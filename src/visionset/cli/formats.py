# usage: from visionset.cli.formats import format_app
"""``visionset format`` — which formats this installation actually has.

Two commands, and neither opens a workspace: plugins are discovered from
installed distributions through ``importlib.metadata``, which is a fact about the
process rather than about any dataset. Running either outside a workspace works,
and that is the point — you ask what is available *before* choosing a ``--format``.

It earns a command because the valid values of ``export --format`` depend on what
somebody installed, and without this the only way to find out is to guess and
read the refusal.

``lossy`` is declared by the format itself. A lossy exporter is not broken; it is
one whose file layout cannot express everything a release can hold — a bbox-only
format asked for a polygon — and ``export`` refuses it until ``--allow-lossy``.

``matrix`` adds the importers and what is known about each plugin: the
geometries it carries, and the tests the verification descriptor records for it.
"""

from __future__ import annotations

from typing import Final

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, note, table
from visionset.formats.matrix import COUNTING_GATES, format_matrix
from visionset.formats.registry import exporters, importers

format_app = typer.Typer(help="Inspect installed formats.", no_args_is_help=True)

_COLUMNS: Final = ("NAME", "DIRECTION", "LOSSY")
_MATRIX_COLUMNS: Final = (
    "FORMAT",
    "DIRECTION",
    "GEOMETRIES",
    "DEGRADED",
    "LOSSY",
    "STATUS",
    "EVIDENCE",
)


@format_app.command("list")
def format_list(json_out: JsonOption = False) -> None:
    """List the installed formats by name, each with the directions it supports.

    ``--json`` lists the exporters only: it is the wire's catalog of what
    ``--format`` accepts on export, and ``format matrix --json`` covers both
    directions.
    """
    found = exporters()
    readers = importers()
    installed = [found[name] for name in sorted(found)]
    if json_out:
        document(wire.page([wire.export_format(p) for p in installed]))
        return
    rows = [
        (
            name,
            "both"
            if name in found and name in readers
            else "export"
            if name in found
            else "import",
            "-" if name not in found else "yes" if found[name].lossy else "no",
        )
        for name in sorted(found.keys() | readers.keys())
    ]
    table(_COLUMNS, rows)
    if not rows:
        note("No formats are installed.")


@format_app.command("matrix")
def format_matrix_command(json_out: JsonOption = False) -> None:
    """List every installed format once per direction, with its verification status."""
    matrix = format_matrix()
    if json_out:
        document(wire.format_matrix(matrix))
        return
    table(
        _MATRIX_COLUMNS,
        [
            (
                row.format,
                row.direction,
                ",".join(row.geometries) or "-",
                ",".join(row.degraded_geometries) or "-",
                "-" if row.lossy is None else ("yes" if row.lossy else "no"),
                row.status,
                ",".join(sorted({e.kind for e in row.evidence if e.gate in COUNTING_GATES})) or "-",
            )
            for row in matrix.rows
        ],
    )
    if not matrix.rows:
        note("No formats are installed.")
