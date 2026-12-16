# Dashboard UI smoke testing

This test checks the real Streamlit dashboard in a browser. It is separate from the
unit-test suite and exercises login, the chat input, the search request, and result
rendering. It deliberately does not print business rows or personal data.

## Start the dashboard

In the project directory, use CMD window 1:

~~~cmd
uv run streamlit run app/ui/dashboard.py
~~~

Keep the dashboard running at `http://localhost:8501`.

## Install the browser once

Use CMD window 2:

~~~cmd
uv run --with playwright python -m playwright install chromium
~~~

## Run the dashboard smoke test

~~~cmd
uv run --with playwright python -m scripts.test_dashboard_ui
~~~

The script uses the dashboard's development demo login by default. If the demo
credentials have been changed, set `LESCO_SMART_SEARCH_USERNAME` and
`LESCO_SMART_SEARCH_PASSWORD` in the terminal before running the script. The
password is read from the environment and is not printed.

The default query is `advocates ki list dikhao`. To test a deeper filter combination:

~~~cmd
uv run --with playwright python -m scripts.test_dashboard_ui --query "advocates dikhao jin ki appointment date 1 January 2025 ke baad hai aur expiry date 31 December 2026 se pehle hai, name aur appointment date show kro"
~~~

The script reports only the response category and aggregate UI metrics. It never
prints result rows, names, CNICs, contact details, or other business data.

## Advocate Panel parity checks

Run the same logical filters in the original LMS Advocate Details page and the
Smart Search dashboard. Compare the original LMS total count with the dashboard's
returned count, then inspect the visible output columns and a small authorized
sample locally. Do not paste personal or sensitive row values into chat.

| Test | Filter/query intent | What to verify |
|---|---|---|
| A1 | All advocates | Baseline count, default limit, returned columns |
| A2 | Advocate Type filter | Filter semantics and count, using an option actually present in the original LMS |
| A3 | Appointment Date from/to | Inclusive date boundaries and NULL behavior |
| A4 | Expiry Date from/to + Appointment Date from/to | Multiple date filters combine with AND |
| A5 | Name contains a partial term + Advocate Type | Text matching and combined filters |
| A6 | Ask for name, type, appointment date, expiry date, file number | Requested display columns and field permissions |
| A7 | Ask for allocated cases and advocate details | Only the approved Case → Advocate relationship is used |

Sensitive UI fields (contact, email, CNIC, NTN, bank/account details and documents)
must not be exposed merely because they exist in the original UI. Their sensitivity,
authorization, masking and display policy must be reviewed separately. This does not
reduce the goal of full coverage for approved original-LMS display fields.

## Exit codes

- `0`: dashboard rendered search results or a successful empty result.
- `1`: dashboard unavailable or the browser test timed out.
- `2`: dashboard rendered a clarification, rejected query, application error, or
  response that the smoke test could not classify. The browser flow completed, but
  the requested search was not confirmed.

This smoke test is not report-parity certification. A module is accepted only after
field mapping, aggregate counts, row-level spot checks, pagination, sorting, and
report-specific semantics have also been verified against the original LMS.
