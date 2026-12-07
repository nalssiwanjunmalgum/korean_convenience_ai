"""API 2 용이성 검토 AI 모델 API — POST /api/v1/ease/reviews"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.auth import require_scope
from app.dependencies import get_ease_service
from app.schemas.ease import EaseReviewRequest, EaseReviewResponse
from app.services.ease_review import EaseReviewService

router = APIRouter(prefix="/api/v1/ease", tags=["ease"])


@router.post(
    "/reviews",
    response_model=EaseReviewResponse,
    summary="용이성 검토 AI 모델 API (API 2)",
    dependencies=[Depends(require_scope("ease"))],
    responses={
        400: {
            "description": "INVALID_REQUEST / INVALID_ERROR_RANGE / ERROR_TEXT_MISMATCH "
            "(보호 구간 오류는 details[] 에 항목별 index·reason 포함, D20)"
        },
        401: {"description": "UNAUTHORIZED"},
        403: {"description": "FORBIDDEN"},
        413: {"description": "INPUT_LIMIT_EXCEEDED"},
        502: {
            "description": "INVALID_AI_RESPONSE / RESPONSE_TEXT_MISMATCH / "
            "PARENTHESIS_SPAN_DETECTED / PROTECTED_SPAN_DETECTED (재검토 소진 후)"
        },
        503: {"description": "EXTERNAL_SERVICE_ERROR"},
        504: {"description": "PROCESSING_TIMEOUT"},
    },
)
async def create_ease_review(
    body: EaseReviewRequest,
    service: EaseReviewService = Depends(get_ease_service),
) -> EaseReviewResponse:
    return await service.review(body)
