"""
로그 파일 설정.

요청 기록은 logs/app.log,
입력값 오류는 logs/validation.log,
서버 오류는 logs/error.log 에 남긴다.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import settings

APP_LOGGER = "hansang_food"  # 일반 요청 로그 이름
VALIDATION_LOGGER = "hansang_food.validation"  # 입력값·HTTP 오류 로그 이름
ERROR_LOGGER = "hansang_food.error"  # 서버 오류 로그 이름

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _file_handler(path: Path, level: int) -> RotatingFileHandler:
    """로그 파일 하나를 연다. 5MB가 넘으면 파일을 나누고, 이전 파일은 5개까지 둔다."""
    handler = RotatingFileHandler(
        path,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    return handler


def setup_logging() -> None:
    """서버가 켜질 때 로그 폴더와 로그 파일 연결을 준비한다. 이미 준비됐으면 다시 하지 않는다."""
    root = logging.getLogger(APP_LOGGER)
    if root.handlers:
        return

    root.setLevel(logging.DEBUG)
    root.propagate = False

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    root.addHandler(console)

    # 로컬 서버는 파일에 남긴다. 파일에 쓸 수 없으면 화면 로그만 쓴다.
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        root.addHandler(_file_handler(settings.log_dir / "app.log", logging.INFO))
        root.addHandler(_file_handler(settings.log_dir / "error.log", logging.ERROR))

        validation = logging.getLogger(VALIDATION_LOGGER)
        validation.setLevel(logging.WARNING)
        validation.propagate = True
        validation.addHandler(_file_handler(settings.log_dir / "validation.log", logging.WARNING))
    except OSError:
        pass

    error = logging.getLogger(ERROR_LOGGER)
    error.setLevel(logging.ERROR)
    error.propagate = True  # 서버 오류는 위쪽 hansang_food 로거를 거쳐 error.log 에도 남는다
