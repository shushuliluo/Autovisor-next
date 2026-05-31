import pytest
from autovisor.plugins.zhihuishu import ZhihuishuPlugin


def test_match_zhihuishu_urls():
    assert ZhihuishuPlugin.match("https://studyvideoh5.zhihuishu.com/course/123") is True
    assert ZhihuishuPlugin.match("https://hike.zhihuishu.com/course/456") is True
    assert ZhihuishuPlugin.match("https://fusioncourseh5.zhihuishu.com/course/789") is True
    assert ZhihuishuPlugin.match("https://wisdom-mooc.zhihuishu.com/study/index?recruitAndCourseId=123") is True


def test_match_rejects_other_domains():
    assert ZhihuishuPlugin.match("https://www.baidu.com") is False
    assert ZhihuishuPlugin.match("https://example.com") is False
    assert ZhihuishuPlugin.match("") is False


def test_plugin_name_and_login_url():
    plugin = ZhihuishuPlugin(config={})
    assert plugin.name == "zhihuishu"
    assert plugin.login_url == "https://passport.zhihuishu.com/login"


def test_plugin_stores_config():
    plugin = ZhihuishuPlugin(config={
        "username": "test",
        "password": "secret",
        "limit_speed": 1.5,
    })
    assert plugin.config["username"] == "test"
    assert plugin.config["limit_speed"] == 1.5


def test_get_background_tasks_returns_list():
    plugin = ZhihuishuPlugin(config={})
    tasks = plugin.get_background_tasks()
    assert isinstance(tasks, list)
    assert len(tasks) >= 2


def test_js_snippets_exist():
    from autovisor.plugins.zhihuishu import (
        REMOVE_PAUSE_JS,
        PLAY_VIDEO_JS,
        VOLUME_NONE_JS,
        CLOSE_QUES_JS,
    )
    assert "pause" in REMOVE_PAUSE_JS
    assert "play" in PLAY_VIDEO_JS
    assert "volume" in VOLUME_NONE_JS
    assert "keyboardevent" in CLOSE_QUES_JS.lower()


def test_is_wisdom_mooc_detection():
    """Verify the catalog's _is_wisdom_mooc property correctly identifies the variant."""
    from unittest.mock import Mock

    # Wisdom-mooc URL
    mock_page_wm = Mock()
    mock_page_wm.url = "https://wisdom-mooc.zhihuishu.com/study/index"
    catalog_wm = ZhihuishuPlugin._Catalog(mock_page_wm, None)
    assert catalog_wm._is_wisdom_mooc is True

    # Non-wisdom-mooc URLs
    mock_page_std = Mock()
    mock_page_std.url = "https://studyvideoh5.zhihuishu.com/course/123"
    catalog_std = ZhihuishuPlugin._Catalog(mock_page_std, None)
    assert catalog_std._is_wisdom_mooc is False

    mock_page_hike = Mock()
    mock_page_hike.url = "https://hike.zhihuishu.com/course/456"
    catalog_hike = ZhihuishuPlugin._Catalog(mock_page_hike, None)
    assert catalog_hike._is_wisdom_mooc is False


def test_background_task_names():
    """Verify background tasks include video_optimize, play_video, skip_questions."""
    plugin = ZhihuishuPlugin(config={})
    tasks = plugin.get_background_tasks()
    names = [t.__name__ for t in tasks]
    assert any("video_optimize" in n for n in names)
    assert any("play_video" in n for n in names)
    assert any("skip_questions" in n for n in names)
