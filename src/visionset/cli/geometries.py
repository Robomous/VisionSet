# usage: from visionset.cli.geometries import geometry_app
"""``visionset geometry`` — which shapes an annotation can carry in this build."""

from __future__ import annotations

from typing import Final

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, table
from visionset.kernel.domain import IMPLEMENTED_GEOMETRIES

geometry_app = typer.Typer(help="Which geometries an annotation can carry.", no_args_is_help=True)

_COLUMNS: Final = ("NAME",)


@geometry_app.command("list")
def geometry_list(json_out: JsonOption = False) -> None:
    """List every geometry a class may declare, by name.

    A schema whose class names a geometry outside this list is refused when it is saved.
    """
    names = sorted(IMPLEMENTED_GEOMETRIES)
    if json_out:
        document(wire.page([{"name": name.value} for name in names]))
        return
    table(_COLUMNS, [(name.value,) for name in names])
