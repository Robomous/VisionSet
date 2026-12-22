"""The five modules `export.py` traces, built from upstream's own layers.

Upstream is `facebookresearch/sam2` at the revision `export.py` pins, and its checkout must be
importable before this module is. Each class names the upstream code it stands in for. The
weights and layers are upstream's; what is rewritten is what the opset 17 TorchScript exporter
cannot take, or what upstream decides with a Python branch:

- `Hiera._get_pos_embed` is constant at 1024 px, so its value is stored instead of its bicubic
  resize.
- The antialiased mask downsample is an explicit triangle convolution.
- Rotary embeddings use real cosine and sine tables instead of complex tensors.
- Branches on prompt type, mask presence and object presence become `torch.where` on inputs.

Every table is a persistent buffer: the tracer copies a non-persistent one at each use, which
multiplies the size of `memory_attention`.
"""

from __future__ import annotations

import math
from typing import Any

import torch
import torch.nn.functional as F
from sam2.modeling.sam2_base import NO_OBJ_SCORE
from sam2.modeling.sam2_utils import get_1d_sine_pe
from torch import Tensor, nn

EMBED_DIM = 256
MEMORY_DIM = 64
GRID = 64
TOKENS = GRID * GRID
IMAGE_SIZE = 1024
LOW_RES = 256
POINTER_TOKENS = EMBED_DIM // MEMORY_DIM


class VisionEncoder(nn.Module):
    """`SAM2Base.forward_image`, plus the embedding a point or box seed decodes from."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model
        trunk = model.image_encoder.trunk
        with torch.no_grad():
            self.register_buffer("pos_embed", trunk._get_pos_embed((LOW_RES, LOW_RES)).clone())
        trunk._get_pos_embed = lambda _hw: self.pos_embed

    def forward(self, pixel_values: Tensor) -> tuple[Tensor, ...]:
        high_res_0, high_res_1, embedding = self.model.forward_image(pixel_values)["backbone_fpn"]
        embedding = embedding.reshape(1, EMBED_DIM, GRID, GRID)
        no_memory = embedding + self.model.no_mem_embed.view(1, -1, 1, 1)
        return (
            embedding,
            no_memory.reshape(1, EMBED_DIM, GRID, GRID),
            high_res_0.reshape(1, 32, 256, 256),
            high_res_1.reshape(1, 64, 128, 128),
        )


class MaskPrompt(nn.Module):
    """The weighted half of `SAM2Base._use_mask_as_output`, for a seed given as a mask."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.mask_downsample = model.mask_downsample
        taps = torch.tensor([1.0, 3, 5, 7, 7, 5, 3, 1]) / 32
        self.register_buffer("kernel", torch.outer(taps, taps)[None, None])
        # Two of the eight taps fall outside the image at each edge.
        weight = torch.ones(LOW_RES)
        weight[0] = weight[-1] = 28 / 32
        self.register_buffer("row_weight", weight.view(1, 1, LOW_RES, 1).clone())
        self.register_buffer("column_weight", weight.view(1, 1, 1, LOW_RES).clone())

    def forward(self, mask: Tensor) -> tuple[Tensor, Tensor]:
        logits = mask * 20.0 - 10.0
        low_res = F.conv2d(logits, self.kernel, stride=4, padding=2)
        return self.mask_downsample(mask), low_res / self.row_weight / self.column_weight


class MaskDecoder(nn.Module):
    """`SAM2Base._forward_sam_heads`: prompt encoder, decoder, mask choice and object pointer."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model

    def forward(
        self,
        image_embeddings: Tensor,
        high_res_features_0: Tensor,
        high_res_features_1: Tensor,
        point_coords: Tensor,
        point_labels: Tensor,
        mask_prompt: Tensor,
        has_mask_prompt: Tensor,
        multimask_output: Tensor,
    ) -> tuple[Tensor, ...]:
        prompt_encoder = self.model.sam_prompt_encoder
        decoder = self.model.sam_mask_decoder
        dense = torch.where(
            has_mask_prompt.view(1, 1, 1, 1) > 0,
            prompt_encoder._embed_masks(mask_prompt),
            prompt_encoder.no_mask_embed.weight.reshape(1, -1, 1, 1),
        )
        masks, ious, tokens, score = decoder.predict_masks(
            image_embeddings=image_embeddings,
            image_pe=prompt_encoder.get_dense_pe(),
            sparse_prompt_embeddings=prompt_encoder._embed_points(
                point_coords, point_labels, pad=True
            ),
            dense_prompt_embeddings=dense,
            repeat_image=False,
            high_res_features=[high_res_features_0, high_res_features_1],
        )
        single_mask, single_iou = decoder._dynamic_multimask_via_stability(masks, ious)
        best = torch.argmax(ious[:, 1:], dim=-1) + 1
        multimask = multimask_output.view(1, 1) > 0
        mask = torch.where(multimask[..., None, None], masks[:, best], single_mask)
        iou = torch.where(multimask, ious[:, best], single_iou)
        token = torch.where(multimask, tokens[:, best][:, 0], tokens[:, 0])
        present = score > 0
        mask = torch.where(present[..., None, None], mask, torch.full_like(mask, NO_OBJ_SCORE))
        pointer = torch.where(present, self.model.obj_ptr_proj(token), self.model.no_obj_ptr)
        return (
            mask.reshape(1, 1, LOW_RES, LOW_RES),
            iou.reshape(1, 1),
            pointer.reshape(1, EMBED_DIM),
            score.reshape(1, 1),
        )


class MemoryEncoder(nn.Module):
    """`SAM2Base._encode_new_memory`, starting from the 256 px mask."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model

    def forward(
        self,
        image_embeddings: Tensor,
        low_res_mask: Tensor,
        object_score_logits: Tensor,
        is_prompted_frame: Tensor,
    ) -> Tensor:
        model = self.model
        mask = F.interpolate(
            low_res_mask, size=(IMAGE_SIZE, IMAGE_SIZE), mode="bilinear", align_corners=False
        )
        mask = torch.where(
            is_prompted_frame.view(1, 1, 1, 1) > 0, (mask > 0).float(), torch.sigmoid(mask)
        )
        mask = mask * model.sigmoid_scale_for_mem_enc + model.sigmoid_bias_for_mem_enc
        features = model.memory_encoder(image_embeddings, mask, skip_mask_sigmoid=True)
        absent = 1 - (object_score_logits > 0).float()
        features = (
            features["vision_features"]
            + absent[..., None, None] * model.no_obj_embed_spatial[..., None, None]
        )
        return features.reshape(1, MEMORY_DIM, GRID, GRID)


def _rotate(x: Tensor, cos: Tensor, sin: Tensor) -> Tensor:
    even, odd = x[..., 0::2], x[..., 1::2]
    return torch.stack((even * cos - odd * sin, even * sin + odd * cos), dim=-1).flatten(-2)


class _RotaryAttention(nn.Module):
    """`RoPEAttention.forward` for its single head, in real arithmetic."""

    def __init__(self, attention: Any) -> None:
        super().__init__()
        if attention.num_heads != 1:
            raise AssertionError(f"expected one attention head, got {attention.num_heads}")
        self.attention = attention

    def forward(
        self,
        query: Tensor,
        key: Tensor,
        value: Tensor,
        cos: Tensor,
        sin: Tensor,
        spatial_tokens: Any = None,
    ) -> Tensor:
        query = _rotate(self.attention.q_proj(query), cos, sin)
        key = self.attention.k_proj(key)
        value = self.attention.v_proj(value)
        channels = key.shape[-1]
        if spatial_tokens is None:
            key = _rotate(key, cos, sin)
        else:
            # Object pointers follow the spatial tokens and have no position to rotate by.
            spatial = _rotate(key[:, :spatial_tokens].reshape(-1, TOKENS, channels), cos, sin)
            key = torch.cat([spatial.reshape(1, -1, channels), key[:, spatial_tokens:]], dim=1)
        weights = torch.softmax(query @ key.transpose(1, 2) / math.sqrt(channels), dim=-1)
        return self.attention.out_proj(weights @ value)


class MemoryAttention(nn.Module):
    """`MemoryAttention.forward` and the bank half of `_prepare_memory_conditioned_features`."""

    def __init__(self, model: Any) -> None:
        super().__init__()
        self.model = model
        layers = model.memory_attention.layers
        self.self_attention = nn.ModuleList(_RotaryAttention(x.self_attn) for x in layers)
        self.cross_attention = nn.ModuleList(_RotaryAttention(x.cross_attn_image) for x in layers)
        with torch.no_grad():
            position = model.image_encoder.neck.position_encoding(
                torch.zeros(1, EMBED_DIM, GRID, GRID)
            )
            memory_position = model.memory_encoder.position_encoding(
                torch.zeros(1, MEMORY_DIM, GRID, GRID)
            )
        tables = [x.freqs_cis.cpu() for y in layers for x in (y.self_attn, y.cross_attn_image)]
        if not all(torch.equal(table, tables[0]) for table in tables):
            raise AssertionError("the rotary tables differ between layers; one cannot be shared")
        self.register_buffer("cos", tables[0].real.clone())
        self.register_buffer("sin", tables[0].imag.clone())
        self.register_buffer("position", position.flatten(2).transpose(1, 2))
        self.register_buffer("memory_position", memory_position.flatten(2).transpose(1, 2))

    def forward(
        self,
        image_embeddings: Tensor,
        memory_features: Tensor,
        memory_slots: Tensor,
        object_pointers: Tensor,
        object_pointer_offsets: Tensor,
    ) -> Tensor:
        model = self.model
        x = image_embeddings.flatten(2).transpose(1, 2) + 0.1 * self.position

        spatial = memory_features.flatten(2).transpose(1, 2)
        slot_position = model.maskmem_tpos_enc[:, 0][model.num_maskmem - 1 - memory_slots]
        spatial_position = self.memory_position + slot_position

        pointers = object_pointers.reshape(1, -1, MEMORY_DIM)
        pointer_position = model.obj_ptr_tpos_proj(
            get_1d_sine_pe(object_pointer_offsets, dim=EMBED_DIM)
        )
        pointer_position = pointer_position[:, None].expand(-1, POINTER_TOKENS, -1)

        value = torch.cat([spatial.reshape(1, -1, MEMORY_DIM), pointers], dim=1)
        key = value + torch.cat(
            [
                spatial_position.reshape(1, -1, MEMORY_DIM),
                pointer_position.reshape(1, -1, MEMORY_DIM),
            ],
            dim=1,
        )
        spatial_tokens = memory_features.shape[0] * TOKENS
        for layer, self_attention, cross_attention in zip(
            model.memory_attention.layers, self.self_attention, self.cross_attention, strict=True
        ):
            h = layer.norm1(x)
            x = x + self_attention(h, h, h, self.cos, self.sin)
            x = x + cross_attention(layer.norm2(x), key, value, self.cos, self.sin, spatial_tokens)
            x = x + layer.linear2(layer.activation(layer.linear1(layer.norm3(x))))
        x = model.memory_attention.norm(x)
        return x.transpose(1, 2).reshape(1, EMBED_DIM, GRID, GRID)
