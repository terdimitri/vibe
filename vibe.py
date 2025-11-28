#!/usr/bin/env python3
import os
import json
import openai
import difflib
import re
import dotenv

# -----------------------------
# File Reading
# -----------------------------
def read_file(path):
    if not os.path.exists(path):
        return f"❌ File not found: {path}"

    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"❌ Could not read {path}: {e}"


# -----------------------------
# Patch Application (difflib)
# -----------------------------
def extract_patch_block(text):
    """
    Extract ```diff ... ``` or raw unified diff.
    """
    fenced = re.search(r"```diff\s+(.*?)```", text, re.DOTALL)
    if fenced:
        return fenced.group(1).strip()

    # If message starts with '---', treat entire thing as diff
    if text.strip().startswith("---"):
        return text.strip()

    return None


def parse_unified_diff(diff_text):
    """
    Returns: (target_path, original_lines, patched_lines)
    For use with difflib.
    """
    # --- a/foo.py
    # +++ b/foo.py
    header = re.search(r"---\s+a/(.*?)\n\+\+\+\s+b/(.*?)\n", diff_text)
    if not header:
        return None, None, None

    old_path, new_path = header.group(1), header.group(2)
    target_path = new_path  # typical git diff semantics

    # Read original file or blank if new
    if os.path.exists(target_path):
        with open(target_path, "r", encoding="utf-8") as f:
            original_lines = f.read().splitlines(True)
    else:
        original_lines = []

    # difflib expects a *diff between original and patched*.
    # But the LLM gives unified diff directly, so we pass it to patch-level parser.
    # We'll reconstruct patched_lines using difflib.
    diff_lines = diff_text.splitlines(True)

    try:
        # difflib.restore: 1 = original, 2 = modified
        patched_lines = list(difflib.restore(diff_lines, which=2))
    except Exception as e:
        print("❌ difflib.restore failed:", e)
        return None, None, None

    return target_path, original_lines, patched_lines


def apply_patch(diff_text):
    """
    Applies unified diff using difflib tools.
    """
    target_path, original_lines, patched_lines = parse_unified_diff(diff_text)
    if target_path is None:
        print("❌ Invalid patch header.")
        return False

    diff_preview = list(difflib.unified_diff(
        original_lines,
        patched_lines,
        fromfile=f"a/{target_path}",
        tofile=f"b/{target_path}",
        lineterm=""
    ))

    if diff_preview:
        print("📄 Patch preview:")
        print("```diff")
        for line in diff_preview:
            print(line)
        print("```")
    else:
        print("ℹ️ Patch introduces no changes.")

    if original_lines == patched_lines:
        return True

    auto_apply = os.environ.get("VIBE_AUTO_APPLY_PATCH", "").lower() in {"1", "true", "yes"}
    if not auto_apply:
        try:
            choice = input("Apply these changes? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("⚪ Patch cancelled.")
            return False

        if choice not in ("y", "yes"):
            print("⚪ Patch cancelled.")
            return False
    else:
        print("⚙️ Auto-apply enabled via VIBE_AUTO_APPLY_PATCH=1.")

    # Write new file contents
    os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
    with open(target_path, "w", encoding="utf-8") as f:
        f.writelines(patched_lines)

    print(f"📁 Applied patch to {target_path}")
    return True


# -----------------------------
# Tool-call helpers
# -----------------------------
OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a UTF-8 encoded file from the workspace and return its contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to read."
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "apply_patch",
            "description": "Apply a unified diff patch to the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "diff": {
                        "type": "string",
                        "description": "A unified diff using git-style headers."
                    }
                },
                "required": ["diff"],
            },
        },
    },
]


def execute_tool_call(tool_call):
    """Execute a tool request and return its textual result."""
    function = getattr(tool_call, "function", None)
    if function is None and isinstance(tool_call, dict):
        function = tool_call.get("function")
    if function is None:
        return "❌ Invalid tool call payload."

    tool_name = getattr(function, "name", None)
    if tool_name is None and isinstance(function, dict):
        tool_name = function.get("name")

    raw_arguments = getattr(function, "arguments", None)
    if raw_arguments is None and isinstance(function, dict):
        raw_arguments = function.get("arguments", "{}")

    try:
        arguments = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError as exc:
        return f"❌ Invalid arguments for {tool_name}: {exc}"

    if tool_name == "read_file":
        path = arguments.get("path")
        if not path:
            return "❌ Missing 'path' for read_file."
        return read_file(path)

    if tool_name == "apply_patch":
        diff = arguments.get("diff")
        if diff is None:
            return "❌ Missing 'diff' for apply_patch."
        ok = apply_patch(diff)
        return "✅ Patch applied." if ok else "❌ Patch failed."

    return f"❌ Unknown tool: {tool_name}"


# -----------------------------
# Main REPL
# -----------------------------
def main():
    print("✨ VibeCode (Read + Patch Edition) — Ctrl+C to exit\n")

    dotenv.load_dotenv()
    client = openai.OpenAI()

    history = [
        {
            "role": "system",
            "content": (
                "You are VibeCode, a CLI coding assistant.\n"
                "When you need workspace context, call the `read_file` tool via the tool calling interface.\n"
                "To modify files, respond with unified diffs inside a ```diff block.\n"
                "Use format:\n"
                "```diff\n"
                "--- a/path\n"
                "+++ b/path\n"
                "@@ ...\n"
                "```\n"
            )
        }
    ]

    while True:
        try:
            user = input("vibe> ").strip()
        except KeyboardInterrupt:
            print("\nbye ✌️")
            break

        # Send to LLM
        history.append({"role": "user", "content": user})

        while True:
            response = client.chat.completions.create(
                model="gpt-5.1",
                service_tier='flex',
                messages=history,
                tools=OPENAI_TOOLS,
            )

            message = response.choices[0].message
            reply = message.content or ""

            assistant_entry = {"role": "assistant", "content": reply}
            tool_calls = getattr(message, "tool_calls", None)
            if tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ]

            history.append(assistant_entry)

            if tool_calls:
                if reply:
                    print("\n" + reply + "\n")

                for tc in tool_calls:
                    tool_result = execute_tool_call(tc)
                    print(f"\n🛠️ Tool {tc.function.name} response:\n{tool_result}\n")
                    history.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result
                    })

                continue

            if reply:
                print("\n" + reply + "\n")

            patch = extract_patch_block(reply)
            if patch:
                print("🔧 Patch detected — applying…")
                ok = apply_patch(patch)
                tool_result = "✅ Patch applied." if ok else "❌ Patch failed."
                print(tool_result + "\n")
                history.append({
                    "role": "tool",
                    "name": "apply_patch",
                    "content": tool_result
                })
                continue

            break


if __name__ == "__main__":
    main()
