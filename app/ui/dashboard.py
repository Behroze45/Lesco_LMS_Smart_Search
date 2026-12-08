import sys
from pathlib import Path

# Ensure the project root is importable when Streamlit runs this file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx
import pandas as pd
import streamlit as st
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess
from app.search.service import is_missing_value_request, run_search

data_access = SQLAlchemyDataAccess()

st.set_page_config(
    page_title="LESCO Smart Search",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
        --lesco-green: #087A49;
        --lesco-dark: #174F3A;
        --lesco-mint: #E5F4ED;
        --lesco-blue: #F2F7FA;
        --lesco-border: #DCE8E1;
    }

    .stApp {
        background: #F7FAF8;
        color: #183B2D;
    }

    [data-testid="stSidebar"] {
        background: #EDF6F1;
        border-right: 1px solid var(--lesco-border);
    }

    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 {
        color: var(--lesco-dark);
    }

    .lesco-brand {
        color: var(--lesco-green);
        font-size: 0.82rem;
        font-weight: 800;
        letter-spacing: 0.13em;
        text-transform: uppercase;
        margin-bottom: 0.35rem;
    }

    .lesco-heading {
        color: var(--lesco-dark);
        font-size: 2rem;
        font-weight: 750;
        line-height: 1.2;
        margin: 0;
    }

    .lesco-subheading {
        color: #64776D;
        font-size: 0.98rem;
        margin-top: 0.45rem;
        margin-bottom: 1.4rem;
    }

    .section-label {
        color: var(--lesco-dark);
        font-size: 1.05rem;
        font-weight: 700;
        margin: 0.3rem 0 0.65rem 0;
    }

    div.stButton > button,
    div.stFormSubmitButton > button {
        background: var(--lesco-green);
        color: white;
        border: 1px solid var(--lesco-green);
        border-radius: 8px;
        font-weight: 650;
        min-height: 2.7rem;
    }

    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover {
        background: var(--lesco-dark);
        border-color: var(--lesco-dark);
        color: white;
    }

    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid var(--lesco-border);
        border-radius: 10px;
        padding: 0.8rem 1rem;
    }

    div[data-testid="stDataFrame"] {
        border: 1px solid var(--lesco-border);
        border-radius: 9px;
        overflow: hidden;
    }

    .result-caption {
        color: #64776D;
        font-size: 0.86rem;
        margin-top: -0.35rem;
    }

    .sidebar-note {
        color: #5F7468;
        font-size: 0.84rem;
        line-height: 1.55;
    }

    hr {
        border-color: var(--lesco-border);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def render_sidebar():
    with st.sidebar:
        st.markdown(
            '<div class="lesco-brand">LESCO · IT Directorate</div>',
            unsafe_allow_html=True,
        )
        st.title("Smart Search")
        st.caption("Natural-language access to LMS records")

        st.divider()

        st.markdown("**System information**")
        st.markdown(
            """
            <div class="sidebar-note">
            <b>AI model</b><br>Qwen 3.5 4B · Ollama<br><br>
            <b>Current database</b><br>SQLite development database<br><br>
            <b>Search mode</b><br>Validated, bounded database queries
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.divider()
        st.markdown("**Example searches**")
        examples = [
            "Show all advocates",
            "Show pending cases with their next hearing dates",
            "Show consumers whose outstanding amount is less than 20000",
            "Ahmed Ali ke tamam cases dikhao",
        ]

        for example in examples:
            st.markdown(f"- {example}")

        st.divider()
        st.markdown(
            '<div class="sidebar-note">'
            'This interface uses the same search service as the CLI. '
            'The language model creates a structured search plan; '
            'application code validates and executes it.'
            '</div>',
            unsafe_allow_html=True,
        )


def render_results(execution):
    plan = execution.plan
    if execution.action != "search" or plan is None:
        st.error("The search result is incomplete. Please submit the query again.")
        return

    st.markdown('<div class="section-label">AI interpretation</div>', unsafe_allow_html=True)
    st.info(plan.explanation)

    metric_columns = st.columns(2)
    total_records = sum(
        len(item["table"].rows)
        for item in execution.results
    )

    metric_columns[0].metric("Result sets", len(execution.results))
    metric_columns[1].metric("Total records returned", total_records)

    st.markdown("---")
    st.markdown('<div class="section-label">Search results</div>', unsafe_allow_html=True)

    for index, result in enumerate(execution.results, start=1):
        result_table = result["table"]
        record_count = len(result_table.rows)

        with st.container(border=True):
            heading_col, count_col = st.columns([5, 1])
            heading_col.markdown(f"**{index}. {result['title']}**")
            count_col.metric("Records", record_count)

            if result_table.rows:
                frame = pd.DataFrame(
                    result_table.rows,
                    columns=result_table.columns,
                )
                # Keep database values untouched; render NULL and blank text
                # consistently in the web table and its CSV export.
                frame = frame.fillna("—").replace(r"^\s*$", "—", regex=True)
                st.dataframe(
                    frame,
                    use_container_width=True,
                    hide_index=True,
                )

                csv_data = frame.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    label="Download this table as CSV",
                    data=csv_data,
                    file_name=f"lesco_search_results_{index}.csv",
                    mime="text/csv",
                    key=f"download_result_{index}",
                )
            else:
                st.info("No records matched this part of the request.")

            if record_count >= plan.result_tables[index - 1].limit:
                st.caption(
                    f"Result limit reached ({plan.result_tables[index - 1].limit}). "
                    "Additional matching records may exist."
                )

    with st.expander("View structured search plan"):
        st.json(plan.model_dump())


def render_clarification(execution, pending_query):
    st.markdown('<div class="section-label">One clarification needed</div>', unsafe_allow_html=True)
    st.warning(execution.clarification_question or "Please select the LMS record type.")

    is_missing_query = is_missing_value_request(pending_query)
    question_text = (execution.clarification_question or "").casefold()
    entity_choice_relevant = any(
        term in question_text
        for term in ("advocate", "consumer", "case", "وکیل", "صارف", "کیس")
    )
    with st.form("clarification_form"):
        if is_missing_query:
            selected_entities = st.multiselect(
                "Which record types should be checked?",
                options=["advocate", "consumer", "case"],
                format_func=str.title,
                key="clarification_entities",
                help="Select one or more. Select all three to search every supported record type.",
            )
            selected_entity = None
        else:
            selected_entity = None
            selected_entities = []
            if entity_choice_relevant:
                selected_entity = st.selectbox(
                    "Choose a likely record type (optional)",
                    options=["advocate", "consumer", "case"],
                    format_func=str.title,
                    index=None,
                    placeholder="Select if one of these matches",
                    key="clarification_entity",
                )

        clarification_text = st.text_area(
            (
                "Or explain what you mean in your own words (optional)"
                if entity_choice_relevant or is_missing_query
                else "Your clarification"
            ),
            placeholder=(
                "e.g. Ahmed Ali is the advocate assigned to a case, "
                "or I mean the case filed by Ahmed Ali..."
            ),
            max_chars=500,
            key="clarification_free_text",
            height=90,
        )

        continue_search = st.form_submit_button(
            "Continue search",
            type="primary",
            use_container_width=True,
        )

    if continue_search:
        if is_missing_query and not selected_entities:
            st.warning("Please select at least one record type.")
        elif (
            not is_missing_query
            and selected_entity is None
            and not clarification_text.strip()
        ):
            st.warning("Select a likely record type or explain in your own words.")
        else:
            clarified_entity = (
                set(selected_entities) if is_missing_query else selected_entity
            )
            try:
                with st.spinner("Searching the selected LMS records..."):
                    next_execution = run_search(
                        pending_query,
                        show_llm_metrics=True,
                        clarified_entity=clarified_entity,
                        clarification_response=(
                            clarification_text.strip() or None
                        ),
                        data_access=data_access,
                    )
                st.session_state["search_execution"] = next_execution
                if next_execution.action != "clarify":
                    st.session_state.pop("pending_query", None)
                st.rerun()
            except (
                httpx.HTTPError,
                ValidationError,
                SQLAlchemyError,
                ValueError,
                TypeError,
            ) as error:
                st.session_state["search_error"] = str(error)

    if st.button("Cancel clarification", key="cancel_clarification"):
        st.session_state.pop("pending_query", None)
        st.session_state.pop("search_execution", None)
        st.rerun()


def main():
    render_sidebar()

    st.markdown(
        '<div class="lesco-brand">LEGAL MANAGEMENT SYSTEM</div>'
        '<h1 class="lesco-heading">LESCO Smart Search</h1>'
        '<p class="lesco-subheading">'
        'Search legal and related records using English, Roman Urdu or Urdu.'
        '</p>',
        unsafe_allow_html=True,
    )

    with st.form("smart_search_form"):
        user_query = st.text_area(
            "What would you like to find?",
            placeholder=(
                "e.g. Show all advocates and separately show Civil cases "
                "with their next hearing dates..."
            ),
            height=115,
            label_visibility="visible",
        )
        submitted = st.form_submit_button(
            "Search LMS",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not user_query.strip():
            st.warning("Please enter a search query.")
            st.session_state.pop("search_execution", None)
            st.session_state.pop("search_error", None)
            st.session_state.pop("pending_query", None)
        else:
            st.session_state.pop("search_execution", None)
            st.session_state.pop("search_error", None)
            st.session_state.pop("pending_query", None)
            st.session_state.pop("clarification_entity", None)
            st.session_state.pop("clarification_entities", None)
            st.session_state.pop("clarification_free_text", None)

            try:
                with st.spinner(
                    "Understanding your request and searching LMS records..."
                ):
                    execution = run_search(
                        user_query,
                        show_llm_metrics=True,
                        data_access=data_access,
                    )
                    st.session_state["search_execution"] = execution
                    st.session_state["last_search_query"] = user_query.strip()
                    if execution.action == "clarify":
                        st.session_state["pending_query"] = user_query.strip()

            except (
                httpx.HTTPError,
                ValidationError,
                SQLAlchemyError,
                ValueError,
                TypeError,
            ) as error:
                st.session_state["search_error"] = str(error)

    if st.session_state.get("search_error"):
        st.error(st.session_state["search_error"])

    execution = st.session_state.get("search_execution")
    if execution is not None:
        st.caption(f"Query: {st.session_state.get('last_search_query', '')}")

        if execution.action == "clarify":
            pending_query = st.session_state.get("pending_query")
            if pending_query:
                render_clarification(execution, pending_query)
            else:
                st.warning(
                    execution.clarification_question
                    or "Please clarify which LMS records you want to search."
                )
        elif execution.action == "reject":
            st.warning(
                "I can only help search records in the LESCO Legal Management "
                "System. Please ask about an advocate, case, consumer, or "
                "another LMS record."
            )
        else:
            render_results(execution)
            st.caption(
                f"Completed in {execution.elapsed_seconds:.2f} seconds."
            )
            if execution.llm_elapsed_seconds is not None:
                st.caption(
                    f"Planner: {execution.llm_elapsed_seconds:.2f}s"
                    + (
                        f" · Database: {execution.database_elapsed_seconds:.2f}s"
                        if execution.database_elapsed_seconds is not None
                        else ""
                    )
                )


if __name__ == "__main__":
    main()
