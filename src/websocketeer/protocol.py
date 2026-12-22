"""The wire format: null-terminated strings packed into websocket text messages.

Client to server, first message:    token NUL name NUL channel NUL
Client to server, later messages:   data NUL
Server to client:                   sender name NUL data NUL

There is no length prefix because websockets already deliver whole messages, so
a receiver always knows where a block starts and ends.
"""

from dataclasses import dataclass, field

TERMINATOR = "\0"


class ProtocolError(Exception):
    """A client sent a message that does not follow the wire format."""


@dataclass(frozen=True)
class JoinRequest:
    """The first message on every connection."""

    token: str = field(repr=False)
    client_name: str
    channel_name: str


def encode_strings(*strings: str) -> str:
    """Pack strings into one block, with a terminator after each."""
    for string in strings:
        if TERMINATOR in string:
            raise ValueError("A string cannot contain a null character")

    return "".join(string + TERMINATOR for string in strings)


def decode_strings(block: str, expected_count: int) -> list[str]:
    """Unpack a block that must hold exactly the expected number of strings."""
    if not block.endswith(TERMINATOR):
        raise ProtocolError("Message must end with a null character")

    strings = block.removesuffix(TERMINATOR).split(TERMINATOR)

    if len(strings) != expected_count:
        raise ProtocolError(
            f"Expected {expected_count} null-terminated string(s), got {len(strings)}"
        )

    return strings


def decode_join_request(block: str) -> JoinRequest:
    """Unpack the first message that a client sends."""
    token, client_name, channel_name = decode_strings(block, expected_count=3)

    if not client_name:
        raise ProtocolError("Client name must not be empty")

    if not channel_name:
        raise ProtocolError("Channel name must not be empty")

    return JoinRequest(token, client_name, channel_name)


def decode_data(block: str) -> str:
    """Unpack a message that a client sends after it has joined."""
    [data] = decode_strings(block, expected_count=1)
    return data


def encode_broadcast(sender_name: str, data: str) -> str:
    """Pack the message that the other clients in the channel receive."""
    return encode_strings(sender_name, data)
