"""The command line entry point."""

import argparse
import asyncio
import contextlib
import logging
import signal
import sys
from pathlib import Path

from websocketeer.config import Config, ConfigError, load_config
from websocketeer.server import ChannelServer

logger = logging.getLogger(__name__)


def main() -> None:
    """Load the configuration and run the server until it is told to stop."""
    arguments = _parse_arguments()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # The library logs every connection, including each health check.
    logging.getLogger("websockets").setLevel(logging.WARNING)

    try:
        config = load_config(arguments.config)
    except ConfigError as error:
        sys.exit(f"Configuration error: {error}")

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run(config))


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="websocketeer",
        description="Relay messages between websocket clients in named channels.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="path to a TOML config file (optional if the environment has the token)",
    )
    return parser.parse_args()


async def _run(config: Config) -> None:
    stop_requested = asyncio.Event()
    loop = asyncio.get_running_loop()

    # Windows does not support signal handlers here. Ctrl+C still works there,
    # because asyncio.run() turns it into a KeyboardInterrupt.
    with contextlib.suppress(NotImplementedError):
        loop.add_signal_handler(signal.SIGINT, stop_requested.set)
        loop.add_signal_handler(signal.SIGTERM, stop_requested.set)

    async with await ChannelServer(config).start():
        logger.info("Listening on ws://%s:%d", config.host, config.port)
        await stop_requested.wait()
        logger.info("Shutting down")


if __name__ == "__main__":
    main()
