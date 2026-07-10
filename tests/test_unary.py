"""Unary pattern: request/response, FieldMask updates, oneof, Any, Empty."""

import grpc
import pytest
from google.protobuf import empty_pb2, field_mask_pb2

from common.v1 import types_pb2
from inventory.v1 import inventory_pb2


async def test_get_seeded_item(inventory_stub):
    item = await inventory_stub.GetItem(inventory_pb2.GetItemRequest(id="widget-1"))
    assert item.name == "Left-handed widget"
    assert item.price.currency_code == "USD"
    assert item.WhichOneof("external_id") == "sku"
    assert item.audit.created_at.seconds > 0  # Timestamp was set


async def test_create_assigns_id_and_audit(inventory_stub):
    request = inventory_pb2.CreateItemRequest(
        item=inventory_pb2.Item(name="Test item", quantity=5, barcode="123")
    )
    created = await inventory_stub.CreateItem(request)
    assert created.id.startswith("item-")
    assert created.WhichOneof("external_id") == "barcode"
    assert created.audit.created_at.seconds > 0

    fetched = await inventory_stub.GetItem(inventory_pb2.GetItemRequest(id=created.id))
    assert fetched.name == "Test item"


async def test_any_roundtrip(inventory_stub):
    item = inventory_pb2.Item(name="With extension")
    item.vendor_extension.Pack(types_pb2.Money(currency_code="JPY", units=100))
    created = await inventory_stub.CreateItem(inventory_pb2.CreateItemRequest(item=item))

    unpacked = types_pb2.Money()
    assert created.vendor_extension.Is(types_pb2.Money.DESCRIPTOR)
    created.vendor_extension.Unpack(unpacked)
    assert unpacked.units == 100


async def test_update_applies_only_masked_fields(inventory_stub):
    patch = inventory_pb2.Item(id="widget-1", name="SHOULD NOT APPLY", quantity=7)
    mask = field_mask_pb2.FieldMask(paths=["quantity"])
    updated = await inventory_stub.UpdateItem(
        inventory_pb2.UpdateItemRequest(item=patch, update_mask=mask)
    )
    assert updated.quantity == 7
    assert updated.name == "Left-handed widget"  # untouched


async def test_update_rejects_unknown_mask_path(inventory_stub):
    mask = field_mask_pb2.FieldMask(paths=["no_such_field"])
    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await inventory_stub.UpdateItem(
            inventory_pb2.UpdateItemRequest(
                item=inventory_pb2.Item(id="widget-1"), update_mask=mask
            )
        )
    assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT


async def test_delete_returns_empty_then_not_found(inventory_stub):
    response = await inventory_stub.DeleteItem(inventory_pb2.DeleteItemRequest(id="gadget-1"))
    assert response == empty_pb2.Empty()

    with pytest.raises(grpc.aio.AioRpcError) as exc_info:
        await inventory_stub.GetItem(inventory_pb2.GetItemRequest(id="gadget-1"))
    assert exc_info.value.code() == grpc.StatusCode.NOT_FOUND
