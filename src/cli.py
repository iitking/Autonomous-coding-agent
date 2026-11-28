"""Command-line interface for the Autonomous Coding Agent."""
from __future__ import annotations

import asyncio
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

app = typer.Typer(
    name="agent",
    help="🤖 Autonomous Coding Agent — GitHub issue to Pull Request, automatically.",
    rich_markup_mode="rich",
)
console = Console()


@app.command()
def solve(
    issue: str = typer.Option(..., "--issue", "-i", help="GitHub issue URL or task description"),
    repo: Optional[str] = typer.Option(None, "--repo", "-r", help="GitHub repo URL (optional)"),
    max_cost: float = typer.Option(5.0, "--max-cost", help="Maximum cost in USD"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Plan only, do not execute"),
    tdd: bool = typer.Option(False, "--tdd", help="Enable Test-Driven Development mode (red-green-refactor)"),
    parallel: int = typer.Option(1, "--parallel", "-p", help="Generate N solutions in parallel (best-of-N)"),
    mcts: bool = typer.Option(False, "--mcts", help="Use Monte-Carlo Tree Search for fix exploration"),
    resume: Optional[str] = typer.Option(None, "--resume", help="Resume an existing run from checkpoint directory"),
) -> None:
    """🚀 Solve a GitHub issue or coding task autonomously."""
    mode_tags = []
    if tdd:
        mode_tags.append("[bold magenta]TDD Mode[/bold magenta]")
    if parallel > 1:
        mode_tags.append(f"[bold yellow]Best-of-{parallel} Parallel[/bold yellow]")
    if mcts:
        mode_tags.append("[bold blue]MCTS Tree Search[/bold blue]")
    if resume:
        mode_tags.append(f"[bold cyan]Resuming {resume}[/bold cyan]")

    modes_str = f"\nModes: {' | '.join(mode_tags)}" if mode_tags else ""

    console.print(
        Panel.fit(
            f"[bold green]Autonomous Coding Agent[/bold green]\n"
            f"Task: [cyan]{issue}[/cyan]{modes_str}",
            border_style="green",
        )
    )

    if dry_run:
        console.print("[yellow]Dry-run mode: planning only.[/yellow]")
        return

    try:
        from src.orchestrator.graph import run_agent

        run_kwargs = {
            "task": issue,
            "repo_url": repo,
            "max_cost_usd": max_cost,
        }
        if tdd:
            run_kwargs["_tdd_mode"] = True
        if parallel > 1:
            run_kwargs["_best_of_n_count"] = parallel
        if mcts:
            run_kwargs["_use_mcts"] = True

        asyncio.run(run_agent(**run_kwargs))
    except ImportError as e:
        console.print(f"[red]Import error:[/red] {e}")
        console.print("[yellow]Make sure all dependencies are installed: pip install -e .[/yellow]")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user.[/yellow]")


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host", help="API host"),
    port: int = typer.Option(8000, "--port", help="API port"),
    reload: bool = typer.Option(False, "--reload", help="Auto-reload on code changes"),
) -> None:
    """🌐 Start the FastAPI server with live WebSocket updates."""
    import uvicorn

    console.print(f"[green]Starting API server at http://{host}:{port}[/green]")
    uvicorn.run("src.api.main:app", host=host, port=port, reload=reload)


@app.command()
def mcp(
    http: bool = typer.Option(False, "--http", help="Use HTTP/SSE transport instead of stdio"),
    port: int = typer.Option(8001, "--port", help="Port for HTTP transport"),
) -> None:
    """🔌 Start the Model Context Protocol (MCP) server for tool integration."""
    from src.mcp.server import main as run_mcp

    console.print(f"[bold cyan]Starting MCP Server ({'HTTP on port ' + str(port) if http else 'stdio'})...[/bold cyan]")
    sys.argv = ["mcp_server"]
    if http:
        sys.argv.extend(["--http", "--port", str(port)])
    run_mcp()


@app.command()
def benchmark(
    tasks: str = typer.Option("evals/custom_tasks/example_tasks.json", "--tasks", "-t", help="Tasks file"),
) -> None:
    """📈 Run automated benchmark suite and check for regressions."""
    from evals.auto_eval import AutoEvaluator

    console.print(f"[cyan]Running benchmark from:[/cyan] {tasks}")
    evaluator = AutoEvaluator(tasks_path=tasks)
    baseline = evaluator.load_baseline()
    current = evaluator.run_benchmark()
    current.print_summary()
    alerts = evaluator.check_regressions(current, baseline)
    for alert in alerts:
        evaluator.send_alert(alert)


@app.command()
def distill(
    input_dir: str = typer.Option("data/trajectories", "--input-dir", help="Trajectories directory"),
    output_dir: str = typer.Option("data/distill", "--output-dir", help="Output directory"),
) -> None:
    """🧠 Export collected successful trajectories into fine-tuning datasets."""
    from src.training.distill import prepare_distillation_data

    console.print("[cyan]Preparing fine-tuning / distillation datasets...[/cyan]")
    summary = prepare_distillation_data(input_dir=input_dir, output_dir=output_dir)
    console.print(f"[green]Dataset export complete:[/green] {summary}")


@app.command()
def status(
    run_id: str = typer.Argument(..., help="Run ID to check status"),
) -> None:
    """📊 Check the status of an agent run."""
    console.print(f"[cyan]Checking status of run:[/cyan] {run_id}")
    console.print("[yellow]Connect to http://localhost:8000/runs/{run_id} for status.[/yellow]")


if __name__ == "__main__":
    app()
