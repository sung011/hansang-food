"""
식판 추론 API 라우터.

main.py 에서 prefix="/tray", tags=["tray"] 를 붙인다.
실제 주소: POST /tray/infer, GET /tray/people/{person_no}, GET /tray/taken-by/{taken_by_no}

하는 일:
- POST /tray/infer : 식판 주인 번호, 찍은 사람 번호, 사진을 받아 추론하고 저장
- GET /tray/people/{person_no} : 그 식판 주인 번호로 저장된 결과를 다시 찾음
- GET /tray/taken-by/{taken_by_no} : 그 사람이 찍은 사진의 결과를 다시 찾음
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile
from starlette.concurrency import run_in_threadpool

from config import settings
from schemas.traySchemas import TrayInferResponse, TrayPersonResults, TrayTakenByResults
from services import trayServices

# 이 라우터의 주소는 main.py 가 붙이는 /tray 뒤에 이어진다.
router = APIRouter()


@router.post("/infer", response_model=TrayInferResponse, response_model_exclude_none=True)
async def infer_tray(
    image: UploadFile | None = File(default=None),
    person_no: str = Form(..., description="식판 주인 번호. 누구의 식판인지 구분한다."),
    taken_by_no: str = Form(..., description="사진을 찍은 사람 번호. 누가 찍었는지 구분한다."),
):
    """
    식판 사진 한 장을 추론한다.

    받는 값: 식판 주인 번호 person_no, 찍은 사람 번호 taken_by_no, 선택 파일 image.
    사진이 없으면 기본 사진 class/default.jpg 를 쓴다.
    하는 일: 두 번호를 확인하고, 결과 번호를 만들고, 사진을 저장한 뒤 service 에서 추론한다.
    돌려주는 값: 두 번호, 그릇별 음식 이름, 묶음, 영양, 결과 사진 주소. 값이 없는 칸은 빼 준다.
    """
    person_no = trayServices.normalize_person_no(person_no)
    taken_by_no = trayServices.normalize_taken_by_no(taken_by_no)
    result_id = trayServices.new_result_id()
    if image is not None and image.filename:
        image_path = await trayServices.save_upload(image, result_id)
    else:
        image_path = settings.tray_default_image
    # 추론은 오래 걸리므로 다른 요청을 막지 않게 별도 스레드에서 실행한다.
    return await run_in_threadpool(
        trayServices.run_inference,
        image_path,
        result_id,
        person_no,
        taken_by_no,
    )


@router.get("/people/{person_no}", response_model=TrayPersonResults, response_model_exclude_none=True)
def results_by_person(person_no: str):
    """
    식판 주인 번호로 저장된 식판 결과를 찾는다.

    받는 값: 식판 주인 번호 person_no.
    하는 일: class/runs 에 남은 결과 중 그 번호의 결과만 최근 것부터 모은다.
    돌려주는 값: 식판 주인 번호와 그 사람의 추론 결과 목록.
    """
    return trayServices.list_results_by_person(person_no)


@router.get("/taken-by/{taken_by_no}", response_model=TrayTakenByResults, response_model_exclude_none=True)
def results_by_taken_by(taken_by_no: str):
    """
    사진을 찍은 사람 번호로 저장된 식판 결과를 찾는다.

    받는 값: 찍은 사람 번호 taken_by_no.
    하는 일: class/runs 에 남은 결과 중 그 사람이 찍은 결과만 최근 것부터 모은다.
    돌려주는 값: 찍은 사람 번호와 그 사람이 찍은 추론 결과 목록.
    """
    return trayServices.list_results_by_taken_by(taken_by_no)
