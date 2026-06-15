"""
SQLite in-memory test for EnergonReport database storage.

Tests the SQLAlchemy model and repository without requiring a live PostgreSQL
connection. Run with:

    python scripts/test_energon_db.py
"""

import sys
from datetime import datetime
from pathlib import Path

# Allow imports from the project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# ---------------------------------------------------------------------------
# SQLite engine — no setup required, runs entirely in memory
# ---------------------------------------------------------------------------
engine = create_engine("sqlite:///:memory:", echo=False)

# SQLite does not enforce CHECK constraints by default; enable them
@event.listens_for(engine, "connect")
def enable_sqlite_check_constraints(dbapi_connection, _):
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


Session = sessionmaker(bind=engine)
db = Session()

from app.storage.energon_report_repository import (  # noqa: E402
    EnergonReportRepository,
    generate_energon_report_id,
)

# ---------------------------------------------------------------------------
# Create the energon_reports table in SQLite
# JSONB is PostgreSQL-only — teach SQLite's compiler to treat it as JSON
# Only create energon_reports, not the entire models.py (other tables use ARRAY etc.)
# ---------------------------------------------------------------------------
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler  # noqa: E402
SQLiteTypeCompiler.visit_JSONB = SQLiteTypeCompiler.visit_JSON

from app.storage.models import Base, EnergonReport  # noqa: E402
Base.metadata.create_all(engine, tables=[EnergonReport.__table__])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
PASS = "\033[92m PASS\033[0m"
FAIL = "\033[91m FAIL\033[0m"

def check(label: str, condition: bool) -> None:
    print(f"  {'✓' if condition else '✗'}{PASS if condition else FAIL}  {label}")
    if not condition:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Test 1: generate_energon_report_id format
# ---------------------------------------------------------------------------
print("\n[1] generate_energon_report_id")
report_id = generate_energon_report_id()
parts = report_id.split("-")
check("returns 3 dash-separated parts",      len(parts) == 3)
check("first part is 8 digits (YYYYMMDD)",   len(parts[0]) == 8 and parts[0].isdigit())
check("second part is 6 digits (HHMMSS)",    len(parts[1]) == 6 and parts[1].isdigit())
check("third part is 9 hex chars",           len(parts[2]) == 9)
check("total length is exactly 25",          len(report_id) == 25)


# ---------------------------------------------------------------------------
# Test 2: create_report inserts a row with status=None
# ---------------------------------------------------------------------------
print("\n[2] create_report")
repo = EnergonReportRepository(db)
report = repo.create_report(
    energon_report_id=report_id,
    user_id="zeya@example.com",
    country="Indonesia",
    vertical="Transport",
    product_offering="PremiumRide",
    analysis_start_date="2026-02-01",
    analysis_end_date="2026-02-28",
)
check("returns EnergonReport instance",          isinstance(report, EnergonReport))
check("energon_report_id matches",               report.energon_report_id == report_id)
check("user_id matches",                         report.user_id == "zeya@example.com")
check("status is None (in progress)",            report.report_generation_status is None)
check("report_html is empty string",             report.report_html == "")
check("report_data is empty dict",               report.report_data == {})
check("access_count is 0",                       report.access_count == 0)
check("start timestamp is set",                  report.report_generation_start_timestamp_utc is not None)


# ---------------------------------------------------------------------------
# Test 3: get_by_id retrieves the row
# ---------------------------------------------------------------------------
print("\n[3] get_by_id")
fetched = repo.get_by_id(report_id)
check("returns the report",                      fetched is not None)
check("energon_report_id matches",               fetched.energon_report_id == report_id)

missing = repo.get_by_id("00000000-000000-00000000")
check("returns None for unknown id",             missing is None)


# ---------------------------------------------------------------------------
# Test 4: mark_complete with status='success'
# ---------------------------------------------------------------------------
print("\n[4] mark_complete — success")
sample_html = "<html><body>Report content</body></html>"
sample_data = {"country": "Indonesia", "quadrants": {"Amplify": {"count": 5}}}
sample_llm  = {"total_input_tokens": 12000, "total_output_tokens": 2400}

result = repo.mark_complete(
    report_id,
    status="success",
    report_html=sample_html,
    report_data=sample_data,
    llm_usage=sample_llm,
)
check("returns True",                            result is True)

updated = repo.get_by_id(report_id)
check("status is 'success'",                     updated.report_generation_status == "success")
check("report_html is written",                  updated.report_html == sample_html)
check("report_data is written",                  updated.report_data == sample_data)
check("end timestamp is set",                    updated.report_generation_end_timestamp_utc is not None)
check("end timestamp >= start timestamp",
      updated.report_generation_end_timestamp_utc >= updated.report_generation_start_timestamp_utc)


# ---------------------------------------------------------------------------
# Test 5: mark_complete with status='failure'
# ---------------------------------------------------------------------------
print("\n[5] mark_complete — failure")
failure_id = generate_energon_report_id()
repo.create_report(
    energon_report_id=failure_id,
    user_id="marcos@example.com",
    country="Philippines",
    vertical="Digital Goods",
    product_offering="Billpay",
    analysis_start_date="2026-03-01",
    analysis_end_date="2026-03-31",
)
repo.mark_complete(failure_id, status="failure")
failed = repo.get_by_id(failure_id)
check("status is 'failure'",                     failed.report_generation_status == "failure")
check("report_html remains empty on failure",    failed.report_html == "")
check("report_data remains empty on failure",    failed.report_data == {})


# ---------------------------------------------------------------------------
# Test 6: increment_access_count
# ---------------------------------------------------------------------------
print("\n[6] increment_access_count")
initial_count = updated.access_count
repo.increment_access_count(report_id)
refreshed = repo.get_by_id(report_id)
check("access_count incremented by 1",           refreshed.access_count == initial_count + 1)
check("last_accessed_at is updated",             refreshed.last_accessed_at is not None)


# ---------------------------------------------------------------------------
# Test 7: mark_complete returns False for unknown id
# ---------------------------------------------------------------------------
print("\n[7] mark_complete — unknown id")
result = repo.mark_complete("99999999-999999-99999999", status="success")
check("returns False for unknown id",            result is False)


# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
print("\n\033[92mAll tests passed.\033[0m\n")
db.close()
