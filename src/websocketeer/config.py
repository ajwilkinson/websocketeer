"""Loads the server's settings from a TOML file and environment variables."""

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

ENVIRONMENT_PREFIX = "WEBSOCKETEER_"


class ConfigError(Exception):
    """The configuration is missing a value or contains an invalid one."""


@dataclass(frozen=True)
class Config:
    """The server's settings."""

    token: str = field(repr=False)
    host: str = "127.0.0.1"
    port: int = 8765
    join_timeout_seconds: float = 10.0
    max_message_bytes: int = 65536


def load_config(
    path: Path | None = None,
    environment: Mapping[str, str] = os.environ,
) -> Config:
    """Build the configuration.

    Environment variables take precedence over the file, and the file takes
    precedence over the defaults. The variable for a setting is its name in
    upper case with a prefix, such as WEBSOCKETEER_TOKEN.
    """
    values = _read_file(path) if path is not None else {}
    settings = {setting.name: setting.type for setting in fields(Config)}

    unknown_names = values.keys() - settings.keys()
    if unknown_names:
        raise ConfigError(f"Unknown setting(s): {', '.join(sorted(unknown_names))}")

    for name in settings:
        variable = ENVIRONMENT_PREFIX + name.upper()
        if variable in environment:
            values[name] = environment[variable]

    if not values.get("token"):
        raise ConfigError(
            "A token is required. Set 'token' in the config file or the "
            f"{ENVIRONMENT_PREFIX}TOKEN environment variable."
        )

    converted = {
        name: _convert(name, value, settings[name]) for name, value in values.items()
    }
    config = Config(**converted)
    _validate(config)
    return config


def _read_file(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except OSError as error:
        raise ConfigError(f"Cannot read {path}: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from error


def _convert(name: str, value: Any, expected_type: type) -> Any:
    try:
        return expected_type(value)
    except (TypeError, ValueError) as error:
        raise ConfigError(
            f"Setting '{name}' must be of type {expected_type.__name__}"
        ) from error


def _validate(config: Config) -> None:
    # Clients send the token in an HTTP header, which limits what it can contain.
    if not re.fullmatch(r"[!-~]+", config.token):
        raise ConfigError(
            "Setting 'token' must contain only ASCII letters, digits and symbols, "
            "without spaces"
        )

    if not 0 <= config.port <= 65535:
        raise ConfigError("Setting 'port' must be between 0 and 65535")

    if not config.join_timeout_seconds > 0:
        raise ConfigError("Setting 'join_timeout_seconds' must be greater than 0")

    if config.max_message_bytes <= 0:
        raise ConfigError("Setting 'max_message_bytes' must be greater than 0")
