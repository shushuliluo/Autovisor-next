import sys
from unittest.mock import patch
from autovisor.main import parse_args


def test_parse_args_default_config():
    with patch.object(sys, "argv", ["autovisor"]):
        args = parse_args()
        assert args.config == "config.toml"


def test_parse_args_custom_config():
    with patch.object(sys, "argv", ["autovisor", "--config", "myconfig.toml"]):
        args = parse_args()
        assert args.config == "myconfig.toml"


def test_parse_args_short_flag():
    with patch.object(sys, "argv", ["autovisor", "-c", "other.toml"]):
        args = parse_args()
        assert args.config == "other.toml"
