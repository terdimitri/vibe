import os
import re
import json
import difflib
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI()

tools = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and folders inside the provided directory path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory to inspect"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the full contents of a repository file for inspection.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File to read"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "submit_edit_operations",
            "description": "Propose semantic edit operations as JSON so the CLI can build a diff and ask for approval.",
            "parameters": {
                "type": "object",
                "properties": {
                    "operations": {
                        "type": "object",
                        "description": "Semantic edit payload with an 'ops' array.",
                        "properties": {
                            "ops": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "file": {"type": "string"},
                                        "target": {"type": "string"},
                                        "edit": {"type": "string"},
                                        "text": {"type": "string"}
                                    },
                                    "required": ["file", "target", "edit"]
                                }
                            }
                        },
                        "required": ["ops"]
                    }
                },
                "required": ["operations"]
            }
        }
    }
]

def list_dir(path):
    try:
        entries = sorted(os.listdir(path))
        return json.dumps({"files": entries})
    except Exception as e:
        return json.dumps({"error": str(e)})

def read_file(path):
    try:
        with open(path, 'r') as f:
            content = f.read()
        return json.dumps({"content": content})
    except Exception as e:
        return json.dumps({"error": str(e)})

def _extract_relative_snippet(anchor, keyword):
    pattern = rf"\b{keyword}\b\s+(.*)"
    match = re.search(pattern, anchor, flags=re.IGNORECASE | re.DOTALL)
    if match:
        snippet = match.group(1).strip()
        return snippet if snippet else None
    return None

def _locate_insert_index(content, anchor):
    if not anchor:
        return len(content)

    exact_idx = content.find(anchor)
    if exact_idx != -1:
        return exact_idx + len(anchor)

    for keyword in ("before", "after"):
        relative = _extract_relative_snippet(anchor, keyword)
        if relative:
            snippet_idx = content.find(relative)
            if snippet_idx != -1:
                return snippet_idx if keyword == "before" else snippet_idx + len(relative)

    normalized = anchor.strip().lower()
    if normalized in {"file start", "start of file", "beginning of file"}:
        return 0
    if normalized in {"file end", "end of file"}:
        return len(content)

    return None

def _apply_operation(content, op):
    edit_type = op.get("edit")
    target = op.get("target", "")
    text = op.get("text")

    if text is None:
        text = ""
    elif not isinstance(text, str):
        raise ValueError("Operation 'text' fields must be strings")

    if edit_type in {"insert", "replace"} and "text" not in op:
        raise ValueError("Insert and replace operations must include a 'text' field")

    if edit_type == "insert":
        index = _locate_insert_index(content, target)
        if index is None:
            raise ValueError(f"Could not locate insert anchor: {target}")
        return content[:index] + text + content[index:]

    if edit_type == "replace":
        if not target:
            raise ValueError("Replace operations require a target snippet")
        idx = content.find(target)
        if idx == -1:
            raise ValueError(f"Target not found for replace: {target[:80]}")
        return content[:idx] + text + content[idx + len(target):]

    if edit_type == "delete":
        if not target:
            raise ValueError("Delete operations require a target snippet")
        idx = content.find(target)
        if idx == -1:
            raise ValueError(f"Target not found for delete: {target[:80]}")
        return content[:idx] + content[idx + len(target):]

    raise ValueError(f"Unsupported edit type: {edit_type}")

def submit_edit_operations(operations):
    try:
        if not isinstance(operations, dict):
            raise ValueError("operations must be an object with an 'ops' array")

        ops = operations.get("ops")
        if ops is None:
            raise ValueError("Missing 'ops' array in operations payload")
        if len(ops) == 0:
            return json.dumps({"status": "noop", "message": "No edit operations provided"})

        original_contents = {}
        current_contents = {}

        for op in ops:
            if not isinstance(op, dict):
                raise ValueError("Each operation must be an object")

            file_path = op.get("file")
            edit_type = op.get("edit")
            if not file_path or not edit_type:
                raise ValueError("Operations require 'file' and 'edit' fields")

            if file_path not in current_contents:
                if os.path.exists(file_path):
                    with open(file_path, 'r') as f:
                        content = f.read()
                else:
                    if edit_type in {"replace", "delete"}:
                        raise ValueError(f"File not found for {edit_type}: {file_path}")
                    content = ""
                original_contents[file_path] = content
                current_contents[file_path] = content

            content = current_contents[file_path]
            updated_content = _apply_operation(content, op)
            current_contents[file_path] = updated_content

        diffs = []
        for file_path, new_content in current_contents.items():
            original_content = original_contents[file_path]
            if new_content == original_content:
                continue
            diff = difflib.unified_diff(
                original_content.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=f"a/{file_path}",
                tofile=f"b/{file_path}"
            )
            diffs.append(''.join(diff))

        if not diffs:
            return json.dumps({"status": "noop", "message": "Operations did not change any files"})

        diff_text = "\n".join(diffs)
        print("\n--- Proposed semantic edit diff ---")
        print(diff_text)
        print("--- End of diff ---\n")

        approval = input("Apply these edits? (yes/no): ").strip().lower()
        if approval != 'yes':
            return json.dumps({"status": "cancelled", "message": "Edits were not applied"})

        for file_path, new_content in current_contents.items():
            if new_content == original_contents[file_path]:
                continue
            directory = os.path.dirname(file_path)
            if directory and not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)
            with open(file_path, 'w') as f:
                f.write(new_content)

        return json.dumps({"status": "success", "message": "Edits applied"})

    except ValueError as err:
        return json.dumps({"status": "error", "message": str(err)})
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)})

def run_assistant():
    messages = [
        {
            "role": "system",
            "content": (
                "You are the Vibe CLI coding assistant. Inspect the repository with list_dir and read_file. "
                "When you need to change code, explain your reasoning and then call submit_edit_operations with a JSON "
                "payload structured as {'ops': [...]} describing the semantic edits. Keep outputs concise. "
                "If a diff proposal is cancelled, do not immediately retry; instead ask the user why they cancelled and what "
                "needs to change before proposing another diff."
            )
        }
    ]
    
    print("AI Code Assistant (type 'exit' to quit)\n")
    
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() == 'exit':
            break
        
        messages.append({"role": "user", "content": user_input})
        
        while True:
            response = client.chat.completions.create(
                model="gpt-5.1",
                messages=messages,
                tools=tools,
                service_tier='flex'
            )
            
            message = response.choices[0].message
            messages.append(message)
            
            if message.tool_calls:
                for tool_call in message.tool_calls:
                    func_name = tool_call.function.name
                    args = json.loads(tool_call.function.arguments)
                    
                    if func_name == "list_dir":
                        result = list_dir(args["path"])
                    elif func_name == "read_file":
                        result = read_file(args["path"])
                    elif func_name == "submit_edit_operations":
                        result = submit_edit_operations(args["operations"])
                    
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result
                    })
            else:
                print(f"\nAssistant: {message.content}\n")
                break

if __name__ == "__main__":
    run_assistant()
