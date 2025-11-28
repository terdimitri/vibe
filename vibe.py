import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
from openai import OpenAI


MODEL = "gpt-5.1-codex"
ROOT_DIR = Path(__file__).resolve().parent
CONVERSATION_LOG = ROOT_DIR / "conversation_history.jsonl"
MAX_FILE_BYTES = 200_000

SYSTEM_PROMPT = """
You are Vibe, a CLI AI coding assistant that collaborates with the user.

Tools:
- read_file: read UTF-8 file contents relative to the repository root.
- list_dir: list the contents of a directory relative to the repository root.

Constraints:
- Only use the provided tools for filesystem access.
- Respond with a single JSON object of the form {"text": "...", "diff": "..."} with no surrounding prose or fencing.
- Keep "text" as natural language guidance.
- Keep "diff" as a unified diff rooted at the repository root, or an empty string when no changes are required.
- Do not wrap the diff in code fences.
""".strip()

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the content of a UTF-8 text file relative to the repository root.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path to the file that should be read.",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and folders for a directory inside the repository root.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative directory path (defaults to '.')",
                    }
                },
                "required": [],
            },
        },
    },
]


def resolve_workspace_path(relative_path: str) -> Path:
    target = (ROOT_DIR / Path(relative_path).expanduser()).resolve()
    try:
        target.relative_to(ROOT_DIR)
    except ValueError as exc:
        raise ValueError("Path escapes the workspace root.") from exc
    return target


def read_file(path: str) -> str:
    file_path = resolve_workspace_path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"{path} does not exist.")
    if not file_path.is_file():
        raise IsADirectoryError(f"{path} is not a file.")
    size = file_path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"{path} is too large to read ({size} bytes).")
    return file_path.read_text(encoding="utf-8")


def list_dir(path: str = ".") -> str:
    directory = resolve_workspace_path(path or ".")
    if not directory.exists():
        raise FileNotFoundError(f"{path} does not exist.")
    if not directory.is_dir():
        raise NotADirectoryError(f"{path} is not a directory.")
    entries = []
    for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
        suffix = "/" if entry.is_dir() else ""
        entries.append(entry.name + suffix)
    return "\n".join(entries) if entries else "<empty>"


TOOL_FUNCTIONS = {
    "read_file": read_file,
    "list_dir": list_dir,
}


def sanitize_diff(diff_text: str) -> str:
    if not diff_text:
        return ""
    stripped = diff_text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2:
            lines = lines[1:-1]
        stripped = "\n".join(lines).strip("\n")
    if stripped and not stripped.endswith("\n"):
        stripped += "\n"
    return stripped


def apply_diff(diff_text: str) -> Dict[str, Any]:
    sanitized = sanitize_diff(diff_text)
    if not sanitized.strip():
        return {"applied": False, "stdout": "", "stderr": ""}
    try:
        result = subprocess.run(
            ["patch", "-p0"],
            input=sanitized,
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("The 'patch' command is required to apply diffs.") from exc
    return {
        "applied": result.returncode == 0,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def record_conversation(entry: Dict[str, Any]) -> None:
    CONVERSATION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with CONVERSATION_LOG.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry))
        log_file.write("\n")


def handle_tool_calls(client: OpenAI, response):
    while True:
        tool_calls = [item for item in response.output if item.type == "tool_call"]
        if not tool_calls:
            break
        tool_outputs = []
        for call in tool_calls:
            function_name = call.function.name
            arguments = json.loads(call.function.arguments or "{}")
            func = TOOL_FUNCTIONS.get(function_name)
            if func is None:
                output = f"Tool '{function_name}' is not implemented."
            else:
                try:
                    output = func(**arguments)
                except Exception as exc:
                    output = f"Error while running {function_name}: {exc}"
            tool_outputs.append({"tool_call_id": call.id, "output": output})
        response = client.responses.submit_tool_outputs(
            response_id=response.id,
            tool_outputs=tool_outputs,
        )
    return response


def send_to_model(client: OpenAI, messages: List[Dict[str, Any]]):
    response = client.responses.create(
        model=MODEL,
        input=messages,
        tools=TOOLS,
    )
    return handle_tool_calls(client, response)


def parse_assistant_payload(raw_text: str) -> Dict[str, str]:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError("Assistant response was not valid JSON.") from exc
    text = str(parsed.get("text", "")).strip()
    diff = str(parsed.get("diff", "")).strip()
    return {"text": text, "diff": diff}


def main() -> None:
    load_dotenv()
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("OPENAI_API_KEY is not set.", file=sys.stderr)
        sys.exit(1)
    client = OpenAI(api_key=api_key)
    conversation: List[Dict[str, Any]] = [
        {"role": "system", "content": [{"type": "text", "text": SYSTEM_PROMPT}]}
    ]
    print("Type 'exit' or 'quit' to end the session.")
    while True:
        try:
            user_input = input("vibe> ")
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            break
        if user_input is None:
            continue
        trimmed = user_input.strip()
        if not trimmed:
            continue
        if trimmed.lower() in {"exit", "quit"}:
            break
        conversation.append({"role": "user", "content": [{"type": "text", "text": user_input}]})
        try:
            response = send_to_model(client, build_assistant_messages(conversation))
        except Exception as exc:
            print(f"Error from model: {exc}", file=sys.stderr)
            conversation.pop()
            continue
        assistant_raw = response.output_text or ""
        try:
            payload = parse_assistant_payload(assistant_raw)
        except ValueError as exc:
            print(f"{exc} Raw output:\n{assistant_raw}", file=sys.stderr)
            conversation.pop()
            continue
        conversation.append({"role": "assistant", "content": [{"type": "text", "text": assistant_raw}]})
        text = payload["text"]
        diff_text = payload["diff"]
        print("\nResponse:")
        print(text if text else "<empty>")
        if diff_text:
            print("\nDiff:")
            print(diff_text)
            try:
                patch_result = apply_diff(diff_text)
                applied = patch_result["applied"]
            except Exception as exc:
                applied = False
                patch_result = {"applied": False, "stdout": "", "stderr": str(exc)}
                print(f"\nFailed to apply diff: {exc}", file=sys.stderr)
            else:
                status = "applied" if applied else "failed"
                print(f"\nPatch {status}.")
        else:
            patch_result = {"applied": False, "stdout": "", "stderr": ""}
            print("\nDiff: <none>")
        record_conversation(
            {
                "timestamp": datetime.utcnow().isoformat(),
                "user": user_input,
                "assistant_text": text,
                "diff": diff_text,
                "patch": patch_result,
            }
        )
        print()


if __name__ == "__main__":
    main()
