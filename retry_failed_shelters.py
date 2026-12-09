"""Retry only the shelters whose check failed in the last run.

Adopt-a-Pet sometimes rate-limits us near the end of a full
check, so a few shelters come back "could not open the page"
and nothing changes for them. This re-checks just those
shelters, using the same run_check code as the full check, so
a retry never touches a shelter that already checked fine:

    python3 retry_failed_shelters.py

It reads the failed shelter names from the shelter_checks table
(the rows from the most recent run) and checks only those.
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_shelters  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedpets.db")


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # The latest check row per shelter: failed ones are the retry set.
    rows = conn.execute(
        "SELECT shelter, note FROM shelter_checks"
        " WHERE (shelter, checked_at) IN ("
        "   SELECT shelter, MAX(checked_at) FROM shelter_checks"
        "   GROUP BY shelter)"
        " AND note LIKE '%check failed%'").fetchall()
    conn.close()
    failed_names = {r["shelter"] for r in rows}
    if not failed_names:
        print("No failed shelter checks to retry.")
        return
    wanted = [s for s in check_shelters.SHELTERS
              if s["name"] in failed_names]
    print("Retrying %d failed shelters:" % len(wanted))
    for s in wanted:
        print("  %s" % s["name"])
    check_shelters.SHELTERS = wanted
    result = check_shelters.run_check()
    print("Retry done.")
    print("New pets added:", result["added"])
    print("Pets updated:", result["updated"])
    print("Pets marked adopted:", ", ".join(result["adopted"]) or "none")
    if result["failed"]:
        print("Still failing:", ", ".join(result["failed"]))


if __name__ == "__main__":
    main()
