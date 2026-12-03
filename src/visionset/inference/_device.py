# usage: from visionset.inference._device import resolved
"""Where a local model actually runs, and whether half precision survives the trip.

**One module because it was two identical methods.** Both local adapters carried
a private ``_resolved_device`` and a ``CPU_FALLBACK_WARNING`` that were the same
text, and adding a third device to two copies is how two copies become two
answers. The rule is promoted here rather than duplicated a third time, which is
the same move ``require_move`` and ``require_draft`` made in the kernel.

**A run-time question, not a configuration one.** What the connection holds is a
*request*, written on a machine that may not be this one; the vocabulary it is
drawn from lives in the kernel, and whether a named device is present right now
lives here. The two are deliberately separate: a device nothing could ever
address is refused when it is written down, and a device this particular machine
does not have is answered at the moment of the call.

**An absent device is refused, never replaced.** A connection asking for a
device this machine does not offer raises ``InferenceDeviceUnavailable``: a
silent run on the CPU is fifty times slower than the one configured, and the
remedy — editing the connection's device — is the caller's to choose. The
runtime layer refuses the same thing before any download or load; this is the
same rule holding at the moment of the call.

**``torch`` is passed in rather than imported**, for the reason the whole package
defers its heavy imports — and with the side benefit that a stub proves every
branch of this on a machine that has neither GPU.
"""

from __future__ import annotations

import os
from functools import cache
from typing import Any, Final

from visionset.inference import _fp16
from visionset.kernel.domain import CUDA, MPS

MPS_FALLBACK_VARIABLE: Final = "PYTORCH_ENABLE_MPS_FALLBACK"
"""What lets an operator Metal has not implemented run on the CPU instead of raising.

torch reads it once, while it registers its Metal backend at ``import torch``:
unset or ``"0"`` makes such an operator raise, and any other value makes it copy
its inputs to the CPU, run there, copy the result back and warn once per
operator. The device of the run does not change: the model and its tensors stay
on ``mps``. Selecting a device the machine lacks is a separate question, refused
by :func:`resolved` and never answered with the CPU.

So it is set in :mod:`visionset.inference`'s module body, the one place certain
to run before this package imports torch, and only with
:func:`os.environ.setdefault`: an operator who exported it, ``0`` included, keeps
that answer, which is the whole of its configuration. Kept because nothing has
shown the shipped models' forward passes are free of such operators on every
supported torch; no test here proves they need it either, and none can without
Apple Silicon. Run with the variable set to ``0`` there before removing it.
"""


def enable_mps_fallback() -> None:
    """Ask for unimplemented Metal operators to run on the CPU, unless already answered.

    Free on every machine that has no Metal at all, which is why it is set
    unconditionally at import and needs no availability check of its own.
    """
    os.environ.setdefault(MPS_FALLBACK_VARIABLE, "1")


def resolved(
    torch: Any, *, device: str, precision: str | None, connection_name: str
) -> tuple[str, bool]:
    """The device this will really run on, and whether it runs in half precision.

    Half precision is CUDA-only, and the test is on the device that *survived*
    rather than on the one that was asked for. fp16 outside CUDA is not the
    conservative choice it looks like: the shims in :mod:`._fp16` exist for
    CUDA's autocast, Metal has no float64 and an inconsistent bfloat16, and
    ``float16`` arithmetic on a CPU is slower than the float32 it was avoiding.
    The kernel's ``precisions_for`` refuses the pairing before it is ever stored;
    this is the same rule holding for a row written before it did.

    Raises:
        InferenceDeviceUnavailable: that device is not on this machine.
    """
    wanted = device.strip()
    if not _present(torch, wanted):
        from visionset.inference import runtime

        raise runtime.device_refusal(
            wanted, offered=runtime.offered(torch), connection_name=connection_name
        )
    return wanted, wanted.startswith(CUDA) and _fp16.wants_half(precision)


def _present(torch: Any, device: str) -> bool:
    """Whether this machine offers that device, right now.

    ``mps`` is asked twice, and the second question is the one that matters.
    ``is_available`` answers *is there a Metal device*, which is not the same as
    *can I put a tensor on it*: on an Intel Mac with a discrete GPU it answers
    true and every allocation then raises ``MPS backend is only supported on
    devices with unified memory``. Measured on an i9 MacBook Pro, macOS 26.6,
    torch 2.13 — ``is_built`` and ``is_available`` both true, ``torch.zeros(1,
    device="mps")`` fatal. Asking ``is_built`` as well would not have helped; it
    is true there too.

    So the second question is asked by *doing it*, which is the only form that
    cannot be wrong, and it is the shape this module already argues for: a
    run-time question answered at the moment of the call.
    """
    if device.startswith(CUDA):
        if not torch.cuda.is_available():
            return False
        _, _, ordinal = device.partition(":")
        return not ordinal or int(ordinal) < int(torch.cuda.device_count())
    if device == MPS:
        return bool(torch.backends.mps.is_available()) and _mps_serves(torch)
    return True


@cache
def _mps_serves(torch: Any) -> bool:
    """Whether Metal will really take a tensor, asked by handing it one.

    **Cached on the array library itself**, so the cost is one allocation of one
    element per process rather than per suggestion — and so that a test handing
    in a different stub gets a different answer without having to clear
    anything, which is what keeps this probe as injectable as the two
    availability flags beside it.

    Only ``RuntimeError`` is caught, because that is what an unusable backend
    raises. Anything else — a stub missing ``zeros``, an import that half
    happened — is a surprise this function has no business converting into a
    quiet "no GPU here", which is the most expensive kind of wrong answer a
    fallback can give.
    """
    try:
        torch.zeros(1, device=MPS)
    except RuntimeError:
        return False
    return True
