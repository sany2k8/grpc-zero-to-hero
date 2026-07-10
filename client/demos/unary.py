"""Unary RPCs (async): get, create, partial update with FieldMask, delete.
Also shows packing a message into google.protobuf.Any.

Run:  uv run python -m client.demos.unary
"""

import asyncio

from google.protobuf import field_mask_pb2

from client.channel import insecure_channel
from client.demos._common import banner, demo_args
from common.v1 import types_pb2
from inventory.v1 import inventory_pb2, inventory_pb2_grpc


async def main(target: str) -> None:
    async with insecure_channel(target) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)

        banner("GetItem (seeded)")
        item = await stub.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
        print(f"{item.id}: {item.name}, {item.quantity} in stock, "
              f"{item.price.units}.{item.price.nanos // 10_000_000:02d} {item.price.currency_code}")
        print(f"oneof external_id -> {item.WhichOneof('external_id')} = {item.sku or item.barcode}")
        print(f"created_at (Timestamp) -> {item.audit.created_at.ToDatetime():%Y-%m-%d %H:%M:%S}")

        banner("CreateItem, with a vendor extension packed into Any")
        new_item = inventory_pb2.Item(
            name="Demo sprocket",
            status=inventory_pb2.ITEM_STATUS_ACTIVE,
            quantity=7,
            price=types_pb2.Money(currency_code="USD", units=4, nanos=250_000_000),
            tags=["demo"],
            attributes={"origin": "demo-script"},
            sku="SPR-42",
        )
        # Any can hold any message; receivers dispatch on the type URL.
        new_item.vendor_extension.Pack(types_pb2.Money(currency_code="JPY", units=600))
        created = await stub.CreateItem(inventory_pb2.CreateItemRequest(item=new_item))
        print(f"created {created.id}")
        print(f"vendor_extension type url: {created.vendor_extension.type_url}")

        banner("UpdateItem with FieldMask: only quantity and tags change")
        patch = inventory_pb2.Item(id=created.id, name="IGNORED", quantity=99, tags=["demo", "patched"])
        mask = field_mask_pb2.FieldMask(paths=["quantity", "tags"])
        updated = await stub.UpdateItem(inventory_pb2.UpdateItemRequest(item=patch, update_mask=mask))
        print(f"name still {updated.name!r} (not in mask), quantity now {updated.quantity}, tags {list(updated.tags)}")

        banner("DeleteItem (returns google.protobuf.Empty)")
        await stub.DeleteItem(inventory_pb2.DeleteItemRequest(id=created.id))
        print(f"deleted {created.id}")


if __name__ == "__main__":
    args = demo_args(__doc__)
    asyncio.run(main(args.target))
