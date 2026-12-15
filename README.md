# Antygrafty

Antygrafty is a free, local-first Python desktop coding IDE. It uses a local LLM through Ollama and does not require a hosted AI subscription or API key.

## Features

- Project folder explorer
- Multi-tab text editor
- Save and open files
- Local Ollama chat with project context
- Terminal command runner
- Configurable model name
- No API usage limits

## Requirements

- Python 3.10+
- Ollama installed and running
- A local coding model

## Setup

```bash
python3 -m pip install -r requirements.txt
ollama pull qwen2.5-coder:7b
python3 antygrafty.py
```

`requirements.txt` is intentionally empty because the app uses only the Python standard library.

Use another model or endpoint:

```bash
ANTYGRAFTY_MODEL=deepseek-coder-v2:16b ANTYGRAFTY_ENDPOINT=http://localhost:11434 python3 antygrafty.py
```

## Controls

- `Ctrl+O`: open a project folder
- `Ctrl+S`: save the active file
- `Ctrl+Enter`: send a chat message
- Terminal: type a command and press **Run**
