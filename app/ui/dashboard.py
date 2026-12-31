import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx  # noqa: I001
import pandas as pd
import streamlit as st
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess
from app.search.clarification import extend_clarification_context
from app.search.entity_intent import mentioned_entity_types
from app.search.service import is_missing_value_request, run_search
from app.ui.export import safe_export_frame
from app.ui.errors import safe_user_error_message
from app.ui.result_pagination import (
    PAGE_LOAD_ERROR_MESSAGE,
    fetch_result_table_page,
)

from app.ui.persistence import (
    create_chat,
    delete_chat,
    initialize_stores,
    list_chats,
    load_chat,
    recent_audit,
    record_query,
    save_chat,
)

data_access = SQLAlchemyDataAccess()
initialize_stores()

st.set_page_config(
    page_title="LESCO Smart Search",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {
        --lesco-primary: #006837;
        --lesco-primary-hover: #00552E;
        --lesco-primary-soft: #EBF3EE;
        --lesco-navy: #1E3A5F;
        --lesco-bg: #F4F8F6;
        --lesco-surface: #FFFFFF;
        --lesco-border: #E2E8E5;
        --lesco-text: #181D1C;
        --lesco-muted: #4B5563;
        --lesco-emerald: #22A049;
    }

    html, body, [class*="css"], .stApp {
        font-family: 'Inter', sans-serif;
        color: var(--lesco-text);
    }
    .stApp { background: var(--lesco-bg); }
    [data-testid="stHeader"] {
        background: rgba(255,255,255,.96);
        border-bottom: 1px solid var(--lesco-border);
    }
    [data-testid="stToolbar"] { right: 1rem; }
    [data-testid="stMainBlockContainer"] {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 100%;
    }

    [data-testid="stSidebar"] {
        background: var(--lesco-surface);
        border-right: 1px solid var(--lesco-border);
    }
    [data-testid="stSidebar"] > div:first-child { padding-top: 1.35rem; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
        color: var(--lesco-text);
        font-size: .9rem;
    }
    [data-testid="stSidebar"] button {
        min-height: 2.55rem;
        border-radius: 8px;
        border: 1px solid transparent;
        font-size: .88rem;
        font-weight: 500;
        text-align: left;
        transition: background .15s ease, border-color .15s ease;
    }
    [data-testid="stSidebar"] button:hover {
        background: var(--lesco-primary-soft);
        border-color: #D2E4D9;
        color: var(--lesco-primary);
    }

    .brand {
        color: var(--lesco-primary);
        font-size: .72rem;
        font-weight: 800;
        letter-spacing: .12em;
        text-transform: uppercase;
    }
    .main-title {
        color: var(--lesco-navy);
        font-size: 1.8rem;
        line-height: 1.25;
        font-weight: 700;
        letter-spacing: -.025em;
        margin: .35rem 0 .45rem;
    }
    .subtle { color: var(--lesco-muted); font-size: .88rem; line-height: 1.6; }
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stChatMessage"] p {
        color: var(--lesco-text);
        font-size: .91rem;
        line-height: 1.65;
    }
    [data-testid="stCaptionContainer"] { color: var(--lesco-muted); }

    div[data-testid="stMetric"] {
        background: var(--lesco-surface);
        border: 1px solid var(--lesco-border);
        border-radius: 12px;
        padding: .85rem 1rem;
        box-shadow: 0 1px 2px rgba(24,29,28,.035);
    }
    div[data-testid="stMetricLabel"] { color: var(--lesco-muted); font-size: .76rem; }
    div[data-testid="stMetricValue"] {
        color: var(--lesco-navy);
        font-size: 1.4rem;
        font-weight: 700;
    }

    [data-testid="stChatMessage"] {
        background: var(--lesco-surface);
        border: 1px solid var(--lesco-border);
        border-radius: 12px;
        padding: .85rem 1rem;
        margin: .65rem 0;
        box-shadow: 0 1px 2px rgba(24,29,28,.025);
    }
    [data-testid="stChatInput"] {
        padding-top: .5rem;
    }
    [data-testid="stChatInput"] textarea {
        min-height: 3.2rem !important;
        border-radius: 8px !important;
        border-color: #C9D6CF !important;
        background: #FFFFFF !important;
    }
    [data-testid="stChatInput"] textarea:focus {
        border-color: var(--lesco-primary) !important;
        box-shadow: 0 0 0 1px var(--lesco-primary) !important;
    }

    div.stButton > button,
    div.stDownloadButton > button,
    [data-testid="stFormSubmitButton"] button {
        border-radius: 8px;
        min-height: 2.45rem;
        font-size: .86rem;
        font-weight: 600;
        border-color: var(--lesco-border);
        transition: background .15s ease, border-color .15s ease;
    }
    div.stButton > button[kind="primary"],
    [data-testid="stFormSubmitButton"] button[kind="primary"] {
        background: var(--lesco-primary);
        border-color: var(--lesco-primary);
        color: #FFFFFF;
    }
    div.stButton > button[kind="primary"]:hover,
    [data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
        background: var(--lesco-primary-hover);
        border-color: var(--lesco-primary-hover);
    }

    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] [data-baseweb="select"] > div,
    [data-testid="stDateInput"] input {
        border-radius: 8px;
        border-color: #C9D6CF;
        background: #FFFFFF;
    }
    [data-testid="stExpander"] {
        border: 1px solid var(--lesco-border);
        border-radius: 10px;
        background: var(--lesco-surface);
    }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--lesco-border);
        border-radius: 10px;
        overflow: hidden;
        background: #FFFFFF;
    }
    [data-testid="stDataFrame"] [role="grid"] { font-size: .86rem !important; }
    [data-testid="stDataFrame"] [role="columnheader"] {
        font-size: .78rem !important;
        font-weight: 700 !important;
        color: var(--lesco-navy) !important;
        background: var(--lesco-primary-soft) !important;
    }
    [data-testid="stPopover"] button { opacity: .65; }
    [data-testid="stPopover"] button:hover { opacity: 1; }
    hr { border-color: var(--lesco-border); }
    [data-testid="stAlert"] { border-radius: 10px; }

    @media (max-width: 768px) {
        [data-testid="stMainBlockContainer"] {
            padding: 1.1rem .9rem 2rem;
        }
        .main-title { font-size: 1.5rem; }
        [data-testid="stChatMessage"] { padding: .7rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _login_screen():
    st.markdown('<div class="brand">LESCO · IT DIRECTORATE</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">Smart Search</div>', unsafe_allow_html=True)
    st.warning(
        "Access is blocked until this workspace is opened through an authenticated "
        "BSS/LMS session. Standalone sign-in is disabled; do not enter LMS credentials here."
    )
    st.caption(
        "The BSS auth:sanctum session, LMS module access, role permissions and "
        "server-side location scope must be validated before search is enabled."
    )

def _execution_snapshot(execution, clarification_context=None):
    if execution.action == "search" and execution.plan is not None:
        return {
            "action": "search",
            "explanation": execution.plan.explanation,
            "tables": [
                {
                    "title": item["title"],
                    "columns": item["table"].columns,
                    "rows": item["table"].rows,
                    "limit": execution.plan.result_tables[index].limit,
                    "has_more": (
                        len(item["table"].rows)
                        == execution.plan.result_tables[index].limit
                    ),
                }
                for index, item in enumerate(execution.results)
            ],
            "elapsed": execution.elapsed_seconds,
            "llm_elapsed": execution.llm_elapsed_seconds,
            "database_elapsed": execution.database_elapsed_seconds,
        }
    snapshot = {
        "action": execution.action,
        "clarification": execution.clarification_question,
        "elapsed": execution.elapsed_seconds,
    }
    if execution.action == "clarify" and clarification_context is not None:
        snapshot["clarification_context"] = clarification_context
    return snapshot


def _render_snapshot(snapshot, turn_index, username):
    action = snapshot.get("action")
    if action == "search":
        tables = snapshot.get("tables", [])
        total = sum(len(table.get("rows", [])) for table in tables)
        is_monthly_dues = any(
            "monthly payments due" in str(table.get("title", "")).casefold()
            for table in tables
        )
        metrics = st.columns(2)
        metrics[0].metric("Reports" if is_monthly_dues else "Result sets", len(tables))
        metrics[1].metric("Cases" if is_monthly_dues else "Records loaded", total)
        explanation = snapshot.get("explanation")
        if explanation:
            st.caption("AI interpretation")
            st.info(explanation)
        for index, table in enumerate(tables, start=1):
            rows = table.get("rows", [])
            st.markdown(f"**{index}. {table.get('title', 'Search results')}** · {len(rows)} records")
            is_monthly_table = "monthly payments due" in str(
                table.get("title", "")
            ).casefold()
            frame = pd.DataFrame(rows, columns=table.get("columns", []))
            frame = frame.fillna("—").replace(
                to_replace=r"^\s*$", value="—", regex=True
            )
            if is_monthly_table:
                frame.insert(0, "Sr.", range(1, len(frame) + 1))
            if rows:
                advocate_status_column = next(
                    (
                        column
                        for column in ("Advocate Status", "Status")
                        if column in frame.columns
                    ),
                    None,
                )
                is_advocate_directory = (
                    "advocate" in str(table.get("title", "")).casefold()
                    and advocate_status_column is not None
                )
                if is_advocate_directory:
                    frame.insert(0, "#", range(1, len(frame) + 1))
                    numeric_status = pd.to_numeric(
                        frame[advocate_status_column], errors="coerce"
                    )
                    frame[advocate_status_column] = numeric_status.map(
                        {1: "Active", 0: "Inactive"}
                    ).where(
                        numeric_status.isin([0, 1]),
                        frame[advocate_status_column],
                    )
                if "Title" in frame.columns and "Advocate Name" in frame.columns:
                    titles = frame.pop("Title")
                    frame["Advocate Name"] = [
                        f"{title} {name}" if title != "—" else name
                        for title, name in zip(titles, frame["Advocate Name"], strict=True)
                    ]
                page_key = (
                    f"result_page_{st.session_state.get('chat_id')}_"
                    f"{turn_index}_{index}"
                )
                page_size = 20
                page_count = max(1, (len(frame) + page_size - 1) // page_size)
                current_page = min(st.session_state.get(page_key, 1), page_count)
                st.session_state[page_key] = current_page
                chat_id = st.session_state.get("chat_id")
                plans = st.session_state.get("search_plans", {})
                search_plan = plans.get((chat_id, turn_index))
                has_more = bool(table.get("has_more")) and search_plan is not None
                first_col, previous_col, nav_status, next_col, last_col = st.columns([1, 1, 3, 1, 1])
                with first_col:
                    if st.button("First", key=f"{page_key}_first", disabled=current_page <= 1, width="stretch"):
                        st.session_state[page_key] = 1
                        st.rerun()
                with previous_col:
                    if st.button("←", key=f"{page_key}_previous", disabled=current_page <= 1, width="stretch"):
                        st.session_state[page_key] = current_page - 1
                        st.rerun()
                with nav_status:
                    page_suffix = "+" if has_more else ""
                    st.caption(
                        f"Page {current_page} of {page_count}{page_suffix} · "
                        f"Showing {(current_page - 1) * page_size + 1}–"
                        f"{min(current_page * page_size, len(frame))} of "
                        f"{len(frame)} loaded records"
                    )
                with next_col:
                    can_advance = current_page < page_count or has_more
                    if st.button("→", key=f"{page_key}_next", disabled=not can_advance, width="stretch"):
                        if current_page >= page_count and has_more:
                            offset = len(rows)
                            try:
                                with st.spinner("Loading the next result page..."):
                                    next_result = fetch_result_table_page(
                                        data_access, search_plan, index - 1, offset
                                    )
                                next_rows = next_result["table"].rows
                                if next_rows:
                                    rows.extend(next_rows)
                                    table["has_more"] = (
                                        len(next_rows) == table.get("limit")
                                    )
                                    table.pop("page_error", None)
                                    table.pop("page_notice", None)
                                    st.session_state[page_key] = current_page + 1
                                    transcript = st.session_state["transcript"]
                                    transcript[turn_index]["response"] = snapshot
                                    save_chat(username, chat_id, transcript)
                                else:
                                    table["has_more"] = False
                                    table["page_notice"] = (
                                        "No additional records are available."
                                    )
                                    transcript = st.session_state["transcript"]
                                    transcript[turn_index]["response"] = snapshot
                                    save_chat(username, chat_id, transcript)
                            except (SQLAlchemyError, ValueError, TypeError):
                                table["page_error"] = PAGE_LOAD_ERROR_MESSAGE
                                transcript = st.session_state["transcript"]
                                transcript[turn_index]["response"] = snapshot
                                save_chat(username, chat_id, transcript)
                        else:
                            st.session_state[page_key] = current_page + 1
                        st.rerun()
                with last_col:
                    if st.button("Last", key=f"{page_key}_last", disabled=has_more or current_page >= page_count, width="stretch"):
                        st.session_state[page_key] = page_count
                        st.rerun()
                if table.get("page_error"):
                    st.error(f"Could not load the next page: {table['page_error']}")
                if table.get("page_notice"):
                    st.info(table["page_notice"])
                if table.get("has_more") and search_plan is None:
                    st.caption(
                        "More records may be available. Re-run this search in the "
                        "current session to continue loading pages."
                    )
                page_frame = frame.iloc[
                    (current_page - 1) * page_size : current_page * page_size
                ]
                st.dataframe(
                    page_frame.style.set_properties(
                        **{"font-size": "16px", "white-space": "normal"}
                    ),
                    width="stretch",
                    hide_index=True,
                    height=min(720, max(240, 48 * (len(page_frame) + 1))),
                )
                st.caption(
                    "Exports include records loaded so far. Load additional pages "
                    "before exporting more results."
                )
                export_col, copy_col = st.columns(2)
                with export_col:
                    st.download_button(
                        "Download loaded rows (CSV)",
                        safe_export_frame(frame).to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"lesco_search_results_{index}.csv",
                        mime="text/csv",
                        key=f"csv_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                        width="stretch",
                    )
                with copy_col:
                    st.download_button(
                        "Download loaded rows (TSV)",
                        safe_export_frame(frame).to_csv(index=False, sep="\t").encode("utf-8-sig"),
                        file_name=f"lesco_search_results_{index}.tsv",
                        mime="text/tab-separated-values",
                        key=f"tsv_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                        width="stretch",
                    )
                with st.expander("Copy table to send for field review"):
                    st.caption(
                        "Neeche headers aur rows select karke copy karein. "
                        "Tab-separated format Excel mein bhi seedha paste hota hai."
                    )
                    st.text_area(
                        "Copyable table",
                        value=safe_export_frame(frame).to_csv(index=False, sep="\t"),
                        height=min(420, max(140, 28 * (len(frame) + 1))),
                        key=f"copy_table_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                    )
            else:
                if is_monthly_table:
                    empty_row = {column: "" for column in frame.columns}
                    first_data_column = next(
                        (
                            column for column in frame.columns
                            if column != "Sr."
                        ),
                        frame.columns[0] if len(frame.columns) else None,
                    )
                    if first_data_column is not None:
                        empty_row[first_data_column] = (
                            "No Inhouse cases found for this month"
                        )
                    empty_frame = pd.DataFrame(
                        [empty_row], columns=frame.columns
                    )
                    st.dataframe(
                        empty_frame,
                        width="stretch",
                        hide_index=True,
                        height=120,
                    )
                    export_col, copy_col = st.columns(2)
                    with export_col:
                        st.download_button(
                            "Download CSV",
                            safe_export_frame(frame).to_csv(index=False).encode("utf-8-sig"),
                            file_name=f"lesco_monthly_dues_{index}.csv",
                            mime="text/csv",
                            key=f"csv_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                            width="stretch",
                        )
                    with copy_col:
                        st.download_button(
                            "Download Excel-compatible TSV",
                            safe_export_frame(frame).to_csv(index=False, sep="\\t").encode("utf-8-sig"),
                            file_name=f"lesco_monthly_dues_{index}.tsv",
                            mime="text/tab-separated-values",
                            key=f"tsv_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                            width="stretch",
                        )
                else:
                    st.caption("No records found for this part of the request.")
        timing = snapshot.get("elapsed")
        if timing is not None:
            st.caption(f"Completed in {timing:.2f} seconds.")
    elif action == "clarify":
        st.warning(snapshot.get("clarification") or "Please clarify which LMS record you mean.")
    elif action == "reject":
        st.warning("I can only search records available in the LESCO Legal Management System.")


def _new_chat(username):
    st.session_state["chat_id"] = None
    st.session_state["transcript"] = []
    st.rerun()


def _load_selected_chat(username, chat_id):
    transcript = load_chat(username, chat_id)
    if transcript is not None:
        st.session_state["chat_id"] = chat_id
        st.session_state["transcript"] = transcript
        st.rerun()


def _render_sidebar(user):
    with st.sidebar:
        st.markdown('<div class="brand">LESCO · IT DIRECTORATE</div>', unsafe_allow_html=True)
        st.subheader("Smart Search")
        st.caption(f"Signed in as **{user['username']}** · {user['role'].title()}")
        if st.button("＋  New chat", width="stretch"):
            _new_chat(user["username"])
        st.divider()
        st.markdown("**Recent chats**")
        for chat in list_chats(user["username"]):
            title = chat["title"] or "New chat"
            label = title if len(title) <= 34 else title[:31] + "..."
            chat_col, menu_col = st.columns([8, 1])
            with chat_col:
                if st.button(label, key=f"chat_{chat['session_id']}", width="stretch"):
                    _load_selected_chat(user["username"], chat["session_id"])
            with menu_col, st.popover("⋯", help="Chat options"):
                if st.button(
                    "Delete chat",
                    key=f"delete_chat_{chat['session_id']}",
                    type="secondary",
                    width="stretch",
                ):
                    delete_chat(user["username"], chat["session_id"])
                    if st.session_state.get("chat_id") == chat["session_id"]:
                        st.session_state["chat_id"] = None
                        st.session_state["transcript"] = []
                    st.rerun()
        st.caption("Chats stay in process memory, expire after 2 hours of inactivity, and clear when the app restarts.")
        if user["role"] == "admin":
            with st.expander("Admin · Query audit"):
                audit_rows = recent_audit()
                st.caption("Recent in-memory query log; cleared when the app restarts. Search results are not stored here.")
                if audit_rows:
                    st.dataframe(pd.DataFrame(audit_rows), width="stretch", hide_index=True)
                else:
                    st.caption("No queries recorded yet.")
        st.divider()
        if st.button("Sign out", width="stretch"):
            for key in ("user", "chat_id", "transcript"):
                st.session_state.pop(key, None)
            st.rerun()


def main():
    user = st.session_state.get("user")
    if not user:
        _login_screen()
        return

    _render_sidebar(user)
    if "transcript" not in st.session_state:
        chat_id = st.session_state.get("chat_id")
        restored = load_chat(user["username"], chat_id) if chat_id else None
        if restored is None:
            st.session_state["chat_id"] = None
            restored = []
        st.session_state["transcript"] = restored

    st.markdown('<div class="brand">LEGAL MANAGEMENT SYSTEM</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">LESCO Smart Search</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="subtle">Search legal and related records in English, Roman Urdu or Urdu.</div>',
        unsafe_allow_html=True,
    )
    st.write("")

    for turn_index, turn in enumerate(st.session_state["transcript"]):
        with st.chat_message("user"):
            st.markdown(turn["query"])
        with st.chat_message("assistant"):
            if turn["response"].get("action") == "error":
                st.error(turn["response"].get("message", "Search failed."))
            else:
                _render_snapshot(turn["response"], turn_index, user["username"])

    prompt = st.chat_input("Ask anything about LMS records...")
    if prompt:
        cleaned = prompt.strip()
        if not cleaned:
            st.warning("Please enter a search query.")
            return
        transcript = st.session_state["transcript"]
        if not st.session_state.get("chat_id"):
            st.session_state["chat_id"] = create_chat(user["username"])
        transcript.append({"query": cleaned, "response": {"action": "pending"}})
        try:
            record_query(user["username"], cleaned)
            previous = transcript[-2] if len(transcript) > 1 else None
            is_clarification = bool(
                previous and previous.get("response", {}).get("action") == "clarify"
            )
            clarification_context = None
            clarification_response = None
            with st.spinner("Understanding your request and searching LMS records..."):
                if is_clarification:
                    clarification_context, clarification_response = (
                        extend_clarification_context(previous, cleaned)
                    )
                    original_query = clarification_context["original_query"]
                    entity_hints = mentioned_entity_types(clarification_response)
                    if is_missing_value_request(original_query):
                        all_entity_answers = {
                            "all", "all entities", "all four", "all 4",
                            "sab", "sabhi", "saary", "chaaron",
                        }
                        if any(
                            answer.casefold().strip() in all_entity_answers
                            for answer in clarification_context["answers"]
                        ):
                            entity_hints = {"advocate", "case", "case_proceeding", "direction_case"}
                        selected_entity = entity_hints or None
                    else:
                        selected_entity = (
                            next(iter(entity_hints)) if len(entity_hints) == 1 else None
                        )
                    execution = run_search(
                        original_query,
                        show_llm_metrics=True,
                        clarified_entity=selected_entity,
                        clarification_response=clarification_response,
                        data_access=data_access,
                    )
                else:
                    execution = run_search(
                        cleaned,
                        show_llm_metrics=True,
                        data_access=data_access,
                    )
                if execution.action == "search" and execution.plan is not None:
                    plans = st.session_state.setdefault("search_plans", {})
                    plans[(st.session_state["chat_id"], len(transcript) - 1)] = (
                        execution.plan
                    )
                if execution.action == "clarify":
                    if clarification_context is None:
                        clarification_context = {
                            "original_query": cleaned,
                            "answers": [],
                        }
                    transcript[-1]["response"] = _execution_snapshot(
                        execution,
                        clarification_context=clarification_context,
                    )
                else:
                    transcript[-1]["response"] = _execution_snapshot(execution)
            st.session_state["transcript"] = transcript
            save_chat(user["username"], st.session_state["chat_id"], transcript)
        except (
            httpx.HTTPError,
            ValidationError,
            SQLAlchemyError,
            ValueError,
            TypeError,
        ) as error:
            transcript[-1]["response"] = {"action": "error", "message": safe_user_error_message(error)}
            st.session_state["transcript"] = transcript
            save_chat(user["username"], st.session_state["chat_id"], transcript)
        st.rerun()


if __name__ == "__main__":
    main()
