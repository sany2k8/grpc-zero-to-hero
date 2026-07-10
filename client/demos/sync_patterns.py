"""All four RPC patterns with the synchronous (thread-based) gRPC API.
Compare with the async demos: same wire protocol, different call surface --
plain iterators and generators instead of async ones.

Run:  uv run python -m client.demos.sync_patterns
"""

import time

import grpc

from client.demos._common import banner, demo_args
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from streaming.v1 import streaming_pb2, streaming_pb2_grpc


def telemetry_points(n: int):
    # Sync client streaming takes a plain generator.
    for i in range(n):
        point = streaming_pb2.TelemetryPoint(device_id=f"sensor-{i % 2}", value=float(i))
        point.at.GetCurrentTime()
        yield point


def chat_messages():
    for text in ["sync hello", "sync bye"]:
        message = streaming_pb2.ChatMessage(user="sync-demo", text=text)
        message.sent_at.GetCurrentTime()
        yield message
        time.sleep(0.05)


def main(target: str) -> None:
    with grpc.insecure_channel(target) as channel:
        inventory = inventory_pb2_grpc.InventoryServiceStub(channel)
        streaming = streaming_pb2_grpc.StreamingServiceStub(channel)

        banner("unary (sync)")
        item = inventory.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
        print(f"  {item.id}: {item.name}")

        banner("server streaming (sync): response is an iterator")
        for item in inventory.ListItems(inventory_pb2.ListItemsRequest()):
            print(f"  {item.id}")

        banner("client streaming (sync): pass a generator")
        summary = streaming.UploadTelemetry(telemetry_points(10))
        print(f"  count={summary.count} mean={summary.mean:.1f}")

        banner("bidirectional streaming (sync): generator in, iterator out")
        for reply in streaming.Chat(chat_messages()):
            print(f"  << {reply.text}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    main(args.target)
