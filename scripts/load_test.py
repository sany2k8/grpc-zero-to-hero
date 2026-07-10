"""Basic load test: unary latency percentiles and streaming throughput.

Run:  uv run python -m server.main                       (separate terminal)
      uv run python scripts/load_test.py [--target ...] [--unary-calls 500]
"""

import argparse
import asyncio
import statistics
import time

import grpc

from streaming.v1 import streaming_pb2, streaming_pb2_grpc


def report_latency(label: str, samples_ms: list[float]) -> None:
    samples_ms.sort()
    n = len(samples_ms)
    print(f"{label}: n={n}")
    print(f"  mean={statistics.mean(samples_ms):.2f}ms "
          f"p50={samples_ms[n // 2]:.2f}ms "
          f"p95={samples_ms[int(n * 0.95)]:.2f}ms "
          f"p99={samples_ms[min(int(n * 0.99), n - 1)]:.2f}ms "
          f"max={samples_ms[-1]:.2f}ms")


async def unary_latency(stub, calls: int, concurrency: int) -> None:
    semaphore = asyncio.Semaphore(concurrency)
    samples: list[float] = []

    async def one_call(i: int) -> None:
        async with semaphore:
            start = time.perf_counter()
            await stub.Echo(streaming_pb2.EchoRequest(text=f"load-{i}"))
            samples.append((time.perf_counter() - start) * 1000)

    start = time.perf_counter()
    await asyncio.gather(*(one_call(i) for i in range(calls)))
    elapsed = time.perf_counter() - start
    report_latency(f"unary Echo (concurrency={concurrency})", samples)
    print(f"  throughput: {calls / elapsed:.0f} calls/s")


async def server_streaming_throughput(stub, messages: int) -> None:
    request = streaming_pb2.PriceRequest(symbols=["LOAD"], updates_per_symbol=messages)
    request.interval.FromNanoseconds(1)  # effectively no pacing
    start = time.perf_counter()
    received = 0
    async for _ in stub.StreamPrices(request):
        received += 1
    elapsed = time.perf_counter() - start
    print(f"server streaming: {received} messages in {elapsed:.2f}s "
          f"= {received / elapsed:.0f} msg/s")


async def client_streaming_throughput(stub, messages: int) -> None:
    async def points():
        for i in range(messages):
            yield streaming_pb2.TelemetryPoint(device_id="load", value=float(i))

    start = time.perf_counter()
    summary = await stub.UploadTelemetry(points())
    elapsed = time.perf_counter() - start
    print(f"client streaming: {summary.count} messages in {elapsed:.2f}s "
          f"= {summary.count / elapsed:.0f} msg/s")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="localhost:50051")
    parser.add_argument("--unary-calls", type=int, default=500)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--stream-messages", type=int, default=5000)
    args = parser.parse_args()

    async with grpc.aio.insecure_channel(args.target) as channel:
        stub = streaming_pb2_grpc.StreamingServiceStub(channel)
        await stub.Echo(streaming_pb2.EchoRequest(text="warmup"))

        await unary_latency(stub, args.unary_calls, args.concurrency)
        await server_streaming_throughput(stub, args.stream_messages)
        await client_streaming_throughput(stub, args.stream_messages)


if __name__ == "__main__":
    asyncio.run(main())
