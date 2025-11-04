#!/usr/bin/env python
from __future__ import annotations

import os
from pathlib import Path
import typer
from rich import print as rprint
from dotenv import load_dotenv

from agentic_test.types import RunState
from agentic_test.utils import new_run_id
from agentic_test.config import load_config_from_env, FrameworkConfig
from agentic_test.graph import build_graph
from agentic_test.mcp.stdio_adapter import StdioAdapter

app = typer.Typer(add_completion=False, no_args_is_help=True)


def _resolve_api_key(cfg: FrameworkConfig, override_env_name: str | None) -> str | None:
    env_name = override_env_name or cfg.model.api_key_env
    return os.getenv(env_name)


@app.command("run")
def run_test(
    spec_path: Path = typer.Argument(..., exists=True, readable=True, help="Path to natural-language test (.txt)"),
    locators: str = typer.Option(..., "--locators", "-L", help="Locators JSON path, directory, or glob"),
    out_dir: Path = typer.Option("runs", "--out-dir", "-o", help="Artifacts directory"),
    provider: str | None = typer.Option(None, "--provider", help="LLM provider (openai, openai_compatible, azure_openai, anthropic, gemini)"),
    model: str | None = typer.Option(None, "--model", "-m", help="LLM model id / deployment"),
    base_url: str | None = typer.Option(None, "--base-url", help="OpenAI-compatible base URL"),
    azure_endpoint: str | None = typer.Option(None, "--azure-endpoint", help="Azure OpenAI endpoint"),
    azure_api_version: str | None = typer.Option(None, "--azure-api-version", help="Azure OpenAI API version"),
    api_key_env: str | None = typer.Option(None, "--api-key-env", help="Env var name that holds the API key"),
    enable_replanning: bool = typer.Option(True, "--replanning/--no-replanning", help="Enable small healing patches on failure"),
    max_attempts: int = typer.Option(2, "--max-attempts", "-r", help="Max attempts per failing step"),
    run_id: str | None = typer.Option(None, "--run-id", help="Override auto-generated run id"),
    headed: bool = typer.Option(False, "--headed/--headless", help="Run the browser headed (show window) or headless"),
):
    """
    Execute a natural-language test using LangGraph + Playwright MCP (single stdio session).

    Examples:
        python scripts/run_test.py run tests/specs/google_search_basic.txt -L 'locators/google/*.json'
        python scripts/run_test.py run tests/specs/google_search_basic.txt -L 'locators/google/*.json' --headed
    """
    load_dotenv()

    # Load env-driven defaults, then apply CLI overrides
    cfg = load_config_from_env()
    if provider:        cfg.model.provider = provider
    if model:           cfg.model.model = model
    if base_url:        cfg.model.base_url = base_url
    if azure_endpoint:  cfg.model.azure_endpoint = azure_endpoint
    if azure_api_version: cfg.model.api_version = azure_api_version
    if api_key_env:     cfg.model.api_key_env = api_key_env
    if max_attempts is not None: max_attempts = int(max_attempts)

    api_key = _resolve_api_key(cfg, api_key_env)
    if not api_key:
        rprint(f"[red]API key missing.[/red] Set [bold]{cfg.model.api_key_env}[/bold] or pass --api-key-env.")
        raise typer.Exit(code=2)

    # Read the NL spec
    instructions = spec_path.read_text(encoding="utf-8").strip()
    if not instructions:
        rprint("[red]Spec file is empty.[/red]")
        raise typer.Exit(code=2)

    # Prepare run dir
    rid = run_id or new_run_id()
    run_dir = out_dir / rid
    run_dir.mkdir(parents=True, exist_ok=True)

    # Show config summary
    rprint(f"[bold]Run:[/bold] {rid}")
    rprint(f"[bold]Spec:[/bold] {spec_path}")
    rprint(f"[bold]Locators:[/bold] {locators}")
    rprint(f"[bold]Provider/Model:[/bold] {cfg.model.provider} / {cfg.model.model}")
    rprint(f"[bold]Browser:[/bold] {'headed' if headed else 'headless'}")
    rprint(f"[dim]Artifacts:[/dim] {run_dir}")

    # Start a single Playwright MCP stdio session for the entire run
    adapter = StdioAdapter(run_dir=str(run_dir), headless=not headed)
    try:
        adapter.start()
        graph = build_graph(
            run_dir=str(run_dir),
            locator_path_or_glob=locators,
            provider=cfg.model.provider,
            model=cfg.model.model,
            api_key=api_key,
            base_url=cfg.model.base_url,
            azure_endpoint=cfg.model.azure_endpoint,
            api_version=cfg.model.api_version,
            max_attempts_per_step=max_attempts,
            enable_replanning=enable_replanning,
            mcp_transport=adapter,  # ← reuse one MCP session
        )

        initial_state = RunState(run_id=rid, instructions_text=instructions)
        final = graph.invoke(initial_state)

        # LangGraph returns a dict; coerce to RunState for pretty printing
        if isinstance(final, dict):
            final = RunState.model_validate(final)

        # Summary
        rprint(f"[bold green]Success:[/bold green] {final.success}")
        if final.last_error:
            rprint(f"[bold red]Last error:[/bold red] {final.last_error}")
        if final.artifacts:
            rprint(f"[bold]Artifacts:[/bold] " + ", ".join(a.path for a in final.artifacts))
        rprint(f"[dim]Log JSONL: {run_dir / 'events.jsonl'}[/dim]")

    finally:
        # Always close the stdio session cleanly
        try:
            adapter.close()
        except Exception:
            pass


if __name__ == "__main__":
    app()
