"""An interactive client: type a line to send it to everyone in the channel.

Usage: python examples/chat_client.py NAME CHANNEL [--url URL]

The token is read from the WEBSOCKETEER_TOKEN environment variable.
"""

import argparse
import asyncio
import os
import sys

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from websocketeer.protocol import decode_strings, encode_strings


async def print_incoming_messages(connection: ClientConnection) -> None:
    async for message in connection:
        sender_name, data = decode_strings(message, expected_count=2)
        print(f"{sender_name}: {data}", flush=True)


async def send_typed_lines(connection: ClientConnection) -> None:
    while line := await asyncio.to_thread(sys.stdin.readline):
        await connection.send(encode_strings(line.rstrip("\r\n")))


async def chat(url: str, token: str, name: str, channel: str) -> None:
    headers = {"Authorization": f"Bearer {token}"}

    async with connect(url, additional_headers=headers) as connection:
        await connection.send(encode_strings(name, channel))
        print(f"Joined channel '{channel}'. Press Ctrl+C to quit.", flush=True)

        receiving = asyncio.create_task(print_incoming_messages(connection))
        sending = asyncio.create_task(send_typed_lines(connection))

        finished, unfinished = await asyncio.wait(
            {receiving, sending},
            return_when=asyncio.FIRST_COMPLETED,
        )

        for task in unfinished:
            task.cancel()

        for task in finished:
            task.result()


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat in a websocketeer channel.")
    parser.add_argument("name")
    parser.add_argument("channel")
    parser.add_argument("--url", default="ws://127.0.0.1:8765")
    arguments = parser.parse_args()

    token = os.environ.get("WEBSOCKETEER_TOKEN")
    if not token:
        sys.exit("Set the WEBSOCKETEER_TOKEN environment variable first.")

    try:
        asyncio.run(chat(arguments.url, token, arguments.name, arguments.channel))
    except KeyboardInterrupt:
        pass
    except (WebSocketException, OSError) as error:
        # The input thread may still be waiting for a line, so exit without it.
        print(f"Disconnected: {error}", file=sys.stderr, flush=True)
        os._exit(1)


if __name__ == "__main__":
    main()
