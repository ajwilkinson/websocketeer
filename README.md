# websocketeer

A simple websocket multiplexer supporting multiple channels.

A client connects with the shared token, then sends its name and a channel name.
The channel is created if it does not exist yet. After that, every string the client
sends is relayed to all the other clients in the same channel, together with the
sender's name.

## Build

You need Python 3.11 or later.

```sh
git clone https://github.com/ajwilkinson/websocketeer.git
cd websocketeer

python3 -m venv .venv
source .venv/bin/activate      # On Windows: .venv\Scripts\activate
pip install .
```

## Configure

Copy the example file, then set `token` in it. The server refuses to start
without a token. It can contain ASCII letters, digits and symbols, but no spaces.

```sh
cp config.example.toml config.toml
python -c "import secrets; print(secrets.token_urlsafe(32))"   # Generates a token
```

`config.toml` is ignored by git, so the token stays out of the repository.

Every setting can also come from an environment variable, which takes precedence
over the file. If you set the token that way, you don't need a file at all.

| Setting                | Environment variable                | Default     | Meaning                                     |
| ---------------------- | ----------------------------------- | ----------- | ------------------------------------------- |
| `token`                | `WEBSOCKETEER_TOKEN`                | none        | The secret that all clients share           |
| `host`                 | `WEBSOCKETEER_HOST`                 | `127.0.0.1` | Address to listen on; `0.0.0.0` for all     |
| `port`                 | `WEBSOCKETEER_PORT`                 | `8765`      | Port to listen on                           |
| `join_timeout_seconds` | `WEBSOCKETEER_JOIN_TIMEOUT_SECONDS` | `10.0`      | Time a new connection has to join a channel |
| `max_message_bytes`    | `WEBSOCKETEER_MAX_MESSAGE_BYTES`    | `65536`     | Largest message a client may send           |

## Run

```sh
websocketeer --config config.toml
```

Press Ctrl+C to stop it.

### Try it out

With the server running, open two more terminals. In each one, activate the
virtual environment, set the token and start the example client with a different
name:

```sh
source .venv/bin/activate
export WEBSOCKETEER_TOKEN="the token from config.toml"
python examples/chat_client.py alice lobby
```

Lines typed in one terminal appear in the other.

### Run with Docker

```sh
docker build -t websocketeer .
docker run --rm -p 8765:8765 -e WEBSOCKETEER_TOKEN="your token" websocketeer
```

## Protocol

Every client sends the shared token in a header on its connection request:

```
Authorization: Bearer <token>
```

If the token is missing or wrong, the server answers `401 Unauthorized` and the
websocket is never opened. Browsers cannot set this header, so the server is
meant for other kinds of client.

After connecting, all messages are websocket **text** messages. Each holds one or
more UTF-8 strings, and every string is followed by a null character (`\0`).

| Direction                             | Content                  |
| ------------------------------------- | ------------------------ |
| Client to server, first message       | `name\0` `channel\0`     |
| Client to server, after that          | `data\0`                 |
| Server to the channel's other clients | `sender name\0` `data\0` |

For example, in Python:

```python
import asyncio

from websockets.asyncio.client import connect


async def main():
    headers = {"Authorization": "Bearer your-token"}

    async with connect("ws://127.0.0.1:8765", additional_headers=headers) as socket:
        await socket.send("alice\0lobby\0")
        await socket.send("hello\0")

        async for message in socket:
            sender, data, _ = message.split("\0")
            print(f"{sender}: {data}")


asyncio.run(main())
```

Some details to know when writing a client:

- **There is no length prefix.** Websockets already deliver each message whole,
  so a receiver always knows where the block ends. A prefix would only be needed
  over a raw stream such as TCP, or if strings could contain null characters.
- **A string cannot contain a null character**, because it marks the end.
- **A successful join has no reply.** A malformed one closes the connection.
- **Names are not unique or verified.** Any client that has the token can use any
  name.
- **Messages are not stored.** A client receives only what is sent while it is
  connected. A channel disappears when its last client leaves.

The server closes the connection when something goes wrong later:

| Close code | Reason                                               |
| ---------- | ---------------------------------------------------- |
| `1007`     | The message does not follow the format above         |
| `1008`     | The client did not join in time                      |
| `1009`     | The message is larger than `max_message_bytes`       |

## Deployment

- **Use TLS outside your own machine.** The server speaks plain `ws://`, which
  sends the token unencrypted. Put something that terminates TLS in front of it,
  such as nginx, Caddy or an AWS Application Load Balancer, so that clients
  connect with `wss://`.
- **On AWS**, run the container on ECS or EC2 behind an Application Load Balancer.
  Point the health check at `/health`, which answers `200 OK`, and supply
  `WEBSOCKETEER_TOKEN` from Secrets Manager.
- **Run one instance only.** Channels are held in memory, so clients connected to
  different instances cannot reach each other.

## Develop

```sh
pip install -e '.[dev]'
pytest
```

| Path                           | Purpose                                       |
| ------------------------------ | --------------------------------------------- |
| `src/websocketeer/protocol.py` | Packs and unpacks the null-terminated strings |
| `src/websocketeer/channels.py` | Tracks which clients are in which channel     |
| `src/websocketeer/server.py`   | Accepts connections and relays messages       |
| `src/websocketeer/config.py`   | Loads and checks the settings                 |
| `src/websocketeer/__main__.py` | The `websocketeer` command                    |
| `examples/chat_client.py`      | An interactive client                         |
