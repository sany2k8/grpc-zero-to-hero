"""StreamingService: the four RPC shapes plus helpers for the deadline,
cancellation, retry, and load-balancing demos.
"""

import asyncio
import logging
import random
from collections import Counter

import grpc
from google.protobuf import timestamp_pb2

from server.interceptors.logging import request_id_var
from streaming.v1 import streaming_pb2, streaming_pb2_grpc

log = logging.getLogger("server.streaming")


def _now() -> timestamp_pb2.Timestamp:
    ts = timestamp_pb2.Timestamp()
    ts.GetCurrentTime()
    return ts


class StreamingService(streaming_pb2_grpc.StreamingServiceServicer):
    def __init__(self, server_id: str):
        self.server_id = server_id
        # Filled in by create_server() once the port is known; used by the
        # Echo "chain:" mode to call itself as a downstream service.
        self.self_target: str | None = None
        self._flaky_attempts: Counter[str] = Counter()

    # -- server streaming ---------------------------------------------------

    async def StreamPrices(self, request, context):
        if not request.symbols:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "symbols must not be empty")
        interval = request.interval.ToTimedelta().total_seconds()
        if interval == 0 and not request.updates_per_symbol:
            interval = 0.2  # don't spin an unbounded stream flat out
        prices = {symbol: random.uniform(50.0, 150.0) for symbol in request.symbols}
        rounds = 0
        try:
            # updates_per_symbol == 0 streams until the client cancels or
            # its deadline expires; both surface here as CancelledError.
            while not request.updates_per_symbol or rounds < request.updates_per_symbol:
                for symbol in request.symbols:
                    prices[symbol] *= random.uniform(0.99, 1.01)
                    yield streaming_pb2.PriceUpdate(symbol=symbol, price=prices[symbol], at=_now())
                rounds += 1
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            log.info("price stream cancelled by client after %d round(s)", rounds)
            raise

    # -- client streaming ---------------------------------------------------

    async def UploadTelemetry(self, request_iterator, context):
        summary = streaming_pb2.TelemetrySummary()
        total = 0.0
        async for point in request_iterator:
            if summary.count == 0:
                summary.min = summary.max = point.value
            summary.count += 1
            summary.min = min(summary.min, point.value)
            summary.max = max(summary.max, point.value)
            total += point.value
            summary.points_per_device[point.device_id] += 1
        if summary.count:
            summary.mean = total / summary.count
        return summary

    # -- bidirectional streaming ----------------------------------------------

    async def Chat(self, request_iterator, context):
        yield streaming_pb2.ChatMessage(
            user="server", text=f"welcome, this is {self.server_id}", sent_at=_now()
        )
        async for message in request_iterator:
            # Reads and writes are independent: nothing forces one reply per
            # request. Here we reply once normally, twice if asked.
            replies = 2 if "again" in message.text else 1
            for i in range(replies):
                yield streaming_pb2.ChatMessage(
                    user="server",
                    text=f"echo {i + 1}/{replies} to {message.user}: {message.text}",
                    sent_at=_now(),
                )

    # -- unary helpers ---------------------------------------------------------

    async def Echo(self, request, context):
        # Echo the caller's request id back as trailing metadata, so clients
        # can confirm metadata propagation end to end.
        request_id = dict(context.invocation_metadata() or ()).get("x-request-id")
        if request_id:
            context.set_trailing_metadata((("x-request-id", request_id),))

        delay = request.delay.ToTimedelta().total_seconds()
        if delay:
            # If the client's deadline fires first, this sleep is cancelled
            # and the client sees DEADLINE_EXCEEDED.
            await asyncio.sleep(delay)

        if request.text.startswith("chain:") and self.self_target:
            return await self._chained_echo(request, context)

        return streaming_pb2.EchoResponse(text=request.text, served_by=self.server_id)

    async def _chained_echo(self, request, context):
        # Deadline propagation: pass the caller's remaining time budget
        # (minus a safety margin) to the downstream call, so the whole chain
        # respects the original client's deadline. gRPC Python does not do
        # this automatically; the server must forward the budget explicitly.
        remaining = context.time_remaining()
        downstream_timeout = remaining * 0.9 if remaining is not None else None
        log.info(
            "chaining downstream echo, remaining budget %s -> timeout %s",
            f"{remaining:.2f}s" if remaining is not None else "none",
            f"{downstream_timeout:.2f}s" if downstream_timeout is not None else "none",
        )
        async with grpc.aio.insecure_channel(self.self_target) as channel:
            stub = streaming_pb2_grpc.StreamingServiceStub(channel)
            downstream = await stub.Echo(
                streaming_pb2.EchoRequest(text=request.text.removeprefix("chain:")),
                timeout=downstream_timeout,
                # Propagate the request id so the log lines correlate.
                metadata=(("x-request-id", request_id_var.get()),),
            )
        return streaming_pb2.EchoResponse(
            text=f"{downstream.text} (via chained call)", served_by=self.server_id
        )

    async def FlakyEcho(self, request, context):
        attempt = self._flaky_attempts[request.key]
        self._flaky_attempts[request.key] += 1
        if attempt < request.fail_first:
            await context.abort(
                grpc.StatusCode.UNAVAILABLE,
                f"flaky failure {attempt + 1}/{request.fail_first} for key {request.key!r}",
            )
        return streaming_pb2.EchoResponse(
            text=f"{request.text} (succeeded on attempt {attempt + 1})",
            served_by=self.server_id,
        )
