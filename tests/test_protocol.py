import pytest

from websocketeer.protocol import (
    ProtocolError,
    decode_data,
    decode_join_request,
    encode_broadcast,
    encode_strings,
)


def test_broadcast_is_two_null_terminated_strings():
    assert encode_broadcast("alice", "hello") == "alice\0hello\0"


def test_join_request_is_decoded():
    request = decode_join_request("secret\0alice\0lobby\0")

    assert request.token == "secret"
    assert request.client_name == "alice"
    assert request.channel_name == "lobby"


def test_token_is_hidden_when_a_join_request_is_printed():
    assert "secret" not in repr(decode_join_request("secret\0alice\0lobby\0"))


@pytest.mark.parametrize(
    "block",
    [
        "",
        "secret\0alice\0lobby",
        "secret\0alice\0",
        "secret\0alice\0lobby\0extra\0",
        "secret\0\0lobby\0",
        "secret\0alice\0\0",
    ],
)
def test_malformed_join_request_is_rejected(block):
    with pytest.raises(ProtocolError):
        decode_join_request(block)


@pytest.mark.parametrize("data", ["hello", "", "héllo 👋", "two\nlines"])
def test_data_is_decoded(data):
    assert decode_data(data + "\0") == data


@pytest.mark.parametrize("block", ["", "hello", "one\0two\0"])
def test_malformed_data_is_rejected(block):
    with pytest.raises(ProtocolError):
        decode_data(block)


def test_encoding_refuses_an_embedded_null():
    with pytest.raises(ValueError):
        encode_strings("one\0two")
