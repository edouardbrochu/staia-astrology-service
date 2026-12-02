"""Transit period API endpoints with hexagonal architecture."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.infrastructure.compute_runtime import AstrologyComputeRuntime, get_compute_runtime
from app.models.requests import TransitPeriodRequest
from app.models.responses import TransitPeriodResult

router = APIRouter(prefix="/astrology", tags=["Astrology Transit Period"])


# Called by: backend/app/infrastructure/repositories/http_astrology_repository.py
@router.post(
    "/transits/period",
    status_code=status.HTTP_200_OK,
    response_model=TransitPeriodResult,
    summary="Get transit data for a date range as compact text plus chart data",
    description="Calculate transits over a date range (past or future) with automatic granularity adjustment, returned as compact text for LLM consumption plus the transit windows the app draws."
)
async def get_transit_period(
    request: TransitPeriodRequest,
    compute_runtime: AstrologyComputeRuntime = Depends(get_compute_runtime),
) -> TransitPeriodResult:
    """Get transit data for any date range as compact text for LLM context, plus chart data."""
    try:
        result = await compute_runtime.run(
            "transit_period",
            request.model_dump(mode="json"),
            route_name="/api/v1/astrology/transits/period",
        )
        return TransitPeriodResult.model_validate(result)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate transit period: {str(e)}"
        )
