"""A connection `serve` accepts sends each write at once.

asyncio turns Nagle's algorithm off only for a socket created with
`IPPROTO_TCP`. The listener named no protocol, so the headers of a response
went out and its body waited for the client's delayed acknowledgement: 40 ms
added to a 2 ms request on Linux.
"""

from __future__ import annotations

import asyncio
import socket

import pytest

from openstategraph.api.listening import bind_listener


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
async def test_an_accepted_connection_does_not_wait_to_send(host: str) -> None:
    try:
        listener = bind_listener(host, 0)
    except OSError:
        pytest.skip(f"no {host} on this machine")

    accepted: asyncio.Future[int] = asyncio.get_running_loop().create_future()

    async def on_connect(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        connection = writer.get_extra_info("socket")
        accepted.set_result(connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
        writer.close()

    async with await asyncio.start_server(on_connect, sock=listener):
        _, client = await asyncio.open_connection(host, listener.getsockname()[1])
        assert await asyncio.wait_for(accepted, timeout=5) != 0
        client.close()
