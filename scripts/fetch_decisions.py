"""Get the decisions of all ICLR 2026 submissions from Paper Copilot.

Writes data/decisions_papercopilot.csv. The ICLR 2026 list of Paper Copilot (github.com/papercopilot/paperlists, ~90 MB),
in the version used for the paper (commit ea8aa3f, May 2026), is downloaded once to data/iclr2026_papercopilot.json.

Usage:
    python scripts/fetch_decisions.py
"""

import json
import os
import subprocess

import pandas as pd
import requests

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DECISIONS_CSV = os.path.join(DATA_DIR, "decisions_papercopilot.csv")
PAPERCOPILOT_URL = ("https://media.githubusercontent.com/media/papercopilot/paperlists/"
                    "ea8aa3f12cc3c602fcd1481d933fa7331897b566/iclr/iclr2026.json")
PAPERCOPILOT_CACHE = os.path.join(DATA_DIR, "iclr2026_papercopilot.json")

ACCEPTED_DECISIONS = {"Oral", "Poster"}


def normalize_decision(status):
    """Map a Paper Copilot status (e.g. 'Reject', 'ICLR 2026 ConditionalPoster') to a decision."""
    s = status.lower()
    for keyword, decision in [("oral", "Oral"), ("poster", "Poster"), ("desk", "Desk Rejected"), ("withdraw", "Withdrawn"),
                              ("reject", "Reject")]:
        if keyword in s:
            return decision
    return "Unknown"


def download_papercopilot():
    """Download the Paper Copilot list of ICLR 2026, unless it is already there."""
    if os.path.exists(PAPERCOPILOT_CACHE):
        return
    print(f"Downloading the Paper Copilot list of ICLR 2026 (~90 MB) to {PAPERCOPILOT_CACHE} ...")
    tmp = PAPERCOPILOT_CACHE + ".part"
    try:
        with requests.get(PAPERCOPILOT_URL, stream=True, timeout=300) as response:
            response.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in response.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
    except requests.RequestException as e:
        print(f"Download with requests failed ({type(e).__name__}: {e}), retrying with curl ...")
        subprocess.run(["curl", "-sL", "-C", "-", "--retry", "10", "--retry-all-errors", PAPERCOPILOT_URL, "-o", tmp], check=True)
    os.replace(tmp, PAPERCOPILOT_CACHE)


def main():
    download_papercopilot()
    with open(PAPERCOPILOT_CACHE) as f:
        papers = json.load(f)

    decisions = pd.DataFrame(
        {"submission_id": paper["id"], "title": paper["title"], "decision": normalize_decision(paper["status"])}
        for paper in papers
    ).drop_duplicates(subset="submission_id")
    decisions["accepted"] = decisions["decision"].isin(ACCEPTED_DECISIONS)
    decisions.to_csv(DECISIONS_CSV, index=False)

    print(f"Wrote {len(decisions)} submissions to {DECISIONS_CSV}")
    print(decisions["decision"].value_counts().to_string())


if __name__ == "__main__":
    main()
