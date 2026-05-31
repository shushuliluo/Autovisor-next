"""Autovisor CLI entry point."""

import argparse
import asyncio
import os
import sys

from .utils.logger import Logger
from .utils.banner import print_banner
from .core.config import Config
from .core.engine import run


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Autovisor — Cross-platform auto course player"
    )
    parser.add_argument(
        "-c", "--config",
        default="config.toml",
        help="Path to the TOML configuration file (default: config.toml)",
    )
    return parser.parse_args(argv)


async def main():
    args = parse_args()

    logger = Logger()
    print_banner()

    try:
        config_path = args.config
        if not os.path.isfile(config_path):
            pkg_config = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "config.toml",
            )
            if os.path.isfile(pkg_config):
                config_path = pkg_config
            else:
                logger.error(f"配置文件不存在: {args.config}")
                sys.exit(-1)

        logger.info("程序启动中...")
        config = Config(config_path)

        if not config.urls:
            logger.error("未检测到有效网址或不支持此类网页, 请检查配置文件!")
            import time
            time.sleep(2)
            sys.exit(-1)

        await run(config)
    except Exception as e:
        logger.log_exception("程序运行时出现未处理异常.", e, shift=True)
        if isinstance(e, KeyError):
            logger.error("配置文件错误!")
        elif isinstance(e, FileNotFoundError):
            logger.error(f"依赖文件缺失: {e.filename}, 请检查安装!")
        else:
            logger.error("系统出错, 请检查后重新启动!")
    finally:
        logger.save()
        try:
            input("程序已结束, 按Enter退出...")
        except (EOFError, OSError):
            pass


if __name__ == "__main__":
    asyncio.run(main())
