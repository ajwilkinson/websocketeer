from pathlib import Path

import pytest

from websocketeer.config import Config, ConfigError, load_config


def write_config(directory: Path, content: str) -> Path:
    path = directory / "config.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_defaults_are_used_when_only_the_token_is_set():
    config = load_config(environment={"WEBSOCKETEER_TOKEN": "secret"})

    assert config == Config(token="secret")


def test_file_is_loaded(tmp_path):
    path = write_config(tmp_path, 'token = "secret"\nport = 9000\n')

    config = load_config(path, environment={})

    assert config.token == "secret"
    assert config.port == 9000


def test_environment_overrides_the_file(tmp_path):
    path = write_config(tmp_path, 'token = "from-file"\nport = 9000\n')
    environment = {"WEBSOCKETEER_TOKEN": "from-env", "WEBSOCKETEER_PORT": "9001"}

    config = load_config(path, environment)

    assert config.token == "from-env"
    assert config.port == 9001


def test_token_is_hidden_when_the_config_is_printed():
    assert "secret" not in repr(Config(token="secret"))


@pytest.mark.parametrize(
    "content",
    [
        "",
        'token = ""',
        'token = "has space"',
        'token = "wröng"',
        'token = "secret"\nprot = 9000',
        'token = "secret"\nport = "abc"',
        'token = "secret"\nport = 70000',
        'token = "secret"\njoin_timeout_seconds = 0',
        'token = "secret"\nmax_message_bytes = 0',
        "not toml",
    ],
)
def test_invalid_file_is_rejected(tmp_path, content):
    path = write_config(tmp_path, content)

    with pytest.raises(ConfigError):
        load_config(path, environment={})


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.toml", environment={})
