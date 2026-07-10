"""Client interceptors in action: logging (request-id injection), auth token
injection, and retry-with-backoff, all composed on one channel.

Start the server with auth enabled to see the auth interceptor matter:
  uv run python -m server.main --auth-token secret123

Run:  uv run python -m client.demos.interceptors_demo --token secret123
"""

import asyncio

import grpc

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from client.interceptors.auth import auth_interceptors
from client.interceptors.logging import LoggingInterceptor
from client.interceptors.retry import RetryInterceptor
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str, token: str) -> None:
    interceptors = [
        LoggingInterceptor(),          # outermost: logs the final outcome
        RetryInterceptor(max_attempts=4),
        *auth_interceptors(token),     # innermost: token applied to every attempt
    ]
    async with insecure_channel(target, interceptors=interceptors) as channel:
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        streaming = streaming_pb2_grpc.StreamingServiceStub(channel)

        banner("unary call through logging + retry + auth interceptors")
        item = await inventory.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
        print(f"  got {item.id}")

        banner("retry interceptor: FlakyEcho fails twice, then succeeds")
        response = await streaming.FlakyEcho(
            streaming_pb2.FlakyEchoRequest(key="interceptor-demo", fail_first=2, text="persistent")
        )
        print(f"  {response.text}")

    banner("without the auth interceptor (only matters if server has --auth-token)")
    async with insecure_channel(target) as channel:
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        try:
            await inventory.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
            print("  succeeded: server is running without --auth-token")
        except grpc.aio.AioRpcError as error:
            print(f"  {error.code().name}: {error.details()}")


if __name__ == "__main__":
    args = demo_args(__doc__, **{"--token": {"default": "secret123", "help": "bearer token"}})
    asyncio.run(main(args.target, args.token))
