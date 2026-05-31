import os

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        raise ImportError(
            "tomli is required for Python < 3.11. Install with: pip install tomli"
        )


class Config:
    """Loads and provides typed access to config.toml."""

    def __init__(self, config_path: str):
        if not os.path.isfile(config_path):
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(config_path, "rb") as f:
            data = tomllib.load(f)

        self.browser = data.get("browser", {})
        self.course = data.get("course", {})
        self.plugin_options = data.get("plugins", {})

    @property
    def urls(self) -> list[str]:
        return self.course.get("urls", [])

    @property
    def limit_max_time(self) -> float:
        return float(self.course.get("limit_max_time", 0))

    @property
    def sound_off(self) -> bool:
        return bool(self.course.get("sound_off", True))
