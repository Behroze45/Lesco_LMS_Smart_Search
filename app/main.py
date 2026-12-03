from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from app.search.service import run_search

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
        table.add_column(column, overflow="fold", no_wrap=False)

    for row in result_table.rows:
        table.add_row(*[row.get(column, "") for column in result_table.columns])

    if result_table.rows:
        console.print(table)
    else:
        console.print("[yellow]No records found.[/yellow]")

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


def process_query(user_query):
    try:
        console.print("\n[cyan]Understanding your request...[/cyan]")
        execution = run_search(user_query, show_llm_metrics=True)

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
            "Please clarify which LMS records you want, such as an advocate, "
            "case, or consumer."
        )
    except ValueError as error:
        console.print()
        console.print(f"[bold red]Search Error:[/bold red] {error}")
    except Exception:
        console.print()
        console.print(
            "[bold red]An unexpected error occurred.[/bold red] "
            "Please try again or contact the system administrator."
        )
    return "error"


def main():
    console.print("[bold cyan]LESCO Smart Search[/bold cyan]")
    console.print(
        "[dim]Natural Language Search for Legal Management System[/dim]"
    )
    pending_query = None
    clarification_used = False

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
                    clarification_used = False
                    console.print("[dim]Previous clarification cancelled.[/dim]")
                    continue

                combined_query = (
                    "Original user request: "
                    + pending_query
                    + "\nUser's clarification: "
                    + user_query
                )
                status = process_query(combined_query)

                if status == "clarify":
                    console.print(
                        "[yellow]I still need a clearer LMS record type. "
                        "Please start a new search with 'new search'.[/yellow]"
                    )
                pending_query = None
                clarification_used = False
                continue

            status = process_query(user_query)
            if status == "clarify":
                pending_query = user_query
                clarification_used = True
                console.print(
                    "[dim]Reply to the question above, or type 'cancel' "
                    "to discard this request.[/dim]"
                )

        except KeyboardInterrupt:
            console.print("\nExiting Smart Search.")
            break


if __name__ == "__main__":
    main()
