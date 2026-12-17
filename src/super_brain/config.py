"""Validated local configuration for sampling and the initial rule."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MonitorConfig:
    sample_interval_seconds: int = 10
    observation_window_seconds: int = 60
    max_frequency_ghz: float = 0.60
    min_average_cpu_percent: float = 10.0

    def validate(self) -> None:
        if not 1 <= self.sample_interval_seconds <= 3600:
            raise ValueError("采样间隔必须为 1 至 3600 秒")
        if not self.sample_interval_seconds <= self.observation_window_seconds <= 86400:
            raise ValueError("观察窗口必须不小于采样间隔且不超过 24 小时")
        if not 0.1 <= self.max_frequency_ghz <= 10.0:
            raise ValueError("CPU 频率阈值必须在 0.1 至 10 GHz 之间")
        if not 0.0 <= self.min_average_cpu_percent <= 100.0:
            raise ValueError("CPU 使用率阈值必须在 0 至 100 之间")


def config_path(data_dir: Path) -> Path:
    return data_dir / "config.ini"


def write_default_config(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[monitor]\n"
        "sample_interval_seconds = 10\n\n"
        "[diagnosis]\n"
        "observation_window_seconds = 60\n"
        "max_frequency_ghz = 0.60\n"
        "min_average_cpu_percent = 10.0\n",
        encoding="utf-8",
    )


def load_config(data_dir: Path) -> MonitorConfig:
    path = config_path(data_dir)
    if not path.exists():
        write_default_config(path)
    parser = configparser.ConfigParser()
    try:
        with path.open("r", encoding="utf-8") as config_file:
            parser.read_file(config_file)
        config = MonitorConfig(
            sample_interval_seconds=parser.getint("monitor", "sample_interval_seconds"),
            observation_window_seconds=parser.getint("diagnosis", "observation_window_seconds"),
            max_frequency_ghz=parser.getfloat("diagnosis", "max_frequency_ghz"),
            min_average_cpu_percent=parser.getfloat("diagnosis", "min_average_cpu_percent"),
        )
    except (OSError, configparser.Error, ValueError) as exc:
        raise ValueError(f"配置文件无法读取或格式无效（{path}）：{exc}") from exc
    config.validate()
    return config


def default_data_dir() -> Path:
    """Return the per-user application data directory, without creating it."""
    import os
    import sys

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "SuperBrain"
        return Path.home() / "AppData" / "Local" / "SuperBrain"
    return Path.home() / ".local" / "share" / "SuperBrain"
