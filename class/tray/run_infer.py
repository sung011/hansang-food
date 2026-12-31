"""
FastAPI 가 식판 추론을 부를 때 쓰는 실행 파일.

이 저장소 .venv 에는 torch 가 없다. 그래서 ML용 Python 으로 이 파일을 실행한다.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    """명령줄에서 사진 경로를 받아 추론하고, 성공하면 TRAY_INFER_OK 를 출력한다."""
    parser = argparse.ArgumentParser(description="식판 사진 한 장을 추론한다.")
    parser.add_argument("--image", required=True, help="입력 사진 경로")
    parser.add_argument("--root", default=str(ROOT), help="hansang-food 프로젝트 루트")
    parser.add_argument("--out", default="", help="이번 추론 결과를 저장할 폴더")
    args = parser.parse_args()

    infer = importlib.import_module("class.tray.infer")
    infer.run_tray_inference(args.image, Path(args.root), args.out or None)
    print("TRAY_INFER_OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
