"""Error handling: standard status codes, rich error details recovered from
grpc-status-details-bin, and a retry vs fail-fast decision driven by the
server's structured ErrorDetail.

Run:  uv run python -m client.demos.errors
"""

import asyncio

import grpc
from google.rpc import error_details_pb2
from grpc_status import rpc_status

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from common.v1 import errors_pb2
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc

# Which codes are worth retrying is a per-code policy decision, not a
# property of the code itself. This table is the classic starting point.
RETRY_HINTS = {
    grpc.StatusCode.UNAVAILABLE: "retry with backoff (transient infra failure)",
    grpc.StatusCode.DEADLINE_EXCEEDED: "retry with a larger deadline, if the op is idempotent",
    grpc.StatusCode.RESOURCE_EXHAUSTED: "retry after backing off (rate limited)",
    grpc.StatusCode.NOT_FOUND: "fail fast (retrying won't create the resource)",
    grpc.StatusCode.INVALID_ARGUMENT: "fail fast (the request itself is wrong)",
    grpc.StatusCode.ALREADY_EXISTS: "fail fast (idempotent create already happened)",
    grpc.StatusCode.UNAUTHENTICATED: "fail fast (fix credentials first)",
}


def describe(error: grpc.aio.AioRpcError) -> None:
    code = error.code()
    print(f"  code    : {code.name}")
    print(f"  message : {error.details()}")
    print(f"  policy  : {RETRY_HINTS.get(code, 'no default policy')}")

    # Rich details ride in the grpc-status-details-bin trailer.
    status = rpc_status.from_call(error)
    if status is None:
        return
    for any_detail in status.details:
        if any_detail.Is(errors_pb2.ErrorDetail.DESCRIPTOR):
            detail = errors_pb2.ErrorDetail()
            any_detail.Unpack(detail)
            print(f"  custom  : reason={detail.reason} domain={detail.domain} "
                  f"retryable={detail.retryable} metadata={dict(detail.metadata)}")
        elif any_detail.Is(error_details_pb2.BadRequest.DESCRIPTOR):
            bad_request = error_details_pb2.BadRequest()
            any_detail.Unpack(bad_request)
            for violation in bad_request.field_violations:
                print(f"  standard: BadRequest field={violation.field!r}: {violation.description}")
        elif any_detail.Is(error_details_pb2.ResourceInfo.DESCRIPTOR):
            info = error_details_pb2.ResourceInfo()
            any_detail.Unpack(info)
            print(f"  standard: ResourceInfo type={info.resource_type} name={info.resource_name}")


async def expect_error(coro_or_call, label: str) -> None:
    banner(label)
    try:
        await coro_or_call
        print("  unexpectedly succeeded")
    except grpc.aio.AioRpcError as error:
        describe(error)


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        streaming = streaming_pb2_grpc.StreamingServiceStub(channel)

        await expect_error(
            inventory.GetItem(inventory_pb2.GetItemRequest(id="no-such-id")),
            "NOT_FOUND with ResourceInfo + custom ErrorDetail",
        )
        await expect_error(
            inventory.GetItem(inventory_pb2.GetItemRequest(id="")),
            "INVALID_ARGUMENT with BadRequest field violations",
        )
        await expect_error(
            inventory.CreateItem(inventory_pb2.CreateItemRequest(
                item=inventory_pb2.Item(id="widget-1", name="duplicate"))),
            "ALREADY_EXISTS",
        )

        banner("DEADLINE_EXCEEDED: 3s server delay against a 0.5s deadline")
        request = streaming_pb2.EchoRequest(text="too slow")
        request.delay.FromSeconds(3)
        try:
            await streaming.Echo(request, timeout=0.5)
        except grpc.aio.AioRpcError as error:
            describe(error)

        banner("UNAVAILABLE from FlakyEcho (no retry policy on this channel)")
        try:
            await streaming.FlakyEcho(streaming_pb2.FlakyEchoRequest(
                key="errors-demo", fail_first=1000, text="x"))
        except grpc.aio.AioRpcError as error:
            describe(error)


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
