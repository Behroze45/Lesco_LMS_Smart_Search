"""Keep unit tests isolated from the developer or live Oracle database."""

import os

# SQLite is an in-memory test double only; application environments require Oracle.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_TYPE"] = "sqlite"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
