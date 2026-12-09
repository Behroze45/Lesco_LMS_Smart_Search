import re

import httpx
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess
from app.search.service import is_missing_value_request, run_search

data_access = SQLAlchemyDataAccess()

console = Console()


def format_cell_value(value):
    """Render missing database values consistently without changing stored data."""
    if value is None:
        return "—"

    if isinstance(value, str) and not value.strip():
        return "—"

    return str(value)


def display_result_table(title, result_table):
    console.print()
    console.print(f"[bold cyan]{title}[/bold cyan]")

    table = Table(
        show_header=True,
        show_lines=True,
        expand=True,
    )

    for column in result_table.columns:
        table.add_column(column, overflow="fold", no_wrap=False)

    for row in result_table.rows:
        table.add_row(
            *[
                format_cell_value(row.get(column))
                for column in result_table.columns
            ]
        )

    if result_table.rows:
        console.print(table)
    else:
        console.print("[yellow]No matching LMS records were found for this search.[/yellow]")

    console.print(f"[dim]Records returned: {len(result_table.rows)}[/dim]")


def display_results(results):
    total_records = 0
    for result in results:
        display_result_table(result["title"], result["table"])
        total_records += len(result["table"].rows)

    console.print()
    console.print(
        f"[bold green]Total records returned across tables: {total_records}[/bold green]"
    )


def process_query(user_query, clarified_entity=None):
    try:
        console.print("\n[cyan]Understanding your request...[/cyan]")
        execution = run_search(
            user_query,
            show_llm_metrics=True,
            clarified_entity=clarified_entity,
            data_access=data_access,
        )

        if execution.action == "clarify":
            console.print()
            console.print(
                f"[bold yellow]Clarification needed:[/bold yellow] "
                f"{execution.clarification_question}"
            )
            return "clarify"

        if execution.action == "reject":
            console.print()
            console.print(
                "[yellow]I can only help search records in the LESCO "
                "Legal Management System. Please ask about an advocate, "
                "case, consumer, or another LMS record.[/yellow]"
            )
            return "complete"

        console.print("\n[bold cyan]Generated Search Plan:[/bold cyan]")
        console.print_json(execution.plan.model_dump_json(indent=2))
        console.print("\n[bold]AI Interpretation:[/bold]")
        console.print(execution.plan.explanation)
        display_results(execution.results)
        console.print(
            f"\n[dim]Total search time: {execution.elapsed_seconds:.2f} seconds[/dim]"
        )
        return "complete"

    except ValidationError:
        console.print()
        console.print(
            "[bold yellow]I couldn't turn that request into a valid search.[/bold yellow]"
        )
        console.print(
            "Please clarify which reviewed LMS record type you mean: advocate, "
            "case, case proceeding, or direction case."
        )
    except ValueError as error:
        console.print()
        console.print(f"[bold red]Search Error:[/bold red] {error}")
    except httpx.HTTPError as error:
        console.print()
        console.print(
            "[bold red]Could not communicate with the local Ollama service.[/bold red] "
            "Check that Ollama is running and try again."
        )
        console.print(f"[dim]Technical details: {error}[/dim]")
    except SQLAlchemyError as error:
        console.print()
        console.print(
            "[bold red]The LMS search database could not complete the request.[/bold red] "
            "Please contact the system administrator if the problem continues."
        )
        console.print(f"[dim]Technical details: {error}[/dim]")
    return "error"


def parse_entity_selection(answer):
    """Parse one or several supported entity choices from a clarification."""
    normalized = answer.casefold().strip()
    all_aliases = {"all", "all entities", "sab", "sabhi", "saary"}
    if settings.database_type == "oracle":
        all_aliases.update({"all four", "all 4", "chaaron"})
        entity_aliases = {
            "advocate": ("advocate", "advocates", "lawyer", "lawyers", "wakeel", "wakil", "vakeel"),
            "case": ("case", "cases", "muqadma", "muqadmay", "muqadme"),
            "case_proceeding": ("proceeding", "proceedings", "hearing", "hearings", "karwai", "karwaiyan"),
            "direction_case": ("direction case", "direction cases", "court direction", "court directions", "writ petition", "writ petitions"),
        }
    else:
        all_aliases.update({"all three", "all 3", "teeno", "teeno entities"})
        entity_aliases = {
            "advocate": ("advocate", "advocates", "lawyer", "lawyers", "wakeel", "wakil", "vakeel"),
            "consumer": ("consumer", "consumers", "customer", "customers"),
            "case": ("case", "cases", "muqadma", "muqadmay", "muqadme"),
        }

    if normalized in all_aliases or re.search(
        r"\b(all of them|all entities|all three|all 3|sabhi|chaaron|teeno)\b",
        normalized,
    ):
        return (
            {"advocate", "case", "case_proceeding", "direction_case"}
            if settings.database_type == "oracle"
            else {"advocate", "consumer", "case"}
        )

    selected = set()
    for entity, aliases in entity_aliases.items():
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", normalized):
                selected.add(entity)
                break
    return selected or None


def main():
    console.print("[bold cyan]LESCO Smart Search[/bold cyan]")
    console.print(
        "[dim]Natural Language Search for Legal Management System[/dim]"
    )
    pending_query = None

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

            if pending_query is not None:
                if user_query.lower() in {"cancel", "new search"}:
                    pending_query = None
                    console.print("[dim]Previous clarification cancelled.[/dim]")
                    continue

                clarified_entities = parse_entity_selection(user_query)
                if clarified_entities is None:
                    console.print(
                        "[yellow]Please specify advocates, consumers, cases, "
                        "or all three. Your original search is still pending.[/yellow]"
                    )
                    continue

                if (
                    len(clarified_entities) > 1
                    and not is_missing_value_request(pending_query)
                ):
                    console.print(
                        "[yellow]For this request, please select one record type: "
                        "advocate, case, case proceeding, or direction case.[/yellow]"
                    )
                    continue

                status = process_query(
                    pending_query,
                    clarified_entity=clarified_entities,
                )
                if status != "clarify":
                    pending_query = None
                continue

            status = process_query(user_query)
            if status == "clarify":
                pending_query = user_query
                console.print(
                    "[dim]Reply to the question above, or type 'cancel' "
                    "to discard this request.[/dim]"
                )

        except KeyboardInterrupt:
            console.print("\nExiting Smart Search.")
            break


if __name__ == "__main__":
    main()
