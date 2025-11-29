import json
import os

import pytest

os.environ.setdefault("OPENAI_API_KEY", "test-key")

import vibe


def test_list_dir_returns_sorted_files(tmp_path):
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")

    response = json.loads(vibe.list_dir(str(tmp_path)))

    assert response["files"] == ["a.txt", "b.txt"]


def test_list_dir_handles_missing_path(tmp_path):
    missing = tmp_path / "missing"

    response = json.loads(vibe.list_dir(str(missing)))

    assert "error" in response
    assert "No such file" in response["error"] or "Errno" in response["error"]


def test_read_file_success(tmp_path):
    target = tmp_path / "note.txt"
    target.write_text("hello", encoding="utf-8")

    response = json.loads(vibe.read_file(str(target)))

    assert response["content"] == "hello"


def test_read_file_missing(tmp_path):
    response = json.loads(vibe.read_file(str(tmp_path / "ghost.txt")))

    assert "error" in response


def test_extract_relative_snippet():
    snippet = vibe._extract_relative_snippet("insert before block: beta", "before")
    assert snippet == "block: beta"

    assert vibe._extract_relative_snippet("no keyword here", "after") is None


def test_locate_insert_index_resolves_relative_anchor():
    content = "alpha\nbeta\n"
    anchor = "insert before beta"

    idx = vibe._locate_insert_index(content, anchor)

    assert content[:idx] == "alpha\n"


def test_apply_operation_insert_relative_anchor():
    op = {
        "edit": "insert",
        "target": "before gamma",
        "text": "beta\n",
    }

    updated = vibe._apply_operation("alpha\ngamma\n", op)

    assert updated == "alpha\nbeta\ngamma\n"


@pytest.mark.parametrize(
    "op",
    [
        {"edit": "replace", "target": "missing", "text": "x"},
        {"edit": "delete", "target": "missing"},
    ],
)
def test_apply_operation_raises_when_target_missing(op):
    with pytest.raises(ValueError):
        vibe._apply_operation("sample", op)


def test_submit_edit_operations_creates_new_file(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: "yes")

    operations = {
        "ops": [
            {
                "file": "notes.txt",
                "target": "file end",
                "edit": "insert",
                "text": "hello world\n",
            }
        ]
    }

    response = json.loads(vibe.submit_edit_operations(operations))

    assert response["status"] == "success"
    assert (tmp_path / "notes.txt").read_text(encoding="utf-8") == "hello world\n"


def test_submit_edit_operations_errors_on_missing_replace(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    operations = {
        "ops": [
            {
                "file": "missing.txt",
                "target": "anything",
                "edit": "replace",
                "text": "x",
            }
        ]
    }

    response = json.loads(vibe.submit_edit_operations(operations))

    assert response["status"] == "error"
    assert "File not found" in response["message"]
