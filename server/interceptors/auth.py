"""Server-side bearer-token authentication.

Rejects application RPCs that do not carry `authorization: Bearer <token>`
metadata. Health, reflection, and channelz stay open so probes and tooling
keep working. The rejection happens before the service method runs, by
swapping in a handler that aborts with UNAUTHENTICATED.
"""

import logging

import grpc

from server.interceptors.wrapping import is_app_method, replace_behavior

log = logging.getLogger("server.auth")


class AuthInterceptor(grpc.aio.ServerInterceptor):
    def __init__(self, token: str):
        self._expected = f"Bearer {token}"

    async def intercept_service(self, continuation, handler_call_details):
        handler = await continuation(handler_call_details)
        method = handler_call_details.method
        if handler is None or not is_app_method(method):
            return handler

        metadata = dict(handler_call_details.invocation_metadata or ())
        provided = metadata.get("authorization")
        if provided == self._expected:
            return handler

        detail = "missing bearer token" if provided is None else "invalid bearer token"
        log.warning("%s rejected: %s", method, detail)
        return self._denied(handler, detail)

    @staticmethod
    def _denied(handler, detail: str):
        # The replacement must match the original handler's streaming shape,
        # otherwise the client sees a framing error instead of a clean status.
        if handler.unary_stream or handler.stream_stream:
            async def deny(request_or_iterator, context):
                await context.abort(grpc.StatusCode.UNAUTHENTICATED, detail)
                yield  # unreachable; makes this an async generator function
        else:
            async def deny(request_or_iterator, context):
                await context.abort(grpc.StatusCode.UNAUTHENTICATED, detail)
        return replace_behavior(handler, deny)
