# usage: from visionset.kernel.domain import Affine, rotation_about_centre
"""Planar affine maps in the pixel frame, the one arithmetic every spatial step shares.

**The frame.** Coordinates are continuous and pixel-edge: ``(0, 0)`` is the
top-left corner of the top-left pixel, ``x`` grows right and ``y`` grows down,
pixel ``(i, j)`` covers ``[i, i + 1) × [j, j + 1)`` and its centre is
``(i + 0.5, j + 0.5)``. A ``W × H`` image spans ``[0, W] × [0, H]`` and its
centre is ``(W / 2, H / 2)``, whether ``W`` and ``H`` are odd or even. Every
label coordinate is already in this frame, the mask rasterizer samples pixel
centres in it, and Pillow's affine transform samples output pixel centres in
it too — so a label moved by a map and pixels resampled through the same map
agree without a half-pixel correction anywhere.

An :class:`Affine` sends ``(x, y)`` to ``(a·x + b·y + c, d·x + e·y + f)``. A
pixel driver resamples by asking, for each output pixel centre, where it came
from: that is :meth:`Affine.inverse`, whose six coefficients are the ones
Pillow's ``Image.transform(..., Image.Transform.AFFINE, data)`` expects.

**Rotation sense.** A positive angle turns counter-clockwise *on screen*, the
sense ``rot90`` and Pillow's ``rotate`` use. With ``y`` down that is the
matrix ``[[cos θ, sin θ], [-sin θ, cos θ]]``: a point right of the centre moves
up. An :class:`~visionset.kernel.domain.geometry.ObbGeometry`'s ``angle`` turns
clockwise on screen, so a rotation by ``θ`` takes it to ``angle - θ``.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin, tan
from typing import Final, Literal

Point = tuple[float, float]


@dataclass(frozen=True)
class Affine:
    """``(x, y) ↦ (a·x + b·y + c, d·x + e·y + f)``, in the pixel-edge frame."""

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float

    def __call__(self, point: Point) -> Point:
        x, y = point
        return (self.a * x + self.b * y + self.c, self.d * x + self.e * y + self.f)

    def then(self, other: Affine) -> Affine:
        """This map followed by ``other``."""
        return Affine(
            a=other.a * self.a + other.b * self.d,
            b=other.a * self.b + other.b * self.e,
            c=other.a * self.c + other.b * self.f + other.c,
            d=other.d * self.a + other.e * self.d,
            e=other.d * self.b + other.e * self.e,
            f=other.d * self.c + other.e * self.f + other.f,
        )

    @property
    def determinant(self) -> float:
        """The linear part's determinant: the factor the map scales areas by, signed."""
        return self.a * self.e - self.b * self.d

    def inverse(self) -> Affine:
        """The map undoing this one.

        Raises:
            ValueError: the map is singular, so it has no inverse.
        """
        det = self.determinant
        if det == 0.0:
            raise ValueError("a singular affine map has no inverse")
        a, b, d, e = self.e / det, -self.b / det, -self.d / det, self.a / det
        return Affine(
            a=a, b=b, c=-(a * self.c + b * self.f), d=d, e=e, f=-(d * self.c + e * self.f)
        )

    def coefficients(self) -> tuple[float, float, float, float, float, float]:
        """``(a, b, c, d, e, f)``, the order Pillow's affine transform reads them in."""
        return (self.a, self.b, self.c, self.d, self.e, self.f)


IDENTITY: Final = Affine(1.0, 0.0, 0.0, 0.0, 1.0, 0.0)


def translation(dx: float, dy: float) -> Affine:
    """Every point moved by ``(dx, dy)``."""
    return Affine(1.0, 0.0, dx, 0.0, 1.0, dy)


def rotation(degrees: float, about: Point = (0.0, 0.0)) -> Affine:
    """A turn of ``degrees`` counter-clockwise on screen about ``about``."""
    theta = radians(degrees)
    cosine, sine = cos(theta), sin(theta)
    cx, cy = about
    return (
        translation(-cx, -cy)
        .then(Affine(cosine, sine, 0.0, -sine, cosine, 0.0))
        .then(translation(cx, cy))
    )


def rotation_about_centre(width: int, height: int, degrees: float) -> Affine:
    """A turn of ``degrees`` counter-clockwise about the centre of a ``width × height`` image."""
    return rotation(degrees, about=(width / 2, height / 2))


def scaling(scale_x: float, scale_y: float, about: Point = (0.0, 0.0)) -> Affine:
    """Each axis scaled about ``about``: by one factor, a uniform zoom; by two, a stretch."""
    cx, cy = about
    return (
        translation(-cx, -cy)
        .then(Affine(scale_x, 0.0, 0.0, 0.0, scale_y, 0.0))
        .then(translation(cx, cy))
    )


def shearing(degrees: float, axis: Literal["horizontal", "vertical"], about: Point) -> Affine:
    """A shear of ``degrees`` along one axis, fixing the line through ``about`` across it.

    ``horizontal`` slides each row by ``tan θ`` times its distance below ``about``,
    so a vertical line leans right as it goes down; ``vertical`` slides each
    column by ``tan θ`` times its distance right of ``about``.
    """
    slope = tan(radians(degrees))
    linear = Affine(1.0, slope, 0.0, 0.0, 1.0, 0.0)
    if axis == "vertical":
        linear = Affine(1.0, 0.0, 0.0, slope, 1.0, 0.0)
    cx, cy = about
    return translation(-cx, -cy).then(linear).then(translation(cx, cy))


def horizontal_flip(width: float) -> Affine:
    """The mirror left to right of a ``width``-wide image: ``(x, y) ↦ (W - x, y)``."""
    return Affine(-1.0, 0.0, width, 0.0, 1.0, 0.0)


def vertical_flip(height: float) -> Affine:
    """The mirror top to bottom of a ``height``-high image: ``(x, y) ↦ (x, H - y)``."""
    return Affine(1.0, 0.0, 0.0, 0.0, -1.0, height)
