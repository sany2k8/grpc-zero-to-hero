"""Error paths: every status code the services produce, plus recovery of
rich error details and the service-config retry policy."""

import grpc
import pytest
from google.rpc import error_details_pb2
from grpc_status import rpc_status

from client.channel import RETRY_SERVICE_CONFIG
from common.v1 import errors_pb2
from inventory.v1 import inventory_pb2
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


def unpack_details(error):
    """Return {message_class: instance} for every detail in the rich status."""
    status = rpc_status.from_call(error)
    assert status is not None, "expected grpc-status-details-bin in trailers"
    found = {}
    for any_detail in status.details:
        for cls in (errors_pb2.ErrorDetail, error_details_pb2.BadRequest, error_details_pb2.ResourceInfo):
            if any_detail.Is(cls.DESCRIPTOR):
                message = cls()
                any_detail.Unpack(message)
                found[cls] = message
    return found


async def test_not_found_carries_rich_details(inventory_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await inventory_stub.GetItem(inventory_pb2.GetItemRequest(id="ghost"))
    error = exc_info.value
    assert error.code() == grpc.StatusCode.NOT_FOUND

    details = unpack_details(error)
    custom = details[errors_pb2.ErrorDetail]
    assert custom.reason == "ITEM_NOT_FOUND"
    assert custom.domain == "inventory.v1"
    assert custom.retryable is False
    assert custom.metadata["resource_id"] == "ghost"
    assert details[error_details_pb2.ResourceInfo].resource_name == "ghost"


async def test_invalid_argument_carries_field_violations(inventory_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await inventory_stub.GetItem(inventory_pb2.GetItemRequest(id=""))
    error = exc_info.value
    assert error.code() == grpc.StatusCode.INVALID_ARGUMENT

    bad_request = unpack_details(error)[error_details_pb2.BadRequest]
    assert bad_request.field_violations[0].field == "id"


async def test_already_exists(inventory_stub):
    request = inventory_pb2.CreateItemRequest(
        item=inventory_pb2.Item(id="widget-1", name="dup")
    )
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await inventory_stub.CreateItem(request)
    assert exc_info.value.code() == grpc.StatusCode.ALREADY_EXISTS


async def test_deadline_exceeded(streaming_stub):
    request = streaming_pb2.EchoRequest(text="slow")
    request.delay.FromSeconds(5)
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await streaming_stub.Echo(request, timeout=0.2)
    assert exc_info.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED


async def test_unavailable_from_flaky_echo(streaming_stub):
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await streaming_stub.FlakyEcho(
            streaming_pb2.FlakyEchoRequest(key="always", fail_first=100, text="x")
        )
    assert exc_info.value.code() == grpc.StatusCode.UNAVAILABLE


async def test_unimplemented_for_unknown_method(channel):
    # Calling a method the server never registered.
    rpc = channel.unary_unary(
        "/streaming.v1.StreamingService/DoesNotExist",
        request_serializer=lambda m: b"",
        response_deserializer=lambda b: b,
    )
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await rpc(b"")
    assert exc_info.value.code() == grpc.StatusCode.UNIMPLEMENTED


async def test_service_config_retries_unavailable(target):
    # Channel-level retry policy: 2 failures are retried transparently and
    # the application sees only the final success.
    async with grpc.aio.insecure_channel(
        target,
        options=[("grpc.service_config", RETRY_SERVICE_CONFIG), ("grpc.enable_retries", 1)],
    ) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        response = await stub.FlakyEcho(
            streaming_pb2.FlakyEchoRequest(key="retry-test", fail_first=2, text="ok")
        )
        assert "attempt 3" in response.text
