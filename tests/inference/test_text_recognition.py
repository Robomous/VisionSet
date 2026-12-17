"""Text recognition from a model: offered per checkpoint on evidence, written as text (#1713).

The drivers here are stand-ins registered only in this file; no recognition driver or
checkpoint ships, so the machinery is exercised and nothing below loads a model.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest
from tests.inference.test_prelabel import FakeProviderPool, Fixture
from tests.kernel.test_admission import REVISION, evidence, item

from visionset.inference import (
    OutputSelection,
    ProviderPool,
    offers_for,
    pre_label,
    prompt_plan,
    recognition_admission_of,
    registry,
    resolve_offers,
)
from visionset.inference import providers as providers_module
from visionset.inference.registry import Discovery, registered
from visionset.kernel import SchemaHasNoDetectableClass, UnsupportedPrompt, UnsupportedTask
from visionset.kernel.domain import (
    AdmissionState,
    Annotation,
    AnnotationSchema,
    AssetRecognition,
    Attribute,
    BboxGeometry,
    ClassificationGeometry,
    ConnectionSetupState,
    ConnectionType,
    CuratedModel,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    ObbGeometry,
    PolygonGeometry,
    PredictedRegion,
    RecognizedText,
    ServedCapability,
    ServedFamily,
    Task,
    TextSpec,
)
from visionset.kernel.ports import Provider, Runner, TextRecognizer

FAMILY = "acme_reader"
MODEL = "acme/reader"
BOX = frozenset({GeometryType.BBOX})
RECOGNIZE = ServedCapability(
    task=Task.TEXT_RECOGNIZE,
    prompt=ModelCapability.TEXT_RECOGNIZE,
    produces=frozenset({GeometryType.BBOX, GeometryType.POLYGON}),
)
DETECT = ServedCapability(
    task=Task.DETECT, prompt=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
)

WORD = LabelClass(
    name="word",
    geometries=(GeometryType.BBOX,),
    attributes=(
        Attribute(name="text", kind="string", required=True),
        Attribute(name="legible", kind="boolean"),
    ),
    text=TextSpec(transcription="text", legibility="legible"),
)
LINE = LabelClass(
    name="line",
    geometries=(GeometryType.POLYGON,),
    attributes=(Attribute(name="reading", kind="string"),),
    text=TextSpec(transcription="reading"),
)
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))


def box(x: float = 1.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=2.0, width=30.0, height=10.0)


def read(text: str, *, geometry: object = None, confidence: float = 0.9, legible: bool = True):  # type: ignore[no-untyped-def]
    return RecognizedText(
        text=text, confidence=confidence, geometry=geometry or box(), legible=legible
    )


def curated(*, with_evidence: bool = True) -> CuratedModel:
    return CuratedModel(
        model_id=MODEL,
        model_revision=REVISION,
        family=FAMILY,
        hint="a text recognizer",
        evidence=evidence() if with_evidence else None,
    )


class ReaderDriver:
    provider_id = "test-reader"

    def __init__(
        self, *, with_evidence: bool = True, offers: tuple[ServedCapability, ...] = (RECOGNIZE,)
    ) -> None:
        self.families: Mapping[str, ServedFamily] = {FAMILY: ServedFamily(offers=offers)}
        self.curated = (curated(with_evidence=with_evidence),)

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> Runner:
        raise AssertionError("an admission test builds nothing")


def install(monkeypatch: pytest.MonkeyPatch, driver: Provider) -> None:
    monkeypatch.setattr(
        registry, "_REGISTERED", [Discovery(providers={driver.provider_id: driver}, skipped=())]
    )


def connection(**overrides: object) -> InferenceConnection:
    fields: dict[str, object] = {
        "name": "reader",
        "connection_type": ConnectionType.LOCAL,
        "model_id": MODEL,
        "model_revision": REVISION,
        "model_family": FAMILY,
        "setup_state": ConnectionSetupState.READY,
        "device": "cpu",
        "precision": "fp32",
    }
    fields.update(overrides)
    return InferenceConnection.model_validate(fields)


# --- the per-checkpoint gate --------------------------------------------------


def test_nothing_shipped_offers_recognition() -> None:
    for provider in registered().providers.values():
        for declared in provider.families.values():
            assert all(offer.task is not Task.TEXT_RECOGNIZE for offer in declared.offers)
            assert all(
                offer.prompt is not ModelCapability.TEXT_RECOGNIZE for offer in declared.offers
            )


def test_a_curated_admitted_checkpoint_is_offered_recognition_as_a_tuple(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, ReaderDriver())

    assert recognition_admission_of(connection()).state is AdmissionState.ADMITTED
    assert offers_for(connection()) == (RECOGNIZE,)


def test_a_checkpoint_without_evidence_keeps_its_other_offers_and_loses_recognition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install(monkeypatch, ReaderDriver(with_evidence=False, offers=(RECOGNIZE, DETECT)))

    assert recognition_admission_of(connection()).state is AdmissionState.UNREVIEWED
    assert offers_for(connection()) == (DETECT,)


def test_a_restricted_licence_is_never_offered_recognition(monkeypatch: pytest.MonkeyPatch) -> None:
    driver = ReaderDriver()
    driver.curated = (
        curated().model_copy(
            update={
                "evidence": evidence(weights_license=(item("restricted", license="CC-BY-NC-4.0"),))
            }
        ),
    )
    install(monkeypatch, driver)

    assert recognition_admission_of(connection()).state is AdmissionState.DENIED
    assert offers_for(connection()) == ()


def test_unproven_integrity_leaves_a_checkpoint_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    driver = ReaderDriver()
    driver.curated = (curated().model_copy(update={"evidence": evidence(integrity=())}),)
    install(monkeypatch, driver)

    assert recognition_admission_of(connection()).state is AdmissionState.PENDING
    assert RECOGNIZE not in offers_for(connection())


@pytest.mark.parametrize(
    "overrides",
    [
        {"model_revision": "0" * 40},
        {"model_id": "acme/reader-typed-in"},
        {"model_family": "other"},
        {
            "connection_type": ConnectionType.HTTP,
            "endpoint_url": "https://example.invalid/v1",
            "provider_id": "test-reader",
            "device": None,
            "precision": None,
        },
    ],
    ids=["another revision", "another model", "another family", "an endpoint"],
)
def test_only_the_exact_local_checkpoint_is_offered_recognition(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, object]
) -> None:
    install(monkeypatch, ReaderDriver())
    elsewhere = connection(**overrides)

    assert recognition_admission_of(elsewhere).state is not AdmissionState.ADMITTED
    assert RECOGNIZE not in offers_for(elsewhere)


def test_the_pool_serves_a_family_without_the_offer_it_is_not_admitted_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = ReaderDriver(with_evidence=False, offers=(RECOGNIZE, DETECT))
    install(monkeypatch, driver)
    monkeypatch.setattr(providers_module, "resolve", lambda *_a, **_k: (driver, FAMILY))

    served = ProviderPool().served(connection(), workspace_root=Path("."))

    assert served.offers == (DETECT,)


def test_the_pool_refuses_a_recognition_only_family_it_is_not_admitted_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = ReaderDriver(with_evidence=False)
    install(monkeypatch, driver)
    monkeypatch.setattr(providers_module, "resolve", lambda *_a, **_k: (driver, FAMILY))

    with pytest.raises(UnsupportedTask, match="not admitted"):
        ProviderPool().served(connection(), workspace_root=Path("."))


# --- text_detect is not recognition ---------------------------------------------


def test_a_text_detector_cannot_be_asked_for_recognition() -> None:
    with pytest.raises(UnsupportedTask, match="does not answer text_recognize"):
        resolve_offers(
            ServedFamily(offers=(DETECT,)),
            OutputSelection(task=Task.TEXT_RECOGNIZE),
            connection_name="detector",
        )


def test_asking_a_detector_with_the_recognition_prompt_is_refused() -> None:
    with pytest.raises(UnsupportedPrompt):
        resolve_offers(
            ServedFamily(offers=(DETECT,)),
            OutputSelection(prompt=ModelCapability.TEXT_RECOGNIZE),
            connection_name="detector",
        )


def test_recognition_is_refused_when_asked_with_text_detect() -> None:
    with pytest.raises(UnsupportedPrompt, match="reads no string"):
        resolve_offers(
            ServedFamily(offers=(RECOGNIZE, DETECT)),
            OutputSelection(task=Task.TEXT_RECOGNIZE, prompt=ModelCapability.TEXT_DETECT),
            connection_name="both",
        )


def test_a_run_naming_nothing_never_asks_a_recognizer() -> None:
    both = ServedFamily(offers=(RECOGNIZE, DETECT))

    resolved = resolve_offers(both, OutputSelection(), connection_name="both")

    assert resolved.offers == (DETECT,)
    assert resolved.prompt is ModelCapability.TEXT_DETECT


def test_a_recognizer_alone_is_not_a_default_run() -> None:
    with pytest.raises(UnsupportedPrompt):
        resolve_offers(ServedFamily(offers=(RECOGNIZE,)), OutputSelection(), connection_name="r")


def test_recognition_resolves_when_asked_for_by_task() -> None:
    resolved = resolve_offers(
        ServedFamily(offers=(RECOGNIZE, DETECT)),
        OutputSelection(task=Task.TEXT_RECOGNIZE),
        connection_name="both",
    )

    assert resolved.offers == (RECOGNIZE,)
    assert resolved.prompt is ModelCapability.TEXT_RECOGNIZE
    assert resolved.produces == RECOGNIZE.produces


# --- the plan -------------------------------------------------------------------


def _schema(*classes: LabelClass) -> AnnotationSchema:
    return AnnotationSchema(project_id=__import__("uuid").uuid4(), version=1, classes=classes)


def test_a_recognition_plan_asks_only_text_classes_and_names_why_it_left_the_others() -> None:
    plan = prompt_plan(
        _schema(WORD, SIGN),
        RECOGNIZE.produces,
        prompt=ModelCapability.TEXT_RECOGNIZE,
        tasks=(Task.TEXT_RECOGNIZE,),
    )

    assert plan.asked == ("word",)
    (left_out,) = plan.excluded
    assert left_out.name == "sign"
    assert left_out.reasons[0].value == "not_a_text_class"


def test_a_required_transcription_does_not_exclude_a_text_class_from_recognition() -> None:
    recognition = prompt_plan(
        _schema(WORD), RECOGNIZE.produces, prompt=ModelCapability.TEXT_RECOGNIZE
    )
    detection = prompt_plan(_schema(WORD), RECOGNIZE.produces)

    assert recognition.asked == ("word",)
    assert detection.asked == ()
    assert detection.excluded[0].reasons[0].value == "required_attribute"


# --- the run --------------------------------------------------------------------


class Reader:
    def __init__(self, pool: ReaderPool) -> None:
        self.pool = pool

    def recognize(self, request: object) -> Iterator[AssetRecognition]:
        self.pool.calls += 1
        for target in request.targets:  # type: ignore[attr-defined]
            yield AssetRecognition(
                asset_id=target.asset_id, model_ref="acme/reader@abc", texts=self.pool.texts
            )


class ReaderPool(FakeProviderPool):
    def __init__(self, texts: tuple[RecognizedText, ...]) -> None:
        super().__init__()
        self.texts = texts

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        return Reader(self)

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return ServedFamily(offers=(RECOGNIZE,))


def _run(fixture: Fixture, **options: object):  # type: ignore[no-untyped-def]
    return pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        task=Task.TEXT_RECOGNIZE,
        pool=fixture.pool,  # type: ignore[arg-type]
        **options,  # type: ignore[arg-type]
    )


@pytest.fixture
def reading(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "reading", classes=(WORD, SIGN), asset_count=1)
    fixture.pool = ReaderPool((read("STOP"), read("", geometry=box(40.0))))
    yield fixture
    fixture.close()


def _stored(fixture: Fixture) -> list[Annotation]:
    return fixture.annotations_on(fixture.assets[0])


def test_a_recognized_text_lands_as_a_region_whose_transcription_attribute_carries_it(
    reading: Fixture,
) -> None:
    outcome = _run(reading)

    stored = _stored(reading)
    assert outcome.annotations_written == 2
    assert sorted(one.attributes["text"] for one in stored) == ["", "STOP"]
    assert {one.label_class for one in stored} == {"word"}
    assert all(one.attributes["legible"] is True for one in stored)
    assert all(one.provenance == "model" and one.model_ref == "acme/reader@abc" for one in stored)
    assert all(one.inference is not None for one in stored)
    inference = stored[0].inference
    assert inference is not None
    assert (inference.task, inference.prompt) == (
        Task.TEXT_RECOGNIZE,
        ModelCapability.TEXT_RECOGNIZE,
    )


def test_an_empty_reading_is_kept_as_a_reading_and_not_as_unreadable(reading: Fixture) -> None:
    _run(reading)

    empty = [one for one in _stored(reading) if one.attributes["text"] == ""]
    assert len(empty) == 1
    assert empty[0].attributes["legible"] is True


@pytest.mark.parametrize("guess", ["x?", ""])
def test_an_unreadable_text_of_a_class_requiring_the_string_gets_an_empty_one(
    reading: Fixture, guess: str
) -> None:
    reading.pool = ReaderPool((read(guess, legible=False),))

    _run(reading)

    (stored,) = _stored(reading)
    assert stored.attributes == {"text": "", "legible": False}


@pytest.mark.parametrize("guess", ["x?", ""])
def test_an_unreadable_text_of_a_class_not_requiring_the_string_omits_it(
    tmp_path: Path, guess: str
) -> None:
    optional = WORD.model_copy(
        update={
            "attributes": (
                Attribute(name="text", kind="string"),
                Attribute(name="legible", kind="boolean"),
            )
        }
    )
    fixture = Fixture(tmp_path, "optional", classes=(optional, SIGN), asset_count=1)
    fixture.pool = ReaderPool((read(guess, legible=False),))
    try:
        _run(fixture)

        (stored,) = fixture.annotations_on(fixture.assets[0])
        assert stored.attributes == {"legible": False}
    finally:
        fixture.close()


def test_a_text_below_the_floor_is_dropped_before_it_is_written(reading: Fixture) -> None:
    reading.pool = ReaderPool((read("faint", confidence=0.1), read("clear", confidence=0.9)))

    outcome = _run(reading)

    assert [one.attributes["text"] for one in _stored(reading)] == ["clear"]
    assert outcome.annotations_written == 1


def test_a_text_class_floor_replaces_the_run_floor_and_is_recorded(reading: Fixture) -> None:
    reading.pool = ReaderPool((read("faint", confidence=0.2), read("clear", confidence=0.9)))

    _run(reading, class_minimum_confidence={"word": 0.2})
    kept = _stored(reading)
    assert sorted(one.attributes["text"] for one in kept) == ["clear", "faint"]
    assert {one.inference.minimum_confidence for one in kept if one.inference} == {0.2}


def test_a_text_class_floor_above_a_reading_drops_it(reading: Fixture) -> None:
    reading.pool = ReaderPool((read("faint", confidence=0.5), read("clear", confidence=0.9)))

    _run(reading, class_minimum_confidence={"word": 0.6})
    assert [one.attributes["text"] for one in _stored(reading)] == ["clear"]


def test_an_unreadable_text_is_discarded_when_its_class_has_no_legibility_attribute(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, "nolegible", classes=(LINE, SIGN), asset_count=1)
    polygon = PolygonGeometry(points=((0.0, 0.0), (20.0, 0.0), (20.0, 8.0), (0.0, 8.0)))
    fixture.pool = ReaderPool(
        (read("kept", geometry=polygon), read("lost", geometry=polygon, legible=False))
    )
    try:
        outcome = _run(fixture)

        assert [one.attributes for one in fixture.annotations_on(fixture.assets[0])] == [
            {"reading": "kept"}
        ]
        assert outcome.regions_discarded == 1
    finally:
        fixture.close()


def test_a_shape_two_text_classes_admit_is_discarded_rather_than_guessed(tmp_path: Path) -> None:
    other = WORD.model_copy(update={"name": "title"})
    fixture = Fixture(tmp_path, "ambiguous", classes=(WORD, other), asset_count=1)
    fixture.pool = ReaderPool((read("who owns me"),))
    try:
        outcome = _run(fixture)

        assert fixture.annotations_on(fixture.assets[0]) == []
        assert outcome.regions_discarded == 1
    finally:
        fixture.close()


def test_a_recognized_text_must_be_drawn_as_a_text_region() -> None:
    with pytest.raises(ValueError, match="bbox, obb or polygon"):
        RecognizedText(text="x", confidence=0.9, geometry=ClassificationGeometry())


def test_a_shape_the_offer_does_not_produce_is_discarded(reading: Fixture) -> None:
    turned = ObbGeometry(cx=10.0, cy=10.0, width=20.0, height=6.0, angle=0.3)
    reading.pool = ReaderPool((read("tilt", geometry=turned),))

    outcome = _run(reading)

    assert outcome.regions_discarded == 1
    assert _stored(reading) == []


def test_a_schema_without_a_text_class_is_refused_before_the_model_runs(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "plain", classes=(SIGN,), asset_count=1)
    pool = ReaderPool((read("STOP"),))
    fixture.pool = pool
    try:
        with pytest.raises(SchemaHasNoDetectableClass):
            _run(fixture)

        assert pool.calls == 0
        assert fixture.annotations_on(fixture.assets[0]) == []
    finally:
        fixture.close()


def test_a_detector_run_over_a_schema_with_a_text_class_writes_no_transcription(
    tmp_path: Path,
) -> None:
    fixture = Fixture(
        tmp_path,
        "detect",
        classes=(WORD, SIGN),
        asset_count=1,
        regions=(PredictedRegion(label="sign", confidence=0.9, geometry=box()),),
    )
    try:
        outcome = pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,  # type: ignore[arg-type]
        )

        assert outcome.annotations_written == 1
        assert [one.label_class for one in fixture.annotations_on(fixture.assets[0])] == ["sign"]
    finally:
        fixture.close()


def test_the_runner_the_driver_builds_is_a_text_recognizer() -> None:
    assert isinstance(Reader(ReaderPool(())), TextRecognizer)
