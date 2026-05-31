import json
import os


def get_cookie_path(plugin_name: str) -> str:
    """Get the cookie file path for a plugin: res/cookies_<name>.json"""
    res_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "res",
    )
    return os.path.join(res_dir, f"cookies_{plugin_name}.json")


def save_cookies(cookies: list, filepath: str) -> None:
    """Save cookies list to a JSON file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(cookies, f)


def load_cookies(filepath: str) -> list | None:
    """Load cookies from a JSON file. Returns None if missing or invalid."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return None
        return data
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def clear_cookies(filepath: str) -> None:
    """Delete the cookie file if it exists."""
    if os.path.exists(filepath):
        os.remove(filepath)
