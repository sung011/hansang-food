"""
입력 오류, HTTP 오류, 서버 오류를 받아 JSON으로 돌려주고 로그에 남긴다.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from logging_setup import ERROR_LOGGER, VALIDATION_LOGGER
from utils.error_report import (
    explain_pydantic_error,
    format_exception_report,
    format_http_report,
    format_validation_report,
    loc_to_path,
    request_id_of,
)

validation_logger = logging.getLogger(VALIDATION_LOGGER)
error_logger = logging.getLogger(ERROR_LOGGER)


def _error_payload(
    request: Request,
    *,
    status_code: int,
    error_type: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """오류 응답 JSON의 공통 모양을 만든다. request_id 와 로그 파일 위치를 넣는다."""
    return {
        "ok": False,
        "request_id": request_id_of(request),
        "error_type": error_type,
        "message": message,
        "details": details or [],
        "log_hint": "자세한 내용은 logs/validation.log 또는 logs/error.log 를 확인하세요",
    }


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """입력값이 규칙에 맞지 않을 때 호출된다. logs/validation.log 에 남기고 422를 돌려준다."""
    report = format_validation_report(request, exc.errors())
    validation_logger.warning(report)

    details = []
    for err in exc.errors():
        loc = err.get("loc") or ()
        details.append(
            {
                "where": loc_to_path(tuple(loc)),
                "field": loc[-1] if loc else None,
                "input": err.get("input"),
                "reason": explain_pydantic_error(err),
            }
        )

    return JSONResponse(
        status_code=422,
        content=_error_payload(
            request,
            status_code=422,
            error_type="validation_error",
            message="입력값이 올바르지 않습니다. 아래 details와 로그 파일을 확인하세요.",
            details=details,
        ),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """코드에서 올린 HTTP 오류를 처리한다. 500 이상은 error.log, 그 아래는 validation.log 에 남긴다."""
    report = format_http_report(request, exc.status_code, exc.detail, exc)
    generic_404 = exc.status_code == 404 and str(exc.detail) == "Not Found"
    if generic_404:
        pass  # 없는 주소를 연 기본 404는 로그에 남기지 않는다
    elif exc.status_code >= 500:
        error_logger.error(report)
    else:
        validation_logger.warning(report)

    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(
            request,
            status_code=exc.status_code,
            error_type="http_error",
            message=str(exc.detail),
        ),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """예상하지 못한 서버 오류를 처리한다. 파일·줄·스택을 logs/error.log 에 남기고 500을 돌려준다."""
    report = format_exception_report(request, exc)
    error_logger.error(report)

    return JSONResponse(
        status_code=500,
        content=_error_payload(
            request,
            status_code=500,
            error_type="server_error",
            message="서버에서 예기치 않은 오류가 났습니다. logs/error.log 에서 파일·줄 번호를 확인하세요.",
        ),
    )
