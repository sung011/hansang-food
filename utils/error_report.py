"""
오류 로그 문구를 만든다.

입력값 오류, HTTP 오류, 서버 예외마다 시각, 요청 ID, 원인, 요청 본문을 한국어로 적는다.
서버 예외는 파일, 함수, 줄, 코드도 찾는다.
"""

from __future__ import annotations

import json
import linecache
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Request

KST = timezone(timedelta(hours=9))
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Pydantic 오류 종류를 한국어 원인 문장으로 바꾼다.
_TYPE_KO: dict[str, str] = {
    "missing": "필수 값이 없습니다",
    "missing_argument": "필수 값이 없습니다",
    "value_error": "값이 올바르지 않습니다",
    "value_error.missing": "필수 값이 없습니다",
    "type_error": "타입이 올바르지 않습니다",
    "int_parsing": "정수(숫자)여야 합니다",
    "int_from_float": "소수 없이 정수여야 합니다",
    "float_parsing": "숫자여야 합니다",
    "bool_parsing": "true 또는 false 여야 합니다",
    "string_type": "문자열이어야 합니다",
    "string_too_short": "글자 수가 너무 짧습니다",
    "string_too_long": "글자 수가 너무 깁니다",
    "string_pattern_mismatch": "허용된 형식이 아닙니다",
    "greater_than": "값이 너무 큽니다",
    "greater_than_equal": "최솟값보다 작습니다",
    "less_than": "값이 너무 작습니다",
    "less_than_equal": "최댓값보다 큽니다",
    "literal_error": "허용된 값 중 하나가 아닙니다",
    "enum": "허용된 값 중 하나가 아닙니다",
    "json_invalid": "JSON 형식이 올바르지 않습니다",
    "json_type": "JSON 객체가 필요합니다",
    "list_type": "리스트여야 합니다",
    "dict_type": "객체(dict)여야 합니다",
    "uuid_parsing": "UUID 형식이 아닙니다",
    "url_parsing": "URL 형식이 아닙니다",
    "email": "이메일 형식이 아닙니다",
}


def now_kst() -> str:
    """지금 시각을 한국 시간 문자열로 돌려준다."""
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


def loc_to_path(loc: tuple[Any, ...] | list[Any]) -> str:
    """오류가 난 입력 위치를 'body → image' 처럼 읽기 쉬운 글로 바꾼다."""
    parts = [str(item) for item in loc]
    return " → ".join(parts) if parts else "(알 수 없음)"


def explain_pydantic_error(err: dict[str, Any]) -> str:
    """입력값 검증 오류 하나를 한국어 원인 문장으로 바꾼다."""
    err_type = str(err.get("type", ""))
    ctx = err.get("ctx") or {}
    base = _TYPE_KO.get(err_type, err.get("msg") or "입력값을 확인하세요")

    extras: list[str] = []
    if "ge" in ctx:
        extras.append(f"허용 범위: {ctx['ge']} 이상")
    if "le" in ctx:
        extras.append(f"허용 범위: {ctx['le']} 이하")
    if "gt" in ctx:
        extras.append(f"허용 범위: {ctx['gt']} 초과")
    if "lt" in ctx:
        extras.append(f"허용 범위: {ctx['lt']} 미만")
    if "min_length" in ctx:
        extras.append(f"최소 {ctx['min_length']}자")
    if "max_length" in ctx:
        extras.append(f"최대 {ctx['max_length']}자")
    if "expected" in ctx:
        extras.append(f"허용 값: {ctx['expected']}")
    if extras:
        return f"{base} ({', '.join(str(x) for x in extras)})"
    return str(base)


def dump_value(value: Any, limit: int = 300) -> str:
    """로그에 적을 입력값을 짧은 글로 바꾼다. 너무 길면 뒤를 자른다."""
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except TypeError:
        text = repr(value)
    if len(text) > limit:
        return text[:limit] + "...(생략)"
    return text


def request_id_of(request: Request) -> str:
    """이 요청에 붙은 request_id 를 꺼낸다. 없으면 '-' 를 돌려준다."""
    return getattr(request.state, "request_id", "-")


def raw_body_of(request: Request) -> str:
    """미들웨어가 저장해 둔 요청 본문을 로그용 글로 바꾼다."""
    raw: bytes = getattr(request.state, "raw_body", b"")
    if not raw:
        return "(본문 없음)"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return f"(바이너리 {len(raw)} bytes — 디코딩 불가)"
    if len(text) > 2000:
        return text[:2000] + "...(생략)"
    return text


def _is_project_file(filename: str) -> bool:
    """이 프로젝트 안의 코드 파일인지 본다. 가상환경과 설치 패키지는 제외한다."""
    path = Path(filename).resolve()
    try:
        path.relative_to(PROJECT_ROOT)
    except ValueError:
        return False
    return ".venv" not in path.parts and "site-packages" not in path.parts


def find_app_frame(exc: BaseException | None = None) -> dict[str, Any] | None:
    """오류가 난 프로젝트 코드의 파일, 함수, 줄, 코드를 찾는다."""
    frames = traceback.extract_tb(exc.__traceback__) if exc else traceback.extract_stack()
    app_frame = None
    for frame in frames:
        if _is_project_file(frame.filename):
            app_frame = frame
    if app_frame is None and frames:
        app_frame = frames[-1]
    if app_frame is None:
        return None

    source = linecache.getline(app_frame.filename, app_frame.lineno).rstrip()
    return {
        "file": app_frame.filename,
        "function": app_frame.name,
        "line": app_frame.lineno,
        "code": source or "(소스 라인을 읽지 못함)",
    }


def format_validation_report(
    request: Request,
    errors: list[dict[str, Any]],
    status_code: int = 422,
) -> str:
    """입력값 검증 실패를 logs/validation.log 에 적을 글로 만든다."""
    lines = [
        "",
        "=" * 78,
        "[오류 발생]",
        f"시각          : {now_kst()} (KST)",
        f"요청 ID       : {request_id_of(request)}",
        "오류 종류     : 입력값 검증 실패 (RequestValidationError)",
        f"HTTP          : {request.method} {request.url.path}",
        f"쿼리          : {request.url.query or '(없음)'}",
        f"클라이언트    : {request.client.host if request.client else '-'}",
        f"상태코드      : {status_code}",
        "",
        "[어디가 문제인가]",
    ]
    if not errors:
        lines.append("  (상세 오류 항목 없음)")
    for i, err in enumerate(errors, start=1):
        loc = err.get("loc") or ()
        lines.extend(
            [
                f"  {i}) 위치     : {loc_to_path(tuple(loc))}",
                f"     필드     : {loc[-1] if loc else '-'}",
                f"     입력값   : {dump_value(err.get('input', '<없음>'))}",
                f"     원인     : {explain_pydantic_error(err)}",
                f"     원문     : {err.get('msg')}",
            ]
        )
    lines.extend(
        [
            "",
            "[요청 본문]",
            raw_body_of(request),
            "=" * 78,
            "",
        ]
    )
    return "\n".join(lines)


def format_http_report(
    request: Request,
    status_code: int,
    detail: Any,
    exc: BaseException | None = None,
) -> str:
    """HTTP 오류를 로그에 적을 글로 만든다. 가능하면 코드 위치도 넣는다."""
    frame = find_app_frame(exc)
    lines = [
        "",
        "=" * 78,
        "[오류 발생]",
        f"시각          : {now_kst()} (KST)",
        f"요청 ID       : {request_id_of(request)}",
        "오류 종류     : HTTP 오류 (HTTPException)",
        f"HTTP          : {request.method} {request.url.path}",
        f"쿼리          : {request.url.query or '(없음)'}",
        f"클라이언트    : {request.client.host if request.client else '-'}",
        f"상태코드      : {status_code}",
        f"메시지        : {detail}",
        "",
        "[어디가 문제인가]",
    ]
    if frame:
        lines.extend(
            [
                f"  파일        : {frame['file']}",
                f"  함수        : {frame['function']}",
                f"  줄          : {frame['line']}",
                f"  코드        : {frame['code']}",
            ]
        )
    else:
        lines.append("  (애플리케이션 코드 위치를 찾지 못함)")
    lines.extend(
        [
            "",
            "[요청 본문]",
            raw_body_of(request),
            "=" * 78,
            "",
        ]
    )
    return "\n".join(lines)


def format_exception_report(request: Request, exc: BaseException) -> str:
    """예상하지 못한 서버 예외를 logs/error.log 에 적을 글로 만든다. 전체 스택도 넣는다."""
    frame = find_app_frame(exc)
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    lines = [
        "",
        "=" * 78,
        "[오류 발생]",
        f"시각          : {now_kst()} (KST)",
        f"요청 ID       : {request_id_of(request)}",
        f"오류 종류     : 서버 예외 ({type(exc).__name__})",
        f"HTTP          : {request.method} {request.url.path}",
        f"쿼리          : {request.url.query or '(없음)'}",
        f"클라이언트    : {request.client.host if request.client else '-'}",
        "상태코드      : 500",
        f"메시지        : {exc}",
        "",
        "[어디가 문제인가]",
    ]
    if frame:
        lines.extend(
            [
                f"  파일        : {frame['file']}",
                f"  함수        : {frame['function']}",
                f"  줄          : {frame['line']}",
                f"  코드        : {frame['code']}",
                f"  어떻게      : {type(exc).__name__} — {exc}",
            ]
        )
    else:
        lines.append(f"  어떻게      : {type(exc).__name__} — {exc}")
    lines.extend(
        [
            "",
            "[요청 본문]",
            raw_body_of(request),
            "",
            "[전체 스택]",
            tb.rstrip(),
            "=" * 78,
            "",
        ]
    )
    return "\n".join(lines)
