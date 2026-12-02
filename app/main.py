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
    try:
        console.print("\n[cyan]Understanding your request...[/cyan]")

        execution = run_search(user_query)

        console.print("\n[bold cyan]Generated Search Plan:[/bold cyan]")
        console.print_json(execution.plan.model_dump_json(indent=2))

        console.print("\n[bold]AI Interpretation:[/bold]")
        console.print(execution.plan.explanation)

        with console.status(
            "[cyan]Displaying LMS search results...[/cyan]",
            spinner="dots",
        ):
            display_results(execution.results)

        console.print(
            f"\n[dim]Total search time: "
            f"{execution.elapsed_seconds:.2f} seconds[/dim]"
        )

    except Exception as error:
        console.print()
        console.print(f"[bold red]Search Error:[/bold red] {error}")


def main():
    console.print("[bold cyan]LESCO Smart Search[/bold cyan]")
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
