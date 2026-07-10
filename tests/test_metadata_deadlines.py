"""Metadata round-trips, deadline propagation through a chained call, and
client-side cancellation."""

import asyncio

import grpc
import pytest

from streaming.v1 import streaming_pb2


async def test_trailing_metadata_echoes_request_id(streaming_stub):
    call = streaming_stub.Echo(
        streaming_pb2.EchoRequest(text="hi"),
        metadata=(("x-request-id", "rid-42"),),
    )
    await call
    trailing = dict(await call.trailing_metadata())
    assert trailing["x-request-id"] == "rid-42"


async def test_chained_call_succeeds_within_budget(streaming_stub):
    response = await streaming_stub.Echo(
        streaming_pb2.EchoRequest(text="chain:inner"), timeout=5.0
    )
    assert response.text == "inner (via chained call)"


async def test_chained_call_propagates_tight_deadline(streaming_stub):
    # Outer deadline is far smaller than the first hop's delay, so the chain
    # never completes; what matters is that the client deadline governs the
    # whole chain, not each hop separately.
    request = streaming_pb2.EchoRequest(text="chain:inner")
    request.delay.FromMilliseconds(500)
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await streaming_stub.Echo(request, timeout=0.2)
    assert exc_info.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED


async def test_client_cancellation(streaming_stub):
    request = streaming_pb2.PriceRequest(symbols=["X"])  # unbounded stream
    request.interval.FromMilliseconds(10)
    stream = streaming_stub.StreamPrices(request)
    await stream.read()
    stream.cancel()
    assert stream.cancelled()
    assert await stream.code() == grpc.StatusCode.CANCELLED


async def test_unary_call_cancelled_by_caller(streaming_stub):
    request = streaming_pb2.EchoRequest(text="never")
    request.delay.FromSeconds(30)
    call = streaming_stub.Echo(request)
    await asyncio.sleep(0.1)
    call.cancel()
    with pytest.raises(asyncio.CancelledError):
        await call
    assert await call.code() == grpc.StatusCode.CANCELLED
