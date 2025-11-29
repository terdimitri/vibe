import os
import json
import subprocess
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
            "description": "Apply a git-style unified diff (paths prefixed with a/ and b/, applied via patch -p1)",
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
        
        # Apply diff using patch -p1 to match git-style paths
        result = subprocess.run(
            ['patch', '-p1'],
            input=diff.encode(),
            capture_output=True
        )
        
        if result.returncode == 0:
            return json.dumps({"status": "success", "message": "Diff applied successfully"})
        else:
            return json.dumps({
                "status": "error",
                "message": f"Patch failed: {result.stderr.decode()}"
            })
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
