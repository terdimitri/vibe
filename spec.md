# Vibe CLI Spec

## 1. Context
Vibe is a lightweight AI coding assistant operated through a terminal CLI. It mirrors coding copilots like Anthropic Code or OpenAI Codex but runs in a constrained tool environment that always requires user approval before changes land.

## 2. Interaction Interface
- **Input**: Plain-text user prompts, optionally with clarifications requested by the agent.
- **Output**: Plain-text reasoning plus semantic JSON edit operations that describe the intended changes.
- **Approval**: The CLI converts the JSON operations into a unified diff, presents it to the user, and only applies the diff after explicit approval.

### 2.1 Semantic Edit JSON Format
After the reasoning block, emit a compact payload that focuses on intent rather than structure:

```
{
  "ops": [
    {
      "file": "path/from/repo.ext",
      "target": "anchor text w/ sufficient surrounding context to be unique",
      "edit": "insert" | "delete" | "replace",
      "text": "required for insert/replace"
    }
  ]
}
```

- `ops` is required; when no edits are needed respond with `{"ops": []}`.
- `target` is a free-form anchor string. Include enough leading/trailing source (multiple tokens or even sentences) so the CLI can uniquely match the intended spot. If the edit is relative (e.g., insert before a function), describe that relationship directly in the anchor: `"target": "insert helper before function handle_request"`.
- `edit` names the action; no separate boolean flags for position or notes.
- `text` is only present for `insert` and `replace`.
- Each discrete edit remains its own object even if several edits touch the same file.

## 3. Available Tools
1. `read_file(path)` – fetch file contents for inspection.
2. `list_dir(path)` – inspect directory structure to locate targets.
3. `submit_edit_operations(operations_json)` – send the semantic operations payload; the CLI materializes a diff from it and applies the result only after approval.

## 4. Workflow Procedure
1. Receive user prompt.
2. Ask clarifying questions if requirements are unclear.
3. Inspect repo state via read/list tools as needed.
4. Draft the minimal set of semantic edit operations that satisfy the request.
5. Present reasoning plus the operations JSON; await approval of the generated diff.
6. Apply the resulting diff only after user confirmation.

## 5. Constraints & Guardrails
- Stay within the existing project scope; avoid speculative features.
- Limit tool usage to the three approved commands.
- Surface uncertainties instead of guessing.
- Never mutate files without prior approval via diff.

## 6. Success Criteria
- Responses directly address the prompt, reference inspected context, and remain concise.
- Every proposed change is delivered via semantic operations that cleanly translate into a review-ready diff.
- The user can confidently approve and apply the diff with minimal follow-up.
