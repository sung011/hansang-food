"""식판 추론 API 응답 형식."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TrayApiInfo(BaseModel):
    """식판 API 주소 안내 형식."""

    ok: bool = True
    infer: str = "POST /tray/infer"
    people: str = "GET /tray/people/{person_no}"
    taken_by: str = "GET /tray/taken-by/{taken_by_no}"
    image_field: str = "image"
    person_field: str = "person_no"
    taken_by_field: str = "taken_by_no"


class TrayResultSummary(BaseModel):
    """저장된 결과 목록의 한 줄. 결과 번호, 식판 주인 번호, 찍은 사람 번호, 입력 사진 주소, 숟가락 여부."""

    result_id: str
    person_no: str | None = None
    taken_by_no: str | None = None
    image: str
    spoon_found: bool


class TrayResultList(BaseModel):
    """저장된 추론 결과 번호 목록."""

    ok: bool = True
    results: list[TrayResultSummary]


class TrayBowlResult(BaseModel):
    """그릇 하나의 결과. 번호, 음식 이름, 묶음, 영양, 상자 색."""

    index: int
    food: str | None = None
    group: str | None = None
    kcal: float | None = None
    carb: float | None = None
    protein: float | None = None
    fat: float | None = None
    bg: str | None = None  # 상자 배경색
    fg: str | None = None  # 상자 글자색


class TrayTotals(BaseModel):
    """그릇 영양을 더한 합계."""

    kcal: float | None = None
    carb: float | None = None
    protein: float | None = None
    fat: float | None = None


class TrayInferResponse(BaseModel):
    """추론 결과 JSON. 숟가락이 없으면 bowls, totals, 결과 사진 주소는 비운다."""

    ok: bool = True
    result_id: str | None = None
    person_no: str | None = None  # 누구의 식판인지 구분하는 번호
    taken_by_no: str | None = None  # 누가 사진을 찍었는지 구분하는 번호
    image: str  # 입력 사진의 공개 주소
    model_repo: str
    spoon_found: bool
    spoon_message: str | None = None
    bowls: list[TrayBowlResult] | None = None
    totals: TrayTotals | None = None
    bowls_image_url: str | None = Field(default=None)
    whole_image_url: str | None = Field(default=None)


class TrayPersonResults(BaseModel):
    """식판 주인 번호로 찾은 식판 결과 목록."""

    ok: bool = True
    person_no: str
    results: list[TrayInferResponse]


class TrayTakenByResults(BaseModel):
    """사진을 찍은 사람 번호로 찾은 식판 결과 목록."""

    ok: bool = True
    taken_by_no: str
    results: list[TrayInferResponse]
