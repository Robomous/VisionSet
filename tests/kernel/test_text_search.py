"""Searching a project's dataset by a text query in the stored vectors' own space (#1772).

The world and its hand-picked vectors are those of ``test_similarity_search``; the encoder is a
stand-in whose text vectors are chosen by hand too, so every expected order is worked out from
the numbers rather than read back from the code under test.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from uuid import uuid4

import pytest
from tests.kernel.test_similarity_search import CAT, MODEL, VECTORS, World, _cosine

from visionset.kernel import (
    AnalyticsTokenInvalid,
    EmbeddingInvalid,
    ProjectNotFound,
    TextEncoderUnsupported,
    TextQueryInvalid,
)
from visionset.kernel.domain import (
    TEXT_QUERY_LANGUAGE,
    TEXT_QUERY_LIMITS,
    TEXT_QUERY_MAX_CHARS,
    AdmissionState,
    AnalyticsFilters,
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    SimilarityQuery,
    SimilarityResult,
    TextEncoderPair,
    TextSubject,
)
from visionset.kernel.ports import TextEmbeddingProvider
from visionset.kernel.services import VectorIndexService

TEXT_MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 64, preprocessing_hash="text-p1")
LIKE_IMAGE_0 = "a cat on the left"
LIKE_IMAGE_4 = "a dog on the right"
UNLIKE_ALL = "nothing of the sort"
#: Refused wherever they stand, trimming included: control, format and separator characters.
EDGE_REFUSALS: tuple[tuple[str, str], ...] = (
    ("trailing-newline", "dog\n"),
    ("leading-tab", "\tdog"),
    ("unit-separator", "dog\x1f"),
    ("trailing-carriage-return", "dog\r"),
    ("zero-width-space", "\u200bdog"),
    ("byte-order-mark", "dog\ufeff"),
    ("right-to-left-override", "a \u202edog"),
    ("word-joiner", "a\u2060dog"),
    ("line-separator", "a\u2028dog"),
    ("paragraph-separator", "a\u2029dog"),
    ("invisible-only", "\u200b\u200c\u200d"),
)
TEXTS: dict[str, tuple[float, ...]] = {
    LIKE_IMAGE_0: (1.0, 0.0, 0.0, 0.0),
    LIKE_IMAGE_4: (0.0, 1.0, 0.0, 0.0),
    UNLIKE_ALL: (0.0, 0.0, 1.0, 0.0),
}


class Encoder:
    """A text vector per query, every query it was asked recorded."""

    def __init__(
        self,
        vectors: Mapping[str, Sequence[float]] = TEXTS,
        *,
        image: EmbeddingModel = MODEL,
        text_hash: str = TEXT_MODEL.preprocessing_hash,
        admission: AdmissionState = AdmissionState.ADMITTED,
    ) -> None:
        self.vectors = vectors
        text = image.model_copy(update={"preprocessing_hash": text_hash})
        self._pair = TextEncoderPair(text=text, image=image, admission=admission)
        self.asked: list[str] = []

    @property
    def pair(self) -> TextEncoderPair:
        return self._pair

    def embed_text(self, text: str) -> EmbeddingVector:
        self.asked.append(text)
        if text not in self.vectors:
            raise TextQueryInvalid(f"over the token window: {text!r}")
        return EmbeddingVector.of(self.vectors[text])


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    made.embed_assets()
    yield made
    made.workspace.close()


def _search(
    world: World,
    text: str = LIKE_IMAGE_0,
    *,
    encoder: TextEmbeddingProvider | None = None,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
    **fields: object,
) -> SimilarityResult:
    query = SimilarityQuery.model_validate({"subject": TextSubject(text=text, kind=kind), **fields})
    return VectorIndexService(world.workspace).search(
        world.project.id, query, MODEL, encoder=encoder or Encoder()
    )


def _ranked(text: str) -> list[int]:
    scores = [_cosine(TEXTS[text], vector) for vector in VECTORS]
    return sorted(range(len(VECTORS)), key=lambda at: -scores[at])


def test_a_text_ranks_the_trunk_s_images_by_cosine_and_echoes_what_encoded_it(
    world: World,
) -> None:
    encoder = Encoder()

    result = _search(world, f"  {LIKE_IMAGE_0} ", encoder=encoder)

    assert [hit.asset_id for hit in result.hits] == [
        world.assets[at].id for at in _ranked(LIKE_IMAGE_0)
    ]
    assert [hit.score for hit in result.hits] == pytest.approx(
        [_cosine(TEXTS[LIKE_IMAGE_0], VECTORS[at]) for at in _ranked(LIKE_IMAGE_0)]
    )
    assert world.outsider.id not in {hit.asset_id for hit in result.hits}
    assert encoder.asked == [LIKE_IMAGE_0]
    assert result.subject_kind is EmbeddingSubjectKind.ASSET
    assert result.model == MODEL
    assert result.text is not None
    assert result.text.text == LIKE_IMAGE_0
    assert result.text.model == TEXT_MODEL
    assert (result.text.language, result.text.limits) == (TEXT_QUERY_LANGUAGE, TEXT_QUERY_LIMITS)
    assert (result.considered, result.size) == (6, 7)


def test_another_text_ranks_another_order(world: World) -> None:
    result = _search(world, LIKE_IMAGE_4)

    assert result.hits[0].asset_id == world.assets[4].id
    assert [hit.asset_id for hit in result.hits][:2] == [
        world.assets[at].id for at in _ranked(LIKE_IMAGE_4)[:2]
    ]


def test_a_search_by_asset_echoes_no_text(world: World) -> None:
    assert world.search().text is None


def test_equal_text_scores_tie_by_asset_id(world: World) -> None:
    result = _search(world, UNLIKE_ALL)

    assert {hit.score for hit in result.hits} == {0.0}
    assert [hit.asset_id for hit in result.hits] == sorted(
        (asset.id for asset in world.assets), key=lambda one: one.int
    )


def test_a_text_ranks_regions_of_the_trunk_when_asked(world: World) -> None:
    world.embed_regions()

    result = _search(world, kind=EmbeddingSubjectKind.REGION)

    assert result.subject_kind is EmbeddingSubjectKind.REGION
    assert result.extraction is not None
    assert world.stray.id not in {hit.annotation_id for hit in result.hits}
    tied = sorted([world.labels[0], *world.framed], key=lambda label: label.id.int)
    assert [hit.annotation_id for hit in result.hits[:3]] == [label.id for label in tied]
    assert result.hits[3].annotation_id == world.labels[3].id


def test_filters_apply_before_ranking_and_text_has_no_self_to_exclude(world: World) -> None:
    cats = _search(world, filters=AnalyticsFilters(classes=(CAT,)))
    kept = _search(world, exclude_self=False)

    assert [hit.asset_id for hit in cats.hits] == [
        world.assets[at].id for at in _ranked(LIKE_IMAGE_0) if at < 3
    ]
    assert kept.hits == _search(world).hits


def test_pages_concatenate_and_a_cursor_is_bound_to_the_text_and_the_encoder(
    world: World,
) -> None:
    whole = _search(world).hits
    first = _search(world, limit=4)
    assert first.next_cursor is not None
    second = _search(world, limit=4, cursor=first.next_cursor)

    assert (*first.hits, *second.hits) == whole
    assert second.next_cursor is None
    with pytest.raises(AnalyticsTokenInvalid):
        _search(world, LIKE_IMAGE_4, limit=4, cursor=first.next_cursor)
    with pytest.raises(AnalyticsTokenInvalid):
        _search(world, limit=4, cursor=first.next_cursor, encoder=Encoder(text_hash="text-p2"))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "\t\n",
        "x" * (TEXT_QUERY_MAX_CHARS + 1),
        "a\x00cat",
        "a cat\non grass",
        "a \x1b[31mcat",
        "a \ud800 cat",
        b"a cat",
        5,
        *(text for _, text in EDGE_REFUSALS),
    ],
    ids=[
        "empty",
        "blank",
        "whitespace",
        "too-long",
        "nul",
        "newline",
        "escape",
        "lone-surrogate",
        "bytes",
        "number",
        *(name for name, _ in EDGE_REFUSALS),
    ],
)
def test_an_unsupported_text_is_refused_before_anything_is_encoded(
    world: World, text: object
) -> None:
    with pytest.raises(TextQueryInvalid):
        SimilarityQuery.checked(text=text)
    with pytest.raises(TextQueryInvalid):
        TextSubject(text=text)  # type: ignore[arg-type]


def test_spaces_trim_and_visible_unicode_is_read() -> None:
    for text, kept in (
        ("  a dog  ", "a dog"),
        ("\u00a0a dog\u3000", "a dog"),
        ("un perro café", "un perro café"),
        ("犬", "犬"),
    ):
        assert SimilarityQuery.checked(text=text).subject == TextSubject(text=kept)


def test_the_longest_allowed_text_and_inner_unicode_are_accepted() -> None:
    assert SimilarityQuery.checked(text="x" * TEXT_QUERY_MAX_CHARS).subject.kind is (
        EmbeddingSubjectKind.ASSET
    )
    accepted = SimilarityQuery.checked(text="  un chat noir ", kind=EmbeddingSubjectKind.REGION)
    assert accepted.subject == TextSubject(text="un chat noir", kind=EmbeddingSubjectKind.REGION)


def test_a_text_names_no_other_subject_and_kind_needs_a_text(world: World) -> None:
    for subject in (
        {"asset_id": world.assets[0].id},
        {"annotation_id": world.labels[0].id},
        {"occurrence_id": world.occurrences[0]},
    ):
        with pytest.raises(EmbeddingInvalid):
            SimilarityQuery.checked(text=LIKE_IMAGE_0, **subject)  # type: ignore[arg-type]
    with pytest.raises(EmbeddingInvalid):
        SimilarityQuery.checked(asset_id=world.assets[0].id, kind=EmbeddingSubjectKind.ASSET)


def test_an_encoder_refusal_reaches_the_caller(world: World) -> None:
    with pytest.raises(TextQueryInvalid):
        _search(world, "over the window")


@pytest.mark.parametrize(
    "encoder",
    [
        Encoder(image=MODEL.model_copy(update={"preprocessing_hash": "p2"})),
        Encoder(image=MODEL.model_copy(update={"revision": "b" * 64})),
        Encoder(image=MODEL.model_copy(update={"model_id": "other"})),
        Encoder(admission=AdmissionState.PENDING),
        Encoder(admission=AdmissionState.UNREVIEWED),
        Encoder(admission=AdmissionState.DENIED),
    ],
    ids=["preprocessing", "revision", "model", "pending", "unreviewed", "denied"],
)
def test_an_incompatible_or_unadmitted_encoder_is_refused_before_it_runs(
    world: World, encoder: Encoder
) -> None:
    query = SimilarityQuery.checked(text=LIKE_IMAGE_0)

    with pytest.raises(TextEncoderUnsupported):
        VectorIndexService(world.workspace).search(world.project.id, query, MODEL, encoder=encoder)
    with pytest.raises(TextEncoderUnsupported):
        VectorIndexService(world.workspace).search(uuid4(), query, MODEL, encoder=encoder)
    assert encoder.asked == []


def test_a_text_search_without_an_encoder_is_refused(world: World) -> None:
    query = SimilarityQuery.checked(text=LIKE_IMAGE_0)

    with pytest.raises(TextEncoderUnsupported):
        VectorIndexService(world.workspace).search(world.project.id, query, MODEL)


def test_a_pair_of_two_checkpoints_is_refused() -> None:
    with pytest.raises(TextEncoderUnsupported):
        TextEncoderPair(
            text=TEXT_MODEL,
            image=MODEL.model_copy(update={"revision": "b" * 64}),
            admission=AdmissionState.ADMITTED,
        )


def test_an_unknown_project_is_refused_after_the_encoder_is_accepted(world: World) -> None:
    encoder = Encoder()
    query = SimilarityQuery.checked(text=LIKE_IMAGE_0)

    with pytest.raises(ProjectNotFound):
        VectorIndexService(world.workspace).search(uuid4(), query, MODEL, encoder=encoder)
    assert encoder.asked == []


def test_a_text_search_writes_nothing_and_keeps_no_trace_of_the_text(world: World) -> None:
    world.embed_regions()
    marker = "zebra-crossing-7f3a"
    encoder = Encoder({marker: (1.0, 0.0, 0.0, 0.0)})
    before = world.rows()
    files = sorted(world.workspace.root.rglob("*"))

    first = _search(world, marker, encoder=encoder)
    second = _search(world, marker, encoder=encoder, kind=EmbeddingSubjectKind.REGION)

    assert world.rows() == before
    assert first == _search(world, marker, encoder=encoder)
    assert first.hits and second.hits
    assert sorted(world.workspace.root.rglob("*")) == files
    for path in files:
        if path.is_file():
            assert marker.encode() not in path.read_bytes(), path
