import os
import re
import tempfile
import pytest

import autovisor.utils.logger as logger_module


@pytest.fixture(autouse=True)
def reset_logger():
    """Reset the Logger singleton between tests."""
    logger_module.Logger._instance = None
    yield
    instance = logger_module.Logger._instance
    if instance is not None:
        try:
            if os.path.isfile(instance.filename):
                os.remove(instance.filename)
        except OSError:
            pass
    logger_module.Logger._instance = None


def test_logger_is_singleton():
    a = logger_module.Logger()
    b = logger_module.Logger()
    assert a is b


def test_logger_creates_log_file():
    logger = logger_module.Logger()
    assert os.path.isfile(logger.filename)
    assert os.path.basename(os.path.dirname(logger.filename)) == "logs"


def test_logger_increments_log_index():
    logger1 = logger_module.Logger()
    index1 = logger1.filename
    logger_module.Logger._instance = None
    logger2 = logger_module.Logger()
    index2 = logger2.filename
    assert index1 != index2


def test_write_log_contains_timestamp():
    logger = logger_module.Logger()
    logger.write_log("test message")
    with open(logger.filename, "r", encoding="utf-8") as f:
        content = f.read()
    assert "test message" in content
    assert re.search(r"\[\d{2}:\d{2}:\d{2}\]", content), \
        f"Expected [HH:MM:SS] timestamp in log output, got: {content!r}"


def test_summarize_exception():
    try:
        raise ValueError("something went wrong")
    except ValueError as e:
        summary = logger_module.Logger.summarize_exception(e)
    assert summary == "ValueError: something went wrong"


def test_summarize_exception_multiline():
    try:
        raise RuntimeError("line1\nline2\nline3")
    except RuntimeError as e:
        summary = logger_module.Logger.summarize_exception(e)
    assert summary == "RuntimeError: line1"
