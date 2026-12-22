"""The websocket server: accepts clients and relays messages between them."""

import asyncio
import hmac
import logging
from http import HTTPStatus

from websockets.asyncio.server import Server, ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed
from websockets.frames import CloseCode
from websockets.http11 import Request, Response

from websocketeer.channels import ChannelRegistry, Client
from websocketeer.config import Config
from websocketeer.protocol import (
    JoinRequest,
    ProtocolError,
    decode_data,
    decode_join_request,
    encode_broadcast,
)

HEALTH_CHECK_PATH = "/health"

logger = logging.getLogger(__name__)


class ChannelServer:
    """Relays each client's messages to the other clients in its channel."""

    def __init__(self, config: Config) -> None:
        self.channels = ChannelRegistry()
        self._config = config

    async def start(self) -> Server:
        """Start listening. The result is a context manager that stops the server."""
        return await serve(
            self._handle_connection,
            self._config.host,
            self._config.port,
            process_request=self._screen_request,
            max_size=self._config.max_message_bytes,
        )

    def _screen_request(
        self,
        connection: ServerConnection,
        request: Request,
    ) -> Response | None:
        """Decide what to do with a request before it becomes a websocket.

        Returning a response ends the request there, and returning None lets it
        continue.
        """
        if request.path == HEALTH_CHECK_PATH:
            return connection.respond(HTTPStatus.OK, "OK\n")

        if not self._is_authorized(request):
            logger.warning("Rejected %s: invalid token", connection.remote_address)
            response = connection.respond(
                HTTPStatus.UNAUTHORIZED,
                "Missing or invalid token\n",
            )
            response.headers["WWW-Authenticate"] = "Bearer"
            return response

        return None

    def _is_authorized(self, request: Request) -> bool:
        """Check for the header "Authorization: Bearer <token>"."""
        header_values = request.headers.get_all("Authorization")

        if len(header_values) != 1:
            return False

        scheme, _, token = header_values[0].partition(" ")

        if scheme.lower() != "bearer":
            return False

        # compare_digest takes the same time wherever the first difference is, so
        # response times do not reveal how much of a guessed token was right.
        return hmac.compare_digest(
            token.encode(errors="surrogateescape"),
            self._config.token.encode(),
        )

    async def _handle_connection(self, connection: ServerConnection) -> None:
        """Look after one client from its first message until it disconnects."""
        try:
            request = await self._receive_join_request(connection)
            await self._relay_messages(connection, request)

        except TimeoutError:
            await connection.close(CloseCode.POLICY_VIOLATION, "Join timed out")

        except ProtocolError as error:
            logger.warning("Closing %s: %s", connection.remote_address, error)
            await connection.close(CloseCode.INVALID_DATA, str(error))

        except ConnectionClosed:
            # The client went away, and there is nobody left to tell.
            pass

    async def _receive_join_request(self, connection: ServerConnection) -> JoinRequest:
        async with asyncio.timeout(self._config.join_timeout_seconds):
            message = await connection.recv()

        return decode_join_request(_require_text(message))

    async def _relay_messages(
        self,
        connection: ServerConnection,
        request: JoinRequest,
    ) -> None:
        """Keep a client in its channel and relay its messages until it leaves."""
        channel_name = request.channel_name
        client = Client(request.client_name, connection)

        self.channels.join(channel_name, client)
        logger.info("%r joined channel %r", client.name, channel_name)

        try:
            async for message in connection:
                data = decode_data(_require_text(message))
                self._broadcast(channel_name, client, data)
        finally:
            self.channels.leave(channel_name, client)
            logger.info("%r left channel %r", client.name, channel_name)

    def _broadcast(self, channel_name: str, sender: Client, data: str) -> None:
        """Send data to every client in the channel except the sender."""
        recipients = self.channels.members(channel_name) - {sender}

        broadcast(
            [recipient.connection for recipient in recipients],
            encode_broadcast(sender.name, data),
        )


def _require_text(message: str | bytes) -> str:
    if isinstance(message, bytes):
        raise ProtocolError("Messages must be text, not binary")

    return message
