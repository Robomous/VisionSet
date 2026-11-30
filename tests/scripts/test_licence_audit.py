"""The licence audit accepts what the allow-list names and fails closed on the rest."""

from __future__ import annotations

import urllib.error
from pathlib import Path

import pytest

from scripts import licence_audit as audit

ALLOWED = {"MIT", "Apache-2.0", "BSD-3-Clause", "MPL-2.0", "Apache-2.0 WITH LLVM-exception"}


@pytest.mark.parametrize(
    ("expression", "bad"),
    [
        ("MIT", []),
        ("(MIT OR Apache-2.0)", []),
        ("GPL-3.0-only OR MIT", []),
        ("MIT AND BSD-3-Clause", []),
        ("MIT AND GPL-3.0-only", ["GPL-3.0-only"]),
        ("GPL-3.0-only", ["GPL-3.0-only"]),
        ("Apache-2.0 WITH LLVM-exception", []),
        (
            "GPL-2.0-only WITH Classpath-exception-2.0",
            ["GPL-2.0-only WITH Classpath-exception-2.0"],
        ),
        ("LicenseRef-Proprietary", ["LicenseRef-Proprietary"]),
        ("", ["(no licence declared)"]),
        ("MIT or Apache-2.0", []),
        ("GPL-3.0-only or MIT", []),
        ("MIT and GPL-3.0-only", ["GPL-3.0-only"]),
        ("MIT AND", ["(unparseable expression)"]),
        ("MIT OR", ["(unparseable expression)"]),
        ("MIT WITH", ["(unparseable expression)"]),
        ("(MIT", ["(unparseable expression)"]),
        ("MIT GPL-3.0-only", ["(unparseable expression)"]),
        ("BSD", ["BSD"]),
    ],
)
def test_expressions(expression: str, bad: list[str]) -> None:
    assert audit.disallowed(expression, ALLOWED) == bad


def test_python_licence_prefers_spdx_then_classifier_then_text() -> None:
    everything = {
        "license_expression": "ISC",
        "classifiers": ["License :: OSI Approved :: MIT License"],
        "license": "BSD-3-Clause",
    }
    assert audit.declared_python_licence(everything) == "ISC"
    assert audit.declared_python_licence({**everything, "license_expression": None}) == "MIT"
    del everything["classifiers"]
    assert audit.declared_python_licence({**everything, "license_expression": ""}) == "BSD-3-Clause"
    assert audit.declared_python_licence({"license_expression": "MIT", "classifiers": []}) == "MIT"
    assert (
        audit.declared_python_licence(
            {"classifiers": ["License :: OSI Approved :: Apache Software License"]}
        )
        == "Apache-2.0"
    )
    assert (
        audit.declared_python_licence({"license": "BSD-3-Clause", "classifiers": []})
        == "BSD-3-Clause"
    )
    assert audit.declared_python_licence({"license": "x\n" * 80}) is None
    assert audit.declared_python_licence({}) is None


def _fetch(table: dict[str, dict[str, object]]):
    return lambda name, version: table[name]


REQ = "alpha==1.0\nbeta==2.0 ; sys_platform == 'linux'\n"


def test_python_audit_passes_allowed_and_fails_unknown_and_disallowed() -> None:
    ok = {"alpha": {"license_expression": "MIT"}, "beta": {"license_expression": "Apache-2.0"}}
    assert audit.audit_python(REQ, ALLOWED, [], _fetch(ok)) == []

    bad = {"alpha": {"license_expression": "AGPL-3.0-only"}, "beta": {}}
    failures = audit.audit_python(REQ, ALLOWED, [], _fetch(bad))
    assert len(failures) == 2
    assert "alpha==1.0" in failures[0]
    assert "beta==2.0" in failures[1]


def test_python_audit_applies_exceptions_by_glob() -> None:
    bad = {"alpha": {"license_expression": "AGPL-3.0-only"}, "beta": {}}
    assert audit.audit_python(REQ, ALLOWED, ["alpha", "BET*"], _fetch(bad)) == []


def test_empty_input_is_a_failure_not_a_pass() -> None:
    assert audit.audit_python("", ALLOWED, [], _fetch({}))


def test_npm_audit_reads_the_pnpm_listing() -> None:
    listing = {
        "ui-core": {"MIT": [{"name": "a"}], "GPL-3.0-only": [{"name": "b"}], "": [{"name": "c"}]}
    }
    failures = audit.audit_npm(listing, ALLOWED, [])
    assert [f.split(":")[1].strip() for f in failures] == ["b", "c"]
    assert audit.audit_npm(listing, ALLOWED, ["b", "c"]) == []


def test_the_committed_allow_list_is_nonempty_spdx() -> None:
    allowed = audit.load_allowed()
    assert "MIT" in allowed
    assert not any(licence.startswith(("GPL", "AGPL", "LGPL")) for licence in allowed)


def test_an_empty_npm_listing_fails_except_where_expected() -> None:
    failures = audit.audit_npm({"media": {}, "annotator": {}}, ALLOWED, [])
    assert len(failures) == 1
    assert failures[0].startswith("media:")


def test_every_workspace_package_the_wheel_bundles_is_audited() -> None:
    assert {"app", "browser-inference"} <= set(audit.NPM_PACKAGES)


def test_a_failed_pypi_fetch_exits_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    requirements = tmp_path / "r.txt"
    requirements.write_text("alpha==1.0\n")

    def offline(name: str, version: str) -> dict[str, object]:
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(audit, "fetch_info", offline)
    assert audit.main(["python", str(requirements)]) == 2
    assert "could not complete" in capsys.readouterr().err
