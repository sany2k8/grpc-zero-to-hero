"""Server auth interceptor and the client-side interceptors."""

import grpc
import pytest

from client.interceptors.auth import auth_interceptors
from client.interceptors.retry import RetryInterceptor
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc
from conftest import AUTH_TOKEN


async def test_missing_token_is_unauthenticated(auth_server):
    target, _ = auth_server
    async with grpc.aio.insecure_channel(target) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)
        with pytest.raises(grpc.aio.AioRpcError) as exc_info:
            await stub.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
        assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED
        assert "missing" in exc_info.value.details()


async def test_wrong_token_is_unauthenticated(auth_server):
    target, _ = auth_server
    async with grpc.aio.insecure_channel(target) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)
        with pytest.raises(grpc.aio.AioRpcError) as exc_info:
            await stub.GetItem(
                inventory_pb2.GetItemRequest(id="widget-1"),
                metadata=(("authorization", "Bearer wrong"),),
            )
        assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED
        assert "invalid" in exc_info.value.details()


async def test_auth_rejection_matches_streaming_shape(auth_server):
    # A rejected server-streaming call must fail with a clean status, not a
    # protocol error, which requires the deny handler to match the shape.
    target, _ = auth_server
    async with grpc.aio.insecure_channel(target) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)
        stream = stub.ListItems(inventory_pb2.ListItemsRequest())
        with pytest.raises(grpc.aio.AioRpcError) as exc_info:
            await stream.read()
        assert exc_info.value.code() == grpc.StatusCode.UNAUTHENTICATED


async def test_client_auth_interceptor_injects_token(auth_server):
    target, _ = auth_server
    async with grpc.aio.insecure_channel(
        target, interceptors=auth_interceptors(AUTH_TOKEN)
    ) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)
        item = await stub.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
        assert item.id == "widget-1"

        # Streaming calls get the token too (one interceptor, four kinds).
        items = [item async for item in stub.ListItems(inventory_pb2.ListItemsRequest())]
        assert len(items) == 3


async def test_health_is_exempt_from_auth(auth_server):
    from grpc_health.v1 import health_pb2, health_pb2_grpc

    target, _ = auth_server
    async with grpc.aio.insecure_channel(target) as channel:
        health_stub = health_pb2_grpc.HealthStub(channel)
        response = await health_stub.Check(health_pb2.HealthCheckRequest())
        assert response.status == health_pb2.HealthCheckResponse.SERVING


async def test_retry_interceptor_recovers_from_unavailable(target):
    async with grpc.aio.insecure_channel(
        target, interceptors=[RetryInterceptor(max_attempts=4, initial_backoff=0.01)]
    ) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        response = await stub.FlakyEcho(
            streaming_pb2.FlakyEchoRequest(key="client-retry", fail_first=2, text="ok")
        )
        assert "attempt 3" in response.text


async def test_retry_interceptor_gives_up_after_max_attempts(target):
    async with grpc.aio.insecure_channel(
        target, interceptors=[RetryInterceptor(max_attempts=2, initial_backoff=0.01)]
    ) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        with pytest.raises(grpc.aio.AioRpcError) as exc_info:
            await stub.FlakyEcho(
                streaming_pb2.FlakyEchoRequest(key="hopeless", fail_first=100, text="x")
            )
        assert exc_info.value.code() == grpc.StatusCode.UNAVAILABLE
