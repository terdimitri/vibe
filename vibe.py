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

    # Write new file contents
    os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
    with open(target_path, "w", encoding="utf-8") as f:
        f.writelines(patched_lines)

    print(f"📁 Applied patch to {target_path}")
    return True


# -----------------------------
# Tool-call helpers
# -----------------------------
def try_parse_tool_call(user_input):
    """
    Detect JSON tool call like:
    {"tool": "read_file", "path": "src/app.js"}
    {"tool": "apply_patch", "diff": "..."}
    """
    try:
        data = json.loads(user_input)
        if isinstance(data, dict) and "tool" in data:
            return data
    except Exception:
        pass
    return None


def try_parse_natural_read(user_input):
    """
    Natural commands like:
    read foo.py
    open foo.py
    show src/main.js
    """
    tokens = user_input.strip().split()
    if len(tokens) == 2 and tokens[0].lower() in ("read", "open", "show"):
        return tokens[1]
    return None


def execute_tool_call(tool_payload):
    """Execute a tool request and return its textual result."""
    tool_name = tool_payload.get("tool")

    if tool_name == "read_file":
        path = tool_payload.get("path")
        if not path:
            return "❌ Missing 'path' for read_file."
        return read_file(path)

    if tool_name == "apply_patch":
        diff = tool_payload.get("diff")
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
                "You can request file reads using:\n"
                "  {\"tool\": \"read_file\", \"path\": \"file\"}\n"
                "To modify files, output unified diffs inside a ```diff block.\n"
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

        # 1. JSON tool call
        tool = try_parse_tool_call(user)
        if tool:
            if tool["tool"] == "read_file":
                path = tool["path"]
                content = read_file(path)
                print(f"\n📄 Contents of {path}:\n{content}\n")
            elif tool["tool"] == "apply_patch":
                diff = tool["diff"]
                apply_patch(diff)
                print()
            continue

        # 2. Natural read command
        natural_path = try_parse_natural_read(user)
        if natural_path:
            content = read_file(natural_path)
            print(f"\n📄 Contents of {natural_path}:\n{content}\n")
            continue

        # 3. Send to LLM
        history.append({"role": "user", "content": user})

        while True:
            response = client.chat.completions.create(
                model="gpt-5.1",
                service_tier='flex',
                messages=history
            )

            reply = response.choices[0].message.content
            print("\n" + reply + "\n")
            history.append({"role": "assistant", "content": reply})

            tool_call = try_parse_tool_call(reply)
            if tool_call:
                tool_result = execute_tool_call(tool_call)
                print(f"🛠️ Tool {tool_call['tool']} response:\n{tool_result}\n")
                history.append({
                    "role": "tool",
                    "name": tool_call["tool"],
                    "content": tool_result
                })
                continue

            break

        # 4. Auto-detect patches from model output
        patch = extract_patch_block(reply)
        if patch:
            print("🔧 Patch detected — applying…")
            ok = apply_patch(patch)
            if ok:
                print("✅ Patch applied.\n")
            else:
                print("❌ Patch failed.\n")


if __name__ == "__main__":
    main()
