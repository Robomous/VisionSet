"""Curation and correction-to-release integrity over HTTP: the SDK suite's scenarios, same facts.

`tests/kernel/test_curation_integrity.py` drives these through the services; this drives them
through the routes. Track consistency has no route that builds a track, so it lives in the SDK
suite only.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.annotation_conformance import CLASSES, payload
from tests.server._api import api_client
from tests.server._flow import (
    asset_ids,
    batch_from_ingest,
    dataset_of,
    open_job,
    project_with_schema,
)
from tests.server._jobs import InlineDispatcher
from tests.server.test_annotation_conformance_routes import (
    _archive,
    _finish,
    _mark,
    _post,
    _publish,
    _stored,
    _trunk,
    _update,
)
from tests.server.test_releases import exported


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def working(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> tuple[str, str]:
    return open_job(client, runner, tmp_path, images=3, classes=CLASSES)


@pytest.fixture()
def assets(client: TestClient, working: tuple[str, str]) -> list[str]:
    return asset_ids(client, working[0])


def _project_of(client: TestClient, batch_id: str) -> str:
    project_id: str = client.get(f"/batches/{batch_id}").json()["project_id"]
    return project_id


def _log(client: TestClient, dataset_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(f"/datasets/{dataset_id}/changes").json()["items"]
    return items


def _operations(client: TestClient, dataset_id: str) -> list[str]:
    return [entry["operation"] for entry in _log(client, dataset_id)]


def _promote(client: TestClient, batch_id: str) -> set[str]:
    response = client.post(f"/batches/{batch_id}/promote")
    assert response.status_code == 200, response.text
    return {asset["id"] for asset in response.json()["items"]}


def _correct(
    client: TestClient, batch_id: str, asset_ids_: list[str] | None = None
) -> tuple[str, str]:
    body: dict[str, Any] = {"name": "fix"}
    if asset_ids_ is not None:
        body["asset_ids"] = asset_ids_
    correction = client.post(f"/batches/{batch_id}/corrections", json=body)
    assert correction.status_code == 201, correction.text
    fix_id: str = correction.json()["id"]
    assert client.post(f"/batches/{fix_id}/approve").status_code == 200
    assert client.post(f"/batches/{fix_id}/start").status_code == 200
    job_id: str = client.get(f"/batches/{fix_id}/jobs").json()["items"][0]["id"]
    assert client.post(f"/jobs/{job_id}/start").status_code == 200
    return fix_id, job_id


def _labels(client: TestClient, release_id: str) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    document = client.get(f"/releases/{release_id}/manifest").json()
    return {
        asset["asset_id"]: sorted(
            ((a["label_class"], a["attributes"]) for a in asset["annotations"]), key=repr
        )
        for asset in document["assets"]
    }


def _snapshot(client: TestClient, release: dict[str, Any]) -> dict[str, Any]:
    return {
        "release": client.get(f"/releases/{release['id']}").json(),
        "manifest": client.get(f"/releases/{release['id']}/manifest").content,
        "export": _archive(
            exported(client, release["id"], format="coco", allow_lossy=True).content
        ),
    }


def _assert_frozen(client: TestClient, release: dict[str, Any], before: dict[str, Any]) -> None:
    assert _snapshot(client, release) == before
    verdict = client.get(f"/releases/{release['id']}/verify").json()
    assert verdict["ok"] is True
    assert verdict["manifest_intact"] is True


def test_promotion_waits_for_completion_and_a_repeat_adds_nothing_and_logs_nothing(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    labeled, empty, skipped = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(labeled, "sign")])
    _mark(client, job_id, empty, "annotated")
    _mark(client, job_id, skipped, "skipped")

    early = client.post(f"/batches/{batch_id}/promote")

    assert early.status_code == 409
    assert early.json()["code"] == "BATCH_NOT_COMPLETE"
    assert _log(client, dataset_id) == []

    _finish(client, batch_id, job_id)
    assert _promote(client, batch_id) == {labeled, empty}
    assert _promote(client, batch_id) == set()
    assert _promote(client, batch_id) == set()
    (entry,) = _log(client, dataset_id)
    assert entry["operation"] == "promote"
    assert entry["subject_ids"] == [batch_id, labeled, empty]
    assert _trunk(client, dataset_id) == {labeled, empty}


def test_remove_then_re_promote_keeps_an_ordered_append_only_log_and_every_label(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    kept, dropped, _ = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(dropped, "sign")])
    _mark(client, job_id, kept, "annotated")
    _mark(client, job_id, assets[2], "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    (label,) = _stored(client, job_id, dropped)
    before = _log(client, dataset_id)

    assert client.delete(f"/datasets/{dataset_id}/assets/{dropped}").status_code == 204

    assert _trunk(client, dataset_id) == {kept}
    assert _stored(client, job_id, dropped) == [label]
    assert client.get(f"/batches/{batch_id}/assets").json()["total"] == 3
    assert client.delete(f"/datasets/{dataset_id}/assets/{dropped}").status_code == 204
    assert client.delete(f"/datasets/{dataset_id}/assets/{assets[2]}").status_code == 204
    assert _operations(client, dataset_id) == ["promote", "remove_asset"]

    assert _promote(client, batch_id) == {dropped}

    log = _log(client, dataset_id)
    assert [entry["operation"] for entry in log] == ["promote", "remove_asset", "promote"]
    assert [entry["subject_ids"] for entry in log] == [
        [batch_id, kept, dropped],
        [dropped],
        [batch_id, dropped],
    ]
    assert log[: len(before)] == before
    assert [entry["occurred_at"] for entry in log] == sorted(entry["occurred_at"] for entry in log)
    assert _trunk(client, dataset_id) == {kept, dropped}
    assert client.get(f"/datasets/{dataset_id}/assets/{dropped}/annotations").json()["items"] == [
        label
    ]


def test_removing_an_asset_needs_no_confirmation_today(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    for asset_id in assets:
        _mark(client, job_id, asset_id, "annotated")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    dataset_id = dataset_of(client, _project_of(client, batch_id))

    assert client.delete(f"/datasets/{dataset_id}/assets/{assets[0]}").status_code == 204
    assert assets[0] not in _trunk(client, dataset_id)


def test_a_published_release_stays_byte_identical_through_curation_correction_and_v2(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    first, second, third = assets
    project_id = _project_of(client, batch_id)
    dataset_id = dataset_of(client, project_id)
    _post(client, job_id, [payload(first, "sign"), payload(second, "lane")])
    _mark(client, job_id, third, "annotated")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    v1 = _publish(client, dataset_id, "v1")
    before = _snapshot(client, v1)

    assert client.delete(f"/datasets/{dataset_id}/assets/{second}").status_code == 204
    _assert_frozen(client, v1, before)
    _promote(client, batch_id)
    _assert_frozen(client, v1, before)

    fix_id, fix_job = _correct(client, batch_id, [first, second])
    (lane,) = _stored(client, fix_job, second)
    assert (
        client.delete(f"/jobs/{fix_job}/annotations", params={"id": [lane["id"]]}).status_code
        == 204
    )
    _mark(client, fix_job, second, "annotated")
    _finish(client, fix_id, fix_job)
    log_length = len(_log(client, dataset_id))
    assert _promote(client, fix_id) == set()
    assert len(_log(client, dataset_id)) == log_length
    _assert_frozen(client, v1, before)

    extra = {"name": "extra", "geometries": ["bbox"]}
    assert (
        client.post(
            f"/projects/{project_id}/schema/versions", json={"classes": [*CLASSES, extra]}
        ).status_code
        == 201
    )
    _assert_frozen(client, v1, before)

    assert client.delete(f"/datasets/{dataset_id}/assets/{first}").status_code == 204
    v2 = _publish(client, dataset_id, "v2")

    assert v2["manifest_hash"] != v1["manifest_hash"]
    assert (v2["asset_count"], v2["annotation_count"]) == (2, 0)
    _assert_frozen(client, v1, before)


def test_a_correction_edit_delete_and_model_proposal_show_in_the_trunk_as_saved(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """The trunk is a live projection of open work: the settled policy."""
    batch_id, job_id = working
    edited, deleted, proposed = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(
        client,
        job_id,
        [payload(edited, "sign"), payload(deleted, "sign"), payload(deleted, "lane")],
    )
    _mark(client, job_id, proposed, "annotated")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)

    fix_id, fix_job = _correct(client, batch_id)
    (sign,) = _stored(client, fix_job, edited)
    patched = client.patch(
        f"/jobs/{fix_job}/annotations", json=[_update(sign, attributes={"tier": "b"})]
    )
    assert patched.status_code == 200, patched.text
    lane = next(a for a in _stored(client, fix_job, deleted) if a["label_class"] == "lane")
    gone = client.delete(f"/jobs/{fix_job}/annotations", params={"id": [lane["id"]]})
    assert gone.status_code == 204

    def trunk_of(asset_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = client.get(
            f"/datasets/{dataset_id}/assets/{asset_id}/annotations"
        ).json()["items"]
        return items

    assert [a["attributes"] for a in trunk_of(edited)] == [{"tier": "b"}]
    assert [a["label_class"] for a in trunk_of(deleted)] == ["sign"]
    assert _trunk(client, dataset_id) == set(assets)
    assert client.post(f"/batches/{fix_id}/promote").status_code == 409


def test_promoting_in_one_project_never_touches_another_and_foreign_assets_cannot_enter(
    client: TestClient,
    working: tuple[str, str],
    assets: list[str],
    runner: InlineDispatcher,
    tmp_path: Path,
) -> None:
    batch_id, job_id = working
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(assets[0], "sign")])
    for asset_id in assets[1:]:
        _mark(client, job_id, asset_id, "annotated")

    other = project_with_schema(client, "other", CLASSES)
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    other_batch = batch_from_ingest(client, runner, other_dir, other, images=2)
    theirs = asset_ids(client, other_batch)
    their_dataset = dataset_of(client, other)

    draft = client.post(f"/projects/{_project_of(client, batch_id)}/batches", json={"name": "d"})
    assert draft.status_code == 201, draft.text
    refused = client.post(f"/batches/{draft.json()['id']}/assets", json={"asset_ids": [theirs[0]]})
    assert refused.status_code == 404
    assert refused.json()["code"] == "ASSET_NOT_FOUND"

    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    assert _trunk(client, their_dataset) == set()
    assert _log(client, their_dataset) == []

    assert client.post(f"/batches/{other_batch}/approve").status_code == 200
    assert client.post(f"/batches/{other_batch}/start").status_code == 200
    their_job = client.get(f"/batches/{other_batch}/jobs").json()["items"][0]["id"]
    assert client.post(f"/jobs/{their_job}/start").status_code == 200
    for asset_id in theirs:
        _mark(client, their_job, asset_id, "annotated")
    _finish(client, other_batch, their_job)
    _promote(client, other_batch)
    mine_log, theirs_log = _log(client, dataset_id), _log(client, their_dataset)

    assert client.delete(f"/datasets/{dataset_id}/assets/{theirs[0]}").status_code == 204
    assert client.delete(f"/datasets/{their_dataset}/assets/{assets[0]}").status_code == 204
    assert _log(client, dataset_id) == mine_log
    assert _log(client, their_dataset) == theirs_log
    assert _trunk(client, their_dataset) == set(theirs)
    assert _trunk(client, dataset_id) == set(assets)

    assert client.delete(f"/datasets/{dataset_id}/assets/{assets[0]}").status_code == 204
    assert _trunk(client, their_dataset) == set(theirs)
    assert _log(client, their_dataset) == theirs_log
    assert len(_log(client, dataset_id)) == len(mine_log) + 1


def test_a_release_during_an_open_correction_with_saved_work_is_refused_unless_consented(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    edited, deleted, third = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(edited, "sign"), payload(deleted, "sign")])
    _mark(client, job_id, third, "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    reviewed = _publish(client, dataset_id, "reviewed")

    fix_id, fix_job = _correct(client, batch_id, [edited, deleted])
    (sign,) = _stored(client, fix_job, edited)
    patched = client.patch(
        f"/jobs/{fix_job}/annotations", json=[_update(sign, attributes={"tier": "b"})]
    )
    assert patched.status_code == 200, patched.text
    (victim,) = _stored(client, fix_job, deleted)
    gone = client.delete(f"/jobs/{fix_job}/annotations", params={"id": [victim["id"]]})
    assert gone.status_code == 204
    _post(client, fix_job, [payload(deleted, "lane")])
    assert client.get(f"/batches/{fix_id}").json()["state"] == "in_annotation"

    refused = client.post(f"/datasets/{dataset_id}/releases", json={"tag": "during"})

    assert refused.status_code == 409, refused.text
    body = refused.json()
    assert body["code"] == "RELEASE_HAS_UNREVIEWED_WORK"
    assert body["detail"]["asset_total"] == 2
    (listed,) = body["detail"]["batches"]
    assert listed["batch_id"] == fix_id
    assert listed["batch_name"] == "fix"
    assert sorted(listed["asset_ids"]) == sorted([edited, deleted])
    tags = [item["tag"] for item in client.get(f"/datasets/{dataset_id}/releases").json()["items"]]
    assert tags == ["reviewed"]

    consented = client.post(
        f"/datasets/{dataset_id}/releases", json={"tag": "during", "allow_unreviewed": True}
    )
    assert consented.status_code == 201, consented.text
    during = consented.json()
    assert reviewed["unreviewed_asset_count"] == 0
    assert during["unreviewed_asset_count"] == 2
    document = client.get(f"/releases/{during['id']}/manifest").json()
    assert document["unreviewed_consent"] == {"asset_ids": sorted([edited, deleted])}
    assert "unreviewed_consent" not in client.get(f"/releases/{reviewed['id']}/manifest").json()
    assert _labels(client, during["id"]) == {
        edited: [("sign", {"tier": "b"})],
        deleted: [("lane", {"tier": "a"})],
    }
    assert _labels(client, reviewed["id"]) == {
        edited: [("sign", {"tier": "a"})],
        deleted: [("sign", {"tier": "a"})],
    }

    before = _snapshot(client, during)
    _mark(client, fix_job, deleted, "annotated")
    _finish(client, fix_id, fix_job)
    _promote(client, fix_id)
    after = _publish(client, dataset_id, "after")

    assert after["unreviewed_asset_count"] == 0
    assert _labels(client, after["id"]) == _labels(client, during["id"])
    assert after["manifest_hash"] != during["manifest_hash"]
    _assert_frozen(client, during, before)
    assert client.get(f"/releases/{reviewed['id']}/verify").json()["ok"] is True


def test_a_release_over_a_member_emptied_in_an_open_correction_is_refused_even_consented(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    deleted, negative, _ = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(deleted, "sign")])
    _mark(client, job_id, negative, "annotated")
    _mark(client, job_id, assets[2], "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    fix_id, fix_job = _correct(client, batch_id, [deleted, negative])
    (victim,) = _stored(client, fix_job, deleted)
    assert (
        client.delete(f"/jobs/{fix_job}/annotations", params={"id": [victim["id"]]}).status_code
        == 204
    )

    for body in ({"tag": "during"}, {"tag": "during", "allow_unreviewed": True}):
        refused = client.post(f"/datasets/{dataset_id}/releases", json=body)
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "RELEASE_HAS_DELETED_LABELS"
        (listed,) = refused.json()["detail"]["batches"]
        assert listed["batch_id"] == fix_id
        assert listed["asset_ids"] == [deleted]
    assert client.get(f"/datasets/{dataset_id}/releases").json()["items"] == []

    _post(client, fix_job, [payload(deleted, "lane")])
    consented = client.post(
        f"/datasets/{dataset_id}/releases", json={"tag": "during", "allow_unreviewed": True}
    )
    assert consented.status_code == 201, consented.text


def test_a_correction_that_skips_a_promoted_asset_leaves_it_a_member_and_in_the_next_release(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """Pins CURRENT behavior: promotion only adds, so skipping in a correction removes nothing."""
    batch_id, job_id = working
    kept, doubted, third = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(kept, "sign"), payload(doubted, "sign")])
    _mark(client, job_id, third, "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    fix_id, fix_job = _correct(client, batch_id, [kept, doubted])

    assert _mark(client, fix_job, doubted, "skipped").status_code == 200
    _finish(client, fix_id, fix_job)
    log_length = len(_log(client, dataset_id))

    assert _promote(client, fix_id) == set()
    assert len(_log(client, dataset_id)) == log_length
    assert _trunk(client, dataset_id) == {kept, doubted}
    release = _publish(client, dataset_id, "after-skip")
    assert release["asset_count"] == 2
    assert set(_labels(client, release["id"])) == {kept, doubted}


def test_promoting_a_correction_re_admits_an_asset_a_curator_removed(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    kept, removed, third = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(kept, "sign"), payload(removed, "sign")])
    _mark(client, job_id, third, "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    assert client.delete(f"/datasets/{dataset_id}/assets/{removed}").status_code == 204
    fix_id, fix_job = _correct(client, batch_id, [kept, removed])
    assert _mark(client, fix_job, kept, "annotated").status_code == 200
    assert _mark(client, fix_job, removed, "annotated").status_code == 200
    _finish(client, fix_id, fix_job)

    assert _promote(client, fix_id) == {removed}

    assert _trunk(client, dataset_id) == {kept, removed}
    assert _operations(client, dataset_id) == ["promote", "remove_asset", "promote"]


def test_a_correction_cannot_carry_an_asset_the_parent_never_had(
    client: TestClient,
    working: tuple[str, str],
    assets: list[str],
    runner: InlineDispatcher,
    tmp_path: Path,
) -> None:
    batch_id, job_id = working
    _post(client, job_id, [payload(assets[0], "sign")])
    for asset_id in assets[1:]:
        _mark(client, job_id, asset_id, "annotated")
    _finish(client, batch_id, job_id)
    project_id = _project_of(client, batch_id)
    other = project_with_schema(client, "other", CLASSES)
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    foreign = asset_ids(client, batch_from_ingest(client, runner, other_dir, other, images=1))[0]
    batches_before = client.get(f"/projects/{project_id}/batches").json()["total"]

    refused = client.post(
        f"/batches/{batch_id}/corrections",
        json={"name": "fix", "asset_ids": [assets[0], foreign]},
    )

    assert refused.status_code == 422
    assert refused.json()["code"] == "ASSET_NOT_IN_BATCH"
    assert client.get(f"/projects/{project_id}/batches").json()["total"] == batches_before


@pytest.mark.parametrize("stage", ["draft", "approved", "in_annotation"])
def test_promotion_is_refused_until_the_batch_is_completed(
    client: TestClient, working: tuple[str, str], assets: list[str], stage: str
) -> None:
    started, _ = working
    project_id = _project_of(client, started)
    dataset_id = dataset_of(client, project_id)
    batch_id = started
    if stage != "in_annotation":
        created = client.post(f"/projects/{project_id}/batches", json={"name": stage})
        assert created.status_code == 201, created.text
        batch_id = created.json()["id"]
        added = client.post(f"/batches/{batch_id}/assets", json={"asset_ids": assets[:1]})
        assert added.status_code == 200, added.text
    if stage == "approved":
        assert client.post(f"/batches/{batch_id}/approve").status_code == 200
    assert client.get(f"/batches/{batch_id}").json()["state"] == stage

    response = client.post(f"/batches/{batch_id}/promote")

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_COMPLETE"
    assert _log(client, dataset_id) == []
    assert _trunk(client, dataset_id) == set()


def test_an_untouched_open_correction_job_does_not_block_remove_promote_or_publish(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    first, second, third = assets
    dataset_id = dataset_of(client, _project_of(client, batch_id))
    _post(client, job_id, [payload(first, "sign")])
    _mark(client, job_id, second, "annotated")
    _mark(client, job_id, third, "skipped")
    _finish(client, batch_id, job_id)
    _promote(client, batch_id)
    fix_id, fix_job = _correct(client, batch_id, [first, second])

    assert client.delete(f"/datasets/{dataset_id}/assets/{first}").status_code == 204
    assert _trunk(client, dataset_id) == {second}
    assert _promote(client, batch_id) == {first}
    release = _publish(client, dataset_id, "while-open")

    assert release["asset_count"] == 2
    assert client.get(f"/batches/{fix_id}").json()["state"] == "in_annotation"
    assert client.get(f"/jobs/{fix_job}").json()["state"] == "in_progress"
    assert client.post(f"/batches/{fix_id}/promote").status_code == 409
    assert _post(client, fix_job, [payload(second, "lane")]).status_code == 201
