"""Tracks which clients are connected to which channel."""

from dataclasses import dataclass

from websockets.asyncio.server import ServerConnection


@dataclass(frozen=True, eq=False)
class Client:
    """A connected client.

    Clients are compared by identity, so two clients may share a name.
    """

    name: str
    connection: ServerConnection


class ChannelRegistry:
    """Holds every channel in memory.

    A channel is created when its first client joins and removed when its last
    client leaves.
    """

    def __init__(self) -> None:
        self._channels: dict[str, set[Client]] = {}

    def join(self, channel_name: str, client: Client) -> None:
        """Add a client to a channel, creating the channel if needed."""
        self._channels.setdefault(channel_name, set()).add(client)

    def leave(self, channel_name: str, client: Client) -> None:
        """Remove a client from a channel, and the channel if it is now empty."""
        members = self._channels[channel_name]
        members.remove(client)

        if not members:
            del self._channels[channel_name]

    def members(self, channel_name: str) -> set[Client]:
        """Return a copy of the clients in a channel, empty if there is none."""
        return set(self._channels.get(channel_name, ()))

    def channel_names(self) -> set[str]:
        """Return the names of the channels that currently exist."""
        return set(self._channels)
