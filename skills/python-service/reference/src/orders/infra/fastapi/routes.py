"""Route functions: each returns an APIRouter over the module-level service functions.

Versioning without a library: a version is `include_router(router, prefix="/vN")` on the root, so
routes belong to the root and see root-level `scope="lifespan"` resources. A new version appears
only when a contract becomes incompatible (a field is removed or changes its type); it declares
ONLY the changed routes and includes the shared ones; a route removed in a version is simply not
included there.
"""

from http import HTTPStatus

from fastapi import APIRouter
from fastapi_typed_errors import with_errors

from orders.services.orders import create_order


def v1_router() -> APIRouter:
    """Version 1. `auto=True` derives the error responses in OpenAPI from the raised errors."""
    router = with_errors(APIRouter(prefix="/orders", tags=["Orders"]), auto=True)
    router.add_api_route(
        "",
        create_order,
        methods=["POST"],
        summary="Create an order",
        status_code=HTTPStatus.CREATED,
    )
    return router


def build_version_routers() -> dict[str, APIRouter]:
    return {"v1": v1_router()}
