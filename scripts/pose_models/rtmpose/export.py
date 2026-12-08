"""Convert OpenMMLab's RTMPose-m COCO 256x192 checkpoint to the ONNX graph VisionSet runs.

Reproduces `rtmpose-m_coco-256x192.onnx`, the file the curated manifest
`src/visionset/inference/checkpoint_manifests/robomous--rtmpose-m-coco-256x192.json` pins,
from the upstream checkpoint of open-mmlab/mmpose at 759b39c13fea6ba094afc1fa932f51dc1b11cbf9
(`configs/body_2d_keypoint/rtmpose/coco/rtmpose-m_8xb256-420e_coco-256x192.py`).

mmpose, mmcv and mmdet are not installed. The network is re-stated below in plain PyTorch,
module for module, under the upstream parameter names, and the checkpoint's state dict is
loaded into it with `strict=True`, so a missing, extra or misshapen tensor fails the run. The
graph holds the network and nothing else: no normalisation, no crop, no SimCC decode; the
driver does those (`src/visionset/inference/rtmpose_provider.py`).

Every step fails the run rather than warning:

  1. verify the checkpoint's size and SHA-256 before `torch.load` reads it
  2. load the state dict strictly into the re-stated network
  3. export through the TorchScript tracer (`dynamo=False`), opset 17, dynamic batch, then
     declare the outputs' joint axis as 17: the tracer names it symbolically
     (`MatMulsimcc_x_dim_1`) once the batch axis is dynamic, though it is fixed by the head
  4. `onnx.checker.check_model`, the input and output names, and one ONNX Runtime run
     compared with PyTorch's answer on the same input
  5. print the file's size and SHA-256 for the manifest

Run, after `uv sync --locked --group browser-models` (torch, onnx, onnxruntime):

    uv run python scripts/pose_models/rtmpose/export.py \\
        --checkpoint rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192-d8dd5ca4_20230127.pth \\
        --out rtmpose-m_coco-256x192.onnx

The checkpoint is published by OpenMMLab at
https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192-d8dd5ca4_20230127.pth
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

CHECKPOINT_SIZE = 54535816
CHECKPOINT_SHA256 = "929f00f2d84764aa0297decf13a84556642e43cbf5fca8cfb16e7326d92dfd97"
OPSET = 17
INPUT_SHAPE = (1, 3, 256, 192)
JOINTS = 17
SIMCC_SPLIT_RATIO = 2.0
PARITY_TOLERANCE = 1e-4


def _network() -> Any:
    import torch
    import torch.nn.functional as functional
    from torch import nn

    class ConvModule(nn.Module):
        def __init__(
            self, inputs: int, outputs: int, kernel: int = 1, stride: int = 1, groups: int = 1
        ):
            super().__init__()
            self.conv = nn.Conv2d(
                inputs, outputs, kernel, stride, kernel // 2, groups=groups, bias=False
            )
            self.bn = nn.BatchNorm2d(outputs, eps=1e-5, momentum=0.1)
            self.act = nn.SiLU()

        def forward(self, x: Any) -> Any:
            return self.act(self.bn(self.conv(x)))

    class DepthwiseSeparable(nn.Module):
        def __init__(self, inputs: int, outputs: int, kernel: int):
            super().__init__()
            self.depthwise_conv = ConvModule(inputs, inputs, kernel, groups=inputs)
            self.pointwise_conv = ConvModule(inputs, outputs, 1)

        def forward(self, x: Any) -> Any:
            return self.pointwise_conv(self.depthwise_conv(x))

    class Block(nn.Module):
        def __init__(self, channels: int, identity: bool):
            super().__init__()
            self.conv1 = ConvModule(channels, channels, 3)
            self.conv2 = DepthwiseSeparable(channels, channels, 5)
            self.identity = identity

        def forward(self, x: Any) -> Any:
            y = self.conv2(self.conv1(x))
            return x + y if self.identity else y

    class ChannelAttention(nn.Module):
        def __init__(self, channels: int):
            super().__init__()
            self.fc = nn.Conv2d(channels, channels, 1)

        def forward(self, x: Any) -> Any:
            return x * functional.hardsigmoid(self.fc(functional.adaptive_avg_pool2d(x, 1)))

    class CSPLayer(nn.Module):
        def __init__(self, inputs: int, outputs: int, blocks: int, identity: bool):
            super().__init__()
            middle = int(outputs * 0.5)
            self.main_conv = ConvModule(inputs, middle, 1)
            self.short_conv = ConvModule(inputs, middle, 1)
            self.final_conv = ConvModule(2 * middle, outputs, 1)
            self.blocks = nn.Sequential(*[Block(middle, identity) for _ in range(blocks)])
            self.attention = ChannelAttention(2 * middle)

        def forward(self, x: Any) -> Any:
            joined = torch.cat([self.blocks(self.main_conv(x)), self.short_conv(x)], 1)
            return self.final_conv(self.attention(joined))

    class SPPBottleneck(nn.Module):
        def __init__(self, inputs: int, outputs: int):
            super().__init__()
            middle = inputs // 2
            self.conv1 = ConvModule(inputs, middle, 1)
            self.conv2 = ConvModule(middle * 4, outputs, 1)

        def forward(self, x: Any) -> Any:
            x = self.conv1(x)
            pooled = [functional.max_pool2d(x, k, 1, k // 2) for k in (5, 9, 13)]
            return self.conv2(torch.cat([x, *pooled], 1))

    class CSPNeXt(nn.Module):
        """CSPNeXt-m: deepen 0.67, widen 0.75, as the config's backbone states."""

        def __init__(self) -> None:
            super().__init__()
            self.stem = nn.Sequential(
                ConvModule(3, 24, 3, 2), ConvModule(24, 24, 3), ConvModule(24, 48, 3)
            )
            stages = (
                (48, 96, 2, True, False),
                (96, 192, 4, True, False),
                (192, 384, 4, True, False),
                (384, 768, 2, False, True),
            )
            for index, (inputs, outputs, blocks, identity, spp) in enumerate(stages, 1):
                layers: list[nn.Module] = [ConvModule(inputs, outputs, 3, 2)]
                if spp:
                    layers.append(SPPBottleneck(outputs, outputs))
                layers.append(CSPLayer(outputs, outputs, blocks, identity))
                setattr(self, f"stage{index}", nn.Sequential(*layers))

        def forward(self, x: Any) -> Any:
            x = self.stem(x)
            for index in range(1, 5):
                x = getattr(self, f"stage{index}")(x)
            return x

    class ScaleNorm(nn.Module):
        def __init__(self, dim: int, eps: float = 1e-5):
            super().__init__()
            self.scale = dim**-0.5
            self.eps = eps
            self.g = nn.Parameter(torch.ones(1))

        def forward(self, x: Any) -> Any:
            norm = torch.norm(x, dim=-1, keepdim=True) * self.scale
            return x / norm.clamp(min=self.eps) * self.g

    class Scale(nn.Module):
        def __init__(self, dim: int):
            super().__init__()
            self.scale = nn.Parameter(torch.ones(dim))

        def forward(self, x: Any) -> Any:
            return x * self.scale

    class RTMCCBlock(nn.Module):
        """The head's gated attention unit, self-attention, one head, no dropout at inference."""

        def __init__(self, dim: int = 256, s: int = 128, expansion: int = 2):
            super().__init__()
            self.s = s
            self.e = dim * expansion
            self.o = nn.Linear(self.e, dim, bias=False)
            self.uv = nn.Linear(dim, 2 * self.e + s, bias=False)
            self.gamma = nn.Parameter(torch.rand(2, s))
            self.beta = nn.Parameter(torch.rand(2, s))
            self.ln = ScaleNorm(dim)
            self.act = nn.SiLU()
            self.res_scale = Scale(dim)
            self.sqrt_s = math.sqrt(s)

        def forward(self, x: Any) -> Any:
            residual = x
            uv = self.act(self.uv(self.ln(x)))
            u, v, base = torch.split(uv, [self.e, self.e, self.s], dim=2)
            base = base.unsqueeze(2) * self.gamma[None, None, :] + self.beta
            q, k = torch.unbind(base, dim=2)
            kernel = torch.square(functional.relu(torch.bmm(q, k.permute(0, 2, 1)) / self.sqrt_s))
            attended = self.o(u * torch.bmm(kernel, v))
            return self.res_scale(residual) + attended

    class RTMCCHead(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.final_layer = nn.Conv2d(768, 17, 7, 1, 3)
            self.mlp = nn.Sequential(ScaleNorm(48), nn.Linear(48, 256, bias=False))
            self.gau = RTMCCBlock()
            self.cls_x = nn.Linear(256, int(192 * SIMCC_SPLIT_RATIO), bias=False)
            self.cls_y = nn.Linear(256, int(256 * SIMCC_SPLIT_RATIO), bias=False)

        def forward(self, features: Any) -> Any:
            tokens = self.gau(self.mlp(torch.flatten(self.final_layer(features), 2)))
            return self.cls_x(tokens), self.cls_y(tokens)

    class RTMPose(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.backbone = CSPNeXt()
            self.head = RTMCCHead()

        def forward(self, x: Any) -> Any:
            return self.head(self.backbone(x))

    return RTMPose()


def _verified(checkpoint: Path) -> None:
    size = checkpoint.stat().st_size
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    if (size, digest) != (CHECKPOINT_SIZE, CHECKPOINT_SHA256):
        sys.exit(
            f"{checkpoint} is {size} bytes with SHA-256 {digest}; the conversion reads the "
            f"upstream file of {CHECKPOINT_SIZE} bytes with SHA-256 {CHECKPOINT_SHA256}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args()

    _verified(arguments.checkpoint)

    import numpy as np
    import onnx
    import onnxruntime
    import torch

    model = _network()
    state = torch.load(arguments.checkpoint, map_location="cpu", weights_only=False)["state_dict"]
    model.load_state_dict(state, strict=True)
    model.eval()

    sample = torch.randn(*INPUT_SHAPE, generator=torch.Generator().manual_seed(0))
    with tempfile.TemporaryDirectory() as scratch:
        traced = Path(scratch) / "traced.onnx"
        torch.onnx.export(
            model,
            (sample,),
            str(traced),
            opset_version=OPSET,
            input_names=["input"],
            output_names=["simcc_x", "simcc_y"],
            dynamic_axes={"input": {0: "batch"}, "simcc_x": {0: "batch"}, "simcc_y": {0: "batch"}},
            dynamo=False,
        )
        graph = onnx.load(str(traced), load_external_data=True)
    for output in graph.graph.output:
        joints = output.type.tensor_type.shape.dim[1]
        joints.Clear()
        joints.dim_value = JOINTS
    onnx.checker.check_model(graph)
    names = ([one.name for one in graph.graph.input], [one.name for one in graph.graph.output])
    if names != (["input"], ["simcc_x", "simcc_y"]):
        sys.exit(f"the exported graph is named {names}, not input -> simcc_x, simcc_y")
    onnx.save(graph, str(arguments.out), save_as_external_data=False)

    with torch.no_grad():
        expected = [one.numpy() for one in model(sample)]
    session = onnxruntime.InferenceSession(str(arguments.out), providers=["CPUExecutionProvider"])
    answered = session.run(["simcc_x", "simcc_y"], {"input": sample.numpy()})
    worst = max(float(np.abs(a - b).max()) for a, b in zip(expected, answered, strict=True))
    if worst > PARITY_TOLERANCE:
        sys.exit(f"ONNX Runtime differs from PyTorch by {worst}, past {PARITY_TOLERANCE}")

    content = arguments.out.read_bytes()
    print(f"{arguments.out}: {len(content)} bytes, sha256 {hashlib.sha256(content).hexdigest()}")
    print(f"largest difference from PyTorch: {worst:.2e}")


if __name__ == "__main__":
    main()
