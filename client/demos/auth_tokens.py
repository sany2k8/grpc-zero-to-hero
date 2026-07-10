"""Token auth three ways: metadata interceptor, channel-level credentials,
and per-RPC credentials. The last two require TLS, because gRPC refuses to
attach call credentials to plaintext connections.

Setup:
  ./scripts/gen_certs.sh
  uv run python -m server.main --tls --auth-token secret123

Run:  uv run python -m client.demos.auth_tokens --token secret123
"""

import asyncio

import grpc

from client.channel import secure_channel, tls_channel_credentials
from client.demos._common import banner, demo_args
from client.interceptors.auth import auth_interceptors
from inventory.v1 import inventory_pb2, inventory_pb2_grpc


async def get_item(channel, **call_kwargs):
    stub = inventory_pb2_grpc.InventoryServiceStub(channel)
    return await stub.GetItem(inventory_pb2.GetItemRequest(id="widget-1"), **call_kwargs)


async def main(target: str, token: str) -> None:
    banner("1. interceptor injects 'authorization' metadata (works on any channel)")
    async with secure_channel(target, interceptors=auth_interceptors(token)) as channel:
        item = await get_item(channel)
        print(f"  ok: {item.id}")

    banner("2. channel-level credentials: composite(TLS, access_token)")
    # Every call on this channel automatically carries the token; use this
    # when one identity covers the whole channel lifetime.
    call_creds = grpc.access_token_call_credentials(token)
    async with secure_channel(target, call_credentials=call_creds) as channel:
        item = await get_item(channel)
        print(f"  ok: {item.id}")

    banner("3. per-RPC credentials: token passed to a single call")
    # Use when different calls act as different principals, or tokens rotate
    # mid-channel. The channel itself carries only TLS.
    async with grpc.aio.secure_channel(target, tls_channel_credentials()) as channel:
        item = await get_item(channel, credentials=grpc.access_token_call_credentials(token))
        print(f"  ok: {item.id}")

        banner("3b. same channel, call WITHOUT credentials -> UNAUTHENTICATED")
        try:
            await get_item(channel)
            print("  succeeded: server is running without --auth-token")
        except grpc.aio.AioRpcError as error:
            print(f"  {error.code().name}: {error.details()}")


if __name__ == "__main__":
    args = demo_args(__doc__, **{"--token": {"default": "secret123", "help": "bearer token"}})
    asyncio.run(main(args.target, args.token))
