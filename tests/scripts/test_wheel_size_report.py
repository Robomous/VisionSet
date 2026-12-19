from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "wheel_size_report.py"
spec = importlib.util.spec_from_file_location("wheel_size_report", SCRIPT)
assert spec and spec.loader
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

ORT = "visionset/_static/ort/"


def make_wheel(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def make_source(path: Path, ceiling: int) -> Path:
    path.write_text(
        f"MAX_WHEEL_BYTES = {ceiling // 1024} * 1024\n"
        "MAX_ORT_BYTES = 10 * 1024 * 1024\n"
        f'ORT_PREFIX = "{ORT}"\n',
        encoding="utf-8",
    )
    return path


def test_the_real_ceiling_is_readable():
    source = report.CEILING_SOURCE
    assert report.read_constant(source, "MAX_WHEEL_BYTES") > 1024 * 1024
    assert report.read_constant(source, "ORT_PREFIX") == ORT


def test_missing_constant_is_an_error(tmp_path):
    source = tmp_path / "source.py"
    source.write_text("OTHER = 1\n", encoding="utf-8")
    with pytest.raises(LookupError):
        report.read_constant(source, "MAX_WHEEL_BYTES")


def test_ort_is_excluded_and_directories_are_ranked(tmp_path):
    wheel = make_wheel(
        tmp_path / "w.whl",
        {
            "visionset/kernel/a.py": b"x" * 3000,
            "visionset/cli/b.py": b"x" * 1000,
            "visionset/_static/assets/app.js": b"x" * 2000,
            f"{ORT}runtime.wasm": b"x" * 50_000,
            "visionset-0.0.0.dist-info/METADATA": b"x" * 10,
        },
    )
    counted, ort, by_directory = report.measure(wheel, ORT)
    assert counted == 6010
    assert ort == 50_000
    assert by_directory["visionset/kernel"] == 3000
    assert by_directory["visionset/_static/assets"] == 2000
    assert all("ort" not in name for name in by_directory)


def test_report_shows_headroom_without_a_warning(tmp_path, capsys):
    wheel = make_wheel(tmp_path / "w.whl", {"visionset/kernel/a.py": b"x" * 1024})
    text, percent = report.render(wheel, make_source(tmp_path / "s.py", 4 * 1024))
    assert percent == pytest.approx(75.0, abs=0.5)
    assert "Headroom" in text and "`visionset/kernel`" in text
    assert "::warning::" not in capsys.readouterr().out


def test_report_warns_under_one_percent_and_never_fails(tmp_path, capsys, monkeypatch):
    wheel = make_wheel(tmp_path / "w.whl", {"visionset/kernel/a.py": b"x" * 4090})
    source = make_source(tmp_path / "s.py", 4 * 1024)
    _, percent = report.render(wheel, source)
    assert percent < 1.0
    assert "::warning::" in capsys.readouterr().out

    over = make_wheel(tmp_path / "over.whl", {"visionset/kernel/a.py": b"x" * 9000})
    report.render(over, source)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(report, "CEILING_SOURCE", source)
    assert report.main(["x", str(over)]) == 0
    assert "Wheel size" in summary.read_text(encoding="utf-8")


def test_growth_against_a_baseline_names_the_directory_that_moved(tmp_path):
    source = make_source(tmp_path / "s.py", 64 * 1024)
    baseline = make_wheel(
        tmp_path / "main.whl",
        {"visionset/kernel/a.py": b"x" * 3000, "visionset/cli/b.py": b"x" * 1000},
    )
    wheel = make_wheel(
        tmp_path / "pr.whl",
        {
            "visionset/kernel/a.py": b"x" * 3000,
            "visionset/cli/b.py": b"x" * 1000,
            "visionset/analytics/c.py": b"x" * 2500,
        },
    )
    text, _ = report.render(wheel, source, baseline=baseline)
    assert "**+2,500 bytes**" in text
    assert "| `visionset/analytics` | +2,500 |" in text
    assert "visionset/kernel` | " not in text.split("Largest changes")[1]


def test_main_accepts_a_baseline_option(tmp_path, monkeypatch):
    source = make_source(tmp_path / "s.py", 64 * 1024)
    wheel = make_wheel(tmp_path / "pr.whl", {"visionset/kernel/a.py": b"x" * 2000})
    baseline = make_wheel(tmp_path / "main.whl", {"visionset/kernel/a.py": b"x" * 1000})
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(report, "CEILING_SOURCE", source)
    assert report.main(["x", str(wheel), "--baseline", str(baseline)]) == 0
    assert "+1,000 bytes" in summary.read_text(encoding="utf-8")
    assert report.main(["x", str(wheel), "--baseline"]) == 2
