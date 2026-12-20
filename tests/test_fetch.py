import urllib.error

import pytest

from bubble.snapshot import fetch_bytes


def test_retries_a_429_then_returns_the_body():
    calls = {"n": 0}

    def opener(url, headers, timeout):
        del headers, timeout
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(url, 429, "busy", hdrs=None, fp=None)
        return b"ok"

    pauses: list[int] = []
    body = fetch_bytes(
        "http://example.test",
        headers={},
        opener=opener,
        pause=pauses.append,
        retries=2,
    )
    assert body == b"ok"
    assert pauses == [1]


def test_a_404_is_not_retried():
    def opener(url, headers, timeout):
        del headers, timeout
        raise urllib.error.HTTPError(url, 404, "missing", hdrs=None, fp=None)

    with pytest.raises(urllib.error.HTTPError):
        fetch_bytes(
            "http://example.test",
            headers={},
            opener=opener,
            pause=lambda _seconds: pytest.fail("should not pause"),
            retries=3,
        )
