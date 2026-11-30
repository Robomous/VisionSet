"""The exceptions file can excuse a finding only while it is complete and unexpired."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from scripts import security_exceptions as exc

TODAY = dt.date(2026, 11, 30)


def _entry(**overrides: object) -> dict[str, object]:
    entry: dict[str, object] = {
        "id": "GHSA-2222-3333-4444",
        "scope": "pip-audit",
        "owner": "maintainers",
        "reason": "not reachable",
        "expires": dt.date(2027, 1, 31),
    }
    entry.update(overrides)
    return {k: v for k, v in entry.items() if v is not None}


def test_valid_entry_passes_and_is_applied() -> None:
    entries = [_entry(), _entry(id="somepkg", scope="licence")]
    assert exc.problems(entries, TODAY) == []
    assert [e.id for e in exc.active(entries, "pip-audit", TODAY)] == ["GHSA-2222-3333-4444"]


def test_expired_entry_fails() -> None:
    found = exc.problems([_entry(expires=dt.date(2026, 11, 29))], TODAY)
    assert any("expired on 2026-11-29" in line for line in found)


def test_entry_expiring_today_still_holds() -> None:
    assert exc.problems([_entry(expires=TODAY)], TODAY) == []


@pytest.mark.parametrize("missing", ["id", "scope", "owner", "reason", "expires"])
def test_missing_field_fails(missing: str) -> None:
    found = exc.problems([_entry(**{missing: None})], TODAY)
    assert any(f"missing {missing}" in line for line in found)


def test_blank_owner_fails() -> None:
    assert exc.problems([_entry(owner="  ")], TODAY)


def test_unknown_scope_fails() -> None:
    assert exc.problems([_entry(scope="everything")], TODAY)


def test_expiry_must_be_a_date_within_a_year() -> None:
    assert exc.problems([_entry(expires="2027-01-31")], TODAY)
    assert exc.problems([_entry(expires=dt.date(2028, 1, 1))], TODAY)


def test_active_refuses_a_bad_file() -> None:
    with pytest.raises(ValueError):
        exc.active([_entry(owner=None)], "pip-audit", TODAY)


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "exceptions.toml"
    path.write_text(body)
    return path


def test_cli_prints_active_ids_for_a_scope(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(
        tmp_path,
        '[[exception]]\nid = "PYSEC-2024-1"\nscope = "pip-audit"\nowner = "m"\n'
        'reason = "r"\nexpires = 2027-01-31\n',
    )
    assert exc.main(["--file", str(path), "ignore", "pip-audit"], today=TODAY) == 0
    assert capsys.readouterr().out.split() == ["PYSEC-2024-1"]


def test_cli_fails_on_expired_entry_without_printing_ids(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(
        tmp_path,
        '[[exception]]\nid = "PYSEC-2024-1"\nscope = "pip-audit"\nowner = "m"\n'
        'reason = "r"\nexpires = 2026-01-01\n',
    )
    assert exc.main(["--file", str(path), "ignore", "pip-audit"], today=TODAY) == 1
    assert capsys.readouterr().out == ""


def test_the_committed_file_is_valid_today() -> None:
    entries = exc.read_entries()
    assert exc.problems(entries, dt.datetime.now(dt.UTC).date()) == []


PACKAGES = {"nvidia-cublas", "nvidia-nccl-cu13", "fsspec", "@scope/pkg"}


@pytest.mark.parametrize("ident", ["*", "**", "-*"])
def test_licence_wildcard_must_not_excuse_everything(ident: str) -> None:
    found = exc.problems([_entry(scope="licence", id=ident)], TODAY, PACKAGES)
    assert found


def test_licence_glob_must_match_a_locked_package() -> None:
    assert exc.problems([_entry(scope="licence", id="nvidia-*")], TODAY, PACKAGES) == []
    assert exc.problems([_entry(scope="licence", id="@scope/pkg")], TODAY, PACKAGES) == []
    found = exc.problems([_entry(scope="licence", id="gone-*")], TODAY, PACKAGES)
    assert any("matches no locked package" in line for line in found)


@pytest.mark.parametrize(
    ("scope", "ident"),
    [
        ("pip-audit", "not an id"),
        ("pip-audit", "GHSA-aaaa-bbbb-cccc"),
        ("pnpm-audit", "CVE-2024-12345"),
        ("secret", "just-a-fingerprint"),
    ],
)
def test_id_format_is_checked_per_scope(scope: str, ident: str) -> None:
    assert exc.problems([_entry(scope=scope, id=ident)], TODAY, PACKAGES)


@pytest.mark.parametrize(
    ("scope", "ident"),
    [
        ("pip-audit", "PYSEC-2024-12"),
        ("pip-audit", "CVE-2024-12345"),
        ("pnpm-audit", "GHSA-2222-3333-4444"),
        ("secret", "c367f3be50dbc65a634ab4985f296412f3080c9e:a/b.py:generic-api-key:587"),
    ],
)
def test_well_formed_ids_pass(scope: str, ident: str) -> None:
    assert exc.problems([_entry(scope=scope, id=ident)], TODAY, PACKAGES) == []


def test_locked_packages_reads_both_lockfiles() -> None:
    names = exc.locked_packages()
    assert "pydantic" in names
    assert "react" in names
    assert "@base-ui/react" in names
