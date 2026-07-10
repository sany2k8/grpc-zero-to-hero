"""Server-side call metrics collection.

Counts completed calls per (method, outcome) and tracks simple latency
sums so an average can be reported. In a real service this would feed
Prometheus or OpenTelemetry; here it is a plain in-memory counter whose
snapshot is logged on graceful shutdown (see server/main.py).
"""

import time
from collections import Counter

import grpc

from server.interceptors.wrapping import current_behavior, is_app_method, replace_behavior


class Metrics:
    def __init__(self):
        self.calls: Counter[tuple[str, str]] = Counter()
        self.latency_ms_total: Counter[str] = Counter()

    def record(self, method: str, outcome: str, elapsed_ms: float) -> None:
        self.calls[(method, outcome)] += 1
        self.latency_ms_total[method] += elapsed_ms

    def snapshot(self) -> list[str]:
        lines = []
        for (method, outcome), count in sorted(self.calls.items()):
            total_for_method = sum(n for (m, _), n in self.calls.items() if m == method)
            avg = self.latency_ms_total[method] / total_for_method
            lines.append(f"{method} {outcome}={count} avg={avg:.1f}ms")
        return lines


def _outcome(context, exc: BaseException | None) -> str:
    if exc is None:
        return "OK"
    # After context.abort() the servicer context knows the status code.
    try:
        code = context.code()
        if code is not None:
            return code.name if hasattr(code, "name") else str(code)
    except Exception:
        pass
    return type(exc).__name__


class MetricsInterceptor(grpc.aio.ServerInterceptor):
    def __init__(self, metrics: Metrics):
        self.metrics = metrics

    async def intercept_service(self, continuation, handler_call_details):
        handler = await continuation(handler_call_details)
        method = handler_call_details.method
        if handler is None or not is_app_method(method):
            return handler

        behavior = current_behavior(handler)
        response_streaming = bool(handler.unary_stream or handler.stream_stream)
        metrics = self.metrics

        if response_streaming:
            async def wrapped(request_or_iterator, context):
                start = time.perf_counter()
                try:
                    async for response in behavior(request_or_iterator, context):
                        yield response
                except BaseException as exc:
                    metrics.record(method, _outcome(context, exc), (time.perf_counter() - start) * 1000)
                    raise
                metrics.record(method, "OK", (time.perf_counter() - start) * 1000)
        else:
            async def wrapped(request_or_iterator, context):
                start = time.perf_counter()
                try:
                    response = await behavior(request_or_iterator, context)
                except BaseException as exc:
                    metrics.record(method, _outcome(context, exc), (time.perf_counter() - start) * 1000)
                    raise
                metrics.record(method, "OK", (time.perf_counter() - start) * 1000)
                return response

        return replace_behavior(handler, wrapped)
