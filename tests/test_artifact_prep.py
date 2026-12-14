"""Regression tests for reusing artifact workspaces."""

from pathlib import Path

import pytest

from evalapp.commands._artifact_prep import prepare_artifact_workspace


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
