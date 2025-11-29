import os
from types import SimpleNamespace

os.environ.setdefault("OPENAI_API_KEY", "test-key")

import vibe


class DummyChoice:
    def __init__(self, message):
        self.message = message


class DummyResponse:
    def __init__(self, message):
        self.choices = [DummyChoice(message)]


class DummyCompletions:
    def __init__(self, scripted_messages):
        self._messages = scripted_messages
        self._index = 0

    def create(self, **_kwargs):
        if self._index >= len(self._messages):
            raise AssertionError("Ran out of scripted messages for FakeOpenAI")
        message = self._messages[self._index]
        self._index += 1
        return DummyResponse(message)


class DummyClient:
    def __init__(self, scripted_messages):
        self.chat = SimpleNamespace(completions=DummyCompletions(scripted_messages))


def _make_tool_call(name, arguments):
    function = SimpleNamespace(name=name, arguments=arguments)
    return SimpleNamespace(function=function, id=f"tool-{name}")


def test_run_assistant_prints_model_response(monkeypatch, capsys):
    scripted = [SimpleNamespace(content="Test response", tool_calls=None)]
    vibe.client = DummyClient(scripted)

    user_inputs = iter(["hello", "exit"])
    monkeypatch.setattr("builtins.input", lambda _: next(user_inputs))

    vibe.run_assistant()

    captured = capsys.readouterr()
    assert "Assistant: Test response" in captured.out


def test_run_assistant_handles_tool_call(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "file.txt").write_text("data", encoding="utf-8")

    tool_message = SimpleNamespace(
        content="",
        tool_calls=[_make_tool_call("list_dir", f'{{"path": "{tmp_path}"}}')],
    )
    final_message = SimpleNamespace(content="Listed files", tool_calls=None)
    vibe.client = DummyClient([tool_message, final_message])

    user_inputs = iter(["list files", "exit"])
    monkeypatch.setattr("builtins.input", lambda _: next(user_inputs))

    vibe.run_assistant()

    captured = capsys.readouterr()
    assert "Assistant: Listed files" in captured.out
