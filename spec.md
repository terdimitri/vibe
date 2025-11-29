# Vibe cli

Vibe is a simple ai coding assistant cli similar to anthropic code and openai codex.

The agent has access to a limited number of tools which request user approval.

## IO:
 - Input: User text prompts
 - Output: Plain text and code diffs.

## Available tools:
1. read files
2. list directory structure
3. apply diff

## UX loop
- user asks a prompt
- agents asks for necessary clarification, uses necessary tools for exploration and provides a diff.
- user approves the diff and it is applied.
