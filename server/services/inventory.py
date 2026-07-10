"""InventoryService: unary RPCs, FieldMask partial updates, rich errors,
plus one server-streaming and one client-streaming method.

Storage is an in-memory dict; the point is the gRPC surface, not persistence.
"""

import asyncio
import logging
import uuid

from google.protobuf import empty_pb2

from common.v1 import types_pb2
from inventory.v1 import inventory_pb2, inventory_pb2_grpc
from server import errors

log = logging.getLogger("server.inventory")

DOMAIN = "inventory.v1"


def _seed_items() -> dict[str, inventory_pb2.Item]:
    items = [
        inventory_pb2.Item(
            id="widget-1",
            name="Left-handed widget",
            status=inventory_pb2.ITEM_STATUS_ACTIVE,
            quantity=42,
            price=types_pb2.Money(currency_code="USD", units=19, nanos=990_000_000),
            tags=["widgets", "bestseller"],
            attributes={"color": "red", "material": "steel"},
            sku="WID-L-001",  # oneof external_id
            dimensions=inventory_pb2.Item.Dimensions(weight_kg=0.35, height_cm=4, width_cm=9),
        ),
        inventory_pb2.Item(
            id="widget-2",
            name="Right-handed widget",
            status=inventory_pb2.ITEM_STATUS_OUT_OF_STOCK,
            quantity=0,
            price=types_pb2.Money(currency_code="USD", units=21, nanos=500_000_000),
            tags=["widgets"],
            attributes={"color": "blue"},
            barcode="0012345678905",  # the other oneof arm
        ),
        inventory_pb2.Item(
            id="gadget-1",
            name="Discontinued gadget",
            status=inventory_pb2.ITEM_STATUS_DISCONTINUED,
            quantity=3,
            price=types_pb2.Money(currency_code="EUR", units=5),
        ),
    ]
    for item in items:
        item.audit.created_at.GetCurrentTime()
        item.audit.updated_at.GetCurrentTime()
        item.audit.cache_ttl.FromSeconds(300)
    return {item.id: item for item in items}


class InventoryService(inventory_pb2_grpc.InventoryServiceServicer):
    def __init__(self):
        self._items = _seed_items()

    # -- unary ------------------------------------------------------------

    async def GetItem(self, request, context):
        if not request.id:
            await errors.abort_rich(
                context,
                errors.invalid_argument(DOMAIN, "id must not be empty", {"id": "required"}),
            )
        item = self._items.get(request.id)
        if item is None:
            await errors.abort_rich(context, errors.not_found(DOMAIN, "item", request.id))
        return item

    async def CreateItem(self, request, context):
        item = self._validated_new_item(request)
        if item is None:
            await errors.abort_rich(
                context,
                errors.invalid_argument(DOMAIN, "item.name must not be empty", {"item.name": "required"}),
            )
        if item.id in self._items:
            await errors.abort_rich(context, errors.already_exists(DOMAIN, "item", item.id))
        self._items[item.id] = item
        log.info("created item %s", item.id)
        return item

    async def UpdateItem(self, request, context):
        stored = self._items.get(request.item.id)
        if stored is None:
            await errors.abort_rich(context, errors.not_found(DOMAIN, "item", request.item.id))
        mask = request.update_mask
        if not mask.paths:
            await errors.abort_rich(
                context,
                errors.invalid_argument(DOMAIN, "update_mask must name at least one field", {"update_mask": "required"}),
            )
        if not mask.IsValidForDescriptor(inventory_pb2.Item.DESCRIPTOR):
            await errors.abort_rich(
                context,
                errors.invalid_argument(
                    DOMAIN,
                    f"update_mask contains unknown paths: {list(mask.paths)}",
                    {"update_mask": "unknown field path"},
                ),
            )
        # FieldMask.MergeMessage copies only the masked fields onto the
        # stored item; replace_* gives PATCH semantics for lists/messages
        # instead of protobuf merge (append) semantics.
        mask.MergeMessage(
            request.item, stored, replace_message_field=True, replace_repeated_field=True
        )
        stored.audit.updated_at.GetCurrentTime()
        return stored

    async def DeleteItem(self, request, context):
        if request.id not in self._items:
            await errors.abort_rich(context, errors.not_found(DOMAIN, "item", request.id))
        del self._items[request.id]
        return empty_pb2.Empty()

    # -- server streaming ---------------------------------------------------

    async def ListItems(self, request, context):
        limit = request.pagination.page_size or 0
        sent = 0
        for item_id in sorted(self._items):
            item = self._items[item_id]
            if request.status_filter and item.status != request.status_filter:
                continue
            yield item
            sent += 1
            if limit and sent >= limit:
                return
            # Small delay so the streaming nature is visible in demos.
            await asyncio.sleep(0.05)

    # -- client streaming ---------------------------------------------------

    async def BulkCreateItems(self, request_iterator, context):
        summary = inventory_pb2.BulkCreateSummary()
        async for request in request_iterator:
            item = self._validated_new_item(request)
            if item is None or item.id in self._items:
                summary.failed += 1
                continue
            self._items[item.id] = item
            summary.created += 1
            summary.created_ids.append(item.id)
        log.info("bulk create: %d created, %d failed", summary.created, summary.failed)
        return summary

    # -- helpers --------------------------------------------------------------

    def _validated_new_item(self, request) -> inventory_pb2.Item | None:
        if not request.item.name:
            return None
        item = inventory_pb2.Item()
        item.CopyFrom(request.item)
        if not item.id:
            item.id = f"item-{uuid.uuid4().hex[:8]}"
        item.audit.created_at.GetCurrentTime()
        item.audit.updated_at.GetCurrentTime()
        return item
