import io
import sys
from autovisor.utils.progress import show_course_progress, show_progress


def test_show_course_progress_with_percent_string():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="50%")
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "51%" in output
    assert "进度:" in output


def test_show_course_progress_with_float_time():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="完成:", cur_time=5.0, limit_time=10.0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "50%" in output
    assert "剩余 5.0 min" in output


def test_show_course_progress_limit_zero_shows_playback_bar():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="30%", limit_time=0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "31%" in output
    assert "█" in output


def test_show_course_progress_at_limit_shows_100_percent():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="完成:", cur_time=10.0, limit_time=10.0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "100%" in output


def test_show_progress_download():
    captured = io.StringIO()
    sys.stdout = captured
    show_progress(desc="下载:", current=512, total=1024)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "50%" in output
    assert "下载:" in output


def test_show_course_progress_empty_cur_time():
    captured = io.StringIO()
    sys.stdout = captured
    show_course_progress(desc="进度:", cur_time="", limit_time=0)
    sys.stdout = sys.__stdout__
    output = captured.getvalue()
    assert "1%" in output
