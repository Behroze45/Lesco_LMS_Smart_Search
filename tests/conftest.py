"""Keep the unit-test process isolated from the developer's configured database.

The .env file may point at the Oracle LMS test database for explicit metadata
validation. Unit tests exercise the SQLite development adapter and must never
initialize a live Oracle connection during test collection.
"""

import os


os.environ["DATABASE_TYPE"] = "sqlite"
os.environ["DATABASE_URL"] = "sqlite:///./data/lesco_smart_search.db"
