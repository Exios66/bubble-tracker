"""Download vendor payloads and write one content-addressed snapshot."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from bubble.ledger import sha256_bytes

RETRYABLE = {429, 500, 502, 503, 504}

YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}
TREASURY_HEADERS = {"User-Agent": "Mozilla/5.0"}
# CNN answers 418 to a bare client. A browser user agent and the page referer
# are what the public chart page sends.
CNN_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
    "Referer": "https://edition.cnn.com/markets/fear-and-greed",
}


def fetch_bytes(
    url: str,
    *,
    headers: dict[str, str],
    timeout: float = 60,
    retries: int = 5,
    pause=time.sleep,
    opener=None,
) -> bytes:
    """GET `url`. 429, 5xx, timeouts and dropped connections are retried. Other HTTP errors raise."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            if opener is not None:
                return opener(url, headers, timeout)
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in RETRYABLE or attempt == retries:
                raise
            pause(2**attempt)
        except (OSError, http.client.HTTPException) as exc:
            # URLError is an OSError, and so are a timeout and a reset while the body is read.
            last = exc
            if attempt == retries:
                raise
            pause(2**attempt)
    raise RuntimeError(f"fetch failed: {url}") from last


def write_snapshot(
    dest: Path,
    files: list[tuple[str, str, bytes]],
    meta: dict,
) -> None:
    """Write raw files and a manifest of their sha256. `files` is (relative path, url, bytes)."""
    entries = []
    for relative, url, payload in files:
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        entries.append(
            {
                "path": relative,
                "url": url,
                "sha256": sha256_bytes(payload),
                "bytes": len(payload),
            }
        )
    body = {**meta, "files": entries}
    (dest / "manifest.json").write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")


def snapshot_id(pulled_at: datetime) -> str:
    if pulled_at.tzinfo is None:
        raise ValueError("pulled_at must be timezone-aware")
    return pulled_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
