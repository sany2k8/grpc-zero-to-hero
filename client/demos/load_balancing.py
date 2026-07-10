"""Client-side load balancing with the round_robin policy.

The client needs a resolver that yields multiple addresses:
  - ipv4:host:port,host:port,...  static list (local demo)
  - dns:///name:port              DNS A/AAAA records (docker-compose demo)

Local:   uv run python -m server.main --port 50051 --server-id a &
         uv run python -m server.main --port 50052 --server-id b &
         uv run python -m server.main --port 50053 --server-id c &
         uv run python -m client.demos.load_balancing \
             --target ipv4:127.0.0.1:50051,127.0.0.1:50052,127.0.0.1:50053

Docker:  docker compose up --build --scale server=3 lb-demo
"""

import asyncio
from collections import Counter

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def run_calls(target: str, lb_policy: str | None, calls: int) -> Counter:
    served_by: Counter[str] = Counter()
    async with insecure_channel(target, lb_policy=lb_policy) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        for _ in range(calls):
            response = await stub.Echo(streaming_pb2.EchoRequest(text="lb probe"), timeout=5)
            served_by[response.served_by] += 1
    return served_by


async def main(target: str, calls: int) -> None:
    banner(f"default policy (pick_first), {calls} calls")
    for server, count in (await run_calls(target, None, calls)).items():
        print(f"  {server}: {count} calls")
    print("  pick_first pins all traffic to one backend")

    banner(f"round_robin, {calls} calls")
    for server, count in sorted((await run_calls(target, "round_robin", calls)).items()):
        print(f"  {server}: {count} calls")
    print("  round_robin rotates across every resolved backend")


if __name__ == "__main__":
    args = demo_args(__doc__, **{"--calls": {"type": int, "default": 12}})
    asyncio.run(main(args.target, args.calls))
