"""grpc.aio server wiring: services, interceptors, TLS/mTLS, health,
reflection, channelz, keepalive/message-size options, graceful shutdown.

Run:  uv run python -m server.main [--port 50051] [--tls|--mtls]
                                   [--auth-token TOKEN] [--server-id ID]
"""

import argparse
import asyncio
import logging
import os
import pathlib
import signal
import socket

import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc
from grpc_reflection.v1alpha import reflection

from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from server.interceptors.auth import AuthInterceptor
from server.interceptors.logging import RequestLoggingInterceptor, request_id_var
from server.interceptors.metrics import Metrics, MetricsInterceptor
from server.services.inventory import InventoryService
from server.services.streaming import StreamingService
from streaming.v1 import streaming_pb2, streaming_pb2_grpc

log = logging.getLogger("server")

CERTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "certs"

INVENTORY_SERVICE = inventory_pb2.DESCRIPTOR.services_by_name["InventoryService"].full_name
STREAMING_SERVICE = streaming_pb2.DESCRIPTOR.services_by_name["StreamingService"].full_name

# Channel/server options. Keepalive pings keep idle HTTP/2 connections from
# being dropped by middleboxes; the message-size caps guard against runaway
# payloads (defaults are 4 MiB receive / unlimited send).
SERVER_OPTIONS = [
    ("grpc.keepalive_time_ms", 30_000),          # ping every 30s when idle
    ("grpc.keepalive_timeout_ms", 10_000),       # close if no ack in 10s
    ("grpc.keepalive_permit_without_calls", 1),  # ping even with no active RPC
    ("grpc.http2.min_ping_interval_without_data_ms", 15_000),
    ("grpc.max_receive_message_length", 10 * 1024 * 1024),
    ("grpc.max_send_message_length", 10 * 1024 * 1024),
]


class RequestIdFilter(logging.Filter):
    """Stamps every log record with the current RPC's request id, giving
    structured logs that correlate across interceptors and services."""

    def filter(self, record):
        record.request_id = request_id_var.get()
        return True


def configure_logging(level=logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s rid=%(request_id)s %(name)s: %(message)s")
    )
    handler.addFilter(RequestIdFilter())
    logging.basicConfig(level=level, handlers=[handler])


def _server_credentials(mtls: bool) -> grpc.ServerCredentials:
    server_key = (CERTS_DIR / "server.key").read_bytes()
    server_crt = (CERTS_DIR / "server.crt").read_bytes()
    if not mtls:
        return grpc.ssl_server_credentials([(server_key, server_crt)])
    # mTLS: additionally verify that clients present a certificate signed by
    # our CA. root_certificates here is what CLIENT certs are checked against.
    ca_crt = (CERTS_DIR / "ca.crt").read_bytes()
    return grpc.ssl_server_credentials(
        [(server_key, server_crt)],
        root_certificates=ca_crt,
        require_client_auth=True,
    )


async def create_server(
    port: int = 50051,
    tls: bool = False,
    mtls: bool = False,
    auth_token: str | None = None,
    server_id: str | None = None,
):
    """Build (but do not start) a fully wired aio server.

    Returns (server, bound_port, health_servicer, metrics). port=0 binds a
    free port, which is how the test suite runs an in-process server.
    """
    server_id = server_id or os.environ.get("SERVER_ID") or f"{socket.gethostname()}:{port}"
    metrics = Metrics()

    # Interceptor order matters: the first is outermost, so logging observes
    # auth rejections too.
    interceptors: list[grpc.aio.ServerInterceptor] = [RequestLoggingInterceptor()]
    if auth_token:
        interceptors.append(AuthInterceptor(auth_token))
    interceptors.append(MetricsInterceptor(metrics))

    server = grpc.aio.server(interceptors=interceptors, options=SERVER_OPTIONS)

    inventory_service = InventoryService()
    streaming_service = StreamingService(server_id=server_id)
    inventory_pb2_grpc.add_InventoryServiceServicer_to_server(inventory_service, server)
    streaming_pb2_grpc.add_StreamingServiceServicer_to_server(streaming_service, server)

    # Health checking protocol (grpc.health.v1). Clients and orchestrators
    # poll Check or subscribe with Watch.
    health_servicer = health.aio.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(health_servicer, server)

    # Server reflection lets grpcurl/evans discover services without protos.
    service_names = (
        INVENTORY_SERVICE,
        STREAMING_SERVICE,
        health.SERVICE_NAME,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(service_names, server)

    # channelz exposes low-level channel/socket state for debugging (grpcdebug
    # or a channelz UI can read it).
    try:
        from grpc_channelz.v1 import channelz

        channelz.add_channelz_servicer(server)
    except Exception as exc:  # optional feature; never block startup on it
        log.warning("channelz unavailable: %s", exc)

    address = f"[::]:{port}"
    if tls or mtls:
        bound_port = server.add_secure_port(address, _server_credentials(mtls))
    else:
        bound_port = server.add_insecure_port(address)

    streaming_service.self_target = f"localhost:{bound_port}"

    for name in ("", INVENTORY_SERVICE, STREAMING_SERVICE):
        await health_servicer.set(name, health_pb2.HealthCheckResponse.SERVING)

    return server, bound_port, health_servicer, metrics


async def serve(args) -> None:
    server, port, health_servicer, metrics = await create_server(
        port=args.port,
        tls=args.tls,
        mtls=args.mtls,
        auth_token=args.auth_token,
        server_id=args.server_id,
    )
    await server.start()
    mode = "mTLS" if args.mtls else "TLS" if args.tls else "insecure"
    log.info("listening on port %d (%s)%s", port, mode,
             ", auth required" if args.auth_token else "")

    # Graceful shutdown: on SIGINT/SIGTERM flip health to NOT_SERVING (so
    # load balancers stop sending new work), then drain in-flight RPCs for
    # up to --grace seconds before closing.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    await stop.wait()
    log.info("shutdown signal received, draining for up to %.0fs", args.grace)
    await health_servicer.enter_graceful_shutdown()
    await server.stop(grace=args.grace)
    log.info("server stopped; call metrics:")
    for line in metrics.snapshot():
        log.info("  %s", line)


def main() -> None:
    parser = argparse.ArgumentParser(description="gRPC showcase server")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 50051)))
    parser.add_argument("--tls", action="store_true", help="serve with TLS (run scripts/gen_certs.sh first)")
    parser.add_argument("--mtls", action="store_true", help="TLS + require client certificates")
    parser.add_argument("--auth-token", default=os.environ.get("GRPC_AUTH_TOKEN"),
                        help="require 'authorization: Bearer <token>' metadata on app RPCs")
    parser.add_argument("--server-id", default=None, help="instance id reported in EchoResponse.served_by")
    parser.add_argument("--grace", type=float, default=10.0, help="drain window on shutdown, seconds")
    args = parser.parse_args()

    configure_logging()
    asyncio.run(serve(args))


if __name__ == "__main__":
    main()
