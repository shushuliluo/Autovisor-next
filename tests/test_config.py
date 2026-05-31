import os
import tempfile
import pytest
from autovisor.core.config import Config

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def test_load_browser_config():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.browser["channel"] == "chrome"
    assert config.browser["executable_path"] == ""
    assert config.browser["headless"] is False


def test_load_course_config():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.course["limit_max_time"] == 30
    assert config.course["sound_off"] is True
    assert len(config.course["urls"]) == 2


def test_load_plugin_options():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    zh_options = config.plugin_options.get("zhihuishu", {})
    assert zh_options["username"] == "testuser"
    assert zh_options["password"] == "testpass"
    assert zh_options["limit_speed"] == 1.5


def test_course_urls_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    urls = config.urls
    assert len(urls) == 2
    assert urls[0] == "https://studyvideoh5.zhihuishu.com/course/12345"


def test_limit_max_time_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.limit_max_time == 30


def test_sound_off_property():
    config = Config(os.path.join(FIXTURES_DIR, "sample_config.toml"))
    assert config.sound_off is True


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        Config("/nonexistent/config.toml")


def test_missing_optional_sections_defaults():
    minimal_toml = b'[browser]\nchannel = "chrome"\n'
    with tempfile.NamedTemporaryFile(mode="wb", delete=False, suffix=".toml") as f:
        f.write(minimal_toml)
        tmp_path = f.name

    try:
        config = Config(tmp_path)
        assert isinstance(config.browser, dict)
        assert isinstance(config.course, dict)
        assert isinstance(config.plugin_options, dict)
        assert config.course == {}
        assert config.plugin_options == {}
    finally:
        os.unlink(tmp_path)
