import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI()

tools = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List all files in a directory",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "description": "The directory path to list files from"
                    }
                },
                "required": ["directory"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "The path to the file to read"
                    }
                },
                "required": ["filepath"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "apply_diff",
            "description": "Apply a unified diff to a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {
                        "type": "string",
                        "description": "The path to the file to modify"
                    },
                    "diff": {
                        "type": "string",
                        "description": "The unified diff to apply"
                    }
                },
                "required": ["filepath", "diff"]
            }
        }
    }
]

def list_files(directory):
    try:
        files = os.listdir(directory)
        return json.dumps({"files": files})
    except Exception as e:
        return json.dumps({"error": str(e)})

def read_file(filepath):
    try:
        with open(filepath, 'r') as f:
            content = f.read()
        return json.dumps({"content": content})
    except Exception as e:
        return json.dumps({"error": str(e)})

def apply_diff(filepath, diff):
    try:
        # Ask for user approval
        print(f"\n--- Proposed diff for {filepath} ---")
        print(diff)
        print("--- End of diff ---\n")
        
        approval = input("Apply this diff? (yes/no): ").strip().lower()
        if approval != 'yes':
            return json.dumps({"status": "cancelled", "message": "Diff not applied"})
        
        # Read current file
        with open(filepath, 'r') as f:
            lines = f.readlines()
        
        # Parse and apply diff
        diff_lines = diff.split('\n')
        result_lines = lines.copy()
        offset = 0
        
        i = 0
        while i < len(diff_lines):
            line = diff_lines[i]
            if line.startswith('@@'):
                # Parse hunk header
                parts = line.split()
                old_range = parts[1].lstrip('-').split(',')
                old_start = int(old_range[0]) - 1
                
                i += 1
                removes = []
                adds = []
                
                while i < len(diff_lines) and not diff_lines[i].startswith('@@'):
                    if diff_lines[i].startswith('-'):
                        removes.append(difflines[i][1:])
                    elif diff_lines[i].startswith('+'):
                        adds.append(diff_lines[i][1:])
                    i += 1
                
                # Apply changes
                pos = old_start + offset
                for _ in removes:
                    if pos < len(result_lines):
                        result_lines.pop(pos)
                        offset -= 1
                
                for add in adds:
                    result_lines.insert(pos, add)
                    pos += 1
                    offset += 1
            else:
                i += 1
        
        # Write back
        with open(filepath, 'w') as f:
            f.writelines(result_lines)
        
        return json.dumps({"status": "success", "message": "Diff applied successfully"})
    except Exception as e:
        return json.dumps({"error": str(e)})

def run_assistant():
    messages = [
        {
            "role": "system",
            "content": "You are a helpful code assistant. You can list files, read files, and apply diffs to modify code."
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
                model="gpt-5.1-codex",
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
                    
                    if func_name == "list_files":
                        result = list_files(args["directory"])
                    elif func_name == "read_file":
                        result = read_file(args["filepath"])
                    elif func_name == "apply_diff":
                        result = apply_diff(args["filepath"], args["diff"])
                    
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
