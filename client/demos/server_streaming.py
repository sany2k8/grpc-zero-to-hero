"""Server streaming RPCs (async): iterate responses as they arrive.

Run:  uv run python -m client.demos.server_streaming
"""

import asyncio

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        banner("ListItems: server streams each item")
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        async for item in inventory.ListItems(inventory_pb2.ListItemsRequest()):
            print(f"  {item.id}: {item.name} [{inventory_pb2.ItemStatus.Name(item.status)}]")

        banner("StreamPrices: 3 updates per symbol, then the server ends the stream")
        streaming = streaming_pb2_grpc.StreamingServiceStub(channel)
        request = streaming_pb2.PriceRequest(symbols=["ACME", "GRPC"], updates_per_symbol=3)
        request.interval.FromMilliseconds(200)
        async for update in streaming.StreamPrices(request):
            print(f"  {update.symbol}: {update.price:8.2f} at {update.at.ToDatetime():%H:%M:%S.%f}"[:60])


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
