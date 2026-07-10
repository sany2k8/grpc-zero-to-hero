"""Operational surface: health checking (grpc.health.v1), server reflection,
and channelz introspection, all queried programmatically.

The same endpoints work with standard tooling:
  grpcurl -plaintext localhost:50051 list
  grpcurl -plaintext localhost:50051 grpc.health.v1.Health/Check

Run:  uv run python -m client.demos.health_reflection
"""

import asyncio

from grpc_channelz.v1 import channelz_pb2, channelz_pb2_grpc
from grpc_health.v1 import health_pb2, health_pb2_grpc
from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc

from client.channel import insecure_channel
from client.demos._common import banner, demo_args


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        banner("health check: overall server and per-service status")
        health = health_pb2_grpc.HealthStub(channel)
        for service in ("", "inventory.v1.InventoryService", "streaming.v1.StreamingService"):
            response = await health.Check(health_pb2.HealthCheckRequest(service=service))
            label = service or "(overall)"
            print(f"  {label}: {health_pb2.HealthCheckResponse.ServingStatus.Name(response.status)}")

        banner("health check for an unknown service -> NOT_FOUND")
        try:
            await health.Check(health_pb2.HealthCheckRequest(service="nope.v1.Nope"))
        except Exception as error:  # AioRpcError
            print(f"  {error.code().name}")

        banner("server reflection: discover services without any .proto files")
        reflection_stub = reflection_pb2_grpc.ServerReflectionStub(channel)

        async def requests():
            yield reflection_pb2.ServerReflectionRequest(list_services="")

        async for reply in reflection_stub.ServerReflectionInfo(requests()):
            for service in reply.list_services_response.service:
                print(f"  {service.name}")

        banner("channelz: server socket/call counts")
        channelz_stub = channelz_pb2_grpc.ChannelzStub(channel)
        servers = await channelz_stub.GetServers(channelz_pb2.GetServersRequest(start_server_id=0))
        for server in servers.server:
            data = server.data
            print(f"  server id={server.ref.server_id} calls: started={data.calls_started} "
                  f"succeeded={data.calls_succeeded} failed={data.calls_failed}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
