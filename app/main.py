
from rich import box
from rich.console import Console
from rich.table import Table
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import SessionLocal
from app.llm.ollama_client import ask_ollama
from app.llm.prompt import build_prompt
from app.search.field_selector import select_response_fields
from app.search.query_builder import search_records
from app.search.schemas import SearchIntent, SearchResultTable
from app.search.validator import validate_search_intent

console = Console()


def interpret_query(user_query: str):

    prompt = build_prompt(user_query)
    response = ask_ollama(prompt)

    intent = SearchIntent.model_validate_json(response)

    # Correct AI field selection using deterministic rules
    intent = select_response_fields(user_query, intent)

    return intent




def render_pydantic_table(table_data: SearchResultTable, title: str):

    # Pydantic has already validated columns and rows.
    table = Table(
        title=title,
        box=box.ROUNDED,
        show_lines=True,
        expand=True
    )

    for column in table_data.columns:
        table.add_column(
            column,
            overflow="fold",
            vertical="middle"
        )

    for row in table_data.rows:
        table.add_row(
            *[row[column] for column in table_data.columns]
        )

    console.print()
    console.print(table)


def display_results(results, intent):

    # ---------------------------------
    # CASE ENTITY
    # ---------------------------------

    if intent.entity == "case":

        
        case_fields = {
            "case_number": "Case Number",
            "title": "Case Title",
            "category": "Case Type",
            "status": "Status",
            "court_name": "Court",
            "filing_date": "Filing Date",
            "next_hearing": "Next Hearing",
            "advocate_name": "Advocate Name"
        }


        advocate_fields = {
            "advocate_name": "Advocate Name",
            "advocate_enrollment": "Enrollment No.",
            "advocate_contact": "Contact"
        }

        if intent.response_mode == "all":
            selected_fields = (
                list(case_fields) + list(advocate_fields)
            )
        else:
            selected_fields = intent.response_fields

        selected_case_fields = [
            field for field in case_fields
            if field in selected_fields
        ]

        selected_advocate_fields = [
            field for field in advocate_fields
            if field in selected_fields
        ]

        # CASE TABLE DATA
        if selected_case_fields:

            columns = [
                case_fields[field]
                for field in selected_case_fields
            ]

            rows = []

            for record in results:

                row = {}

                for field in selected_case_fields:

                    label = case_fields[field]
                    if field == "advocate_name":
                        value = (
                            record.advocate.name
                            if record.advocate
                            else "Not assigned"
                        )
                    else:
                        value = getattr(record, field, None)

                    row[label] = (
                        str(value)
                        if value is not None
                        else "Not available"
                    )

                rows.append(row)

            case_table_data = SearchResultTable(
                columns=columns,
                rows=rows
            )

            render_pydantic_table(
                case_table_data,
                "CASE INFORMATION"
            )

        # ADVOCATE TABLE DATA
        if selected_advocate_fields:

            columns = ["Case Number"] + [
                advocate_fields[field]
                for field in selected_advocate_fields
            ]

            rows = []

            for record in results:

                advocate = record.advocate

                row = {
                    "Case Number": str(record.case_number)
                }

                for field in selected_advocate_fields:

                    label = advocate_fields[field]

                    if advocate is None:
                        value = "Not assigned"

                    elif field == "advocate_name":
                        value = advocate.name

                    elif field == "advocate_enrollment":
                        value = advocate.enrollment_number

                    elif field == "advocate_contact":
                        value = advocate.contact

                    else:
                        value = None

                    row[label] = (
                        str(value)
                        if value is not None
                        else "Not available"
                    )

                rows.append(row)

            advocate_table_data = SearchResultTable(
                columns=columns,
                rows=rows
            )

            render_pydantic_table(
                advocate_table_data,
                "RELATED ADVOCATE INFORMATION"
            )

    # ---------------------------------
    # ADVOCATE ENTITY
    # ---------------------------------

    elif intent.entity == "advocate":

        field_labels = {
            "name": "Advocate Name",
            "enrollment_number": "Enrollment No.",
            "contact": "Contact"
        }

        if intent.response_mode == "all":
            selected_fields = list(field_labels)
        else:
            selected_fields = intent.response_fields

        selected_fields = [
            field for field in field_labels
            if field in selected_fields
        ]

        columns = [
            field_labels[field]
            for field in selected_fields
        ]

        rows = []

        for record in results:

            row = {}

            for field in selected_fields:

                label = field_labels[field]
                value = getattr(record, field, None)

                row[label] = (
                    str(value)
                    if value is not None
                    else "Not available"
                )

            rows.append(row)

        table_data = SearchResultTable(
            columns=columns,
            rows=rows
        )

        render_pydantic_table(
            table_data,
            "ADVOCATE INFORMATION"
        )

    # ---------------------------------
    # CONSUMER ENTITY
    # ---------------------------------

    elif intent.entity == "consumer":

        field_labels = {
            "reference_number": "Reference Number",
            "consumer_name": "Consumer Name",
            "billing_status": "Billing Status",
            "outstanding_amount": "Outstanding Amount",
            "meter_reading": "Meter Reading"
        }

        if intent.response_mode == "all":
            selected_fields = list(field_labels)
        else:
            selected_fields = intent.response_fields

        selected_fields = [
            field for field in field_labels
            if field in selected_fields
        ]

        columns = [
            field_labels[field]
            for field in selected_fields
        ]

        rows = []

        for record in results:

            row = {}

            for field in selected_fields:

                label = field_labels[field]
                value = getattr(record, field, None)

                if field == "outstanding_amount" and value is not None:
                    value = f"Rs. {value}"

                row[label] = (
                    str(value)
                    if value is not None
                    else "Not available"
                )

            rows.append(row)

        table_data = SearchResultTable(
            columns=columns,
            rows=rows
        )

        render_pydantic_table(
            table_data,
            "CONSUMER INFORMATION"
        )

    console.print()
    console.print(
        f"[bold]Total Records Found: {len(results)}[/bold]"
    )





def run_search(user_query: str):

    intent = interpret_query(user_query)

    validate_search_intent(intent)

    db = SessionLocal()

    try:
        results = search_records(db, intent)

        print("\nAI Interpretation:")
        print(intent.model_dump_json(indent=4))

        print("\nSearch Results:")

        if not results:
            print("No matching records found.")
            return

        display_results(results, intent)

    finally:
        db.close()


def main():

    print("=" * 55)
    print("       LESCO SMART SEARCH")
    print("=" * 55)
    print("Ask questions in English, Roman Urdu or Urdu.")
    print("Type 'exit', 'quit' or 'q' to close the application.")
    print("=" * 55)

    while True:

        try:
            query = input("\nYour search: ").strip()

            if query.lower() in ["exit", "quit", "q"]:
                print("\nLESCO Smart Search closed. Goodbye!")
                break

            if not query:
                print("Please enter a search query.")
                continue

            print("\nUnderstanding your request...")

            run_search(query)

        except KeyboardInterrupt:
            print("\n\nApplication interrupted. Goodbye!")
            break

        except (ValueError, OSError, SQLAlchemyError) as error:
            print(f"\nSearch error: {error}")
            print("Please try another query.")


if __name__ == "__main__":
    main()
