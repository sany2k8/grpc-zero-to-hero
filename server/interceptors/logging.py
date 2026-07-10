"""Server-side request logging with request-id correlation.

Every RPC gets a request id: taken from the client's x-request-id metadata
if present, generated otherwise. The id is stored in a contextvar so that
any log line emitted while handling the RPC (services included) carries it.
See server/main.py for the logging.Filter that injects it into records.
"""

import contextvars
import logging
import time
import uuid

import grpc

from server.interceptors.wrapping import current_behavior, is_app_method, replace_behavior

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

log = logging.getLogger("server.access")


class RequestLoggingInterceptor(grpc.aio.ServerInterceptor):
    async def intercept_service(self, continuation, handler_call_details):
        handler = await continuation(handler_call_details)
        method = handler_call_details.method
        if handler is None or not is_app_method(method):
            return handler

        metadata = dict(handler_call_details.invocation_metadata or ())
        request_id = metadata.get("x-request-id") or uuid.uuid4().hex[:12]

        behavior = current_behavior(handler)
        response_streaming = bool(handler.unary_stream or handler.stream_stream)

        if response_streaming:
            # Streaming behaviors are async generator functions; the wrapper
            # must be one too, re-yielding each response.
            async def wrapped(request_or_iterator, context):
                token = request_id_var.set(request_id)
                start = time.perf_counter()
                sent = 0
                try:
                    async for response in behavior(request_or_iterator, context):
                        sent += 1
                        yield response
                    log.info(
                        "%s finished stream: %d message(s) in %.1fms",
                        method, sent, (time.perf_counter() - start) * 1000,
                    )
                except BaseException as exc:
                    # Includes asyncio.CancelledError (client cancelled or
                    # deadline hit) and grpc aborts.
                    log.info(
                        "%s ended after %d message(s) in %.1fms: %s",
                        method, sent, (time.perf_counter() - start) * 1000,
                        type(exc).__name__,
                    )
                    raise
                finally:
                    request_id_var.reset(token)
        else:
            async def wrapped(request_or_iterator, context):
                token = request_id_var.set(request_id)
                start = time.perf_counter()
                try:
                    response = await behavior(request_or_iterator, context)
                    log.info(
                        "%s ok in %.1fms",
                        method, (time.perf_counter() - start) * 1000,
                    )
                    return response
                except BaseException as exc:
                    log.info(
                        "%s failed in %.1fms: %s",
                        method, (time.perf_counter() - start) * 1000,
                        type(exc).__name__,
                    )
                    raise
                finally:
                    request_id_var.reset(token)

        return replace_behavior(handler, wrapped)
