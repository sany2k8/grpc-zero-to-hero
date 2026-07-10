"""Helpers for building rich gRPC errors.

A plain context.abort(code, message) only carries a status code and a string.
The richer pattern packs structured protobuf messages into
google.rpc.Status.details, which travels in the grpc-status-details-bin
trailer. Clients recover it with grpc_status.rpc_status.from_call().
"""

from google.rpc import code_pb2, error_details_pb2, status_pb2
from grpc_status import rpc_status

from common.v1 import errors_pb2


def rich_status(
    code: int,
    message: str,
    reason: str,
    domain: str,
    retryable: bool = False,
    metadata: dict[str, str] | None = None,
    extra_details: tuple = (),
):
    """Build a grpc.Status carrying our custom ErrorDetail plus any standard
    details from google/rpc/error_details.proto (BadRequest, ResourceInfo...).

    `code` is a google.rpc.code_pb2 value, e.g. code_pb2.NOT_FOUND.
    """
    detail = errors_pb2.ErrorDetail(
        reason=reason,
        domain=domain,
        retryable=retryable,
        metadata=metadata or {},
    )
    status = status_pb2.Status(code=code, message=message)
    status.details.add().Pack(detail)
    for extra in extra_details:
        status.details.add().Pack(extra)
    return rpc_status.to_status(status)


async def abort_rich(context, status) -> None:
    """Abort an aio RPC with a rich status.

    grpc.aio's ServicerContext has no abort_with_status(), so we unpack the
    grpc.Status: the packed details ride along in its trailing metadata as
    the grpc-status-details-bin entry.
    """
    await context.abort(status.code, status.details, trailing_metadata=status.trailing_metadata)


def not_found(domain: str, resource_type: str, resource_id: str):
    return rich_status(
        code_pb2.NOT_FOUND,
        f"{resource_type} {resource_id!r} not found",
        reason=f"{resource_type.upper()}_NOT_FOUND",
        domain=domain,
        retryable=False,
        metadata={"resource_id": resource_id},
        extra_details=(
            error_details_pb2.ResourceInfo(
                resource_type=resource_type,
                resource_name=resource_id,
                description="no such resource",
            ),
        ),
    )


def invalid_argument(domain: str, message: str, field_violations: dict[str, str]):
    bad_request = error_details_pb2.BadRequest(
        field_violations=[
            error_details_pb2.BadRequest.FieldViolation(field=field, description=desc)
            for field, desc in field_violations.items()
        ]
    )
    return rich_status(
        code_pb2.INVALID_ARGUMENT,
        message,
        reason="INVALID_REQUEST",
        domain=domain,
        retryable=False,
        extra_details=(bad_request,),
    )


def already_exists(domain: str, resource_type: str, resource_id: str):
    return rich_status(
        code_pb2.ALREADY_EXISTS,
        f"{resource_type} {resource_id!r} already exists",
        reason=f"{resource_type.upper()}_ALREADY_EXISTS",
        domain=domain,
        retryable=False,
        metadata={"resource_id": resource_id},
    )
