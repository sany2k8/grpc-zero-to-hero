"""Client interceptor that logs each call and tags it with a request id.

The x-request-id metadata it adds (when the caller didn't set one) is what
the server's logging interceptor picks up, so one id correlates client and
server log lines for the same RPC.
"""

import logging
import time
import uuid

import grpc

log = logging.getLogger("client")


def _ensure_request_id(client_call_details):
    metadata = grpc.aio.Metadata(*(client_call_details.metadata or ()))
    request_id = dict(metadata).get("x-request-id")
    if request_id is None:
        request_id = uuid.uuid4().hex[:12]
        metadata.add("x-request-id", request_id)
    return client_call_details._replace(metadata=metadata), request_id


class LoggingInterceptor(
    grpc.aio.UnaryUnaryClientInterceptor,
    grpc.aio.UnaryStreamClientInterceptor,
):
    async def intercept_unary_unary(self, continuation, client_call_details, request):
        details, request_id = _ensure_request_id(client_call_details)
        start = time.perf_counter()
        try:
            call = await continuation(details, request)
            response = await call
            log.info(
                "%s OK in %.1fms rid=%s",
                details.method, (time.perf_counter() - start) * 1000, request_id,
            )
            return response
        except grpc.aio.AioRpcError as error:
            log.info(
                "%s %s in %.1fms rid=%s: %s",
                details.method, error.code().name,
                (time.perf_counter() - start) * 1000, request_id, error.details(),
            )
            raise

    async def intercept_unary_stream(self, continuation, client_call_details, request):
        details, request_id = _ensure_request_id(client_call_details)
        log.info("%s stream opened rid=%s", details.method, request_id)
        return await continuation(details, request)
