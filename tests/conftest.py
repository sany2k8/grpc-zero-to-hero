"""Test fixtures: an in-process grpc.aio server bound to a free port.

Each test gets a fresh server (port 0 lets the OS pick), so tests are
isolated and can run in parallel workers without port clashes.
"""

import grpc
import pytest_asyncio

from inventory.v1 import inventory_pb2_grpc
from server.main import create_server
from streaming.v1 import streaming_pb2_grpc

AUTH_TOKEN = "test-token"


@pytest_asyncio.fixture
async def target():
    server, port, _, _ = await create_server(port=0, server_id="test-server")
    await server.start()
    yield f"localhost:{port}"
    await server.stop(grace=None)


@pytest_asyncio.fixture
async def channel(target):
    async with grpc.aio.insecure_channel(target) as channel:
        yield channel


@pytest_asyncio.fixture
def inventory_stub(channel):
    return inventory_pb2_grpc.InventoryServiceStub(channel)


@pytest_asyncio.fixture
def streaming_stub(channel):
    return streaming_pb2_grpc.StreamingServiceStub(channel)


@pytest_asyncio.fixture
async def auth_server():
    """Server requiring `authorization: Bearer test-token`, plus its health
    servicer so shutdown behavior can be tested."""
    server, port, health_servicer, _ = await create_server(
        port=0, auth_token=AUTH_TOKEN, server_id="auth-test-server"
    )
    await server.start()
    yield f"localhost:{port}", health_servicer
    await server.stop(grace=None)
