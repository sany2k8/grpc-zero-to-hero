"""Client streaming RPCs (async): the client sends an async generator of
requests, the server answers once at the end.

Run:  uv run python -m client.demos.client_streaming
"""

import asyncio
import random

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def telemetry_points(n: int):
    for i in range(n):
        point = streaming_pb2.TelemetryPoint(
            device_id=f"sensor-{i % 3}", value=random.gauss(20.0, 5.0)
        )
        point.at.GetCurrentTime()
        yield point
        await asyncio.sleep(0.02)


async def new_items(names: list[str]):
    for name in names:
        yield inventory_pb2.CreateItemRequest(item=inventory_pb2.Item(name=name, quantity=1))


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        banner("UploadTelemetry: 30 points streamed up, one summary back")
        streaming = streaming_pb2_grpc.StreamingServiceStub(channel)
        summary = await streaming.UploadTelemetry(telemetry_points(30))
        print(f"  count={summary.count} min={summary.min:.2f} max={summary.max:.2f} mean={summary.mean:.2f}")
        for device, count in sorted(summary.points_per_device.items()):
            print(f"  {device}: {count} points")

        banner("BulkCreateItems: invalid entries counted, not fatal")
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        result = await inventory.BulkCreateItems(new_items(["Bolt", "", "Nut"]))  # "" fails validation
        print(f"  created={result.created} failed={result.failed} ids={list(result.created_ids)}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
