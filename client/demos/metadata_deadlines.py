"""Metadata (headers/trailers), deadlines, deadline propagation across a
chained call, and cancellation from the client side.

Run:  uv run python -m client.demos.metadata_deadlines
"""

import asyncio

import grpc

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)

        banner("custom metadata: request headers out, initial + trailing metadata back")
        call = stub.Echo(
            streaming_pb2.EchoRequest(text="with metadata"),
            metadata=(("x-request-id", "demo-rid-123"), ("x-client-version", "1.0")),
        )
        response = await call
        print(f"  response: {response.text}")
        print(f"  initial metadata : {dict(await call.initial_metadata()) or '(none)'}")
        trailing = {k: v for k, v in (await call.trailing_metadata() or ()) if not k.endswith('-bin')}
        print(f"  trailing metadata: {trailing}")

        banner("deadline: client allows 1s, server needs 3s -> DEADLINE_EXCEEDED")
        slow = streaming_pb2.EchoRequest(text="slow")
        slow.delay.FromSeconds(3)
        try:
            await stub.Echo(slow, timeout=1.0)
        except grpc.aio.AioRpcError as error:
            print(f"  {error.code().name} after ~1s: {error.details()}")

        banner("deadline propagation: server chains a downstream call within our budget")
        # The server forwards its remaining time_remaining() to the nested
        # Echo call; watch the server log for the budget arithmetic.
        response = await stub.Echo(streaming_pb2.EchoRequest(text="chain:propagated"), timeout=5.0)
        print(f"  {response.text}")

        banner("client-side cancellation of a server stream")
        request = streaming_pb2.PriceRequest(symbols=["ACME"])  # unbounded stream
        request.interval.FromMilliseconds(100)
        stream = stub.StreamPrices(request)
        received = 0
        async for _ in stream:
            received += 1
            if received == 5:
                stream.cancel()  # server sees asyncio.CancelledError
                break
        print(f"  cancelled after {received} updates; call status: {(await stream.code()).name}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
