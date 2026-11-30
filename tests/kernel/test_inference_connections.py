"""`InferenceConnection` and its service: the configuration auto-labeling runs on.

Three things are asserted here that nothing else in the suite can see:

- the **type-conditional rule**, which is the whole reason two kinds share one
  aggregate — each carries its own parameters and refuses the other's;
- the **workspace scoping**, which is a claim about the table rather than about a
  value, so it is asserted against the mapping and the columns; and
- that **nothing in this layer reaches a model**, which is a property of the
  import graph and is the boundary this slice exists to establish.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    InferenceConnectionInvalid,
    InferenceConnectionNameTaken,
    InferenceConnectionNotFound,
    InvalidName,
)
from visionset.kernel.adapters import _mappers as m
from visionset.kernel.adapters import _tables as t
from visionset.kernel.domain import (
    ALLOWED_HOSTS_ENV_VAR,
    BATCH_JOB_KEY,
    CONNECTION_JOB_KEY,
    CPU,
    CREDENTIAL_ENVS_ENV_VAR,
    CUDA,
    MPS,
    NON_CREDENTIAL_ENV_NAMES,
    PRE_LABEL_CONFIDENCE_KEY,
    PRE_LABEL_GEOMETRIES_KEY,
    ConnectionAction,
    ConnectionSetupState,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    ModelOrigin,
    Precision,
    connection_actions,
    credential_env_problem,
    endpoint_host_problem,
    endpoint_url_problem,
    parse_allowed_hosts,
    parse_credential_envs,
    pre_label_job_payload,
    precisions_for,
)
from visionset.kernel.errors import InferenceConnectionModelFixed, InferenceConnectionNotTestable
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

LOCAL = dict(
    connection_type=ConnectionType.LOCAL,
    model_id="some/model",
    model_revision="abc123",
    device="cpu",
    precision="fp32",
)

HTTP = dict(
    connection_type=ConnectionType.HTTP,
    model_id="some/model",
    model_revision="abc123",
    endpoint_url="https://example.invalid/predict",
)


@pytest.fixture()
def connections(tmp_path: Path):  # noqa: ANN201 - a fixture handing back two objects
    workspace = WorkspaceService.init(tmp_path / "ws", name="inference")
    yield InferenceConnectionService(workspace)
    workspace.close()


# --- where the weights come from ------------------------------------------------


def test_a_connection_records_where_its_weights_come_from_by_default() -> None:
    """Derived from the kind when nobody says: today's only local path is the
    hub, and an endpoint somebody stood up is their own."""
    assert InferenceConnection(name="x", **LOCAL).origin is ModelOrigin.HUGGINGFACE
    assert InferenceConnection(name="x", **HTTP).origin is ModelOrigin.CUSTOM


def test_an_origin_somebody_states_is_kept() -> None:
    stated = InferenceConnection(name="x", **LOCAL, origin=ModelOrigin.ROBOMOUS)
    assert stated.origin is ModelOrigin.ROBOMOUS


def test_the_service_derives_and_honours_the_origin(connections) -> None:  # noqa: ANN001
    local = connections.create("local", **LOCAL)
    assert local.origin is ModelOrigin.HUGGINGFACE
    remote = connections.create("remote", **HTTP)
    assert remote.origin is ModelOrigin.CUSTOM
    stated = connections.create("stated", **LOCAL, origin=ModelOrigin.ROBOMOUS)
    assert connections.get(stated.id).origin is ModelOrigin.ROBOMOUS


# --- the type-conditional rule ------------------------------------------------


def test_a_local_connection_needs_its_local_parameters() -> None:
    for missing in ("device", "precision"):
        parameters = dict(LOCAL)
        del parameters[missing]
        with pytest.raises(ValidationError, match=f"local connection needs {missing}"):
            InferenceConnection(name="x", **parameters)


def test_an_http_connection_needs_its_endpoint() -> None:
    parameters = dict(HTTP)
    del parameters["endpoint_url"]
    with pytest.raises(ValidationError, match="http connection needs endpoint_url"):
        InferenceConnection(name="x", **parameters)


def test_each_kind_refuses_the_others_parameters() -> None:
    """The half a "required field" rule usually forgets, and the one that rots.

    A local connection carrying an `endpoint_url` is the shape that makes a later
    reader ask which field the adapter should believe.
    """
    with pytest.raises(ValidationError, match="local connection cannot carry endpoint_url"):
        InferenceConnection(name="x", **LOCAL, endpoint_url="https://example.invalid")
    with pytest.raises(ValidationError, match="http connection cannot carry device"):
        InferenceConnection(name="x", **HTTP, device="cpu")


def test_a_blank_name_or_model_reference_is_refused() -> None:
    for field in ("name", "model_id", "model_revision"):
        parameters = dict(LOCAL) | {"name": "x"}
        parameters[field] = "   "
        with pytest.raises(ValidationError, match="non-blank"):
            InferenceConnection(**parameters)


def test_an_edit_that_would_break_the_kind_is_refused(connections) -> None:  # noqa: ANN001
    """`update` rebuilds the model rather than mutating it, so the rule runs.

    `model_copy(update=…)` does not validate — this is the test that would catch
    an `update` written that way, because clearing a local parameter would sail
    straight through it.
    """
    made = connections.create("local", **LOCAL)
    with pytest.raises(
        InferenceConnectionInvalid, match="local connection cannot carry endpoint_url"
    ):
        connections.update(made.id, endpoint_url="https://example.invalid")


def test_the_service_refuses_in_the_kernels_own_vocabulary(connections) -> None:  # noqa: ANN001
    """No pydantic `ValidationError` escapes a service call.

    `ReleaseService._read_manifest` states the rule this pins: nothing from
    outside the kernel's vocabulary leaves the kernel. It matters at the wire,
    where an untranslated `ValidationError` is a 500 on a request whose only
    fault is a bad payload — which is exactly how this was caught.
    """
    with pytest.raises(InferenceConnectionInvalid) as refusal:
        connections.create(
            "x", connection_type=ConnectionType.LOCAL, model_id="m", model_revision="r"
        )
    assert not isinstance(refusal.value, ValidationError)
    # The domain's own sentence, without pydantic's frame around it.
    assert str(refusal.value) == "a local connection needs device"


# --- the two closed vocabularies ----------------------------------------------


@pytest.mark.parametrize(
    ("written", "stored"),
    [
        ("cpu", "cpu"),
        ("cuda", "cuda"),
        ("cuda:1", "cuda:1"),
        (" CUDA ", "cuda"),
        ("mps", "mps"),
        (" MPS ", "mps"),
    ],
)
def test_a_device_this_build_can_address_is_kept_and_normalized(written: str, stored: str) -> None:
    """Case and surrounding space are forgiven; `cuda:N` is a device, not a typo."""
    made = InferenceConnection(name="x", **(dict(LOCAL) | {"device": written, "precision": "fp32"}))
    assert made.device == stored


@pytest.mark.parametrize(
    "written", ["gpu", "auto", "cuda:", "cuda:x", "cuda 1", "", "cpu0", "mps:0"]
)
def test_a_device_nothing_here_could_address_is_refused(written: str) -> None:
    """The gap this closes: every one of these was accepted and then ignored.

    The adapters resolve anything they cannot honour onto the CPU in full
    precision, so a connection saying `gpu` used to describe a run that never
    happened and went on displaying `gpu` while it did not happen. `mps` used to
    be refused for that same reason and is a device now, because the adapters
    resolve it; `gpu` and `auto` still name nothing they could resolve. There is
    only ever one Metal GPU, so `mps:0` is a typo rather than the second-device
    escape `cuda:N` is.
    """
    with pytest.raises(ValidationError, match="not a device this build can run on"):
        InferenceConnection(name="x", **(dict(LOCAL) | {"device": written}))


@pytest.mark.parametrize(
    ("written", "stored"),
    [
        ("fp16", Precision.FP16),
        ("FP16", Precision.FP16),
        (" float16 ", Precision.FP16),
        ("half", Precision.FP16),
        ("fp32", Precision.FP32),
        ("float32", Precision.FP32),
        ("full", Precision.FP32),
    ],
)
def test_the_spellings_this_build_has_honoured_normalize_onto_the_vocabulary(
    written: str, stored: Precision
) -> None:
    """A row written under the free-text field stays readable.

    `_fp16.HALF_PRECISION_NAMES` has accepted `float16` and `half` for as long as
    the field has existed, so those rows were written by somebody following the
    product. A vocabulary that closed around them by refusing them would refuse
    them on the way *out* of the store, which is a workspace that will not list.
    """
    made = InferenceConnection(name="x", **(dict(LOCAL) | {"device": "cuda", "precision": written}))
    assert made.precision is stored


@pytest.mark.parametrize("written", ["fp8", "bf16", "float64", "int8", "auto", ""])
def test_a_precision_outside_the_vocabulary_is_refused(written: str) -> None:
    with pytest.raises(ValidationError):
        InferenceConnection(name="x", **(dict(LOCAL) | {"precision": written}))


def test_half_precision_is_refused_on_a_cpu_and_offered_on_a_gpu() -> None:
    """The cross-field rule, which is the one neither vocabulary can state alone.

    Both local adapters resolve half precision as *this device is CUDA and the
    connection asked for fp16*, so `cpu` + `fp16` is not a slow run: it is a
    setting with no effect that the row would go on displaying as though it had
    one.
    """
    with pytest.raises(ValidationError, match="fp16 is not available on cpu"):
        InferenceConnection(name="x", **(dict(LOCAL) | {"device": "cpu", "precision": "fp16"}))

    with pytest.raises(ValidationError, match="fp16 is not available on mps"):
        InferenceConnection(name="x", **(dict(LOCAL) | {"device": "mps", "precision": "fp16"}))

    for device in ("cuda", "cuda:1"):
        made = InferenceConnection(
            name="x", **(dict(LOCAL) | {"device": device, "precision": "fp16"})
        )
        assert made.precision is Precision.FP16


def test_the_conditioning_rule_has_one_owner() -> None:
    """The validator above and every form that offers a choice read this function.

    Two copies of "fp16 needs CUDA" is how a form comes to offer what the kernel
    refuses, which is the shape `ui-capabilities` bans one layer up.
    """
    assert precisions_for(CPU) == (Precision.FP32,)
    assert precisions_for(MPS) == (Precision.FP32,)
    assert precisions_for(CUDA) == (Precision.FP16, Precision.FP32)
    assert precisions_for("cuda:3") == (Precision.FP16, Precision.FP32)


def test_the_service_refuses_a_bad_vocabulary_in_the_kernels_own_words(connections) -> None:  # noqa: ANN001
    """Not a `ValidationError`, and not a 500 on a request whose fault is a typo."""
    with pytest.raises(InferenceConnectionInvalid) as refusal:
        connections.create("x", **(dict(LOCAL) | {"device": "gpu"}))
    assert not isinstance(refusal.value, ValidationError)
    assert "not a device this build can run on" in str(refusal.value)

    made = connections.create("y", **LOCAL)
    with pytest.raises(InferenceConnectionInvalid, match="fp16 is not available on cpu"):
        connections.update(made.id, precision="fp16")


def test_editing_a_device_alone_can_leave_a_pair_the_kernel_refuses(connections) -> None:  # noqa: ANN001
    """The half of the rule an edit could otherwise walk around.

    `update` rebuilds and revalidates rather than patching a column, so moving a
    `cuda` + `fp16` connection onto the CPU is refused as the pair it would
    produce — a partial edit cannot leave a row the create path would not accept.
    """
    made = connections.create("z", **(dict(LOCAL) | {"device": "cuda", "precision": "fp16"}))
    with pytest.raises(InferenceConnectionInvalid, match="fp16 is not available on cpu"):
        connections.update(made.id, device="cpu")

    moved = connections.update(made.id, device="cpu", precision="fp32")
    assert (moved.device, moved.precision) == ("cpu", Precision.FP32)


# --- workspace scoping --------------------------------------------------------


def test_a_connection_is_workspace_scoped_and_carries_no_parent_key() -> None:
    """The scoping claim, asserted where it actually lives.

    Workspace scoping here is the *absence* of a parent column, not a value in
    one: a connection belongs to the workspace, and the workspace is the file the
    row lives in. This fails if somebody gives the row a `project_id` — or any
    other foreign key — which would silently turn `list()` from "every
    connection" into "every connection with a null parent".
    """
    columns = {column.name for column in t.InferenceConnectionRow.__table__.columns}
    assert "project_id" not in columns
    assert not t.InferenceConnectionRow.__table__.foreign_keys
    assert m.INFERENCE_CONNECTIONS.parent_column is None


def test_listing_answers_with_every_connection_in_the_workspace(connections) -> None:  # noqa: ANN001
    connections.create("one", **LOCAL)
    connections.create("two", **HTTP)
    assert [one.name for one in connections.list()] == ["one", "two"]


# --- names --------------------------------------------------------------------


def test_a_name_is_taken_case_insensitively(connections) -> None:  # noqa: ANN001
    connections.create("Local", **LOCAL)
    with pytest.raises(InferenceConnectionNameTaken, match="'Local'") as refusal:
        connections.create("local", **HTTP)
    assert "workspace" not in str(refusal.value)


def test_a_blank_name_is_an_invalid_name_not_a_collision(connections) -> None:  # noqa: ANN001
    with pytest.raises(InvalidName):
        connections.create("   ", **LOCAL)


def test_renaming_a_connection_to_its_own_name_is_allowed(connections) -> None:  # noqa: ANN001
    """The `exclude=` case, which `TokenService` never needed because it cannot rename."""
    made = connections.create("local", **LOCAL)
    assert connections.update(made.id, name="local").name == "local"


def test_a_connection_resolves_by_name_case_insensitively(connections) -> None:  # noqa: ANN001
    made = connections.create("Local", **LOCAL)
    assert connections.get_by_name("lOcAl").id == made.id


def test_a_connection_resolves_by_id_or_by_name(connections) -> None:  # noqa: ANN001
    made = connections.create("Local", **LOCAL)
    assert connections.resolve(str(made.id)) == made
    assert connections.resolve("lOcAl") == made


def test_resolving_an_unknown_connection_is_refused(connections) -> None:  # noqa: ANN001
    with pytest.raises(InferenceConnectionNotFound):
        connections.resolve(str(uuid4()))
    with pytest.raises(InferenceConnectionNotFound):
        connections.resolve("nothing")
    with pytest.raises(InvalidName):
        connections.resolve("   ")


# --- setup state --------------------------------------------------------------


def test_the_kind_decides_the_state_a_connection_is_born_in(connections) -> None:  # noqa: ANN001
    """Local weights are absent until fetched; an endpoint has nothing to set up."""
    assert connections.create("l", **LOCAL).setup_state is ConnectionSetupState.NOT_SET_UP
    assert connections.create("h", **HTTP).setup_state is ConnectionSetupState.READY


def test_creating_a_connection_does_not_move_the_setup_state_a_caller_asks_for(
    connections,  # noqa: ANN001
) -> None:
    """A caller cannot declare weights present that were never fetched.

    `ConnectionCreate` has no `setup_state` field and the service takes no such
    argument; this pins the consequence rather than the shape, so a later slice
    that adds the parameter has to decide to.
    """
    assert connections.create("l", **LOCAL).setup_state is ConnectionSetupState.NOT_SET_UP


# --- deleting -----------------------------------------------------------------


def test_deleting_a_connection_removes_only_that_row(connections) -> None:  # noqa: ANN001
    made = connections.create("one", **LOCAL)
    connections.create("two", **HTTP)
    connections.delete(made.id)
    assert [one.name for one in connections.list()] == ["two"]
    with pytest.raises(InferenceConnectionNotFound):
        connections.get(made.id)


def test_deleting_an_unknown_connection_is_refused(connections) -> None:  # noqa: ANN001
    made = connections.create("one", **LOCAL)
    connections.delete(made.id)
    with pytest.raises(InferenceConnectionNotFound):
        connections.delete(made.id)


# --- the boundary this slice exists to draw -----------------------------------


def test_configuring_a_connection_reaches_no_model_runtime() -> None:
    """Nothing in this layer imports an inference stack, and nothing may.

    The kernel knows the configuration; the `ModelProvider` port knows the
    protocol; resolving one into the other is the composition root's job outside
    the kernel. Asserted as an import-graph fact because that is
    what "creating a connection downloads nothing" actually rests on — a mocked
    call would prove only that this test did not download anything.

    Read at the source, which is the whole of what a test sharing a process with
    the rest of the suite can honestly ask. The transitive half — that nothing
    this module reaches drags a runtime in behind it — is a fact about
    `sys.modules`, and `sys.modules` belongs to the run rather than to this test:
    where the runtime is installed, any earlier test that imports it for its own
    reasons has already decided the answer. That half lives in
    `tests/architecture/test_optional_runtime.py`, asked in an interpreter that
    has imported nothing else, and it does not belong back here.
    """
    import ast

    from visionset.kernel.services import inference_connection_service as module

    tree = ast.parse(Path(module.__file__).read_text())
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    runtimes = {"torch", "transformers", "huggingface_hub", "httpx", "requests", "urllib"}
    assert not imported & runtimes


# --- what kind of model a connection points at --------------------------------


def test_a_new_connection_knows_nothing_about_its_model_yet(connections) -> None:  # noqa: ANN001
    """Nothing is fetched at creation, so nothing has been read at creation.

    NULL here is "nobody has looked", which is exactly true of a connection
    nobody has downloaded — and telling it apart from "looked and found nothing"
    is what stops the look from being repeated forever.
    """
    assert connections.create("local", **LOCAL).model_family is None


def test_recording_the_weights_ready_records_what_they_turned_out_to_be(
    connections,  # noqa: ANN001
) -> None:
    """The two things the caller has learned, written together.

    The state and the family are one commit because they are one finding: the
    weights are here, and this is what they are.
    """
    made = connections.create("local", **LOCAL)
    ready = connections.record_weights_ready(made.id, model_family="sam2")
    assert ready.setup_state is ConnectionSetupState.READY
    assert ready.model_family == "sam2"


def test_a_caller_that_did_not_find_out_leaves_the_answer_alone(connections) -> None:  # noqa: ANN001
    """`None` means *I did not find out*, on `update`'s convention.

    A caller that cannot read a config must not be able to erase an answer
    somebody else read — silence is not a finding.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")
    assert connections.record_weights_ready(made.id).model_family == "sam2"


def test_recording_a_family_on_an_already_ready_connection_writes_it(
    connections,  # noqa: ANN001
) -> None:
    """The idempotent early return compares the fields, never the state alone.

    This is the whole backfill path: a row written before the column existed is
    `ready` already, so a guard that returned on the state would silently drop
    the one thing the caller came to record.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id)
    assert connections.record_weights_ready(made.id, model_family="sam2").model_family == "sam2"
    assert connections.get(made.id).model_family == "sam2"


def test_pointing_a_connection_at_another_model_forgets_what_kind_it_was(
    connections,  # noqa: ANN001
) -> None:
    """A stale family reads exactly like a fresh one, which is why it is dropped.

    The answer was read out of the old model's config; nothing has read the new
    one. Keeping it would leave the row declaring what its *previous* weights
    could be asked for, and every client filtering on that declaration would
    believe it. The one row that can still move its model while carrying a
    family is a set-up connection whose files were found damaged and purged —
    back at `not_set_up`, family still recorded — so that is the row this
    exercises.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")
    purged = connections.record_weights_missing(made.id)
    assert purged.setup_state is ConnectionSetupState.NOT_SET_UP
    assert purged.model_family == "sam2"

    assert connections.update(made.id, model_id="other/model").model_family is None


def test_editing_anything_else_keeps_the_family(connections) -> None:  # noqa: ANN001
    """Renaming a connection or moving it to another device changes no weights."""
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")
    assert connections.update(made.id, name="renamed").model_family == "sam2"
    assert connections.update(made.id, device="cpu", precision="fp32").model_family == "sam2"


def test_a_set_up_connections_model_is_fixed(connections) -> None:  # noqa: ANN001
    """Once the weights are here the connection *is* those weights.

    Either half of the reference — the model id or the revision — moving means
    different weights, and a row that already holds weights refuses both, staying
    exactly as it was. The refusal is raised through the same declaration a
    client renders, so `update_model` leaving `allowed_actions` and this refusal
    arriving are one rule: a different model is a new connection.
    """
    made = connections.create("local", **LOCAL)
    ready = connections.record_weights_ready(made.id, model_family="sam2")
    assert ConnectionAction.UPDATE_MODEL not in connection_actions(
        ready.setup_state, connection_type=ready.connection_type
    )

    with pytest.raises(InferenceConnectionModelFixed, match="new connection"):
        connections.update(made.id, model_id="other/model")
    with pytest.raises(InferenceConnectionModelFixed):
        connections.update(made.id, model_revision="beef1234")
    kept = connections.get(made.id)
    assert kept.model_id == LOCAL["model_id"]
    assert kept.setup_state is ConnectionSetupState.READY
    assert kept.model_family == "sam2"


def test_a_connection_still_waiting_for_weights_may_change_its_model(
    connections,  # noqa: ANN001
) -> None:
    """Before the weights arrive the reference is a plan, and a plan may change.

    Nothing is committed to the model a `not_set_up` row names — no file on disk,
    no family read out of a config — so moving the reference costs nobody
    anything, and `update_model` says so.
    """
    made = connections.create("local", **LOCAL)
    assert ConnectionAction.UPDATE_MODEL in connection_actions(
        made.setup_state, connection_type=made.connection_type
    )
    edited = connections.update(made.id, model_id="other/model", model_revision="beef1234")
    assert edited.model_id == "other/model"
    assert edited.setup_state is ConnectionSetupState.NOT_SET_UP
    assert edited.model_family is None


def test_editing_anything_else_leaves_a_connection_set_up(connections) -> None:  # noqa: ANN001
    """Renaming or moving devices changes nothing about which weights are meant.

    The companion of the two above, and the reason the reset is conditioned on
    the model reference rather than on "something was edited": sending a renamed
    connection back for a download it does not need would be its own defect.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")

    assert connections.update(made.id, name="renamed").setup_state is ConnectionSetupState.READY
    assert (
        connections.update(made.id, device=CUDA, precision=Precision.FP16).setup_state
        is ConnectionSetupState.READY
    )


def test_resupplying_the_same_model_reference_is_not_a_change(connections) -> None:  # noqa: ANN001
    """A mention is not an edit, and the only client there is mentions every field.

    The app's edit form PATCHes the whole shape — a rename arrives carrying the
    model id it already had. Reading "was this field supplied" as "did the model
    move" would send a renamed connection back for a download of weights that
    never left, so the reset compares values.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")

    renamed = connections.update(
        made.id,
        name="renamed",
        model_id=LOCAL["model_id"],
        model_revision=LOCAL["model_revision"],
    )
    assert renamed.setup_state is ConnectionSetupState.READY
    assert renamed.model_family == "sam2"


def test_an_endpoints_model_is_fixed_at_creation(connections) -> None:  # noqa: ANN001
    """Born `ready`, so never retargetable: the rule read through the declaration.

    An `http` connection has no weights to wait for, which is why it is ready at
    once — and why there is no moment in which its model is still a plan. Its
    endpoint and credential remain its own to change.
    """
    made = connections.create("remote", **HTTP)
    assert made.setup_state is ConnectionSetupState.READY
    with pytest.raises(InferenceConnectionModelFixed, match="fixed at creation"):
        connections.update(made.id, model_id="other/model", model_revision="beef1234")
    moved = connections.update(made.id, endpoint_url="https://elsewhere.invalid/predict")
    assert moved.endpoint_url == "https://elsewhere.invalid/predict"


def test_the_model_a_row_already_names_is_not_a_move(connections) -> None:  # noqa: ANN001
    """The only client there is sends the whole shape on every edit.

    A rename arrives carrying the model id the row already has; read as a move it
    would be refused on a set-up connection, so the rule compares values and a
    mention is not a move.
    """
    made = connections.create("local", **LOCAL)
    connections.record_weights_ready(made.id, model_family="sam2")
    renamed = connections.update(
        made.id,
        name="renamed",
        model_id=LOCAL["model_id"],
        model_revision=LOCAL["model_revision"],
    )
    assert renamed.name == "renamed"
    assert renamed.setup_state is ConnectionSetupState.READY
    assert renamed.model_family == "sam2"


def test_a_pre_label_payload_round_trips_its_three_facts() -> None:
    batch_id, connection_id = uuid4(), uuid4()

    payload = pre_label_job_payload(uuid4(), batch_id, connection_id, 0.35)

    assert payload[BATCH_JOB_KEY] == str(batch_id)
    assert payload[CONNECTION_JOB_KEY] == str(connection_id)
    assert payload[PRE_LABEL_CONFIDENCE_KEY] == 0.35
    assert payload[PRE_LABEL_GEOMETRIES_KEY] is None


def test_a_pre_label_payload_keeps_the_shape_selection_sorted_and_json_plain() -> None:
    """Sorted values, never enum members: a queue row is JSON, and two launches
    naming the same shapes in a different order are the same selection."""
    payload = pre_label_job_payload(
        uuid4(),
        uuid4(),
        uuid4(),
        0.35,
        geometries=frozenset({GeometryType.POLYGON, GeometryType.BBOX}),
    )

    assert payload[PRE_LABEL_GEOMETRIES_KEY] == ["bbox", "polygon"]


# --- which driver serves a connection ----------------------------------------


def test_a_provider_is_recorded_as_given_without_asking_what_is_installed(
    connections,  # noqa: ANN001
) -> None:
    """The kernel cannot see the entry-point scan, so it does not pretend to.

    A driver nobody has installed is accepted here and refused where the
    registry is visible — the same treatment a model id pointing at nothing
    gets.
    """
    made = connections.create("local", **LOCAL, provider_id="nobody-ships-this")

    assert made.provider_id == "nobody-ships-this"


def test_a_connection_records_no_provider_unless_one_is_given(
    connections,  # noqa: ANN001
) -> None:
    """``None`` is the honest answer for a model no catalog offered, and is what
    every row written before the column existed holds."""
    assert connections.create("local", **LOCAL).provider_id is None


def test_a_blank_provider_is_refused_because_it_says_what_absent_already_says() -> None:
    with pytest.raises(ValidationError, match="provider_id is a driver's own id"):
        InferenceConnection(**LOCAL, name="local", provider_id="   ")


def test_pointing_at_another_model_forgets_which_driver_served_the_old_one(
    connections,  # noqa: ANN001
) -> None:
    """The recorded driver was recorded for the model this row used to name.

    It travels with ``model_family`` for the same reason: which driver serves
    the *new* model is a question nobody has answered yet, and keeping the old
    answer would resolve the connection through a driver that never saw it.
    """
    made = connections.create("local", **LOCAL, provider_id="sam")

    moved = connections.update(made.id, model_id="other/model")

    assert moved.provider_id is None
    assert moved.model_family is None


def test_a_repin_that_names_a_driver_keeps_the_one_it_named(
    connections,  # noqa: ANN001
) -> None:
    """Moving from one offered checkpoint to another carries the new owner, and
    that answer is newer than the rule that clears it."""
    made = connections.create("local", **LOCAL, provider_id="sam")

    moved = connections.update(made.id, model_id="other/model", provider_id="grounding-dino")

    assert moved.provider_id == "grounding-dino"
    # The family still goes: it is read from a config nothing has looked at yet.
    assert moved.model_family is None


def test_an_edit_that_moves_nothing_leaves_the_recorded_driver_alone(
    connections,  # noqa: ANN001
) -> None:
    """The only client there is sends the whole shape on every edit, so a rename
    arrives carrying the model id it already had."""
    made = connections.create("local", **LOCAL, provider_id="sam")

    renamed = connections.update(made.id, name="renamed", model_id=LOCAL["model_id"])

    assert renamed.provider_id == "sam"


def test_a_download_records_the_driver_for_a_connection_that_named_none(
    connections,  # noqa: ANN001
) -> None:
    """How a row written before this column existed acquires one.

    The download had to resolve a driver to fetch anything, so the one it
    actually used is a better answer than deriving it again on every read.
    """
    made = connections.create("local", **LOCAL)

    ready = connections.record_weights_ready(made.id, model_family="sam2", provider_id="sam")

    assert ready.provider_id == "sam"


def test_a_re_download_that_names_no_driver_leaves_the_recorded_one(
    connections,  # noqa: ANN001
) -> None:
    made = connections.create("local", **LOCAL, provider_id="sam")

    rechecked = connections.record_weights_ready(made.id, model_family="sam2")

    assert rechecked.provider_id == "sam"


# --- asking an endpoint what it answers ----------------------------------------


def test_only_an_http_connection_can_be_asked_about_its_endpoint(connections) -> None:  # noqa: ANN001
    hosted = connections.create(
        "hosted",
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="v1",
        endpoint_url="https://example.invalid/predict",
    )
    assert connections.require_endpoint_testable(hosted.id).id == hosted.id
    local = connections.create(
        "local",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="v1",
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(InferenceConnectionNotTestable, match="no endpoint"):
        connections.require_endpoint_testable(local.id)


def test_an_endpoint_answer_is_recorded_as_family_and_driver(connections) -> None:  # noqa: ANN001
    hosted = connections.create(
        "hosted",
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="v1",
        endpoint_url="https://example.invalid/predict",
    )
    answered = connections.record_endpoint_answer(
        hosted.id, model_family="point_suggest", provider_id="http"
    )
    assert (answered.model_family, answered.provider_id) == ("point_suggest", "http")
    assert answered.setup_state is ConnectionSetupState.READY
    # Recording the same answer again is not an edit.
    assert (
        connections.record_endpoint_answer(
            hosted.id, model_family="point_suggest", provider_id="http"
        ).updated_at
        == answered.updated_at
    )


def test_moving_the_endpoint_forgets_what_the_old_one_declared(connections) -> None:  # noqa: ANN001
    hosted = connections.create(
        "hosted",
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="v1",
        endpoint_url="https://example.invalid/predict",
    )
    connections.record_endpoint_answer(hosted.id, model_family="point_suggest", provider_id="http")
    renamed = connections.update(hosted.id, name="still-hosted")
    assert renamed.model_family == "point_suggest", "a rename is not a move"
    same = connections.update(hosted.id, endpoint_url="https://example.invalid/predict")
    assert same.model_family == "point_suggest", "the value it already had is not a move"
    moved = connections.update(hosted.id, endpoint_url="https://example.invalid/other")
    assert moved.model_family is None
    assert moved.provider_id == "http", "the driver still serves it; only the declaration is stale"


# --- the credential: a variable's name, never the secret -----------------------


def test_an_http_connection_names_the_variable_holding_its_credential() -> None:
    made = InferenceConnection(name="x", **HTTP, credential_env="ACME_TOKEN")
    assert made.credential_env == "ACME_TOKEN"


def test_a_local_connection_cannot_carry_a_credential_variable() -> None:
    with pytest.raises(ValidationError, match="local connection cannot carry credential_env"):
        InferenceConnection(name="x", **LOCAL, credential_env="ACME_TOKEN")


@pytest.mark.parametrize("written", ["", "  ", "9TOKEN", "ACME-TOKEN", "ACME TOKEN", "a.b"])
def test_a_name_no_shell_would_accept_as_a_variable_is_refused(written: str) -> None:
    with pytest.raises(ValidationError, match="credential_env"):
        InferenceConnection(name="x", **HTTP, credential_env=written)


def test_the_credential_variable_is_stored_and_cleared_by_the_empty_string(
    connections,  # noqa: ANN001
) -> None:
    """`None` keeps its meaning of *leave this alone* on an edit, so the one
    value that removes a credential is the empty string — the only shape a form
    with a cleared input can send."""
    hosted = connections.create("hosted", **HTTP, credential_env="ACME_TOKEN")
    assert hosted.credential_env == "ACME_TOKEN"
    renamed = connections.update(hosted.id, name="still-hosted")
    assert renamed.credential_env == "ACME_TOKEN"
    cleared = connections.update(hosted.id, credential_env="")
    assert cleared.credential_env is None
    blank_on_create = connections.create("bare", **HTTP, credential_env="")
    assert blank_on_create.credential_env is None


def test_changing_the_credential_variable_forgets_nothing(connections) -> None:  # noqa: ANN001
    hosted = connections.create("hosted", **HTTP)
    connections.record_endpoint_answer(hosted.id, model_family="point_suggest", provider_id="http")
    edited = connections.update(hosted.id, credential_env="ACME_TOKEN")
    assert (edited.model_family, edited.provider_id) == ("point_suggest", "http")
    assert edited.setup_state is ConnectionSetupState.READY


# --- write-time rules on the reference and the endpoint (#961) -----------------


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/hosts",
        "not a url",
        "javascript:alert(1)",
        "ftp://example.invalid/",
        "https://",
        "https://example.invalid:port/",
        "http://h\x00",
    ],
)
def test_an_endpoint_that_is_not_an_http_url_is_refused_on_create(
    connections,  # noqa: ANN001
    url: str,
) -> None:
    with pytest.raises(InferenceConnectionInvalid, match="endpoint"):
        connections.create("remote", **(HTTP | {"endpoint_url": url}))
    assert connections.list() == []


def test_a_credential_in_the_endpoint_is_refused_and_never_echoed(connections) -> None:  # noqa: ANN001
    url = "https://someone:not-a-real-secret@example.invalid/predict"
    with pytest.raises(InferenceConnectionInvalid, match="credential_env") as refusal:
        connections.create("remote", **(HTTP | {"endpoint_url": url}))
    assert "not-a-real-secret" not in str(refusal.value)

    made = connections.create("remote", **HTTP)
    with pytest.raises(InferenceConnectionInvalid) as refusal:
        connections.update(made.id, endpoint_url=url)
    assert "not-a-real-secret" not in str(refusal.value)
    assert connections.get(made.id).endpoint_url == HTTP["endpoint_url"]


@pytest.mark.parametrize("revision", ["main", "MAIN", "master", "HEAD", "latest"])
def test_a_moving_pointer_is_not_a_pinned_revision(connections, revision: str) -> None:  # noqa: ANN001
    with pytest.raises(InferenceConnectionInvalid, match="moving pointer"):
        connections.create("local", **(LOCAL | {"model_revision": revision}))
    made = connections.create("local", **LOCAL)
    with pytest.raises(InferenceConnectionInvalid, match="moving pointer"):
        connections.update(made.id, model_revision=revision)


def test_a_row_stored_before_the_rules_still_loads_and_can_be_renamed(
    connections,  # noqa: ANN001
) -> None:
    """The rules judge what an edit moves, never what a stored row already holds."""
    legacy = InferenceConnection(
        name="legacy",
        **(HTTP | {"model_revision": "main", "endpoint_url": "not a url"}),
        setup_state=ConnectionSetupState.READY,
    )
    with connections._workspace.unit_of_work() as uow:  # noqa: SLF001 - a pre-rule row
        uow.inference_connections.add(legacy)

    renamed = connections.update(
        legacy.id, name="renamed", model_revision="main", endpoint_url="not a url"
    )
    assert (renamed.name, renamed.endpoint_url) == ("renamed", "not a url")


@pytest.mark.parametrize("name", ["x" * 300, "tab\there"])
def test_a_name_stored_before_the_rules_does_not_block_another_edit(
    connections,  # noqa: ANN001
    name: str,
) -> None:
    """The form re-sends the name on every edit; only a *moved* name is judged."""
    legacy = InferenceConnection(name=name, **LOCAL)
    with connections._workspace.unit_of_work() as uow:  # noqa: SLF001 - a pre-rule row
        uow.inference_connections.add(legacy)

    edited = connections.update(legacy.id, name=name, device="mps")
    assert (edited.name, edited.device) == (name, "mps")
    with pytest.raises(InvalidName):
        connections.update(legacy.id, name=name + "\nmore")


# --- the endpoint host policy and the credential variable (#1331) ---------------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/predict",
        "http://localhost:8000/predict",
        "http://[::1]:8000/predict",
        "http://10.0.0.5/predict",
        "http://172.16.0.9/predict",
        "http://192.168.1.20/predict",
        "http://[fd00::5]/predict",
        "https://models.example.com/predict",
    ],
)
def test_loopback_private_ranges_and_names_are_endpoints_by_default(url: str) -> None:
    assert endpoint_host_problem(url, carries_credential=False, allowed_hosts=frozenset()) is None


@pytest.mark.parametrize(
    ("url", "said"),
    [
        ("http://169.254.169.254/latest/meta-data", "link-local"),
        ("http://[fe80::1]/predict", "link-local"),
        ("http://[fe80::1%25eth0]/predict", "link-local"),
        ("http://[::ffff:169.254.169.254]/predict", "link-local"),
        ("http://[::ffff:a9fe:a9fe]/predict", "link-local"),
        ("http://2852039166/predict", "link-local"),
        ("http://0xA9FEA9FE/predict", "link-local"),
        ("http://0251.0376.0251.0376/predict", "link-local"),
        ("http://169.254.43518/predict", "link-local"),
        ("http://169.254.169.254./predict", "link-local"),
        ("http://0.0.0.0:8000/predict", "unspecified"),
        ("http://0/predict", "unspecified"),
        ("http://0.1.2.3/predict", "unspecified"),
        ("http://[::169.254.169.254]/predict", "link-local"),
        ("http://[::]:8000/predict", "unspecified"),
        ("http://[::ffff:0.0.0.0]/predict", "unspecified"),
        ("http://[64:ff9b::a9fe:a9fe]/predict", "link-local"),
        ("http://[2002:a9fe:a9fe::1]/predict", "link-local"),
        ("http://[fd00:ec2::254]/predict", "metadata"),
        ("http://100.100.100.200/latest/meta-data", "metadata"),
    ],
)
def test_unspecified_and_link_local_hosts_are_refused_in_every_spelling(
    url: str, said: str
) -> None:
    problem = endpoint_host_problem(url, carries_credential=False, allowed_hosts=frozenset())
    assert problem is not None and said in problem
    assert ALLOWED_HOSTS_ENV_VAR in problem


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        ("http://192.168.1.20/predict", True),
        ("http://models.example.com/predict", True),
        ("http://127.0.0.1:8000/predict", False),
        ("http://localhost:8000/predict", False),
        ("http://[::1]/predict", False),
        ("https://192.168.1.20/predict", False),
        ("https://models.example.com/predict", False),
    ],
)
def test_a_credential_goes_over_plain_http_only_to_loopback(url: str, refused: bool) -> None:
    problem = endpoint_host_problem(url, carries_credential=True, allowed_hosts=frozenset())
    assert (problem is not None) is refused
    if refused:
        assert "https" in (problem or "")


def test_an_allowed_host_is_exempt_in_any_spelling_and_only_that_host() -> None:
    allowed = parse_allowed_hosts(" 169.254.169.254 , Models.Example.COM, [fe80::1] ,")
    assert allowed == {"169.254.169.254", "models.example.com", "fe80::1"}
    for url in (
        "http://169.254.169.254/x",
        "http://2852039166/x",
        "http://[::ffff:169.254.169.254]/x",
        "http://models.example.com/x",
        "http://[fe80::1]/x",
        "http://[fe80::1%25eth0]/x",
    ):
        assert endpoint_host_problem(url, carries_credential=True, allowed_hosts=allowed) is None
    assert endpoint_host_problem(
        "http://169.254.170.2/x", carries_credential=False, allowed_hosts=allowed
    )
    assert endpoint_host_problem(
        "http://other.example.com/x", carries_credential=True, allowed_hosts=allowed
    )


@pytest.mark.parametrize(
    "entry", ["*.example.com", "example.com:8080", "http://example.com", "a/b", "[example]", "a b"]
)
def test_a_malformed_allow_list_entry_fails_loudly(entry: str) -> None:
    with pytest.raises(ValueError, match=ALLOWED_HOSTS_ENV_VAR) as refused:
        parse_allowed_hosts(f"ok.example.com,{entry}")
    assert repr(entry) in str(refused.value)


def test_an_unset_or_blank_allow_list_allows_nothing_extra() -> None:
    assert parse_allowed_hosts(None) == frozenset()
    assert parse_allowed_hosts("  ") == frozenset()


@pytest.mark.parametrize("name", ["PATH", "HOME", "SSH_AUTH_SOCK", "path", "LD_PRELOAD"])
def test_a_process_variable_is_never_a_credential(name: str) -> None:
    assert name.upper() in NON_CREDENTIAL_ENV_NAMES
    problem = credential_env_problem(name, allowed=None)
    assert problem is not None and "is reserved" in problem


@pytest.mark.parametrize(
    "name",
    [
        "MLFLOW_TRACKING_PASSWORD",
        "AWS_SECRET_ACCESS_KEY",
        "aws_session_token",
        "VISIONSET_INFERENCE_ALLOWED_HOSTS",
        "Mlflow_Tracking_Token",
    ],
)
def test_another_services_secret_is_never_an_endpoints_credential(name: str) -> None:
    problem = credential_env_problem(name, allowed=None)
    assert problem is not None and "is reserved" in problem


@pytest.mark.parametrize("name", ["HF_TOKEN", "ACME_TOKEN", "AWSOME_TOKEN", "MY_AWS_TOKEN"])
def test_a_name_outside_the_reserved_list_is_accepted(name: str) -> None:
    assert credential_env_problem(name, allowed=None) is None


@pytest.mark.parametrize(
    "url",
    [
        "http://%31%36%39.254.169.254/latest/meta-data",
        "http://169.254.169.254%2e/",
        "http://metadat%61.google.internal/",
        "http://%30.0.0.0:8000/",
        "http://[fe80::1%25eth0]/predict",
    ],
)
def test_a_percent_encoded_host_is_refused_before_it_is_judged(url: str) -> None:
    problem = endpoint_url_problem(url)
    assert problem is not None and "percent-encoded" in problem


@pytest.mark.parametrize("url", ["http://münchen.example/p", "http://a*b.example/p"])
def test_a_host_that_is_not_plain_ascii_is_refused(url: str) -> None:
    problem = endpoint_url_problem(url)
    assert problem is not None and "xn--" in problem


@pytest.mark.parametrize(
    "url", ["http://xn--mnchen-3ya.example/p", "http://model_server.lan/p", "http://[fd00::5]/p"]
)
def test_a_plain_host_passes_the_url_check(url: str) -> None:
    assert endpoint_url_problem(url) is None


def test_an_ipv4_compatible_spelling_of_loopback_is_not_loopback() -> None:
    """``::127.0.0.1`` is not routed to this machine, so a credential over
    ``http`` to it would cross the network."""
    assert endpoint_host_problem(
        "http://[::127.0.0.1]/p", carries_credential=True, allowed_hosts=frozenset()
    )
    assert (
        endpoint_host_problem(
            "http://[::ffff:127.0.0.1]/p", carries_credential=True, allowed_hosts=frozenset()
        )
        is None
    )


def test_an_operator_list_that_names_nothing_fails_loudly() -> None:
    with pytest.raises(ValueError, match="names no variable"):
        parse_credential_envs(" , ")


def test_the_operator_list_is_the_only_names_accepted_when_set() -> None:
    allowed = parse_credential_envs("ACME_TOKEN, OTHER_TOKEN")
    assert allowed == {"ACME_TOKEN", "OTHER_TOKEN"}
    assert credential_env_problem("ACME_TOKEN", allowed=allowed) is None
    problem = credential_env_problem("STRAY_TOKEN", allowed=allowed)
    assert problem is not None and CREDENTIAL_ENVS_ENV_VAR in problem
    assert credential_env_problem("STRAY_TOKEN", allowed=None) is None
    assert parse_credential_envs(None) is None
    assert parse_credential_envs(" ") is None
    with pytest.raises(ValueError, match=CREDENTIAL_ENVS_ENV_VAR):
        parse_credential_envs("ACME_TOKEN,1BAD")


def test_the_host_policy_is_applied_on_create_and_on_an_edit_that_moves_the_endpoint(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ALLOWED_HOSTS_ENV_VAR, raising=False)
    metadata = "http://169.254.169.254/latest/meta-data"
    with pytest.raises(InferenceConnectionInvalid, match="link-local"):
        connections.create("remote", **(HTTP | {"endpoint_url": metadata}))
    assert connections.list() == []
    made = connections.create("lan", **(HTTP | {"endpoint_url": "http://192.168.1.20/predict"}))
    with pytest.raises(InferenceConnectionInvalid, match="link-local"):
        connections.update(made.id, endpoint_url="http://[::ffff:169.254.169.254]/x")
    assert connections.get(made.id).endpoint_url == "http://192.168.1.20/predict"

    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "169.254.169.254")
    assert connections.update(made.id, endpoint_url=metadata).endpoint_url == metadata


def test_a_credential_over_plain_http_is_refused_whichever_edit_brings_them_together(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ALLOWED_HOSTS_ENV_VAR, raising=False)
    lan = HTTP | {"endpoint_url": "http://192.168.1.20/predict"}
    with pytest.raises(InferenceConnectionInvalid, match="https"):
        connections.create("remote", **lan, credential_env="ACME_TOKEN")
    made = connections.create("remote", **lan)
    with pytest.raises(InferenceConnectionInvalid, match="https"):
        connections.update(made.id, credential_env="ACME_TOKEN")
    secured = connections.create("secured", **HTTP, credential_env="ACME_TOKEN")
    with pytest.raises(InferenceConnectionInvalid, match="https"):
        connections.update(secured.id, endpoint_url="http://192.168.1.20/predict")
    looped = connections.create(
        "looped",
        **(HTTP | {"endpoint_url": "http://127.0.0.1:8000/p"}),
        credential_env="ACME_TOKEN",
    )
    assert looped.credential_env == "ACME_TOKEN"

    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "192.168.1.20")
    assert connections.update(made.id, credential_env="ACME_TOKEN").credential_env == "ACME_TOKEN"


def test_a_malformed_allow_list_refuses_every_http_write(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "*.example.com")
    with pytest.raises(InferenceConnectionInvalid, match=ALLOWED_HOSTS_ENV_VAR):
        connections.create("remote", **HTTP)
    assert connections.create("here", **LOCAL).connection_type is ConnectionType.LOCAL


def test_the_credential_variable_rules_are_applied_on_write(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(CREDENTIAL_ENVS_ENV_VAR, raising=False)
    with pytest.raises(InferenceConnectionInvalid, match="is reserved"):
        connections.create("remote", **HTTP, credential_env="HOME")
    made = connections.create("remote", **HTTP)
    with pytest.raises(InferenceConnectionInvalid, match="is reserved"):
        connections.update(made.id, credential_env="PATH")

    monkeypatch.setenv(CREDENTIAL_ENVS_ENV_VAR, "ACME_TOKEN")
    with pytest.raises(InferenceConnectionInvalid, match=CREDENTIAL_ENVS_ENV_VAR):
        connections.update(made.id, credential_env="STRAY_TOKEN")
    assert connections.update(made.id, credential_env="ACME_TOKEN").credential_env == "ACME_TOKEN"
    assert connections.update(made.id, credential_env="").credential_env is None

    monkeypatch.setenv(CREDENTIAL_ENVS_ENV_VAR, "ACME_TOKEN,not valid")
    with pytest.raises(InferenceConnectionInvalid, match=CREDENTIAL_ENVS_ENV_VAR):
        connections.update(made.id, credential_env="ACME_TOKEN")


def test_a_row_that_predates_the_policy_stays_editable_for_everything_else(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "169.254.169.254")
    made = connections.create(
        "old", **(HTTP | {"endpoint_url": "http://169.254.169.254/x"}), credential_env="HOME_TOKEN"
    )
    monkeypatch.delenv(ALLOWED_HOSTS_ENV_VAR)
    renamed = connections.update(made.id, name="renamed", endpoint_url="http://169.254.169.254/x")
    assert renamed.name == "renamed"


def test_a_refusal_never_echoes_the_url_or_the_credential(
    connections,  # noqa: ANN001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACME_TOKEN", "not-a-real-secret")
    url = "http://192.168.1.20/predict?key=also-not-a-secret"
    with pytest.raises(InferenceConnectionInvalid) as refused:
        connections.create("remote", **(HTTP | {"endpoint_url": url}), credential_env="ACME_TOKEN")
    assert "not-a-real-secret" not in str(refused.value)
    assert "also-not-a-secret" not in str(refused.value)
