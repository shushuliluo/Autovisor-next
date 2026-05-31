import pytest
from autovisor.plugins.chaoxing import ChaoxingPlugin


def test_match_chaoxing_urls():
    assert ChaoxingPlugin.match(
        "https://mooc1.chaoxing.com/mycourse/studentstudy?chapterId=123"
    ) is True
    assert ChaoxingPlugin.match(
        "https://mooc2-ans.chaoxing.com/mooc2-ans/mycourse/stu?courseid=456"
    ) is True


def test_match_rejects_other_domains():
    assert ChaoxingPlugin.match("https://www.baidu.com") is False
    assert ChaoxingPlugin.match("https://zhihuishu.com/course/1") is False
    assert ChaoxingPlugin.match("") is False


def test_plugin_name_and_login_url():
    plugin = ChaoxingPlugin(config={})
    assert plugin.name == "chaoxing"
    assert "chaoxing.com" in plugin.login_url


def test_plugin_stores_config():
    plugin = ChaoxingPlugin(config={"username": "testuser", "password": "testpass"})
    assert plugin.config["username"] == "testuser"


def test_get_background_tasks_returns_list():
    plugin = ChaoxingPlugin(config={})
    tasks = plugin.get_background_tasks()
    assert isinstance(tasks, list)
    assert len(tasks) >= 1
