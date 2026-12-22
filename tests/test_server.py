"""Runs a real server on a free port and talks to it with real clients."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from websocketeer.config import Config
from websocketeer.server import ChannelServer

TOKEN = "test-token"
AUTHORIZED = {"Authorization": f"Bearer {TOKEN}"}


class RunningServer:
    def __init__(self, server: ChannelServer, port: int) -> None:
        self.server = server
        self.port = port

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    @asynccontextmanager
    async def client(self, name: str, channel: str) -> AsyncIterator[ClientConnection]:
        """Connect a client and wait until the server has added it."""
        count_before = len(self.server.channels.members(channel))

        async with connect(self.url, additional_headers=AUTHORIZED) as connection:
            await connection.send(f"{name}\0{channel}\0")
            await self.wait_for_member_count(channel, count_before + 1)
            yield connection

    async def wait_for_member_count(self, channel: str, count: int) -> None:
        async with asyncio.timeout(2):
            while len(self.server.channels.members(channel)) != count:
                await asyncio.sleep(0.005)


@pytest.fixture
async def running_server() -> AsyncIterator[RunningServer]:
    config = Config(
        token=TOKEN,
        port=0,
        join_timeout_seconds=0.2,
        max_message_bytes=1024,
    )
    server = ChannelServer(config)

    async with await server.start() as listener:
        port = listener.sockets[0].getsockname()[1]
        yield RunningServer(server, port)


async def receive(connection: ClientConnection) -> str | bytes:
    async with asyncio.timeout(2):
        return await connection.recv()


async def wait_for_close(connection: ClientConnection) -> tuple[int, str]:
    with pytest.raises(ConnectionClosed) as raised:
        await receive(connection)

    return raised.value.rcvd.code, raised.value.rcvd.reason


async def test_message_reaches_every_other_client_in_the_channel(running_server):
    async with (
        running_server.client("alice", "lobby") as alice,
        running_server.client("bob", "lobby") as bob,
        running_server.client("carol", "lobby") as carol,
    ):
        await alice.send("hello\0")
        assert await receive(bob) == "alice\0hello\0"
        assert await receive(carol) == "alice\0hello\0"

        # The first thing alice receives is bob's message, not an echo of her own.
        await bob.send("hi\0")
        assert await receive(alice) == "bob\0hi\0"


async def test_message_stays_in_its_channel(running_server):
    async with (
        running_server.client("alice", "red") as alice,
        running_server.client("bob", "red") as bob,
        running_server.client("carol", "blue") as carol,
        running_server.client("dave", "blue") as dave,
    ):
        await alice.send("for red\0")
        assert await receive(bob) == "alice\0for red\0"

        await dave.send("for blue\0")
        assert await receive(carol) == "dave\0for blue\0"


async def test_clients_with_the_same_name_can_talk(running_server):
    async with (
        running_server.client("alice", "lobby") as first,
        running_server.client("alice", "lobby") as second,
    ):
        await first.send("hello\0")
        assert await receive(second) == "alice\0hello\0"


async def test_channel_exists_only_while_it_has_clients(running_server):
    channels = running_server.server.channels
    assert channels.channel_names() == set()

    async with running_server.client("alice", "lobby"):
        assert channels.channel_names() == {"lobby"}

    await running_server.wait_for_member_count("lobby", 0)
    assert channels.channel_names() == set()


async def test_channel_survives_a_client_leaving(running_server):
    async with (
        running_server.client("alice", "lobby") as alice,
        running_server.client("bob", "lobby") as bob,
    ):
        async with running_server.client("carol", "lobby"):
            pass

        await running_server.wait_for_member_count("lobby", 2)
        await alice.send("still here\0")
        assert await receive(bob) == "alice\0still here\0"


@pytest.mark.parametrize(
    "headers",
    [
        [],
        [("Authorization", "")],
        [("Authorization", TOKEN)],
        [("Authorization", "Bearer")],
        [("Authorization", "Bearer wrong")],
        [("Authorization", f"Bearer {TOKEN}x")],
        [("Authorization", f"Basic {TOKEN}")],
        [("Authorization", f"Bearer {TOKEN}"), ("Authorization", "Bearer wrong")],
    ],
)
async def test_connection_without_the_token_is_refused(running_server, headers):
    with pytest.raises(InvalidStatus) as raised:
        await connect(running_server.url, additional_headers=headers)

    assert raised.value.response.status_code == 401


async def test_token_with_non_ascii_bytes_is_refused(running_server):
    reader, writer = await asyncio.open_connection("127.0.0.1", running_server.port)
    writer.write(
        b"GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
        b"Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
        b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
        b"Authorization: Bearer \xff\xfe\r\n\r\n"
    )

    async with asyncio.timeout(2):
        status_line = await reader.readline()

    writer.close()
    await writer.wait_closed()
    assert status_line == b"HTTP/1.1 401 Unauthorized\r\n"


async def test_client_that_never_joins_is_disconnected(running_server):
    async with connect(
        running_server.url,
        additional_headers=AUTHORIZED,
    ) as connection:
        assert await wait_for_close(connection) == (1008, "Join timed out")


@pytest.mark.parametrize("message", ["no terminator", "one\0two\0", b"binary\0"])
async def test_malformed_message_disconnects_only_its_sender(running_server, message):
    async with (
        running_server.client("alice", "lobby") as alice,
        running_server.client("bob", "lobby") as bob,
        running_server.client("mallory", "lobby") as mallory,
    ):
        await mallory.send(message)
        code, _ = await wait_for_close(mallory)
        assert code == 1007

        await alice.send("hello\0")
        assert await receive(bob) == "alice\0hello\0"


async def test_oversized_message_is_rejected(running_server):
    async with running_server.client("alice", "lobby") as alice:
        await alice.send("x" * 2000 + "\0")
        code, _ = await wait_for_close(alice)
        assert code == 1009


async def test_health_check_answers_plain_http(running_server):
    reader, writer = await asyncio.open_connection("127.0.0.1", running_server.port)
    writer.write(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")

    async with asyncio.timeout(2):
        status_line = await reader.readline()

    writer.close()
    await writer.wait_closed()
    assert status_line == b"HTTP/1.1 200 OK\r\n"
