import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import httpx
import pandas as pd
import streamlit as st
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess
from app.search.clarification import extend_clarification_context
from app.search.entity_intent import mentioned_entity_types
from app.search.service import is_missing_value_request, run_search
from app.security.authentication import authenticate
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
    :root { --green:#087A49; --dark:#174F3A; --mint:#EAF4EE; --border:#DCE8E1; }
    .stApp { background:#F7FAF8; color:#183B2D; font-size:1.05rem; }
    [data-testid="stMarkdownContainer"] p, [data-testid="stChatMessage"] p { font-size:1.05rem; line-height:1.65; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] { font-size:1rem; }
    [data-testid="stSidebar"] button { font-size:.96rem; min-height:2.55rem; }
    [data-testid="stPopover"] button { opacity:.45; transition:opacity .15s ease; }
    [data-testid="stPopover"] button:hover { opacity:1; }
    [data-testid="stChatMessage"] { padding-top:.65rem; padding-bottom:.65rem; }
    [data-testid="stSidebar"] { background:#EDF6F1; border-right:1px solid var(--border); }
    .brand { color:var(--green); font-size:.76rem; font-weight:800; letter-spacing:.13em; }
    .main-title { color:var(--dark); font-size:2rem; font-weight:760; margin:.2rem 0; }
    .subtle { color:#64776D; font-size:.9rem; }
    div[data-testid="stMetric"] { background:white; border:1px solid var(--border); border-radius:11px; padding:.45rem .7rem; }
    div[data-testid="stMetricLabel"] { font-size:.75rem; }
    div[data-testid="stMetricValue"] { font-size:1.35rem; }
    div[data-testid="stChatInput"] textarea { border-radius:28px !important; min-height:52px !important; }
    div[data-testid="stChatInput"] { padding-top:.4rem; }
    div[data-testid="stDataFrame"] { border:1px solid var(--border); border-radius:10px; overflow:hidden; font-size:1rem; }
    div[data-testid="stDataFrame"] [role="grid"] { font-size:1rem !important; }\n    div[data-testid="stDataFrame"] [role="columnheader"] { font-size:1rem !important; font-weight:700; }
    div.stButton > button { border-radius:10px; }
    hr { border-color:var(--border); }
    </style>
    """,
    unsafe_allow_html=True,
)


def _login_screen():
    st.markdown('<div class="brand">LESCO · IT DIRECTORATE</div>', unsafe_allow_html=True)
    st.markdown('<div class="main-title">Smart Search</div>', unsafe_allow_html=True)
    st.caption("Sign in to access the Legal Management System search workspace.")
    with st.form("login_form"):
        username = st.text_input("Username", placeholder="Enter username")
        password = st.text_input("Password", type="password", placeholder="Enter password")
        submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
    if submitted:
        user = authenticate(username, password)
        if user:
            st.session_state["user"] = user
            st.session_state["chat_id"] = None
            st.session_state["transcript"] = []
            st.rerun()
        st.error("Invalid username or password.")
    st.caption("Development demo accounts: admin / admin123 · employee / employee123")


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


def _render_snapshot(snapshot, turn_index):
    action = snapshot.get("action")
    if action == "search":
        tables = snapshot.get("tables", [])
        total = sum(len(table.get("rows", [])) for table in tables)
        if tables and total == 0:
            st.info("No records found.")
            timing = snapshot.get("elapsed")
            if timing is not None:
                st.caption(f"Completed in {timing:.2f} seconds.")
            return
        metrics = st.columns(2)
        metrics[0].metric("Result sets", len(tables))
        metrics[1].metric("Records returned", total)
        explanation = snapshot.get("explanation")
        if explanation:
            st.caption("AI interpretation")
            st.info(explanation)
        for index, table in enumerate(tables, start=1):
            rows = table.get("rows", [])
            st.markdown(f"**{index}. {table.get('title', 'Search results')}** · {len(rows)} records")
            if rows:
                frame = pd.DataFrame(rows, columns=table.get("columns", []))
                frame = frame.fillna("—").replace(to_replace=r"^\s*$", value="—", regex=True)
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
                    st.caption(
                        f"Page {current_page} of {page_count} · "
                        f"Showing {(current_page - 1) * page_size + 1}–"
                        f"{min(current_page * page_size, len(frame))} of {len(frame)} records"
                    )
                with next_col:
                    if st.button("→", key=f"{page_key}_next", disabled=current_page >= page_count, width="stretch"):
                        st.session_state[page_key] = current_page + 1
                        st.rerun()
                with last_col:
                    if st.button("Last", key=f"{page_key}_last", disabled=current_page >= page_count, width="stretch"):
                        st.session_state[page_key] = page_count
                        st.rerun()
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
                export_col, copy_col = st.columns(2)
                with export_col:
                    st.download_button(
                        "Download CSV",
                        frame.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"lesco_search_results_{index}.csv",
                        mime="text/csv",
                        key=f"csv_{st.session_state.get('chat_id')}_{turn_index}_{index}",
                        width="stretch",
                    )
                with copy_col:
                    st.download_button(
                        "Download Excel-compatible TSV",
                        frame.to_csv(index=False, sep="\t").encode("utf-8-sig"),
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
                        value=frame.to_csv(index=False, sep="\t"),
                        height=min(420, max(140, 28 * (len(frame) + 1))),
                        key=f"copy_table_{st.session_state.get('chat_id')}_{turn_index}_{index}",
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
        st.caption("Chats automatically expire 2 hours after the latest activity.")
        if user["role"] == "admin":
            with st.expander("Admin · Query audit"):
                audit_rows = recent_audit()
                st.caption("Permanent query log. Search results are not stored here.")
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
                _render_snapshot(turn["response"], turn_index)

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
        record_query(user["username"], cleaned)
        try:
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
                            entity_hints = (
                                {"advocate", "case", "case_proceeding", "direction_case"}
                                if settings.database_type == "oracle"
                                else {"advocate", "consumer", "case"}
                            )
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
            transcript[-1]["response"] = {"action": "error", "message": str(error)}
            st.session_state["transcript"] = transcript
            save_chat(user["username"], st.session_state["chat_id"], transcript)
        st.rerun()


if __name__ == "__main__":
    main()
