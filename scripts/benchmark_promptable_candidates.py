#!/usr/bin/env python3
"""Promptable-segmentation benchmark for VisionSet #1501 (single positive point -> mask).

Models: efficientsam-ti, efficientsam-s, mobilesam (candidates); slimsam, sam2.1 (served today).

    python scripts/benchmark_promptable_candidates.py setup
        # scratch venv + pinned clones + pinned weights, sha256 verified
    $VISIONSET_BENCH_DIR/venv/bin/python scripts/benchmark_promptable_candidates.py all
        # every model x {cpu,cuda}, writes out/results.json + out/results.md
    ... worker --model mobilesam --device cuda   # one cell

Everything is written under VISIONSET_BENCH_DIR (default: a directory in the system temp dir), never
in
the repository, which is only read: the SAM drivers' selection rule (highest predicted IoU of the
three multimask outputs) and the reference fixture image. SlimSAM and SAM 2.1 are read from the
local Hugging Face cache, so fetch them first (`visionset` connection download, or `hf download`).
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
from pathlib import Path

HERE = Path(
    os.environ.get(
        "VISIONSET_BENCH_DIR", Path(tempfile.gettempdir()) / "visionset-promptable-bench"
    )
)
HERE.mkdir(parents=True, exist_ok=True)
SRC = HERE / "src"
WEIGHTS = HERE / "weights"
OUT = HERE / "out"
REPO = Path(__file__).resolve().parent.parent
FIXTURE_PY = REPO / "scripts" / "browser_models" / "efficientsam" / "fixture.py"
HF_HOME = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"

PINS = {
    "efficientsam_code": (
        "https://github.com/yformer/EfficientSAM.git",
        "d525f622e6f640acf5a0fc37c7ca1f243da5bde0",
    ),
    "mobilesam_code": (
        "https://github.com/ChaoningZhang/MobileSAM.git",
        "f706ad9c4eb7f219c00d9050e46328518ffb65d2",
    ),
}
HF_REV = "1cf49585c39567bfc49e991ab8eb31f491ad4877"
WEIGHT_FILES = {
    "efficient_sam_vitt.pt": (
        "dff858b19600a46461cbb7de98f796b23a7a888d9f5e34c0b033f7d6eb9e4e6a",
        f"https://huggingface.co/yunyangx/EfficientSAM/resolve/{HF_REV}/efficient_sam_vitt.pt",
    ),
    "efficient_sam_vits.pt": (
        "339376940b92351ae26dd1162e2305a1cc6f5cde735105e91286251abd9a6b65",
        f"https://huggingface.co/yunyangx/EfficientSAM/resolve/{HF_REV}/efficient_sam_vits.pt",
    ),
}
MOBILESAM_WEIGHT_SHA = "6dbb90523a35330fedd7f1d3dfc66f995213d81b29a5ca8108dbcdd4e37d6c2f"
TORCH_PINS = [
    "torch==2.15.0",
    "torchvision==0.29.2",
    "transformers==5.26.0",
    "timm",
    "opencv-python-headless",
    "numpy",
    "pillow",
    "psutil",
]

MODELS = ["efficientsam-ti", "efficientsam-s", "mobilesam", "slimsam", "sam2.1"]
HF_MODELS = {
    "slimsam": ("Zigeng/SlimSAM-uniform-77", "sam"),
    "sam2.1": ("facebook/sam2.1-hiera-tiny", "sam2"),
}
THREADS = 12
TIMED_ENCODE, TIMED_DECODE, WARMUP = 15, 30, 2
SEED = 1501
CPU_TIMING_REPEATS = 2


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- setup
def setup() -> None:
    SRC.mkdir(exist_ok=True)
    WEIGHTS.mkdir(exist_ok=True)
    if not (HERE / "venv").exists():
        subprocess.run(["uv", "venv", "-q", "--python", "3.13", str(HERE / "venv")], check=True)
        subprocess.run(
            ["uv", "pip", "install", "-q", "--python", str(HERE / "venv/bin/python"), *TORCH_PINS],
            check=True,
        )
    for key, (url, sha) in PINS.items():
        d = SRC / key.split("_")[0]
        if not d.exists():
            subprocess.run(["git", "clone", "-q", url, str(d)], check=True)
        subprocess.run(["git", "-C", str(d), "checkout", "-q", sha], check=True)
        got = subprocess.run(
            ["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        assert got == sha, (key, got)
    for name, (digest, url) in WEIGHT_FILES.items():
        p = WEIGHTS / name
        if not p.exists():
            urllib.request.urlretrieve(url, p)
        assert sha256(p) == digest, f"{name} sha256 mismatch"
    assert sha256(SRC / "mobilesam/weights/mobile_sam.pt") == MOBILESAM_WEIGHT_SHA
    print("setup ok")


# --------------------------------------------------------------------------- synthetic data
def _polygon(rng, cx, cy, rx, ry, kind):
    import numpy as np

    if kind == "ellipse":
        n, jitter = 72, 0.0
    else:
        n, jitter = int(rng.integers(5, 9)), 0.25
    theta0 = rng.uniform(0, 2 * np.pi)
    ang = np.sort(
        theta0
        + np.linspace(0, 2 * np.pi, n, endpoint=False)
        + rng.uniform(-0.15, 0.15, n) * (kind != "ellipse")
    )
    rad = 1.0 + rng.uniform(-jitter, jitter, n)
    rot = rng.uniform(0, np.pi)
    x, y = rx * rad * np.cos(ang), ry * rad * np.sin(ang)
    return [
        (
            float(cx + x[i] * np.cos(rot) - y[i] * np.sin(rot)),
            float(cy + x[i] * np.sin(rot) + y[i] * np.cos(rot)),
        )
        for i in range(n)
    ]


def make_image(rng, w, h, hard=False):
    """Textured background + 1-3 filled convex shapes.

    Object 0 is drawn last (on top), so its GT is its full mask.

    Returns (rgb uint8 HxWx3, [object masks bool HxW], click (x, y) at object 0's centre,
    [centres])."""
    import numpy as np
    from PIL import Image, ImageDraw

    low = rng.random((h // 40 + 2, w // 40 + 2, 3))
    bg = np.asarray(
        Image.fromarray((low * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR),
        dtype=np.float32,
    )
    yy, xx = np.mgrid[0:h, 0:w]
    stripes = 14 * np.sin(xx / rng.uniform(3, 9) + yy / rng.uniform(3, 9))
    bg = 0.55 * bg + 55 + stripes[..., None] + rng.normal(0, 10, (h, w, 3))
    img = np.clip(bg, 0, 255).astype(np.uint8)
    if hard:  # distractor blobs under the objects
        for _ in range(int(rng.integers(3, 6))):
            blob = Image.new("L", (w, h), 0)
            ImageDraw.Draw(blob).polygon(
                _polygon(
                    rng,
                    rng.uniform(0, w),
                    rng.uniform(0, h),
                    rng.uniform(30, 90),
                    rng.uniform(30, 90),
                    "polygon",
                ),
                fill=1,
            )
            bm = np.asarray(blob, dtype=bool)
            img[bm] = np.clip(
                rng.uniform(0, 255, 3) + rng.normal(0, 12, (int(bm.sum()), 3)), 0, 255
            ).astype(np.uint8)
    n_obj = int(rng.integers(1, 4))
    objs, centres = [], []
    for _ in range(n_obj):
        for _try in range(60):
            rx, ry = rng.uniform(38, 110), rng.uniform(38, 110)
            cx = rng.uniform(rx + 8, w - rx - 8)
            cy = rng.uniform(ry + 8, h - ry - 8)
            if all(
                np.hypot(cx - ox, cy - oy) > max(rx, ry) + orad + 12 for ox, oy, orad in centres
            ):
                centres.append((cx, cy, max(rx, ry)))
                objs.append((cx, cy, rx, ry))
                break
    masks, polys = [], []
    for cx, cy, rx, ry in objs:
        poly = _polygon(rng, cx, cy, rx, ry, "ellipse" if rng.random() < 0.5 else "polygon")
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).polygon(poly, fill=1)
        masks.append(np.asarray(m, dtype=bool))
        polys.append(poly)
    out = img.astype(np.float32)
    for i in reversed(range(len(objs))):
        for _try in range(100):
            col = rng.uniform(0, 255, 3)
            if np.linalg.norm(col - img[masks[i]].mean(0)) > (45 if hard else 110):
                break
        tex = col + rng.normal(0, 16 if hard else 7, (h, w, 3))
        out[masks[i]] = tex[masks[i]]
        if hard:
            # two-tone object: an inner patch makes part-versus-whole ambiguous;
            # GT stays the whole object
            cx, cy, rx, ry = objs[i]
            inner = Image.new("L", (w, h), 0)
            ImageDraw.Draw(inner).polygon(
                [(cx + (x - cx) * 0.45, cy + (y - cy) * 0.45) for x, y in polys[i]], fill=1
            )
            im = np.asarray(inner, dtype=bool)
            tex2 = np.clip(col + rng.choice([-1, 1]) * 50, 0, 255) + rng.normal(0, 16, (h, w, 3))
            out[im] = tex2[im]
    out = np.clip(out, 0, 255).astype(np.uint8)
    # GT of object i excludes anything drawn on top of it (objects with lower index)
    gts = []
    for i, m in enumerate(masks):
        g = m.copy()
        for j in range(i):
            g &= ~masks[j]
        gts.append(g)
    click = (objs[0][0], objs[0][1])
    assert gts[0][int(round(click[1])), int(round(click[0]))]
    return out, gts, click, [(o[0], o[1]) for o in objs]


def synthetic_set(n=20, w=640, h=480, hard=False):
    import numpy as np

    rng = np.random.default_rng(SEED + 2 if hard else SEED)
    return [make_image(rng, w, h, hard) for _ in range(n)]


def native_set():
    import numpy as np

    rng = np.random.default_rng(SEED + 1)
    return [make_image(rng, 517, 333), make_image(rng, 333, 517)]


def fixture_prompts():
    spec = importlib.util.spec_from_file_location("efficientsam_fixture", FIXTURE_PY)
    f = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    import numpy as np

    px = f.reference_image()
    assert hashlib.sha256(px.tobytes()).hexdigest() == f.REFERENCE_IMAGE_SHA256
    yy, xx = np.mgrid[0 : f.HEIGHT, 0 : f.WIDTH]
    circle = (xx - f.CIRCLE_CENTER_X) ** 2 + (yy - f.CIRCLE_CENTER_Y) ** 2 <= f.CIRCLE_RADIUS**2
    rect = (xx >= f.RECT_X0) & (xx < f.RECT_X1) & (yy >= f.RECT_Y0) & (yy < f.RECT_Y1)
    rc = ((f.RECT_X0 + f.RECT_X1) / 2, (f.RECT_Y0 + f.RECT_Y1) / 2)
    cc = (float(f.CIRCLE_CENTER_X), float(f.CIRCLE_CENTER_Y))
    pt = np.ascontiguousarray(px.transpose(1, 0, 2))
    return {
        "landscape-rectangle": (px, rect, rc),
        "landscape-circle": (px, circle, cc),
        "portrait-rectangle": (pt, rect.T, (rc[1], rc[0])),
    }


def iou(a, b):
    import numpy as np

    u = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / u) if u else 0.0


# --------------------------------------------------------------------------- adapters
class Adapter:
    """preprocess(img)->st (host side + upload), encode(st)->st with st['emb'].

    decode(st, pts, labels)->(bool HxW, score).
    """

    name = ""
    prompt_notes: dict = {}

    # when set, decode() also stores every multimask output in self.last_all (outside timed runs)
    keep_all = False

    def __init__(self, torch, device):
        self.torch, self.device = torch, device

    def sync(self):
        if self.device.startswith("cuda"):
            self.torch.cuda.synchronize()

    def n_params(self):
        return (
            sum(p.numel() for p in self.model.parameters()),
            sum(p.numel() for p in self.encoder_module().parameters()),
        )


class EfficientSam(Adapter):
    def __init__(self, torch, device, variant):
        super().__init__(torch, device)
        self.variant = variant
        self.name = f"efficientsam-{variant}"

    def weight_files(self):
        return [
            WEIGHTS / ("efficient_sam_vitt.pt" if self.variant == "ti" else "efficient_sam_vits.pt")
        ]

    def prepare(self):
        sys.path.insert(0, str(SRC / "efficientsam"))
        from efficient_sam.efficient_sam import build_efficient_sam

        self._build = build_efficient_sam

    def load(self):
        build_efficient_sam = self._build
        dim, heads = (192, 3) if self.variant == "ti" else (384, 6)
        self.model = (
            build_efficient_sam(dim, heads, checkpoint=str(self.weight_files()[0]))
            .eval()
            .to(self.device)
        )

    def encoder_module(self):
        return self.model.image_encoder

    def preprocess(self, img):
        t = self.torch.from_numpy(img).permute(2, 0, 1).float().div(255.0)[None].to(self.device)
        return {"t": t, "hw": img.shape[:2]}

    def encode(self, st):
        with self.torch.no_grad():
            st["emb"] = self.model.get_image_embeddings(st["t"])
        return st

    def decode(self, st, points, labels):
        torch = self.torch
        h, w = st["hw"]
        pts = torch.tensor([[points]], dtype=torch.float32, device=self.device)
        lab = torch.tensor([[labels]], dtype=torch.int64, device=self.device)
        with torch.no_grad():
            masks, iou_pred = self.model.predict_masks(
                st["emb"],
                pts,
                lab,
                multimask_output=True,
                input_h=h,
                input_w=w,
                output_h=h,
                output_w=w,
            )
        best = int(iou_pred.flatten().argmax())
        if self.keep_all:
            self.last_all = [(masks[0, 0, i] >= 0).cpu().numpy() for i in range(masks.shape[2])]
        return (masks[0, 0, best] >= 0).cpu().numpy(), float(iou_pred.flatten()[best])


class MobileSam(Adapter):
    name = "mobilesam"

    def weight_files(self):
        return [SRC / "mobilesam/weights/mobile_sam.pt"]

    def prepare(self):
        sys.path.insert(0, str(SRC / "mobilesam"))
        from mobile_sam import SamPredictor, sam_model_registry

        self._registry, self._predictor_cls = sam_model_registry, SamPredictor

    def load(self):
        self.model = self._registry["vit_t"](checkpoint=str(self.weight_files()[0]))
        self.model.to(self.device).eval()
        self.predictor = self._predictor_cls(self.model)

    def encoder_module(self):
        return self.model.image_encoder

    def preprocess(self, img):
        p = self.predictor
        resized = p.transform.apply_image(img)
        t = self.torch.as_tensor(resized, device=self.device).permute(2, 0, 1).contiguous()[None]
        return {"t": t, "hw": img.shape[:2]}

    def encode(self, st):
        with self.torch.no_grad():
            self.predictor.set_torch_image(st["t"], st["hw"])
        st["emb"] = self.predictor.features
        return st

    def decode(self, st, points, labels):
        import numpy as np

        self.predictor.features = st["emb"]
        self.predictor.original_size = st["hw"]
        self.predictor.input_size = tuple(st["t"].shape[-2:])
        self.predictor.is_image_set = True
        masks, scores, _ = self.predictor.predict(
            point_coords=np.array(points, dtype=np.float32),
            point_labels=np.array(labels),
            multimask_output=True,
        )
        best = int(scores.argmax())
        if self.keep_all:
            self.last_all = [m.astype(bool) for m in masks]
        return masks[best].astype(bool), float(scores[best])


class HfSam(Adapter):
    def __init__(self, torch, device, key):
        super().__init__(torch, device)
        self.name = key
        self.model_id, self.family = HF_MODELS[key]
        snaps = sorted(
            (HF_HOME / ("models--" + self.model_id.replace("/", "--")) / "snapshots").iterdir()
        )
        assert len(snaps) == 1, snaps
        self.snapshot = snaps[0]

    def weight_files(self):
        return [self.snapshot / "model.safetensors"]

    def prepare(self):
        import transformers

        self._tf = transformers

    def load(self):
        transformers = self._tf
        proc_cls, model_cls = {
            "sam": ("SamProcessor", "SamModel"),
            "sam2": ("AutoProcessor", "Sam2Model"),
        }[self.family]
        kw = {"revision": self.snapshot.name, "local_files_only": True}
        self.processor = getattr(transformers, proc_cls).from_pretrained(self.model_id, **kw)
        self.model = (
            getattr(transformers, model_cls)
            .from_pretrained(self.model_id, dtype=self.torch.float32, use_safetensors=True, **kw)
            .to(self.device)
            .eval()
        )

    def encoder_module(self):
        return self.model.vision_encoder

    def preprocess(self, img):
        from PIL import Image

        inputs = self.processor(images=Image.fromarray(img), return_tensors="pt").to(self.device)
        st = {"inputs": inputs, "hw": img.shape[:2]}
        if self.family == "sam":
            st["reshaped"] = tuple(inputs["reshaped_input_sizes"][0].tolist())
        return st

    def encode(self, st):
        with self.torch.no_grad():
            st["emb"] = self.model.get_image_embeddings(st["inputs"]["pixel_values"])
        return st

    def decode(self, st, points, labels):
        torch = self.torch
        h, w = st["hw"]
        pts = [[float(x), float(y)] for x, y in points]
        with torch.no_grad():
            if self.family == "sam":
                rh, rw = st["reshaped"]
                scaled = [[x * rw / w, y * rh / h] for x, y in pts]
                ip = torch.tensor([[scaled]], dtype=torch.float32, device=self.device)
                il = torch.tensor([[labels]], dtype=torch.long, device=self.device)
                out = self.model(
                    input_points=ip,
                    input_labels=il,
                    image_embeddings=st["emb"],
                    multimask_output=True,
                )
                lifted = self.processor.post_process_masks(
                    out.pred_masks,
                    original_sizes=[[h, w]],
                    reshaped_input_sizes=[[rh, rw]],
                    binarize=True,
                )[0]
            else:
                inp = self.processor(
                    original_sizes=[[h, w]],
                    input_points=[[pts]],
                    input_labels=[[labels]],
                    return_tensors="pt",
                ).to(self.device)
                out = self.model(
                    input_points=inp["input_points"],
                    input_labels=inp["input_labels"],
                    image_embeddings=st["emb"],
                    multimask_output=True,
                )
                lifted = self.processor.post_process_masks(
                    out.pred_masks, original_sizes=[[h, w]], binarize=True
                )[0]
        scores = out.iou_scores.flatten().tolist()
        best = max(range(len(scores)), key=lambda i: scores[i])
        if self.keep_all:
            self.last_all = [m.cpu().numpy().astype(bool) for m in lifted.reshape(-1, h, w)]
        return lifted.reshape(-1, h, w)[best].cpu().numpy().astype(bool), float(scores[best])


def make_adapter(model, torch, device):
    if model.startswith("efficientsam-"):
        return EfficientSam(torch, device, model.split("-")[1])
    if model == "mobilesam":
        return MobileSam(torch, device)
    return HfSam(torch, device, model)


# --------------------------------------------------------------------------- worker
def stats(xs):
    import numpy as np

    return {
        "median_ms": round(float(np.median(xs)), 3),
        "p90_ms": round(float(np.percentile(xs, 90)), 3),
        "min_ms": round(float(min(xs)), 3),
        "n": len(xs),
    }


def rss_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


def worker(model: str, device: str, out_dir: Path, timing_only: bool = False) -> dict:
    os.environ["HF_HUB_OFFLINE"] = "1"
    import numpy as np
    import psutil
    import torch

    torch.set_num_threads(THREADS)
    res = {
        "model": model,
        "device_requested": device,
        "torch_threads": torch.get_num_threads(),
        "torch_interop_threads": torch.get_num_interop_threads(),
    }
    modules_before = set(sys.modules)
    load_start = os.getloadavg()[0]
    dev = "cpu"
    if device == "cuda":
        dev = "cuda:0"
        res["gpu"] = torch.cuda.get_device_name(0)
        assert "4070" in res["gpu"], f"cuda:0 is {res['gpu']}, expected the RTX 4070"
        torch.cuda.init()
        torch.zeros(1, device=dev)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats(0)
    ad = make_adapter(model, torch, dev)
    res["rss_before_load_mb"] = round(psutil.Process().memory_info().rss / 2**20, 1)
    t0 = time.perf_counter()
    ad.prepare()
    res["import_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    ad.load()
    ad.sync()
    res["cold_load_s"] = round(time.perf_counter() - t0, 3)
    res["imported_modules_nonstdlib"] = sorted(
        {m.split(".")[0] for m in set(sys.modules) - modules_before}
        - set(sys.stdlib_module_names)
        - {"__main__"}
        - {m for m in sys.modules if m.startswith("_")}
    )
    res["weight_files"] = [
        {"file": str(p), "bytes": p.stat().st_size, "sha256": sha256(p)} for p in ad.weight_files()
    ]
    total, enc = ad.n_params()
    res["params_total"], res["params_image_encoder"] = total, enc
    res["input_resolution"] = 1024
    res["precision"] = "fp32"

    synth = synthetic_set()
    img0, gts0, click0, _ = synth[0]
    # first call (lazy kernel init, allocator, autotune), kept separate from steady state
    t0 = time.perf_counter()
    st = ad.encode(ad.preprocess(img0))
    ad.decode(st, [click0], [1])
    ad.sync()
    res["first_call_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    for _ in range(WARMUP):
        st = ad.encode(ad.preprocess(img0))
        ad.decode(st, [click0], [1])
    ad.sync()
    pre, enc_t, dec_t = [], [], []
    for _ in range(TIMED_ENCODE):
        t0 = time.perf_counter()
        st = ad.preprocess(img0)
        ad.sync()
        t1 = time.perf_counter()
        ad.encode(st)
        ad.sync()
        t2 = time.perf_counter()
        pre.append((t1 - t0) * 1000)
        enc_t.append((t2 - t1) * 1000)
    for _ in range(WARMUP):
        ad.decode(st, [click0], [1])
    for _ in range(TIMED_DECODE):
        t0 = time.perf_counter()
        ad.decode(st, [click0], [1])  # returns a host bool mask, so the device is already drained
        dec_t.append((time.perf_counter() - t0) * 1000)
    res["timing_image"] = "synthetic[0], 640x480"
    res["preprocess"], res["encode"], res["decode"] = stats(pre), stats(enc_t), stats(dec_t)
    res["encode_plus_decode_median_ms"] = round(
        res["preprocess"]["median_ms"] + res["encode"]["median_ms"] + res["decode"]["median_ms"], 3
    )

    if timing_only:
        res["peak_rss_mb"] = rss_mb()
        res["loadavg_start_end"] = [round(load_start, 2), round(os.getloadavg()[0], 2)]
        return res

    def quality(images):
        ious, oracle, pscores, picks = [], [], [], []
        ad.keep_all = True
        for img, gts, click, _c in images:
            st = ad.encode(ad.preprocess(img))
            m, s = ad.decode(st, [click], [1])
            assert m.shape == img.shape[:2]
            all_i = [iou(x, gts[0]) for x in ad.last_all]
            ious.append(iou(m, gts[0]))
            oracle.append(max(all_i))
            picks.append(int(np.argmax([iou(x, m) for x in ad.last_all])))
            pscores.append(s)
        ad.keep_all = False
        return {
            "n": len(ious),
            "mean_iou": round(float(np.mean(ious)), 4),
            "median_iou": round(float(np.median(ious)), 4),
            "min_iou": round(float(min(ious)), 4),
            "frac_iou_ge_0.8": round(float(np.mean([i >= 0.8 for i in ious])), 3),
            "oracle_best_of_3_mean_iou": round(float(np.mean(oracle)), 4),
            "mean_predicted_iou": round(float(np.mean(pscores)), 4),
            "chosen_mask_index_counts": [picks.count(i) for i in range(3)],
            "per_image_iou": [round(i, 4) for i in ious],
        }

    # quality: 20 synthetic 640x480 images, click at object 0's centre; "hard" adds clutter,
    # low contrast and a
    # two-tone object (inner patch), so part-versus-whole ambiguity decides the top-ranked mask
    res["quality_synthetic"] = quality(synth)
    res["quality_hard"] = quality(synthetic_set(hard=True))

    # negative-point probe: positive on object 0, negative on object 1 (images with >= 2 objects)
    pos_only, with_neg, ious_pos, ious_neg = [], [], [], []
    for img, gts, click, centres in synth:
        if len(gts) < 2:
            continue
        st = ad.encode(ad.preprocess(img))
        neg = centres[1]
        a, _ = ad.decode(st, [click], [1])
        b, _ = ad.decode(st, [click, neg], [1, 0])
        pos_only.append(float((a & gts[1]).sum() / gts[1].sum()))
        with_neg.append(float((b & gts[1]).sum() / gts[1].sum()))
        ious_pos.append(iou(a, gts[0]))
        ious_neg.append(iou(b, gts[0]))
    res["negative_point_probe"] = {
        "n_images": len(pos_only),
        "mean_leak_into_obj1_pos_only": round(float(np.mean(pos_only)), 4),
        "mean_leak_into_obj1_with_negative": round(float(np.mean(with_neg)), 4),
        "mean_iou_obj0_pos_only": round(float(np.mean(ious_pos)), 4),
        "mean_iou_obj0_with_negative": round(float(np.mean(ious_neg)), 4),
    }

    # native-coordinate handling: non-square, non-1024 inputs
    native = []
    for img, gts, click, _c in native_set():
        st = ad.encode(ad.preprocess(img))
        m, _ = ad.decode(st, [click], [1])
        native.append(
            {
                "image_hw": list(img.shape[:2]),
                "mask_hw": list(m.shape),
                "shape_ok": tuple(m.shape) == tuple(img.shape[:2]),
                "iou_vs_gt": round(iou(m, gts[0]), 4),
            }
        )
    res["native_resolution"] = native

    # repo fixture: masks saved for cross-model agreement, plus IoU vs the fixture's own region
    masks, fx = {}, {}
    for name, (img, gt, click) in fixture_prompts().items():
        st = ad.encode(ad.preprocess(img))
        m, s = ad.decode(st, [click], [1])
        masks[name] = np.packbits(m)
        fx[name] = {
            "iou_vs_fixture_region": round(iou(m, gt), 4),
            "mask_hw": list(m.shape),
            "predicted_iou": round(s, 4),
        }
    res["fixture"] = fx
    out_dir.mkdir(exist_ok=True)
    np.savez_compressed(out_dir / f"fixture_masks_{model}_{device}.npz", **masks)

    res["loadavg_start_end"] = [round(x, 2) for x in (load_start, os.getloadavg()[0])]
    res["peak_rss_mb"] = rss_mb()
    if device == "cuda":
        res["peak_cuda_allocated_mb"] = round(torch.cuda.max_memory_allocated(0) / 2**20, 1)
        res["peak_cuda_reserved_mb"] = round(torch.cuda.max_memory_reserved(0) / 2**20, 1)
    return res


def run_worker_cli(model, device, timing_only=False, tag=""):
    out = OUT / f"{model}_{device}{tag}.json"
    try:
        res = worker(model, device, OUT, timing_only)
        res["status"] = "ok"
    except Exception:
        res = {
            "model": model,
            "device_requested": device,
            "status": "failed",
            "error": traceback.format_exc(),
        }
    OUT.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    print(f"{model} {device}: {res['status']}")


# --------------------------------------------------------------------------- aggregation
STATIC_DEPS = {}


def static_imports(pkg_dir: Path) -> list[str]:
    mods = set()
    for f in pkg_dir.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods.add(node.module.split(".")[0])
    return sorted(mods - set(sys.stdlib_module_names) - {pkg_dir.name})


def env_info():
    import cv2
    import numpy
    import PIL
    import timm
    import torch
    import torchvision
    import transformers

    def sh(c):
        return subprocess.run(c, shell=True, capture_output=True, text=True).stdout.strip()

    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "timm": timm.__version__,
        "transformers": transformers.__version__,
        "numpy": numpy.__version__,
        "pillow": PIL.__version__,
        "opencv": cv2.__version__,
        "cuda_runtime": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version(),
        "gpus": sh(
            "nvidia-smi --query-gpu=index,name,driver_version,memory.total --format=csv,noheader"
        ),
        "cuda_device_used": "torch cuda:0 = " + torch.cuda.get_device_name(0),
        "cpu": sh("lscpu | grep 'Model name' | sed 's/.*: *//'"),
        "logical_cpus": os.cpu_count(),
        "torch_threads_set": THREADS,
        "kernel": platform.release(),
        "repo_commit": sh(f"git -C {REPO} rev-parse HEAD"),
        "efficientsam_commit": sh(f"git -C {SRC / 'efficientsam'} rev-parse HEAD"),
        "mobilesam_commit": sh(f"git -C {SRC / 'mobilesam'} rev-parse HEAD"),
        "hf_snapshots": {
            k: sorted(
                p.name
                for p in (HF_HOME / ("models--" + v[0].replace("/", "--")) / "snapshots").iterdir()
            )
            for k, v in HF_MODELS.items()
        },
        "image_set_sha256": {
            "easy": hashlib.sha256(b"".join(i[0].tobytes() for i in synthetic_set())).hexdigest(),
            "hard": hashlib.sha256(
                b"".join(i[0].tobytes() for i in synthetic_set(hard=True))
            ).hexdigest(),
        },
    }


def agreement(results):
    import numpy as np

    def load(model, dev):
        p = OUT / f"fixture_masks_{model}_{dev}.npz"
        if not p.exists():
            return None
        z = np.load(p)
        out = {}
        for k in z.files:
            h, w = (384, 512) if k.startswith("landscape") else (512, 384)
            out[k] = np.unpackbits(z[k])[: h * w].reshape(h, w).astype(bool)
        return out

    ag = {}
    for dev in ("cpu", "cuda"):
        ref = load("sam2.1", dev)
        if ref is None:
            continue
        for m in MODELS:
            if m == "sam2.1":
                continue
            got = load(m, dev)
            if got is None:
                continue
            ag[f"{m}|{dev}"] = {k: round(iou(got[k], ref[k]), 4) for k in ref} | {
                "mean": round(float(np.mean([iou(got[k], ref[k]) for k in ref])), 4)
            }
    return ag


def table(results):
    def g(m, d, *path):
        r = results.get(f"{m}|{d}")
        if not r or r.get("status") != "ok":
            return "FAILED"
        for p in path:
            r = r[p]
        return r

    rows = ["| metric | " + " | ".join(MODELS) + " |", "|---|" + "---|" * len(MODELS)]

    def row(label, fn):
        rows.append(f"| {label} | " + " | ".join(str(fn(m)) for m in MODELS) + " |")

    row(
        "cpu/cuda loadavg(1m) at start (machine was shared)",
        lambda m: f"{g(m, 'cpu', 'loadavg_start_end')[0]}/{g(m, 'cuda', 'loadavg_start_end')[0]}",
    )
    row(
        "weights on disk (MB)",
        lambda m: (
            round(g(m, "cpu", "weight_files")[0]["bytes"] / 1e6, 1)
            if g(m, "cpu") != "FAILED"
            else "FAILED"
        ),
    )
    row(
        "params total / image encoder (M)",
        lambda m: (
            "FAILED"
            if g(m, "cpu") == "FAILED"
            else (
                f"{g(m, 'cpu', 'params_total') / 1e6:.1f} / "
                f"{g(m, 'cpu', 'params_image_encoder') / 1e6:.1f}"
            )
        ),
    )
    for d in ("cpu", "cuda"):
        row(f"{d}: import deps (s)", lambda m, d=d: g(m, d, "import_s"))
        row(f"{d}: cold load (s)", lambda m, d=d: g(m, d, "cold_load_s"))
        row(f"{d}: first call (ms)", lambda m, d=d: g(m, d, "first_call_ms"))
        for k in ("preprocess", "encode", "decode"):
            row(
                f"{d}: {k} median / p90 (ms)",
                lambda m, d=d, k=k: (
                    "FAILED"
                    if g(m, d) == "FAILED"
                    else f"{g(m, d, k, 'median_ms')} / {g(m, d, k, 'p90_ms')}"
                ),
            )
        row(f"{d}: peak RSS (MB)", lambda m, d=d: g(m, d, "peak_rss_mb"))
    row(
        "cuda: peak allocated / reserved (MB)",
        lambda m: (
            "FAILED"
            if g(m, "cuda") == "FAILED"
            else (
                f"{g(m, 'cuda', 'peak_cuda_allocated_mb')} / "
                f"{g(m, 'cuda', 'peak_cuda_reserved_mb')}"
            )
        ),
    )
    for d in ("cpu", "cuda"):
        row(
            f"{d}: easy-set IoU mean / median (n=20)",
            lambda m, d=d: (
                "FAILED"
                if g(m, d) == "FAILED"
                else (
                    f"{g(m, d, 'quality_synthetic', 'mean_iou')} / "
                    f"{g(m, d, 'quality_synthetic', 'median_iou')}"
                )
            ),
        )
        row(
            f"{d}: hard-set IoU mean / median (n=20)",
            lambda m, d=d: (
                "FAILED"
                if g(m, d) == "FAILED"
                else (
                    f"{g(m, d, 'quality_hard', 'mean_iou')} / "
                    f"{g(m, d, 'quality_hard', 'median_iou')}"
                )
            ),
        )
        row(
            f"{d}: hard-set best-of-3 oracle IoU mean",
            lambda m, d=d: (
                "FAILED"
                if g(m, d) == "FAILED"
                else g(m, d, "quality_hard", "oracle_best_of_3_mean_iou")
            ),
        )
    return "\n".join(rows)


def run_all():
    OUT.mkdir(exist_ok=True)
    results = {}
    for m in MODELS:
        for d in ("cpu", "cuda"):
            me = [
                sys.executable,
                str(Path(__file__).resolve()),
                "worker",
                "--model",
                m,
                "--device",
                d,
            ]
            subprocess.run(me, check=False)
            r = json.loads((OUT / f"{m}_{d}.json").read_text())
            if d == "cpu" and r["status"] == "ok":
                # the host is shared with other sessions: repeat timing in fresh processes,
                # keep the quietest run
                runs = [
                    {
                        "encode_median_ms": r["encode"]["median_ms"],
                        "loadavg": r["loadavg_start_end"],
                        "src": "main",
                    }
                ]
                best = r
                for k in range(CPU_TIMING_REPEATS):
                    subprocess.run(me + ["--timing-only", "--tag", f"_rep{k}"], check=False)
                    t = json.loads((OUT / f"{m}_{d}_rep{k}.json").read_text())
                    if t["status"] != "ok":
                        continue
                    runs.append(
                        {
                            "encode_median_ms": t["encode"]["median_ms"],
                            "loadavg": t["loadavg_start_end"],
                            "src": f"rep{k}",
                        }
                    )
                    if t["encode"]["median_ms"] < best["encode"]["median_ms"]:
                        best = t
                for key in (
                    "preprocess",
                    "encode",
                    "decode",
                    "first_call_ms",
                    "loadavg_start_end",
                    "peak_rss_mb",
                    "encode_plus_decode_median_ms",
                ):
                    r[key] = best[key]
                r["timing_repeats"] = runs
                r["timing_source"] = (
                    f"quietest of {len(runs)} fresh-process runs (lowest encode median)"
                )
            results[f"{m}|{d}"] = r
    final = {
        "env": env_info(),
        "config": {
            "warmup": WARMUP,
            "timed_encode": TIMED_ENCODE,
            "timed_decode": TIMED_DECODE,
            "seed": SEED,
            "selection": "highest predicted IoU of 3 multimask outputs",
        },
        "results": results,
        "agreement_vs_sam2.1_on_fixture": agreement(results),
        "static_imports": {
            "efficient_sam": static_imports(SRC / "efficientsam/efficient_sam"),
            "mobile_sam": static_imports(SRC / "mobilesam/mobile_sam"),
        },
    }
    (OUT / "results.json").write_text(json.dumps(final, indent=1))
    (OUT / "results.md").write_text(table(results) + "\n")
    print(table(results))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "all", "worker", "table"])
    ap.add_argument("--model")
    ap.add_argument("--device")
    ap.add_argument("--timing-only", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.cmd == "setup":
        setup()
    elif a.cmd == "worker":
        run_worker_cli(a.model, a.device, a.timing_only, a.tag)
    elif a.cmd == "table":
        r = json.loads((OUT / "results.json").read_text())
        print(table(r["results"]))
    else:
        run_all()


if __name__ == "__main__":
    main()
