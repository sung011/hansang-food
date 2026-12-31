"""
FastAPI 앱의 시작 파일 (진입점).

서버를 켜면 이 파일이 먼저 실행됩니다.

하는 일 요약:
1. 서버 시작 시: 오류 로그 준비
2. 오류가 나면: exception_handlers 가 logs/error.log 또는 logs/validation.log 에 내용을 남김
3. 주소 연결:
   - /tray/infer → 식판 사진 추론 API
   - /tray/people/{person_no} → 식판 주인 번호로 결과 조회
   - /tray/taken-by/{taken_by_no} → 사진을 찍은 사람 번호로 결과 조회
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from exception_handlers import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from logging_setup import setup_logging
from routers import tray
from utils.middleware import RequestContextMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    서버가 '켜질 때'와 '꺼질 때' 할 일을 정한다.

    켜질 때:
    - 로그 설정

    꺼질 때:
    - 따로 정리할 작업은 아직 없다
    """
    setup_logging()
    yield  # 이 줄 이후부터 실제 HTTP 요청을 받기 시작한다.


# FastAPI 앱 객체. 서버가 이 객체를 보고 요청을 받는다.
app = FastAPI(lifespan=lifespan)

# --- 미들웨어 (요청이 라우터에 닿기 전에 거치는 공통 처리) ---

# 요청마다 request_id 를 붙이고, 끝난 뒤 logs/app.log 에 한 줄을 남긴다.
app.add_middleware(RequestContextMiddleware)

# --- 예외(오류) 핸들러: 종류별로 로그에 남기고 응답을 돌려준다 ---
app.add_exception_handler(RequestValidationError, validation_exception_handler)  # 입력값 오류 → 422
app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # 의도적으로 올린 HTTP 오류
app.add_exception_handler(Exception, unhandled_exception_handler)  # 그 외 예상 못 한 서버 오류 → 500

# --- 라우터 연결: 주소(URL)와 처리 코드를 이어 붙인다 ---
# 자세한 기능 목록은 각 routers/*.py 파일 맨 위 주석을 본다.


# tray: 식판 사진 추론 API. 앞에 /tray 를 붙이고, /docs 에서는 tray 묶음으로 보여 준다.
app.include_router(tray.router, prefix="/tray", tags=["tray"])

# Cloudflare Python Workers 에서만 workers 모듈이 있다.
# 로컬 fastapi dev 에는 이 모듈이 없어서 건너뛴다.
try:
    from workers import asgi
except ImportError:
    pass
else:
    Default = asgi.entrypoint(app)
