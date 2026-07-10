"""TLS and mutual TLS.

Setup:
  ./scripts/gen_certs.sh
  uv run python -m server.main --tls     # server auth only
  uv run python -m server.main --mtls    # + client cert verification

Run:  uv run python -m client.demos.tls [--mtls]
"""

import asyncio

import grpc

from client.channel import secure_channel
from client.demos._common import banner, demo_args
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str, mtls: bool) -> None:
    banner(f"secure channel ({'mTLS: presenting client cert' if mtls else 'TLS: verifying server only'})")
    async with secure_channel(target, mtls=mtls) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        response = await stub.Echo(streaming_pb2.EchoRequest(text="over TLS"))
        print(f"  {response.text} (served_by {response.served_by})")

    if mtls:
        banner("negative case: TLS-only client against an mTLS server")
        try:
            async with secure_channel(target, mtls=False) as channel:
                stub = streaming_pb2_grpc.StreamingServiceStub(channel)
                await stub.Echo(streaming_pb2.EchoRequest(text="no client cert"), timeout=3)
            print("  unexpectedly succeeded (is the server really in --mtls mode?)")
        except grpc.aio.AioRpcError as error:
            print(f"  rejected as expected: {error.code().name}")


if __name__ == "__main__":
    args = demo_args(__doc__, **{"--mtls": {"action": "store_true", "help": "present a client certificate"}})
    asyncio.run(main(args.target, args.mtls))
