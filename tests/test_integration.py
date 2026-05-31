"""End-to-end smoke tests that verify the system wires together correctly."""

import os
import sys
import tempfile
import pytest


def test_plugin_discovery_finds_zhihuishu():
    """Verify the zhihuishu plugin is discoverable."""
    from autovisor.core.engine import discover_plugins
    plugins = discover_plugins()
    names = [p.name for p in plugins]
    assert "zhihuishu" in names, f"Expected zhihuishu plugin, found: {names}"


def test_zhihuishu_plugin_matches_valid_url():
    from autovisor.plugins.zhihuishu import ZhihuishuPlugin
    assert ZhihuishuPlugin.match(
        "https://studyvideoh5.zhihuishu.com/student/course/12345"
    ) is True


def test_config_loading_roundtrip():
    """Verify a valid TOML config can be loaded correctly."""
    config_content = """\
[browser]
channel = "edge"
executable_path = ""
headless = false

[course]
urls = ["https://studyvideoh5.zhihuishu.com/course/test"]
limit_max_time = 30
sound_off = true

[plugins.zhihuishu]
username = ""
password = ""
limit_speed = 1.0
enable_auto_captcha = false
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".toml", delete=False) as f:
        f.write(config_content)
        tmp_path = f.name

    try:
        from autovisor.core.config import Config
        config = Config(tmp_path)
        assert config.browser["channel"] == "edge"
        assert len(config.urls) == 1
        assert config.limit_max_time == 30
    finally:
        os.unlink(tmp_path)
