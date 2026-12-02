
import httpx
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.query_builder import execute_search_plan
from app.search.schemas import SearchPlan
from app.search.validator import validate_search_plan
from app.search.value_normalizer import normalize_search_plan

console = Console()


def display_result_table(title, result_table):
    console.print()
    console.print(f"[bold cyan]{title}[/bold cyan]")

    table = Table(
        show_header=True,
        show_lines=True,
        expand=True,
    )

    for column in result_table.columns:
        table.add_column(
            column,
            overflow="fold",
            no_wrap=False,
        )

    for row in result_table.rows:
        table.add_row(
            *[
                row.get(column, "")
                for column in result_table.columns
            ]
        )

    if result_table.rows:
        console.print(table)
    else:
        console.print("[yellow]No records found.[/yellow]")

    console.print(
        f"[dim]Records returned: {len(result_table.rows)}[/dim]"
    )


def display_results(results):
    total_records = 0

    for result in results:
        display_result_table(
            result["title"],
            result["table"],
        )
        total_records += len(result["table"].rows)

    console.print()
    console.print(
        f"[bold green]Total records returned across tables: "
        f"{total_records}[/bold green]"
    )


def process_query(user_query):
    db = SessionLocal()

    try:
        console.print(
            "\n[cyan]Understanding your request...[/cyan]"
        )

        # 1. Ask the LLM to generate a structured plan.
        prompt = build_prompt(user_query)
        llm_response = ask_ollama(prompt)

        # 2. Parse the plan.
        plan = SearchPlan.model_validate_json(llm_response)

        # 3. Normalize recognized multilingual values.
        plan = normalize_search_plan(plan)

        console.print(
            "\n[bold cyan]Generated Search Plan:[/bold cyan]"
        )
        console.print_json(plan.model_dump_json(indent=2))

        console.print("\n[bold]AI Interpretation:[/bold]")
        console.print(plan.explanation)

        # 4. Validate every result table independently.
        validate_search_plan(plan)

        # 5. Execute bounded, independent queries.
        with console.status(
            "[cyan]Searching LMS database...[/cyan]",
            spinner="dots",
        ):
            results = execute_search_plan(db, plan)

        # 6. Display results exactly once.
        display_results(results)

    except (
        ValueError,
        TypeError,
        ValidationError,
        httpx.HTTPError,
        SQLAlchemyError,
    ) as error:
        console.print()
        console.print(
            f"[bold red]Search Error:[/bold red] {error}"
        )

    finally:
        db.close()


def main():
    console.print(
        "[bold cyan]LESCO Smart Search[/bold cyan]"
    )
    console.print(
        "[dim]Natural Language Search for Legal Management System[/dim]"
    )

    while True:
        try:
            user_query = console.input(
                "\n[bold yellow]Your search: [/bold yellow]"
            ).strip()

            if user_query.lower() in {"exit", "quit"}:
                console.print("Exiting Smart Search.")
                break

            if not user_query:
                continue

            process_query(user_query)

        except KeyboardInterrupt:
            console.print("\nExiting Smart Search.")
            break


if __name__ == "__main__":
    main()
