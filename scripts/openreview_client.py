"""Helpers for fetch_threads.py: a rate-limited OpenReview client and crash-safe jsonl caches.

Every request is paced (at least min_interval seconds apart), slowed down after a 429 and stopped on a bot challenge.
Credentials (OPENREVIEW_USERNAME, OPENREVIEW_PASSWORD) are read from the environment or from .env in the repo root.
"""

import json
import os
import random
import sys
import threading
import time

import requests
from requests.adapters import HTTPAdapter

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASEURL = "https://api2.openreview.net"

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
COOLDOWNS = [5 * 60, 10 * 60, 20 * 60, 40 * 60]  # seconds, after the client's own retries fail
MAX_SLOWDOWN = 16.0


class RateLimitAbort(Exception):
    """Raised when OpenReview keeps refusing requests; progress is cached, rerun later."""


class ChallengeAbort(Exception):
    """Raised when OpenReview answers with a bot challenge; do not retry automatically."""


class Throttle:
    """Pacing state shared by all adapters of a session."""

    def __init__(self, min_interval=1.0, jitter=0.25):
        self.min_interval = min_interval
        self.jitter = jitter
        self.slowdown = 1.0
        self.last_request = 0.0
        self.last_status = None
        self.n_requests = 0
        self.lock = threading.Lock()

    def wait(self):
        interval = self.min_interval * self.slowdown + random.uniform(0, self.jitter)
        remaining = self.last_request + interval - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)

    def record(self, status):
        self.last_request = time.monotonic()
        self.n_requests += 1
        self.last_status = status
        if status == 429:
            self.slowdown = min(self.slowdown * 2, MAX_SLOWDOWN)
            print(f"  rate limited (429) - slowing down to one request per "
                  f"{self.min_interval * self.slowdown:.1f}s")
        elif status is not None and status < 400 and self.slowdown > 1.0:
            self.slowdown = max(1.0, self.slowdown * 0.98)


class ThrottledAdapter(HTTPAdapter):
    """HTTPAdapter that waits for the shared Throttle before every request."""

    def __init__(self, throttle, **kwargs):
        super().__init__(**kwargs)
        self.throttle = throttle

    def send(self, request, **kwargs):
        with self.throttle.lock:
            self.throttle.wait()
            response = None
            try:
                response = super().send(request, **kwargs)
            finally:
                self.throttle.record(response.status_code if response is not None else None)
        if response.status_code == 403 and "Challenge" in response.text:
            raise ChallengeAbort(
                "OpenReview answered with a bot challenge (403 ChallengeRequiredError). "
                "Stopping without retrying. Check that you are logged in, wait a while and "
                "rerun - progress so far is cached.")
        return response


def install_throttle(session, min_interval=1.0):
    """Replace every adapter on the session with a throttled one that keeps its retry policy."""
    throttle = Throttle(min_interval)
    for prefix, adapter in list(session.adapters.items()):
        session.mount(prefix, ThrottledAdapter(throttle, max_retries=adapter.max_retries))
    session.throttle = throttle
    return throttle


def load_dotenv(path=os.path.join(REPO_DIR, ".env")):
    """Minimal .env loader; existing environment variables take precedence."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if value.strip():
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def get_client(min_interval=1.0):
    """Log in to OpenReview and return a client whose requests are all throttled."""
    load_dotenv()
    username = os.environ.get("OPENREVIEW_USERNAME")
    password = os.environ.get("OPENREVIEW_PASSWORD")
    if not username or not password:
        sys.exit("Set OPENREVIEW_USERNAME and OPENREVIEW_PASSWORD in .env or the environment.")
    try:
        import openreview
    except ImportError:
        sys.exit("openreview-py is required: pip install openreview-py")
    client = openreview.api.OpenReviewClient(
        baseurl=BASEURL, username=username, password=password)
    install_throttle(client.session, min_interval)
    return client


def is_transient(exc, throttle):
    """True if an exception looks like rate limiting / server trouble rather than a real error."""
    if isinstance(exc, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
        return True
    return throttle is not None and throttle.last_status in RETRYABLE_STATUS


def call_api(client, fn, *args, **kwargs):
    """Call a client method, cooling down for minutes when OpenReview keeps refusing."""
    throttle = getattr(client.session, "throttle", None)
    last = None
    for attempt, cooldown in enumerate([0] + COOLDOWNS):
        if cooldown:
            print(f"  OpenReview keeps refusing requests ({last}) - cooling down for "
                  f"{cooldown // 60} min (cool-down {attempt}/{len(COOLDOWNS)})")
            time.sleep(cooldown)
        try:
            return fn(*args, **kwargs)
        except ChallengeAbort:
            raise
        except Exception as exc:
            if not is_transient(exc, throttle):
                raise
            last = exc
    raise RateLimitAbort(f"giving up after {len(COOLDOWNS)} cool-downs: {last}")


def load_jsonl(path):
    """Read a jsonl cache, removing a last line that was cut off mid-write."""
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        data = f.read()
    end = data.rfind(b"\n") + 1
    if end < len(data):
        print(f"{os.path.basename(path)}: removing a partially written last line "
              f"({len(data) - end} bytes); it will be fetched again")
        with open(path, "rb+") as f:
            f.truncate(end)
        data = data[:end]
    records = []
    for i, line in enumerate(data.splitlines(), 1):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}: corrupt line {i} ({e})") from e
    return records


class JsonlAppender:
    """Append records to a jsonl file, flushing and fsyncing after every record."""

    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8")

    def write(self, record):
        self.f.write(json.dumps(record) + "\n")
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
