"""Transparent retries via service config JSON. The channel retries
UNAVAILABLE responses to FlakyEcho with exponential backoff; application
code makes exactly one call and never sees the failed attempts.

Compare with client/demos/interceptors_demo.py, where the retry loop is
explicit application-level code.

Run:  uv run python -m client.demos.retry_config
"""

import asyncio
import time
import uuid

import grpc

from client.channel import RETRY_SERVICE_CONFIG, insecure_channel
from client.demos._common import banner, demo_args
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str) -> None:
    key = f"retry-demo-{uuid.uuid4().hex[:6]}"

    banner("channel WITHOUT retry policy: first UNAVAILABLE bubbles up")
    async with insecure_channel(target) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        try:
            await stub.FlakyEcho(streaming_pb2.FlakyEchoRequest(key=key + "-a", fail_first=2, text="x"))
        except grpc.aio.AioRpcError as error:
            print(f"  {error.code().name}: {error.details()}")

    banner("channel WITH service-config retryPolicy (maxAttempts=4)")
    print(f"  service config: {RETRY_SERVICE_CONFIG}")
    async with insecure_channel(target, service_config=RETRY_SERVICE_CONFIG) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        start = time.perf_counter()
        response = await stub.FlakyEcho(
            streaming_pb2.FlakyEchoRequest(key=key + "-b", fail_first=2, text="transparent retries")
        )
        elapsed = time.perf_counter() - start
        print(f"  {response.text}")
        print(f"  took {elapsed * 1000:.0f}ms -- the backoff delays happened inside the channel")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
