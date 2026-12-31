"""
요청마다 request_id 를 붙이고, 끝난 뒤 logs/app.log 에 한 줄을 남긴다.
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Receive, Scope, Send

from logging_setup import APP_LOGGER

logger = logging.getLogger(APP_LOGGER)


class RequestContextMiddleware:
    """모든 HTTP 요청을 가로채 요청 ID를 붙이고, 처리 시간과 상태코드를 기록한다."""

    def __init__(self, app: ASGIApp) -> None:
        """다음으로 요청을 넘길 앱을 기억한다."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """요청 본문을 한 번 읽어 두고, 응답 헤더에 X-Request-ID 를 넣은 뒤 처리 결과를 로그에 남긴다."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex[:8]
        chunks: list[bytes] = []
        more_body = True
        while more_body:
            message = await receive()
            chunks.append(message.get("body", b""))
            more_body = message.get("more_body", False)
        body = b"".join(chunks)

        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        state["raw_body"] = body

        replayed = False

        async def receive_replay() -> dict:
            """이미 읽은 요청 본문을 앱에 다시 넘긴다. 그 뒤에는 원래 연결을 그대로 쓴다."""
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            # 본문은 이미 넘겼다. 파일 응답이 연결 종료를 기다릴 때 빈 요청을 반복하면 멈춘다.
            return await receive()

        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: dict) -> None:
            """응답이 시작될 때 상태코드를 기억하고, 헤더에 요청 ID를 넣는다."""
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(raw=message.setdefault("headers", []))
                headers["X-Request-ID"] = request_id
            await send(message)

        path = scope.get("path", "")
        method = scope.get("method", "")
        try:
            await self.app(scope, receive_replay, send_wrapper)
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "요청 완료 | id=%s | %s %s | status=%s | %.1fms",
                request_id,
                method,
                path,
                status_code,
                elapsed_ms,
            )
