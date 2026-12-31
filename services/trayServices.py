"""
식판 추론 업무 규칙.

FastAPI용 Python 3.15 에는 torch 가 없다.
그래서 ML용 Python 으로 class/tray/run_infer.py 를 실행한다.
추론할 때마다 class/runs/{result_id} 에 결과를 남겨 나중에 다시 찾는다.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import uuid
from datetime import datetime
from importlib import import_module
from pathlib import Path

from fastapi import HTTPException, UploadFile

from config import settings
from schemas.traySchemas import (
    TrayBowlResult,
    TrayInferResponse,
    TrayPersonResults,
    TrayResultList,
    TrayResultSummary,
    TrayTakenByResults,
    TrayTotals,
)

tray_constants = import_module("class.tray.constants")

_INFER_LOCK = threading.Lock()  # 추론은 한 번에 하나만 실행한다
_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
_MAX_BYTES = 15 * 1024 * 1024  # 올릴 수 있는 사진 최대 크기
_RESULT_ID = re.compile(r"^[A-Za-z0-9_-]+$")  # 결과 번호에 쓸 수 있는 글자
_PERSON_NO = re.compile(r"^[0-9]{1,20}$")  # 사람 번호는 숫자만 받는다


def class_dir() -> Path:
    """식판 결과와 기본 사진이 있는 class/ 폴더 경로를 돌려준다."""
    return settings.project_root / "class"


def runs_dir() -> Path:
    """추론 결과를 결과 번호별로 저장하는 class/runs 폴더 경로를 돌려준다."""
    return class_dir() / "runs"


def public_result(result_id: str | None = None) -> TrayInferResponse:
    """저장된 추론 결과를 API가 쓰는 형태로 바꾼다. 퍼센트와 Q단계는 넣지 않는다."""
    folder, found_id = _result_folder(result_id)
    path = folder / "combined_result.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="아직 식판 추론 결과가 없습니다.")

    payload = json.loads(path.read_text(encoding="utf-8"))
    bowls = []
    totals = {"kcal": 0.0, "carb": 0.0, "protein": 0.0, "fat": 0.0}
    counted = 0
    for row in payload.get("combined_bowls") or []:
        index = int(row.get("index") or 0)
        style = tray_constants.style_for(row.get("food"), row.get("group"))
        bowls.append(
            TrayBowlResult(
                index=index,
                food=row.get("food"),
                group=row.get("group"),
                kcal=row.get("kcal"),
                carb=row.get("carb"),
                protein=row.get("protein"),
                fat=row.get("fat"),
                bg=style["bg"],
                fg=style["fg"],
            )
        )
        if all(row.get(key) is not None for key in totals):
            counted += 1
            for key in totals:
                totals[key] += float(row[key])

    spoon_found = bool(payload.get("spoon_found"))
    image_url = _public_image_url(str(payload.get("image") or ""))
    file_prefix = _file_prefix(folder)
    person_no = str(payload.get("person_no") or "") or None
    taken_by_no = str(payload.get("taken_by_no") or "") or None
    if not spoon_found:
        # 숟가락이 없으면 양과 영양을 계산할 수 없어서 그릇 결과와 사진 주소를 빼 준다.
        return TrayInferResponse(
            result_id=found_id,
            person_no=person_no,
            taken_by_no=taken_by_no,
            image=image_url,
            model_repo=str(payload.get("model_repo") or ""),
            spoon_found=False,
            spoon_message=tray_constants.spoon_message(False),
        )
    return TrayInferResponse(
        result_id=found_id,
        person_no=person_no,
        taken_by_no=taken_by_no,
        image=image_url,
        model_repo=str(payload.get("model_repo") or ""),
        spoon_found=True,
        spoon_message=tray_constants.spoon_message(True),
        bowls=bowls,
        totals=TrayTotals(**totals) if counted else TrayTotals(),
        bowls_image_url=f"{file_prefix}/combined_bowls.png",
        whole_image_url=f"{file_prefix}/combined_whole.png",
    )


def list_results() -> TrayResultList:
    """저장된 추론 결과 번호를 최근 것부터 돌려준다."""
    items = []
    for result_id in _saved_ids():
        folder = runs_dir() / result_id
        payload = json.loads((folder / "combined_result.json").read_text(encoding="utf-8"))
        items.append(
            TrayResultSummary(
                result_id=result_id,
                person_no=str(payload.get("person_no") or "") or None,
                taken_by_no=str(payload.get("taken_by_no") or "") or None,
                image=_public_image_url(str(payload.get("image") or "")),
                spoon_found=bool(payload.get("spoon_found")),
            )
        )
    return TrayResultList(results=items)


def resolve_tray_file(file_path: str) -> Path:
    """class/ 아래 결과 파일만 연다. 폴더 밖으로 나가거나 허용하지 않은 확장자면 404."""
    target = (class_dir() / file_path).resolve()
    root = class_dir().resolve()
    if root not in target.parents and target != root:
        raise HTTPException(status_code=404, detail="결과 파일을 찾을 수 없습니다.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="결과 파일을 찾을 수 없습니다.")
    if target.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".json"}:
        raise HTTPException(status_code=404, detail="결과 파일을 찾을 수 없습니다.")
    return target


async def save_upload(upload: UploadFile, result_id: str) -> Path:
    """올린 사진을 검사한 뒤 class/runs/{result_id}/input 파일로 저장한다."""
    content_type = (upload.content_type or "").lower()
    if content_type not in _ALLOWED_TYPES:
        raise HTTPException(status_code=422, detail="jpg, png, webp 사진만 올릴 수 있습니다.")
    data = await upload.read()
    if not data:
        raise HTTPException(status_code=422, detail="빈 파일은 추론할 수 없습니다.")
    if len(data) > _MAX_BYTES:
        raise HTTPException(status_code=422, detail="사진 크기는 15MB 이하여야 합니다.")

    suffix = {"image/png": ".png", "image/webp": ".webp"}.get(content_type, ".jpg")
    folder = runs_dir() / result_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"input{suffix}"
    path.write_bytes(data)
    return path


def new_result_id() -> str:
    """이번 추론 결과를 찾을 번호를 만든다. 예: 20261231T034337_18a9d37c"""
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    return f"{stamp}_{uuid.uuid4().hex[:8]}"


def normalize_person_no(person_no: str | None) -> str:
    """식판 주인 번호를 확인하고 앞뒤 공백을 뺀다. 누구의 식판인지 구분할 때 쓴다."""
    return _normalize_number(
        person_no,
        "식판 주인 번호를 입력해야 합니다.",
        "식판 주인 번호는 숫자만 넣을 수 있습니다.",
    )


def normalize_taken_by_no(taken_by_no: str | None) -> str:
    """사진을 찍은 사람 번호를 확인하고 앞뒤 공백을 뺀다. 누가 찍었는지 구분할 때 쓴다."""
    return _normalize_number(
        taken_by_no,
        "사진을 찍은 사람 번호를 입력해야 합니다.",
        "사진을 찍은 사람 번호는 숫자만 넣을 수 있습니다.",
    )


def list_results_by_person(person_no: str) -> TrayPersonResults:
    """식판 주인 번호로 저장된 식판 결과를 최근 것부터 돌려준다."""
    person_no = normalize_person_no(person_no)
    results = _results_matching("person_no", person_no)
    if not results:
        raise HTTPException(status_code=404, detail="그 식판 주인 번호의 결과가 없습니다.")
    return TrayPersonResults(person_no=person_no, results=results)


def list_results_by_taken_by(taken_by_no: str) -> TrayTakenByResults:
    """사진을 찍은 사람 번호로 저장된 식판 결과를 최근 것부터 돌려준다."""
    taken_by_no = normalize_taken_by_no(taken_by_no)
    results = _results_matching("taken_by_no", taken_by_no)
    if not results:
        raise HTTPException(status_code=404, detail="그 사람이 찍은 식판 결과가 없습니다.")
    return TrayTakenByResults(taken_by_no=taken_by_no, results=results)


def run_inference(
    image_path: Path,
    result_id: str | None = None,
    person_no: str | None = None,
    taken_by_no: str | None = None,
) -> TrayInferResponse:
    """ML용 Python 으로 사진 한 장을 추론하고, 저장된 결과를 API 응답 형태로 돌려준다."""
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail=f"입력 사진이 없습니다: {image_path}")
    if not settings.tray_python.is_file():
        raise RuntimeError(f"식판 추론용 Python 이 없습니다: {settings.tray_python}")

    person_no = normalize_person_no(person_no)
    taken_by_no = normalize_taken_by_no(taken_by_no)
    result_id = result_id or new_result_id()
    folder = runs_dir() / result_id
    folder.mkdir(parents=True, exist_ok=True)
    image_path = _store_input_image(image_path, folder)

    script = settings.project_root / "class" / "tray" / "run_infer.py"
    with _INFER_LOCK:
        completed = subprocess.run(
            [
                str(settings.tray_python),
                str(script),
                "--image",
                str(image_path),
                "--root",
                str(settings.project_root),
                "--out",
                str(folder),
            ],
            cwd=str(settings.project_root),
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    if completed.returncode != 0 or "TRAY_INFER_OK" not in completed.stdout:
        detail = (completed.stderr or completed.stdout or "추론 프로세스가 실패했습니다.").strip()
        raise RuntimeError(f"식판 추론에 실패했습니다: {detail[-2000:]}")
    _write_result_meta(folder, result_id, person_no, taken_by_no)
    return public_result(result_id)


def _result_folder(result_id: str | None) -> tuple[Path, str | None]:
    """결과 번호가 있으면 그 폴더를, 없으면 가장 최근 결과 폴더를 찾는다."""
    if result_id:
        if not _RESULT_ID.fullmatch(result_id):
            raise HTTPException(status_code=404, detail="식판 추론 결과를 찾을 수 없습니다.")
        folder = runs_dir() / result_id
        if not (folder / "combined_result.json").is_file():
            raise HTTPException(status_code=404, detail="식판 추론 결과를 찾을 수 없습니다.")
        return folder, result_id
    saved = _saved_ids()
    if saved:
        return runs_dir() / saved[0], saved[0]
    raise HTTPException(status_code=404, detail="아직 식판 추론 결과가 없습니다.")


def _saved_ids() -> list[str]:
    """저장된 결과 번호를 최근 것부터 모은다."""
    root = runs_dir()
    if not root.is_dir():
        return []
    ids = [
        path.name
        for path in root.iterdir()
        if path.is_dir() and _RESULT_ID.fullmatch(path.name) and (path / "combined_result.json").is_file()
    ]
    return sorted(ids, reverse=True)


def _store_input_image(image_path: Path, folder: Path) -> Path:
    """이번 추론에 쓴 사진을 그 결과 폴더에 둔다."""
    resolved = image_path.resolve()
    if folder.resolve() in resolved.parents or resolved.parent == folder.resolve():
        return resolved
    suffix = resolved.suffix.lower() if resolved.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    stored = folder / f"input{suffix}"
    stored.write_bytes(resolved.read_bytes())
    return stored


def _normalize_number(value: str | None, missing: str, invalid: str) -> str:
    """번호 앞뒤 공백을 빼고, 비었거나 숫자가 아니면 422를 올린다."""
    text = (value or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail=missing)
    if not _PERSON_NO.fullmatch(text):
        raise HTTPException(status_code=422, detail=invalid)
    return text


def _results_matching(field: str, value: str) -> list[TrayInferResponse]:
    """저장된 결과 중 지정한 번호 칸이 같은 것만 최근 것부터 모은다."""
    results = []
    for result_id in _saved_ids():
        folder = runs_dir() / result_id
        payload = json.loads((folder / "combined_result.json").read_text(encoding="utf-8"))
        if str(payload.get(field) or "") == value:
            results.append(public_result(result_id))
    return results


def _write_result_meta(folder: Path, result_id: str, person_no: str, taken_by_no: str) -> None:
    """저장된 결과 JSON에 이번 result_id, 식판 주인 번호, 찍은 사람 번호를 적어 둔다."""
    path = folder / "combined_result.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["result_id"] = result_id
    payload["person_no"] = person_no
    payload["taken_by_no"] = taken_by_no
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _public_image_url(stored: str) -> str:
    """저장된 입력 사진 경로를 다른 사람도 열 수 있는 API 주소로 바꾼다."""
    if not stored:
        return ""
    path = Path(stored)
    try:
        resolved = path.resolve()
        root = class_dir().resolve()
    except OSError:
        return ""
    if root not in resolved.parents or not resolved.is_file():
        return ""
    return f"/tray/files/{resolved.relative_to(root).as_posix()}"


def _file_prefix(folder: Path) -> str:
    """결과 폴더를 /tray/files/... 주소의 앞부분으로 바꾼다."""
    root = class_dir().resolve()
    return f"/tray/files/{folder.resolve().relative_to(root).as_posix()}"
