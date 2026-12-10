# usage: from visionset.kernel.domain import Affine, rotation_about_centre
"""Planar affine and projective maps in the pixel frame, the arithmetic every spatial step shares.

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


@dataclass(frozen=True)
class Homography:
    """``(x, y) ↦ ((a·x + b·y + c) / w, (d·x + e·y + f) / w)`` with ``w = g·x + h·y + i``.

    A projective map of the plane, in the same pixel-edge frame as :class:`Affine`:
    it keeps straight lines straight but not parallel ones parallel. Its use is
    a canvas mapped onto a convex quadrilateral near it, where ``w`` stays
    positive over the canvas both ways, so no point it is asked about crosses
    the horizon. :meth:`coefficients` of the inverse are the eight Pillow's
    ``Image.transform(..., Image.Transform.PERSPECTIVE, data)`` expects.
    """

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float
    g: float
    h: float
    i: float = 1.0

    def __call__(self, point: Point) -> Point:
        x, y = point
        w = self.g * x + self.h * y + self.i
        return ((self.a * x + self.b * y + self.c) / w, (self.d * x + self.e * y + self.f) / w)

    def inverse(self) -> Homography:
        """The map undoing this one, scaled so its last coefficient is 1.

        Raises:
            ValueError: the map is singular, or its inverse sends the origin to infinity.
        """
        a, b, c, d, e, f, g, h, i = (
            self.a,
            self.b,
            self.c,
            self.d,
            self.e,
            self.f,
            self.g,
            self.h,
            self.i,
        )
        adjugate = (
            e * i - f * h,
            c * h - b * i,
            b * f - c * e,
            f * g - d * i,
            a * i - c * g,
            c * d - a * f,
            d * h - e * g,
            b * g - a * h,
            a * e - b * d,
        )
        if a * adjugate[0] + b * adjugate[3] + c * adjugate[6] == 0.0:
            raise ValueError("a singular projective map has no inverse")
        last = adjugate[8]
        if last == 0.0:
            raise ValueError("this projective map's inverse sends the origin to infinity")
        return Homography(*(value / last for value in adjugate))

    def coefficients(self) -> tuple[float, float, float, float, float, float, float, float]:
        """``(a, b, c, d, e, f, g, h)`` over ``i``, the order Pillow's perspective reads them in."""
        i = self.i
        return (
            self.a / i,
            self.b / i,
            self.c / i,
            self.d / i,
            self.e / i,
            self.f / i,
            self.g / i,
            self.h / i,
        )


PlaneMap = Affine | Homography
"""A map of the pixel plane a spatial step moves labels and pixels through."""


def quad_warp(
    width: float, height: float, corners: tuple[Point, Point, Point, Point]
) -> Homography:
    """The projective map taking a ``width × height`` canvas's corners to ``corners``.

    ``corners`` are where the top-left, top-right, bottom-right and bottom-left
    corners land, in that order, and must be a convex quadrilateral. The unit
    square's closed form (Heckbert 1989) after scaling the canvas onto it.

    Raises:
        ValueError: the corners are collinear in a way no projective map reaches.
    """
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
    dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    det = dx1 * dy2 - dx2 * dy1
    if det == 0.0:
        raise ValueError("the corners of a projective warp are not a quadrilateral")
    g = (dx3 * dy2 - dx2 * dy3) / det
    h = (dx1 * dy3 - dx3 * dy1) / det
    a, b, c = x1 - x0 + g * x1, x3 - x0 + h * x3, x0
    d, e, f = y1 - y0 + g * y1, y3 - y0 + h * y3, y0
    return Homography(
        a / width, b / height, c, d / width, e / height, f, g / width, h / height, 1.0
    )


def horizontal_flip(width: float) -> Affine:
    """The mirror left to right of a ``width``-wide image: ``(x, y) ↦ (W - x, y)``."""
    return Affine(-1.0, 0.0, width, 0.0, 1.0, 0.0)


def vertical_flip(height: float) -> Affine:
    """The mirror top to bottom of a ``height``-high image: ``(x, y) ↦ (x, H - y)``."""
    return Affine(1.0, 0.0, 0.0, 0.0, -1.0, height)
