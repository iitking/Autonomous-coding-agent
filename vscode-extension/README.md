# Autonomous Coding Agent — VS Code Extension

Trigger the Autonomous Coding Agent directly from your Visual Studio Code editor.

## Features

- **Solve GitHub Issue**: Open Command Palette (`Cmd+Shift+P` / `Ctrl+Shift+P`) → `Autonomous Agent: Solve GitHub Issue`, paste the issue URL, and watch the agent create branches, fix code, and submit Pull Requests.
- **Start Local Server**: Launches the FastAPI REST & WebSocket streaming server.
- **Open Dashboard**: One-click opening of the local monitoring dashboard.

## Settings

- `autonomousAgent.serverUrl`: Base URL for the agent API server (default: `http://localhost:8000`).
- `autonomousAgent.pythonPath`: Python interpreter with `autonomous-coding-agent` installed (default: `python`).

## Build and Install

```bash
cd vscode-extension
npm install
npm run compile
npx vsce package
code --install-extension autonomous-coding-agent-vscode-0.1.0.vsix
```
