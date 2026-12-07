"""명세의 오류 응답 규격.

응답 본문은 {"code": <HTTP 상태 코드>, "error": "<오류 구분>", "message": "<문구>"} (D4 확정, 2026-12-02).
명세 원문은 code·message 만 예시했고 오류 구분은 [표 9] 열에만 있었다. 호출 시스템이 같은 HTTP 코드 안의
상황을 구분할 수 있도록 본문 필드 `error` 로 노출한다. 헤더로는 보내지 않는다.

보호 구간 입력 오류(400 INVALID_ERROR_RANGE / ERROR_TEXT_MISMATCH)에는 어느 항목이 왜 틀렸는지 담은
`details` 배열을 덧붙인다(D20 확정, 2026-12-07). 그 외 오류 응답에는 `details` 키가 없다.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    INVALID_REQUEST = "INVALID_REQUEST"
    INVALID_ERROR_RANGE = "INVALID_ERROR_RANGE"
    ERROR_TEXT_MISMATCH = "ERROR_TEXT_MISMATCH"
    INPUT_LIMIT_EXCEEDED = "INPUT_LIMIT_EXCEEDED"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    EXTERNAL_SERVICE_ERROR = "EXTERNAL_SERVICE_ERROR"
    INVALID_AI_RESPONSE = "INVALID_AI_RESPONSE"
    RESPONSE_TEXT_MISMATCH = "RESPONSE_TEXT_MISMATCH"
    PARENTHESIS_SPAN_DETECTED = "PARENTHESIS_SPAN_DETECTED"  # 명세 [표 9] 원문 행
    PROTECTED_SPAN_DETECTED = "PROTECTED_SPAN_DETECTED"  # D8(2026-12-02) 추가, D19(2026-12-07) 복귀. [표 9] 행 보충
    PROCESSING_TIMEOUT = "PROCESSING_TIMEOUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.INVALID_REQUEST: 400,
    ErrorCode.INVALID_ERROR_RANGE: 400,
    ErrorCode.ERROR_TEXT_MISMATCH: 400,
    ErrorCode.INPUT_LIMIT_EXCEEDED: 413,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.EXTERNAL_SERVICE_ERROR: 503,
    ErrorCode.INVALID_AI_RESPONSE: 502,
    ErrorCode.RESPONSE_TEXT_MISMATCH: 502,
    ErrorCode.PARENTHESIS_SPAN_DETECTED: 502,
    ErrorCode.PROTECTED_SPAN_DETECTED: 502,
    ErrorCode.PROCESSING_TIMEOUT: 504,
    ErrorCode.INTERNAL_ERROR: 500,
}

# 용이성 검토 API(API 2) [표 9] 의 message 문구
EASE_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_REQUEST: "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.",
    ErrorCode.INVALID_ERROR_RANGE: "보호 구간의 시작·끝 위치를 확인해 주세요.",
    ErrorCode.ERROR_TEXT_MISMATCH: "보호 구간의 error_text가 원문과 일치하지 않습니다.",
    ErrorCode.INPUT_LIMIT_EXCEEDED: "입력 텍스트가 허용 길이를 초과했습니다.",
    ErrorCode.UNAUTHORIZED: "API 인증 정보가 없거나 유효하지 않습니다.",
    ErrorCode.FORBIDDEN: "해당 API를 호출할 권한이 없습니다.",
    ErrorCode.EXTERNAL_SERVICE_ERROR: "외부 AI 서비스를 이용하지 못했습니다.",
    ErrorCode.INVALID_AI_RESPONSE: "AI 응답이 검토 결과 규격을 충족하지 않습니다.",
    ErrorCode.RESPONSE_TEXT_MISMATCH: "AI 응답의 error_text가 원문과 일치하지 않습니다.",
    ErrorCode.PARENTHESIS_SPAN_DETECTED: "AI 응답에 괄호 안 구간이 탐지 결과로 포함되었습니다.",
    ErrorCode.PROTECTED_SPAN_DETECTED: "AI 응답에 보호 구간이 탐지 결과로 포함되었습니다.",
    ErrorCode.PROCESSING_TIMEOUT: "AI 검토 처리 시간이 초과되었습니다.",
    ErrorCode.INTERNAL_ERROR: "서버 내부 오류로 요청을 처리하지 못했습니다.",
}


# 보호 구간 항목별 오류: index, start_idx, end_idx, error_text, error, reason[, with_index]
ErrorDetail = dict[str, Any]


class ApiError(Exception):
    """명세의 오류 응답으로 변환되는 예외.

    detail 은 로그에만 남기고 응답에는 넣지 않는다. details 는 호출 시스템에 돌려주는 항목별 오류 목록이며
    보호 구간 입력 오류(D20)에서만 채운다.
    """

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        detail: str = "",
        details: list[ErrorDetail] | None = None,
    ) -> None:
        self.code = code
        self.status = HTTP_STATUS[code]
        self.message = message or EASE_MESSAGES[code]
        self.detail = detail
        self.details = details
        super().__init__(f"{code} ({self.status}): {self.message} {detail}".rstrip())


def error_response(code: ErrorCode, message: str, details: list[ErrorDetail] | None = None) -> JSONResponse:
    content: dict[str, Any] = {"code": HTTP_STATUS[code], "error": code.value, "message": message}
    if details is not None:
        content["details"] = details
    return JSONResponse(status_code=HTTP_STATUS[code], content=content)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        level = logging.ERROR if exc.status >= 500 else logging.INFO
        logger.log(level, "api_error %s %s detail=%s", request.url.path, exc.code, exc.detail)
        return error_response(exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI 기본 422 대신 명세의 400 INVALID_REQUEST. JSON 파싱 실패도 여기로 온다.
        logger.info("invalid_request %s %s", request.url.path, exc.errors())
        return error_response(ErrorCode.INVALID_REQUEST, EASE_MESSAGES[ErrorCode.INVALID_REQUEST])

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # 프레임워크가 직접 던지는 HTTPException 도 명세 형식으로. 대표 사례: 본문이 UTF-8 로 디코딩되지 않을 때
        # FastAPI 가 400 "There was an error parsing the body" 를 던진다(S3 실제 호출에서 발견, 2026-12-03).
        if exc.status_code == 400:
            logger.info("invalid_request %s framework: %s", request.url.path, exc.detail)
            return error_response(ErrorCode.INVALID_REQUEST, EASE_MESSAGES[ErrorCode.INVALID_REQUEST])
        if exc.status_code == 404:
            return JSONResponse(
                status_code=404, content={"code": 404, "error": "NOT_FOUND", "message": "요청한 경로가 없습니다."}
            )
        if exc.status_code == 405:
            return JSONResponse(
                status_code=405,
                content={"code": 405, "error": "METHOD_NOT_ALLOWED", "message": "허용되지 않는 메서드입니다."},
            )
        logger.warning("http_exception %s status=%s detail=%s", request.url.path, exc.status_code, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.status_code, "error": "HTTP_ERROR", "message": str(exc.detail)},
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error %s", request.url.path)
        return error_response(ErrorCode.INTERNAL_ERROR, EASE_MESSAGES[ErrorCode.INTERNAL_ERROR])
