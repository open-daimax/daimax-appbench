"""Regression tests for reusing artifact workspaces."""

import json
from pathlib import Path

import click
import pytest

from evalapp.commands._artifact_prep import prepare_artifact_workspace
from evalapp.services.evaluation import EvaluationService


@pytest.mark.parametrize("kind", ["url", "apk", "app"])
def test_artifact_markers_stay_out_of_previous_source_project(
    tmp_path: Path, kind: str,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    output = tmp_path / "output"
    project_dir = output / "sample" / "generated_projects" / "expo"
    project_dir.parent.mkdir(parents=True)
    project_dir.symlink_to(source, target_is_directory=True)
    marker = ".h5_url" if kind == "url" else ".package_installed"
    (source / marker).write_text("original", encoding="utf-8")
    artifact = "https://example.org" if kind == "url" else tmp_path / f"demo.{kind}"

    prepare_artifact_workspace(output, "sample", **{kind: artifact})

    assert (source / marker).read_text(encoding="utf-8") == "original"
    assert not project_dir.is_symlink()
    assert str(artifact) in (project_dir / marker).read_text(encoding="utf-8")


@pytest.mark.parametrize("broken", [False, True])
def test_project_replaces_previous_link(tmp_path: Path, broken: bool) -> None:
    output = tmp_path / "output"
    link = output / "sample" / "generated_projects" / "expo"
    link.parent.mkdir(parents=True)
    previous = tmp_path / "previous"
    if not broken:
        previous.mkdir()
        (previous / "source.txt").write_text("original", encoding="utf-8")
    link.symlink_to(previous, target_is_directory=True)
    current = tmp_path / "current"
    current.mkdir()

    prepare_artifact_workspace(output, "sample", project=current, target_platform="web")

    assert link.is_symlink()
    assert link.resolve() == current.resolve()
    if not broken:
        assert (previous / "source.txt").read_text(encoding="utf-8") == "original"


@pytest.mark.parametrize("allow_links", [True, False])
def test_fresh_project_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, allow_links: bool,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app.txt").write_text("demo", encoding="utf-8")
    output = tmp_path / "output"
    if not allow_links:
        def deny_symlink(*args, **kwargs) -> None:
            raise PermissionError("Symlinks unavailable")

        monkeypatch.setattr("os.symlink", deny_symlink)

    prepare_artifact_workspace(output, "sample", project=source, target_platform="web")

    project = output / "sample" / "generated_projects" / "expo"
    assert project.is_symlink() == allow_links
    assert (project / "app.txt").read_text(encoding="utf-8") == "demo"


@pytest.mark.parametrize("nested", [False, True])
def test_project_source_inside_destination_is_preserved(tmp_path: Path, nested: bool) -> None:
    destination = tmp_path / "sample" / "generated_projects" / "expo"
    source = destination / "app" if nested else destination
    source.mkdir(parents=True)
    original = source / "app.txt"
    original.write_text("original", encoding="utf-8")

    with pytest.raises(click.UsageError, match="--output"):
        prepare_artifact_workspace(tmp_path, "sample", project=source, target_platform="web")

    assert original.read_text(encoding="utf-8") == "original"


@pytest.mark.parametrize("use_alias", [False, True])
def test_project_rejects_output_inside_source(tmp_path: Path, use_alias: bool) -> None:
    source = tmp_path / "source"
    source.mkdir()
    output = source / "results"
    if use_alias:
        alias = tmp_path / "alias"
        alias.symlink_to(source, target_is_directory=True)
        output = alias / "results"

    with pytest.raises(click.UsageError, match="--output"):
        prepare_artifact_workspace(output, "sample", project=source, target_platform="web")

    assert not output.exists()


@pytest.mark.parametrize("report", ["{", "null"])
def test_url_survives_unreadable_sample_report(tmp_path: Path, report: str) -> None:
    from evalapp.evaluation.runner.collectors import read_sample_report_data

    url = "https://example.org/current"
    platform = prepare_artifact_workspace(tmp_path, "sample", url=url)
    (tmp_path / "sample" / "sample_report.json").write_text(report, encoding="utf-8")

    data = read_sample_report_data(tmp_path, "sample", platform)

    assert data["h5_url"] == url
    assert data["duration_ms"] == 0


@pytest.mark.parametrize("kind, platform", [
    ("url", "expo_web"),
    ("apk", "expo_android"),
    ("app", "expo_ios"),
])
def test_batch_retest_preserves_single_artifact_platform(
    tmp_path: Path, kind: str, platform: str,
) -> None:
    artifact = "https://example.org" if kind == "url" else tmp_path / f"demo.{kind}"
    prepare_artifact_workspace(tmp_path, "sample", **{kind: artifact})

    assert EvaluationService.build_retest_pairs(tmp_path, ["sample"]) == [("sample", platform)]


def test_batch_retest_expands_shared_project_once_per_expo_platform(tmp_path: Path) -> None:
    prepare_artifact_workspace(tmp_path, "sample", url="https://example.org")
    prepare_artifact_workspace(tmp_path, "sample", apk=tmp_path / "demo.apk")

    assert EvaluationService.build_retest_pairs(tmp_path, ["sample", "sample"]) == [
        ("sample", "expo_android"), ("sample", "expo_web"),
    ]


@pytest.mark.parametrize("original", [
    b'{"platforms":', b'\xff', b'[]', b'{"platforms":"expo_web"}', b'{"platforms":[null]}',
])
def test_invalid_metadata_stops_artifact_writes(tmp_path: Path, original: bytes) -> None:
    meta = tmp_path / "meta.json"
    meta.write_bytes(original)
    with pytest.raises(click.ClickException, match="meta.json"):
        prepare_artifact_workspace(tmp_path, "sample", url="https://example.org")

    assert meta.read_bytes() == original
    assert not (tmp_path / "sample").exists()


def test_artifact_update_keeps_existing_workspace_metadata(tmp_path: Path) -> None:
    meta = tmp_path / "meta.json"
    meta.write_text('{"name":"demo","platforms":["expo_ios"]}', encoding="utf-8")
    prepare_artifact_workspace(tmp_path, "sample", url="https://example.org")

    assert json.loads(meta.read_text(encoding="utf-8")) == {
        "name": "demo", "platforms": ["expo_ios", "expo_web"],
    }
