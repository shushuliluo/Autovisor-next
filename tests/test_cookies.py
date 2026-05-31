import json
import os
import tempfile
import pytest
from autovisor.utils.cookies import save_cookies, load_cookies, clear_cookies, get_cookie_path


SAMPLE_COOKIES = [
    {"name": "session", "value": "abc123", "domain": ".example.com"},
    {"name": "token", "value": "xyz789", "domain": ".example.com"},
]


def test_save_and_load_cookies_roundtrip():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        path = f.name
    try:
        save_cookies(SAMPLE_COOKIES, path)
        loaded = load_cookies(path)
        assert loaded == SAMPLE_COOKIES
    finally:
        os.unlink(path)


def test_load_cookies_missing_file_returns_none():
    result = load_cookies("/nonexistent/path/cookies.json")
    assert result is None


def test_load_cookies_invalid_json_returns_none():
    with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
        f.write("not valid json{{{")
        path = f.name
    try:
        result = load_cookies(path)
        assert result is None
    finally:
        os.unlink(path)


def test_clear_cookies_removes_file():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        path = f.name
    save_cookies(SAMPLE_COOKIES, path)
    assert os.path.exists(path)
    clear_cookies(path)
    assert not os.path.exists(path)


def test_clear_cookies_nonexistent_does_not_raise():
    clear_cookies("/nonexistent/path/cookies.json")


def test_get_cookie_path():
    result = get_cookie_path("zhihuishu")
    expected_suffix = f"res{os.sep}cookies_zhihuishu.json"
    assert result.endswith(expected_suffix), f"Expected path to end with {expected_suffix!r}, got {result!r}"


def test_save_cookies_creates_parent_directory():
    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "subdir", "cookies.json")
        save_cookies(SAMPLE_COOKIES, path)
        assert os.path.isfile(path)
