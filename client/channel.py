"""Channel construction helpers shared by all demos and tests.

Covers channel options (keepalive, message-size caps), retry policy via
service config JSON, client-side load balancing policy selection, and
TLS/mTLS channel credentials.
"""

import json
import pathlib

import grpc

CERTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "certs"

# Retry policy expressed as service config JSON. The channel retries
# transparently: application code makes one call and never sees the failed
# attempts. Only codes listed in retryableStatusCodes are retried, so this
# is safe for idempotent RPCs only. Demo: client/demos/retry_config.py
RETRY_SERVICE_CONFIG = json.dumps(
    {
        "methodConfig": [
            {
                "name": [{"service": "streaming.v1.StreamingService", "method": "FlakyEcho"}],
                "retryPolicy": {
                    "maxAttempts": 4,
                    "initialBackoff": "0.1s",
                    "maxBackoff": "2s",
                    "backoffMultiplier": 2.0,
                    "retryableStatusCodes": ["UNAVAILABLE"],
                },
            }
        ]
    }
)


def default_options(
    service_config: str | None = None,
    lb_policy: str | None = None,
) -> list[tuple[str, int | str]]:
    options: list[tuple[str, int | str]] = [
        # Keepalive: ping an idle connection so NATs/proxies don't drop it
        # and dead peers are detected.
        ("grpc.keepalive_time_ms", 30_000),
        ("grpc.keepalive_timeout_ms", 10_000),
        # Message-size caps (both directions), matching the server's.
        ("grpc.max_receive_message_length", 10 * 1024 * 1024),
        ("grpc.max_send_message_length", 10 * 1024 * 1024),
    ]
    if lb_policy:
        # "round_robin" spreads calls across all resolved backend addresses;
        # the default "pick_first" pins every call to one backend.
        options.append(("grpc.lb_policy_name", lb_policy))
    if service_config:
        options.append(("grpc.service_config", service_config))
        options.append(("grpc.enable_retries", 1))
    return options


def insecure_channel(target: str, interceptors=None, **kwargs) -> grpc.aio.Channel:
    return grpc.aio.insecure_channel(
        target, options=default_options(**kwargs), interceptors=interceptors
    )


def tls_channel_credentials(mtls: bool = False) -> grpc.ChannelCredentials:
    """TLS credentials trusting our local CA; with mtls=True the client also
    presents its own certificate (required by a --mtls server)."""
    ca_crt = (CERTS_DIR / "ca.crt").read_bytes()
    if not mtls:
        return grpc.ssl_channel_credentials(root_certificates=ca_crt)
    return grpc.ssl_channel_credentials(
        root_certificates=ca_crt,
        private_key=(CERTS_DIR / "client.key").read_bytes(),
        certificate_chain=(CERTS_DIR / "client.crt").read_bytes(),
    )


def secure_channel(
    target: str,
    mtls: bool = False,
    call_credentials: grpc.CallCredentials | None = None,
    interceptors=None,
    **kwargs,
) -> grpc.aio.Channel:
    credentials = tls_channel_credentials(mtls=mtls)
    if call_credentials is not None:
        # Channel-level auth: composite credentials attach the call
        # credentials (e.g. a bearer token) to every RPC on this channel.
        credentials = grpc.composite_channel_credentials(credentials, call_credentials)
    return grpc.aio.secure_channel(
        target, credentials, options=default_options(**kwargs), interceptors=interceptors
    )
