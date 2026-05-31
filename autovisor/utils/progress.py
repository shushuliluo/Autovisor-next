def show_course_progress(desc: str, cur_time=None, limit_time: float = 0) -> None:
    """Print a console progress bar for course playback or time-limit mode.

    When limit_time == 0: shows playback percent (0-100%).
    When limit_time > 0:  shows time-used / time-limit with remaining minutes.
    """
    assert limit_time >= 0, "limit_time 必须为非负数!"

    if limit_time == 0:
        cur_time = "0%" if cur_time == "" or cur_time is None else cur_time
        if isinstance(cur_time, (int, float)):
            percent = int(cur_time)
        else:
            percent = int(str(cur_time).split("%")[0]) + 1
        if percent >= 80:
            percent = 100
        percent = max(0, min(percent, 100))
        length = int(percent * 30 // 100)
        bar = ("█" * length).ljust(30, " ")
        print(f"\r{desc} |{bar}| {percent}%\t".ljust(50), end="", flush=True)
    else:
        cur_time = 0 if cur_time == "" or cur_time is None else cur_time
        if isinstance(cur_time, str):
            cur_time = 0
        left_time = round(limit_time - cur_time, 1)
        percent = int(cur_time / limit_time * 100) if limit_time > 0 else 0
        if left_time <= 0:
            percent = 100
        percent = max(0, min(percent, 100))
        length = int(percent * 20 // 100)
        bar = ("█" * length).ljust(20, " ")
        print(
            f"\r{desc} |{bar}| {percent}%\t剩余 {left_time} min\t".ljust(50),
            end="",
            flush=True,
        )


def show_progress(desc: str, current: int, total: int, suffix: str = "", width: int = 30) -> None:
    """Print a generic console progress bar."""
    if total == 0:
        percent = 0
    else:
        percent = int(current / total * 100)
    length = int(percent * width // 100)
    bar = ("█" * length).ljust(width, " ")
    print(f"\r{desc} |{bar}| {percent}%\t{suffix}".ljust(50), end="", flush=True)
