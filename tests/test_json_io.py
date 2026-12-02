"""Formatting contracts for the shared JSON helpers."""

import json
from pathlib import Path

import pytest

from evalapp.utils.json_io import dumps, write_json


@pytest.mark.parametrize("indent", [-1, 0, 2, 4])
def test_indent_matches_standard_library(indent: int, tmp_path: Path) -> None:
    data = {"results": [{"label": "示例"}]}
    expected = json.dumps(data, ensure_ascii=False, indent=indent)
    assert dumps(data, indent=indent) == expected

    path = tmp_path / "report.json"
    write_json(path, data, indent=indent)
    assert path.read_text(encoding="utf-8") == expected
