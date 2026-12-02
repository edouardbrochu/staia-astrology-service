"""Relationship API endpoints: synastry and composite charts."""

from fastapi import APIRouter, Depends, status

from app.infrastructure.compute_runtime import AstrologyComputeRuntime, get_compute_runtime
from app.models.requests import RelationshipRequest
from app.models.responses import CompositeResult, SynastryResult

router = APIRouter(prefix="/astrology", tags=["Relationship"])


# Called by: backend/app/infrastructure/repositories/http_astrology_repository.py
@router.post(
    "/synastry",
    status_code=status.HTTP_200_OK,
    response_model=SynastryResult,
    summary="Get synastry analysis as compact text plus chart data",
    description="Calculate synastry aspects between two birth charts, returned as compact text for LLM consumption plus the score and aspects the app draws."
)
async def get_synastry(
    request: RelationshipRequest,
    compute_runtime: AstrologyComputeRuntime = Depends(get_compute_runtime),
) -> SynastryResult:
    """Get synastry analysis as compact text for LLM context, plus chart data."""
    result = await compute_runtime.run(
        "synastry",
        request.model_dump(mode="json"),
        route_name="/api/v1/astrology/synastry",
    )
    return SynastryResult.model_validate(result)


# Called by: backend/app/infrastructure/repositories/http_astrology_repository.py
@router.post(
    "/composite",
    status_code=status.HTTP_200_OK,
    response_model=CompositeResult,
    summary="Get midpoint composite chart as compact text plus chart data",
    description="Calculate the midpoint composite chart of two birth charts, returned as compact text for LLM consumption plus the wheel the app draws."
)
async def get_composite(
    request: RelationshipRequest,
    compute_runtime: AstrologyComputeRuntime = Depends(get_compute_runtime),
) -> CompositeResult:
    """Get the composite chart as compact text for LLM context, plus chart data."""
    result = await compute_runtime.run(
        "composite",
        request.model_dump(mode="json"),
        route_name="/api/v1/astrology/composite",
    )
    return CompositeResult.model_validate(result)
