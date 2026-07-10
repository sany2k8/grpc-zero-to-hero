from common.v1 import types_pb2 as _types_pb2
from google.protobuf import any_pb2 as _any_pb2
from google.protobuf import empty_pb2 as _empty_pb2
from google.protobuf import field_mask_pb2 as _field_mask_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ItemStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ITEM_STATUS_UNSPECIFIED: _ClassVar[ItemStatus]
    ITEM_STATUS_ACTIVE: _ClassVar[ItemStatus]
    ITEM_STATUS_DISCONTINUED: _ClassVar[ItemStatus]
    ITEM_STATUS_OUT_OF_STOCK: _ClassVar[ItemStatus]
ITEM_STATUS_UNSPECIFIED: ItemStatus
ITEM_STATUS_ACTIVE: ItemStatus
ITEM_STATUS_DISCONTINUED: ItemStatus
ITEM_STATUS_OUT_OF_STOCK: ItemStatus

class Item(_message.Message):
    __slots__ = ("id", "name", "status", "quantity", "price", "tags", "attributes", "sku", "barcode", "dimensions", "audit", "vendor_extension")
    class AttributesEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: str
        def __init__(self, key: _Optional[str] = ..., value: _Optional[str] = ...) -> None: ...
    class Dimensions(_message.Message):
        __slots__ = ("weight_kg", "height_cm", "width_cm")
        WEIGHT_KG_FIELD_NUMBER: _ClassVar[int]
        HEIGHT_CM_FIELD_NUMBER: _ClassVar[int]
        WIDTH_CM_FIELD_NUMBER: _ClassVar[int]
        weight_kg: float
        height_cm: float
        width_cm: float
        def __init__(self, weight_kg: _Optional[float] = ..., height_cm: _Optional[float] = ..., width_cm: _Optional[float] = ...) -> None: ...
    ID_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    QUANTITY_FIELD_NUMBER: _ClassVar[int]
    PRICE_FIELD_NUMBER: _ClassVar[int]
    TAGS_FIELD_NUMBER: _ClassVar[int]
    ATTRIBUTES_FIELD_NUMBER: _ClassVar[int]
    SKU_FIELD_NUMBER: _ClassVar[int]
    BARCODE_FIELD_NUMBER: _ClassVar[int]
    DIMENSIONS_FIELD_NUMBER: _ClassVar[int]
    AUDIT_FIELD_NUMBER: _ClassVar[int]
    VENDOR_EXTENSION_FIELD_NUMBER: _ClassVar[int]
    id: str
    name: str
    status: ItemStatus
    quantity: int
    price: _types_pb2.Money
    tags: _containers.RepeatedScalarFieldContainer[str]
    attributes: _containers.ScalarMap[str, str]
    sku: str
    barcode: str
    dimensions: Item.Dimensions
    audit: _types_pb2.AuditInfo
    vendor_extension: _any_pb2.Any
    def __init__(self, id: _Optional[str] = ..., name: _Optional[str] = ..., status: _Optional[_Union[ItemStatus, str]] = ..., quantity: _Optional[int] = ..., price: _Optional[_Union[_types_pb2.Money, _Mapping]] = ..., tags: _Optional[_Iterable[str]] = ..., attributes: _Optional[_Mapping[str, str]] = ..., sku: _Optional[str] = ..., barcode: _Optional[str] = ..., dimensions: _Optional[_Union[Item.Dimensions, _Mapping]] = ..., audit: _Optional[_Union[_types_pb2.AuditInfo, _Mapping]] = ..., vendor_extension: _Optional[_Union[_any_pb2.Any, _Mapping]] = ...) -> None: ...

class GetItemRequest(_message.Message):
    __slots__ = ("id",)
    ID_FIELD_NUMBER: _ClassVar[int]
    id: str
    def __init__(self, id: _Optional[str] = ...) -> None: ...

class CreateItemRequest(_message.Message):
    __slots__ = ("item",)
    ITEM_FIELD_NUMBER: _ClassVar[int]
    item: Item
    def __init__(self, item: _Optional[_Union[Item, _Mapping]] = ...) -> None: ...

class UpdateItemRequest(_message.Message):
    __slots__ = ("item", "update_mask")
    ITEM_FIELD_NUMBER: _ClassVar[int]
    UPDATE_MASK_FIELD_NUMBER: _ClassVar[int]
    item: Item
    update_mask: _field_mask_pb2.FieldMask
    def __init__(self, item: _Optional[_Union[Item, _Mapping]] = ..., update_mask: _Optional[_Union[_field_mask_pb2.FieldMask, _Mapping]] = ...) -> None: ...

class DeleteItemRequest(_message.Message):
    __slots__ = ("id",)
    ID_FIELD_NUMBER: _ClassVar[int]
    id: str
    def __init__(self, id: _Optional[str] = ...) -> None: ...

class ListItemsRequest(_message.Message):
    __slots__ = ("status_filter", "pagination")
    STATUS_FILTER_FIELD_NUMBER: _ClassVar[int]
    PAGINATION_FIELD_NUMBER: _ClassVar[int]
    status_filter: ItemStatus
    pagination: _types_pb2.Pagination
    def __init__(self, status_filter: _Optional[_Union[ItemStatus, str]] = ..., pagination: _Optional[_Union[_types_pb2.Pagination, _Mapping]] = ...) -> None: ...

class BulkCreateSummary(_message.Message):
    __slots__ = ("created", "failed", "created_ids")
    CREATED_FIELD_NUMBER: _ClassVar[int]
    FAILED_FIELD_NUMBER: _ClassVar[int]
    CREATED_IDS_FIELD_NUMBER: _ClassVar[int]
    created: int
    failed: int
    created_ids: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, created: _Optional[int] = ..., failed: _Optional[int] = ..., created_ids: _Optional[_Iterable[str]] = ...) -> None: ...
