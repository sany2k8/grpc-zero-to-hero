"""Server streaming, client streaming, and bidirectional streaming."""

import asyncio

import grpc

from inventory.v1 import inventory_pb2
from streaming.v1 import streaming_pb2


async def test_server_streaming_list_items(inventory_stub):
    items = [item async for item in inventory_stub.ListItems(inventory_pb2.ListItemsRequest())]
    assert len(items) == 3
    assert [item.id for item in items] == sorted(item.id for item in items)


async def test_server_streaming_filter_and_page_size(inventory_stub):
    request = inventory_pb2.ListItemsRequest(status_filter=inventory_pb2.ITEM_STATUS_ACTIVE)
    items = [item async for item in inventory_stub.ListItems(request)]
    assert [item.id for item in items] == ["widget-1"]

    request = inventory_pb2.ListItemsRequest()
    request.pagination.page_size = 2
    items = [item async for item in inventory_stub.ListItems(request)]
    assert len(items) == 2


async def test_server_streaming_bounded_price_stream(streaming_stub):
    request = streaming_pb2.PriceRequest(symbols=["A", "B"], updates_per_symbol=3)
    request.interval.FromMilliseconds(10)
    updates = [update async for update in streaming_stub.StreamPrices(request)]
    assert len(updates) == 6  # 2 symbols x 3 rounds
    assert {update.symbol for update in updates} == {"A", "B"}


async def test_client_streaming_telemetry_summary(streaming_stub):
    async def points():
        for value in [1.0, 2.0, 3.0, 4.0]:
            yield streaming_pb2.TelemetryPoint(device_id="dev-1", value=value)

    summary = await streaming_stub.UploadTelemetry(points())
    assert summary.count == 4
    assert summary.min == 1.0
    assert summary.max == 4.0
    assert summary.mean == 2.5
    assert summary.points_per_device["dev-1"] == 4


async def test_client_streaming_bulk_create_counts_failures(inventory_stub):
    async def requests():
        yield inventory_pb2.CreateItemRequest(item=inventory_pb2.Item(name="ok-1"))
        yield inventory_pb2.CreateItemRequest(item=inventory_pb2.Item(name=""))  # invalid
        yield inventory_pb2.CreateItemRequest(item=inventory_pb2.Item(name="ok-2"))

    summary = await inventory_stub.BulkCreateItems(requests())
    assert summary.created == 2
    assert summary.failed == 1
    assert len(summary.created_ids) == 2


async def test_bidi_chat_reads_and_writes_are_independent(streaming_stub):
    call = streaming_stub.Chat()

    welcome = await call.read()
    assert "welcome" in welcome.text

    # "again" asks the server for two replies to one request: no 1:1 pairing.
    await call.write(streaming_pb2.ChatMessage(user="t", text="say it again"))
    first = await call.read()
    second = await call.read()
    assert "1/2" in first.text and "2/2" in second.text

    await call.done_writing()
    assert await call.read() == grpc.aio.EOF
    assert await call.code() == grpc.StatusCode.OK


async def test_cancelling_stream_leaves_server_usable(streaming_stub):
    request = streaming_pb2.PriceRequest(symbols=["X"])  # unbounded
    request.interval.FromMilliseconds(10)
    stream = streaming_stub.StreamPrices(request)
    received = 0
    async for _ in stream:
        received += 1
        if received == 3:
            stream.cancel()
            break
    assert stream.cancelled()

    # The server handled the CancelledError and still serves new RPCs.
    response = await streaming_stub.Echo(streaming_pb2.EchoRequest(text="alive"))
    assert response.text == "alive"
