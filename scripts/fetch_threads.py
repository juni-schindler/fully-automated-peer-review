"""Download all ICLR 2026 submissions with their replies (reviews, comments, decisions, ...) from OpenReview.

Writes data/openreview_replies.jsonl (one line per submission). The download is throttled and resumable: rerun the script
to continue. Needs an OpenReview account: OPENREVIEW_USERNAME and OPENREVIEW_PASSWORD in .env or the environment.

Usage:
    python scripts/fetch_threads.py [--min-interval 1.0] [--refresh]
"""

import argparse
import os
import sys
import time

from openreview_client import ChallengeAbort, JsonlAppender, RateLimitAbort, call_api, get_client, load_jsonl

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_CACHE = os.path.join(REPO_DIR, "data", "openreview_replies.jsonl")

SUBMISSION_INVITATION = "ICLR.cc/2026/Conference/-/Submission"
PAGE_SIZE = 50  # submissions per request; each comes with all its replies


def submission_record(note, position):
    """Cache record for one submission; position is its index in the number-sorted listing."""
    return {
        "submission_id": note.id,
        "submission_number": note.number,
        "position": position,
        "replies": (note.details or {}).get("replies", []),
    }


def download_listing(client, have, offset, out):
    """Page through all submissions, starting at listing position `offset`."""
    _, total = call_api(client, client.get_notes, invitation=SUBMISSION_INVITATION, limit=1, with_count=True)
    if offset >= total:
        print(f"Submission listing complete ({total} submissions)")
        return
    n_pages = -(-(total - offset) // PAGE_SIZE)
    print(f"OpenReview lists {total} submissions; resuming at position {offset} ({n_pages} pages to fetch)")
    start = time.monotonic()
    for page in range(1, n_pages + 1):
        notes = call_api(client, client.get_notes, invitation=SUBMISSION_INVITATION, details="replies", sort="number:asc",
                         limit=PAGE_SIZE, offset=offset)
        if not notes:
            break
        for i, note in enumerate(notes):
            if note.id not in have:
                out.write(submission_record(note, offset + i))
                have.add(note.id)
        offset += len(notes)
        if page % 10 == 0 or page == n_pages:
            eta = (time.monotonic() - start) / page * (n_pages - page)
            print(f"  page {page}/{n_pages}: {len(have)} submissions cached, ~{eta / 60:.0f} min left")


def download_replies(client):
    """Download all submissions with their replies, resuming after the last cached one."""
    cached = load_jsonl(RAW_CACHE)
    have = {r["submission_id"] for r in cached}
    offset = max((r["position"] for r in cached), default=-1) + 1
    del cached
    print(f"{len(have)} submissions already cached in {RAW_CACHE}")
    with JsonlAppender(RAW_CACHE) as out:
        download_listing(client, have, offset, out)
    print(f"Download finished after {client.session.throttle.n_requests} requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-interval", type=float, default=1.0, help="minimum seconds between API requests (default 1.0)")
    parser.add_argument("--refresh", action="store_true", help="move the cache to .bak and download everything again")
    args = parser.parse_args()

    if args.refresh and os.path.exists(RAW_CACHE):
        os.replace(RAW_CACHE, RAW_CACHE + ".bak")
        print(f"Moved {RAW_CACHE} to {RAW_CACHE}.bak")
    client = get_client(args.min_interval)
    try:
        download_replies(client)
    except (RateLimitAbort, ChallengeAbort, KeyboardInterrupt) as e:
        n_cached = len(load_jsonl(RAW_CACHE))
        sys.exit(f"\nStopped ({type(e).__name__}: {e}). {n_cached} submissions are cached; "
                 f"rerun the script to continue where it left off.")
    print(f"{len(load_jsonl(RAW_CACHE))} submissions cached in {RAW_CACHE}")


if __name__ == "__main__":
    main()
