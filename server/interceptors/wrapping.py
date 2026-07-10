"""Utilities shared by the server interceptors.

grpc.aio server interceptors work by returning a (possibly replaced)
RpcMethodHandler from intercept_service(). To run code around the actual
RPC you rebuild the handler with a wrapped behavior. These helpers keep
that mechanical part in one place.
"""

import grpc

# Interceptors only apply themselves to this project's services. Framework
# services (health, reflection, channelz) are left untouched so they stay
# reachable without auth and their handlers never need wrapping.
APP_PACKAGE_PREFIXES = ("/inventory.", "/streaming.")


def is_app_method(method: str) -> bool:
    return method.startswith(APP_PACKAGE_PREFIXES)


def replace_behavior(handler: grpc.RpcMethodHandler, behavior) -> grpc.RpcMethodHandler:
    """Rebuild `handler` with `behavior`, keeping its (de)serializers."""
    if handler.unary_unary:
        factory = grpc.unary_unary_rpc_method_handler
    elif handler.unary_stream:
        factory = grpc.unary_stream_rpc_method_handler
    elif handler.stream_unary:
        factory = grpc.stream_unary_rpc_method_handler
    else:
        factory = grpc.stream_stream_rpc_method_handler
    return factory(
        behavior,
        request_deserializer=handler.request_deserializer,
        response_serializer=handler.response_serializer,
    )


def current_behavior(handler: grpc.RpcMethodHandler):
    return (
        handler.unary_unary
        or handler.unary_stream
        or handler.stream_unary
        or handler.stream_stream
    )
