"""The augmentation registry and a step's ``version`` and ``params``, on every surface.

REST, the CLI and MCP each project the one kernel registry, so the three
catalogs are compared with each other and with the kernel's own serialization.
A recipe written with a registered version and declared params reads back with
both on every surface, and a legacy recipe keeps the hash it always had.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli import _flow as cli
from tests.fixtures.augmentation_goldens import GOLDENS as GOLDENS_PATH
from tests.mcp import _flow as mcp
from tests.server._api import api_client
from typer.testing import CliRunner

from visionset import wire
from visionset.cli.main import app
from visionset.kernel.domain import (
    AUGMENT_OPERATIONS,
    AugmentOp,
    AugmentParameter,
    ParameterKind,
    RecipeSpec,
    augment_operation,
    augment_operations,
    recipe_hash,
    recipe_presets,
    variant_seed,
)
from visionset.server.models import RecipeSpecBody

GOLDENS: dict[str, Any] = json.loads(GOLDENS_PATH.read_text(encoding="utf-8"))

SIGMA = AugmentParameter(
    name="sigma",
    kind=ParameterKind.FLOAT,
    default=1.0,
    minimum=0.0,
    maximum=3.0,
    exclusive_minimum=True,
    description="test parameter",
)
COUNT = AugmentParameter(
    name="count", kind=ParameterKind.INT, default=1, minimum=1, maximum=4, description="test"
)
FLAG = AugmentParameter(name="flag", kind=ParameterKind.BOOL, default=False, description="test")
HFLIP_V2 = augment_operation(AugmentOp.HFLIP).model_copy(
    update={
        "version": 2,
        "parameters": (*augment_operation(AugmentOp.HFLIP).parameters, COUNT, FLAG, SIGMA),
    }
)

VERSIONED: dict[str, Any] = {
    "target": None,
    "steps": [
        {
            "kind": "augment",
            "op": "hflip",
            "version": 2,
            "params": {"sigma": 2, "flag": True, "count": 3},
        }
    ],
    "variants_per_asset": 1,
}
VERSIONED_READ_BACK = [
    {
        "kind": "augment",
        "op": "hflip",
        "amount": 0.2,
        "version": 2,
        "params": {"count": 3, "flag": True, "sigma": 2.0},
    }
]


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "rest") as made:
        yield made


@pytest.fixture()
def second_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(AUGMENT_OPERATIONS, (AugmentOp.HFLIP, 2), HFLIP_V2)  # type: ignore[index]


def _kernel_catalog() -> dict[str, Any]:
    rows = [one.model_dump(mode="json") for one in augment_operations()]
    return {"items": rows, "total": len(rows)}


def _catalogs(client: TestClient) -> dict[str, Any]:
    response = client.get("/augmentation-operations")
    assert response.status_code == 200, response.text
    printed = CliRunner().invoke(app, ["recipe", "operations", "--json"])
    assert printed.exit_code == 0, printed.output
    return {
        "rest": response.json(),
        "cli": json.loads(printed.stdout),
        "mcp": mcp.payload(mcp.call("list_augmentation_operations")),
    }


# --- the catalog ----------------------------------------------------------------


def test_every_surface_publishes_the_registry_as_the_kernel_serializes_it(
    client: TestClient,
) -> None:
    expected = _kernel_catalog()

    assert [(row["op"], row["version"]) for row in expected["items"]] == [
        (op.value, version) for op, version in AUGMENT_OPERATIONS
    ]
    assert _catalogs(client) == {"rest": expected, "cli": expected, "mcp": expected}


@pytest.mark.usefixtures("second_version")
def test_a_registered_version_reaches_every_surface_with_every_parameter(
    client: TestClient,
) -> None:
    expected = _kernel_catalog()
    added = next(row for row in expected["items"] if row["version"] == 2)

    assert [one["name"] for one in added["parameters"]] == ["amount", "count", "flag", "sigma"]
    assert added["parameters"][-1] == {
        "name": "sigma",
        "kind": "float",
        "default": 1.0,
        "minimum": 0.0,
        "maximum": 3.0,
        "exclusive_minimum": True,
        "inert": False,
        "description": "test parameter",
    }
    assert _catalogs(client) == {"rest": expected, "cli": expected, "mcp": expected}


def test_the_cli_table_names_every_registered_operation_and_its_parameters() -> None:
    printed = CliRunner().invoke(app, ["recipe", "operations"])

    assert printed.exit_code == 0, printed.output
    for operation in augment_operations():
        assert operation.op.value in printed.stdout
    assert "amount float (0.0, 0.5] default 0.2 (no effect on this operation)" in printed.stdout


# --- version and params, written and read back -----------------------------------


def _project(client: TestClient) -> str:
    created = client.post("/projects", json={"name": "road-signs"})
    assert created.status_code == 201, created.text
    project_id: str = created.json()["id"]
    return project_id


@pytest.mark.usefixtures("second_version")
def test_rest_stores_and_reads_back_a_version_and_its_params(client: TestClient) -> None:
    base = f"/projects/{_project(client)}/preprocessing-recipes"

    created = client.post(base, json={"name": "v2", "spec": VERSIONED})

    assert created.status_code == 201, created.text
    assert created.json()["spec"]["steps"] == VERSIONED_READ_BACK
    read = client.get(f"{base}/v2").json()
    assert read["spec"]["steps"] == VERSIONED_READ_BACK
    replaced = client.put(f"{base}/v2", json={"name": "v2", "spec": read["spec"]})
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["spec"] == read["spec"]


@pytest.mark.usefixtures("second_version")
@pytest.mark.parametrize(
    ("step", "reason"),
    [
        ({"version": 3}, "hflip has no version 3; registered versions: 1, 2"),
        ({"version": 2, "params": {"sigma": 9.0}}, "must lie in (0.0, 3.0]"),
        ({"version": 2, "params": {"other": 1}}, "hflip has no parameter 'other'"),
        ({"params": {"sigma": 1.0}}, "hflip has no parameter 'sigma'"),
        ({"version": "2"}, "version"),
        ({"version": 2, "params": {"flag": "yes"}}, "params"),
    ],
)
def test_rest_refuses_an_unregistered_version_or_a_bad_param_as_a_validation_error(
    client: TestClient, step: dict[str, Any], reason: str
) -> None:
    spec = {**VERSIONED, "steps": [{"kind": "augment", "op": "hflip", **step}]}

    stored = client.post(
        f"/projects/{_project(client)}/preprocessing-recipes", json={"name": "bad", "spec": spec}
    )
    assessed = client.post(
        "/releases/00000000-0000-0000-0000-000000000000/recipe-assessment?format=coco", json=spec
    )

    for response in (stored, assessed):
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "VALIDATION_ERROR"
        assert reason in response.text


@pytest.mark.parametrize("max_degrees", [5e-324, 0.0, 45.5])
def test_rest_refuses_a_rotate_angle_bound_outside_its_range(
    client: TestClient, max_degrees: float
) -> None:
    spec = {
        "target": None,
        "steps": [{"kind": "augment", "op": "rotate", "params": {"max_degrees": max_degrees}}],
        "variants_per_asset": 1,
    }

    stored = client.post(
        f"/projects/{_project(client)}/preprocessing-recipes", json={"name": "tilt", "spec": spec}
    )

    assert stored.status_code == 422, stored.text
    assert "must lie in [0.01, 45.0]" in stored.text


@pytest.mark.usefixtures("second_version")
def test_mcp_stores_and_reads_back_a_version_and_its_params(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = mcp.project(monkeypatch, tmp_path)

    created = mcp.payload(
        mcp.call("create_preprocessing_recipe", project=named, name="v2", spec=VERSIONED)
    )

    assert created["spec"]["steps"] == VERSIONED_READ_BACK
    read = mcp.payload(mcp.call("get_preprocessing_recipe", project=named, name="v2"))
    assert read == created
    replaced = mcp.payload(
        mcp.call("update_preprocessing_recipe", project=named, name="v2", spec=read["spec"])
    )
    assert replaced["spec"] == read["spec"]
    refused = mcp.call(
        "create_preprocessing_recipe",
        project=named,
        name="bad",
        spec={**VERSIONED, "steps": [{"kind": "augment", "op": "hflip", "version": 3}]},
    )
    assert refused.is_error
    assert "hflip has no version 3" in str(refused.content)


@pytest.mark.usefixtures("second_version")
def test_the_cli_round_trips_a_version_and_its_params_through_show_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    root = cli.workspace(tmp_path)
    name = cli.project(root)
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(VERSIONED), encoding="utf-8")
    cli.ok(root, "recipe", "create", "v2", "-p", name, "--spec", str(spec_file))

    shown = cli.payload(root, "recipe", "show", "v2", "-p", name)

    assert shown["spec"]["steps"] == VERSIONED_READ_BACK
    shown_file = tmp_path / "shown.json"
    shown_file.write_text(json.dumps(shown), encoding="utf-8")
    cli.ok(root, "recipe", "update", "v2", "-p", name, "--spec", str(shown_file))
    assert cli.payload(root, "recipe", "show", "v2", "-p", name)["spec"] == shown["spec"]
    spec_file.write_text(
        json.dumps({**VERSIONED, "steps": [{"kind": "augment", "op": "hflip", "version": 3}]}),
        encoding="utf-8",
    )
    refused = cli.run(root, "recipe", "create", "bad", "-p", name, "--spec", str(spec_file))
    assert refused.exit_code == 1
    assert "hflip has no version 3" in refused.output


# --- a legacy recipe keeps its hash ----------------------------------------------

#: ``all-v1`` of the legacy goldens: every op at version 1, no params. Spelled out
#: so a change to the goldens file cannot move it silently.
ALL_V1_HASH = "019b471ca4aecfc06e63890f44f4e00b6bda0d862f2584af391add6641a7d7ce"


@pytest.mark.parametrize("name", sorted(GOLDENS["recipes"]))
def test_a_legacy_recipe_hashes_as_before_through_every_projection(name: str) -> None:
    golden = GOLDENS["recipes"][name]
    from_rest = RecipeSpecBody.model_validate(golden["document"]).to_domain()
    read_back = RecipeSpecBody.model_validate(
        RecipeSpecBody.of(from_rest).model_dump(mode="json")
    ).to_domain()
    from_wire = RecipeSpec.model_validate(wire.recipe_spec(from_rest))

    assert {recipe_hash(one) for one in (from_rest, read_back, from_wire)} == {golden["hash"]}
    for draw in golden["draws"]:
        assert (
            variant_seed(recipe_hash(from_wire), draw["content_hash"], draw["k"]).hex()
            == (draw["seed"])
        )


def test_the_legacy_hash_is_pinned_and_survives_rest_storage(client: TestClient) -> None:
    document = GOLDENS["recipes"]["all-v1"]["document"]
    base = f"/projects/{_project(client)}/preprocessing-recipes"
    assert client.post(base, json={"name": "legacy", "spec": document}).status_code == 201

    stored = client.get(f"{base}/legacy").json()["spec"]

    assert all(
        (step["version"], step["params"]) == (1, {})
        for step in stored["steps"]
        if step["kind"] == "augment"
    )
    assert recipe_hash(RecipeSpec.model_validate(stored)) == ALL_V1_HASH
    assert recipe_hash(RecipeSpec.model_validate(document)) == ALL_V1_HASH


# --- presets and balance ----------------------------------------------------------

BALANCED: dict[str, Any] = {
    "target": None,
    "steps": [{"kind": "augment", "op": "hflip"}],
    "variants_per_asset": 3,
    "balance": {"policy": "class_target", "targets": {"sign": 9}},
}
BALANCED_READ_BACK = {"policy": "class_target", "targets": {"sign": 9}, "max_variants": None}


def test_every_surface_publishes_the_preset_catalog_as_the_kernel_serializes_it(
    client: TestClient,
) -> None:
    expected = wire.page([wire.recipe_preset(one) for one in recipe_presets()])
    response = client.get("/recipe-presets")
    printed = CliRunner().invoke(app, ["recipe", "presets", "--json"])

    assert response.status_code == 200, response.text
    assert printed.exit_code == 0, printed.output
    assert {
        "rest": response.json(),
        "cli": json.loads(printed.stdout),
        "mcp": mcp.payload(mcp.call("list_recipe_presets")),
    } == {"rest": expected, "cli": expected, "mcp": expected}
    assert [
        RecipeSpecBody.model_validate(row["spec"]).to_domain() for row in expected["items"]
    ] == [one.spec for one in recipe_presets()]


def test_rest_and_mcp_store_a_balance_and_read_it_back(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    base = f"/projects/{_project(client)}/preprocessing-recipes"
    named = mcp.project(monkeypatch, tmp_path)

    stored = client.post(base, json={"name": "bal", "spec": BALANCED})
    told = mcp.payload(
        mcp.call("create_preprocessing_recipe", project=named, name="bal", spec=BALANCED)
    )

    assert stored.status_code == 201, stored.text
    assert stored.json()["spec"]["balance"] == told["spec"]["balance"] == BALANCED_READ_BACK
    assert client.get(f"{base}/bal").json()["spec"] == stored.json()["spec"]


@pytest.mark.parametrize(
    ("balance", "reason"),
    [
        ({"policy": "uniform", "targets": {"sign": 2}}, "names no targets"),
        ({"policy": "class_target"}, "at least one class"),
        ({"policy": "most"}, "policy"),
    ],
)
def test_rest_refuses_a_balance_that_cannot_mean_anything(
    client: TestClient, balance: dict[str, Any], reason: str
) -> None:
    spec = {**BALANCED, "balance": balance}

    stored = client.post(
        f"/projects/{_project(client)}/preprocessing-recipes", json={"name": "bad", "spec": spec}
    )

    assert stored.status_code == 422, stored.text
    assert stored.json()["code"] == "VALIDATION_ERROR"
    assert reason in stored.text


@pytest.mark.parametrize(
    "balance",
    [
        {"policy": "class_target", "targets": {"sign": True}},
        {"policy": "class_target", "targets": {"sign": 2.0}},
        {"policy": "uniform", "max_variants": True},
    ],
)
def test_rest_refuses_a_balance_count_that_is_not_a_whole_number(
    client: TestClient, balance: dict[str, Any]
) -> None:
    stored = client.post(
        f"/projects/{_project(client)}/preprocessing-recipes",
        json={"name": "bad", "spec": {**BALANCED, "balance": balance}},
    )

    assert stored.status_code == 422, stored.text
