import * as vscode from 'vscode';
import { spawn } from 'child_process';

let terminal: vscode.Terminal | undefined;

export function activate(context: vscode.ExtensionContext) {
    const outputChannel = vscode.window.createOutputChannel("Autonomous Agent");

    // Command: Solve GitHub Issue
    const solveCommand = vscode.commands.registerCommand('autonomousAgent.solveIssue', async () => {
        const issueUrl = await vscode.window.showInputBox({
            prompt: "Enter GitHub Issue URL to solve (e.g., https://github.com/org/repo/issues/42)",
            placeHolder: "https://github.com/...",
            validateInput: (value) => {
                if (!value || !value.startsWith("http")) {
                    return "Please enter a valid URL.";
                }
                return null;
            }
        });

        if (!issueUrl) {
            return;
        }

        const config = vscode.workspace.getConfiguration('autonomousAgent');
        const pythonPath = config.get<string>('pythonPath', 'python');

        vscode.window.withProgress({
            location: vscode.ProgressLocation.Notification,
            title: `Autonomous Agent: Solving issue...`,
            cancellable: false
        }, async (progress) => {
            progress.report({ increment: 0, message: "Initializing agent..." });

            if (!terminal || terminal.exitStatus !== undefined) {
                terminal = vscode.window.createTerminal("Autonomous Agent");
            }
            terminal.show();
            terminal.sendText(`${pythonPath} -m src.cli solve --issue "${issueUrl}"`);

            vscode.window.showInformationMessage(`Agent launched to solve: ${issueUrl}`);
        });
    });

    // Command: Start Local Server
    const startServerCommand = vscode.commands.registerCommand('autonomousAgent.startServer', async () => {
        const config = vscode.workspace.getConfiguration('autonomousAgent');
        const pythonPath = config.get<string>('pythonPath', 'python');

        if (!terminal || terminal.exitStatus !== undefined) {
            terminal = vscode.window.createTerminal("Autonomous Agent Server");
        }
        terminal.show();
        terminal.sendText(`${pythonPath} -m src.cli serve`);
        vscode.window.showInformationMessage("Autonomous Agent API Server started on http://localhost:8000");
    });

    // Command: Open Web Dashboard
    const openDashboardCommand = vscode.commands.registerCommand('autonomousAgent.openDashboard', () => {
        const config = vscode.workspace.getConfiguration('autonomousAgent');
        const serverUrl = config.get<string>('serverUrl', 'http://localhost:8000');
        vscode.env.openExternal(vscode.Uri.parse(serverUrl));
    });

    context.subscriptions.push(solveCommand, startServerCommand, openDashboardCommand);
}

export function deactivate() {
    if (terminal) {
        terminal.dispose();
    }
}
