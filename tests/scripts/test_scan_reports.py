"""The guards that stop a scan passing because it looked at nothing."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import scan_reports as sr

EXPORT = """\
alpha==1.0 ; sys_platform == 'win32' \\
    --hash=sha256:aa \\
    --hash=sha256:bb
    # via x
numpy==2.4.0 ; python_full_version < '3.12' \\
    --hash=sha256:cc
numpy==2.5.0 ; python_full_version >= '3.12' \\
    --hash=sha256:dd
beta==2.0
"""


def test_unmark_drops_markers_keeps_hashes_and_splits_repeated_packages() -> None:
    first, second = sr.unmark(EXPORT)
    assert "alpha==1.0 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb" in first
    assert ";" not in first + second
    assert "numpy==2.4.0" in first and "numpy==2.5.0" not in first
    assert "numpy==2.5.0" in second and "alpha" not in second
    assert "beta==2.0" in first
    assert "# via" not in first


def test_every_exported_pin_lands_in_some_layer() -> None:
    audited = {pin for layer in sr.unmark(EXPORT) for pin in sr.pins(layer)}
    assert (
        audited
        == sr.pins(EXPORT)
        == {
            ("alpha", "1.0"),
            ("numpy", "2.4.0"),
            ("numpy", "2.5.0"),
            ("beta", "2.0"),
        }
    )


def _report(*deps: dict[str, object]) -> dict[str, object]:
    return {"dependencies": list(deps)}


REQS = "alpha==1.0\nbeta==2.0\n"


def test_report_passes_when_every_pin_was_audited() -> None:
    report = _report(
        {"name": "alpha", "version": "1.0", "vulns": []}, {"name": "Beta", "version": "2.0"}
    )
    assert sr.check_pip_audit([report], REQS) == []


def test_report_fails_on_a_skipped_pin() -> None:
    report = _report(
        {"name": "alpha", "version": "1.0", "vulns": []},
        {"name": "beta", "version": "2.0", "skip_reason": "environment marker"},
    )
    found = sr.check_pip_audit([report], REQS)
    assert any("skipped" in line for line in found)


def test_report_fails_on_a_pin_missing_from_the_report() -> None:
    found = sr.check_pip_audit([_report({"name": "alpha", "version": "1.0"})], REQS)
    assert "beta==2.0 was not audited" in found


def test_report_fails_on_a_vulnerability() -> None:
    vuln = {"id": "PYSEC-2024-1", "description": "bad"}
    report = _report(
        {"name": "alpha", "version": "1.0", "vulns": [vuln]}, {"name": "beta", "version": "2.0"}
    )
    assert any("PYSEC-2024-1" in line for line in sr.check_pip_audit([report], REQS))


def test_report_without_dependencies_or_pins_fails() -> None:
    assert sr.check_pip_audit([{}], REQS)
    assert sr.check_pip_audit([_report()], "")


def test_report_command_fails_when_a_layer_has_no_report(tmp_path: Path) -> None:
    (tmp_path / "layer-0.txt").write_text(REQS)
    assert sr.main(["pip-audit-report", str(tmp_path)]) == 1
    (tmp_path / "layer-0.json").write_text(json.dumps(_report({"name": "alpha", "version": "1.0"})))
    assert sr.main(["pip-audit-report", str(tmp_path)]) == 1
    (tmp_path / "layer-0.json").write_text(
        json.dumps(_report({"name": "alpha", "version": "1.0"}, {"name": "beta", "version": "2.0"}))
    )
    assert sr.main(["pip-audit-report", str(tmp_path)]) == 0


def test_sbom_must_be_cyclonedx_with_components(tmp_path: Path) -> None:
    good = tmp_path / "good.cdx.json"
    good.write_text(json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "x"}]}))
    empty = tmp_path / "empty.cdx.json"
    empty.write_text(json.dumps({"bomFormat": "CycloneDX"}))
    junk = tmp_path / "junk.cdx.json"
    junk.write_text("No projects matched the filter")
    other = tmp_path / "other.cdx.json"
    other.write_text(json.dumps({"bomFormat": "SPDX", "components": [1]}))

    assert sr.check_sbom(good, set()) == []
    assert sr.check_sbom(empty, set())
    assert sr.check_sbom(empty, {"empty.cdx.json"}) == []
    assert sr.check_sbom(junk, {"junk.cdx.json"})
    assert sr.check_sbom(other, set())
    assert sr.main(["sbom", str(good), str(empty)]) == 1
    assert sr.main(["sbom", "--allow-empty", "empty.cdx.json", str(good), str(empty)]) == 0
    assert sr.main(["sbom", str(tmp_path / "missing.json")]) == 1
