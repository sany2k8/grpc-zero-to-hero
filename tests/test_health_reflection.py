"""Health checking protocol, reflection, and graceful-shutdown health flip."""

import grpc
import pytest
from grpc_health.v1 import health_pb2, health_pb2_grpc
from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc


async def test_health_serving(channel):
    stub = health_pb2_grpc.HealthStub(channel)
    for service in ("", "inventory.v1.InventoryService", "streaming.v1.StreamingService"):
        response = await stub.Check(health_pb2.HealthCheckRequest(service=service))
        assert response.status == health_pb2.HealthCheckResponse.SERVING


async def test_health_unknown_service_not_found(channel):
    stub = health_pb2_grpc.HealthStub(channel)
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await stub.Check(health_pb2.HealthCheckRequest(service="ghost.v1.Ghost"))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND


async def test_graceful_shutdown_flips_health_to_not_serving(auth_server):
    target, health_servicer = auth_server
    async with grpc.aio.insecure_channel(target) as channel:
        stub = health_pb2_grpc.HealthStub(channel)
        before = await stub.Check(health_pb2.HealthCheckRequest())
        assert before.status == health_pb2.HealthCheckResponse.SERVING

        # This is what server/main.py calls when SIGTERM arrives, before
        # draining: load balancers see NOT_SERVING and stop sending traffic.
        await health_servicer.enter_graceful_shutdown()

        after = await stub.Check(health_pb2.HealthCheckRequest())
        assert after.status == health_pb2.HealthCheckResponse.NOT_SERVING


async def test_reflection_lists_services(channel):
    stub = reflection_pb2_grpc.ServerReflectionStub(channel)

    async def requests():
        yield reflection_pb2.ServerReflectionRequest(list_services="")

    services = set()
    async for reply in stub.ServerReflectionInfo(requests()):
        services.update(s.name for s in reply.list_services_response.service)

    assert "inventory.v1.InventoryService" in services
    assert "streaming.v1.StreamingService" in services
    assert "grpc.health.v1.Health" in services
