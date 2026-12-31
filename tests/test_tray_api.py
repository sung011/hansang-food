"""식판 추론 API 주소를 확인하는 테스트."""

import json
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient

from main import app
from schemas.traySchemas import TrayBowlResult, TrayInferResponse, TrayTotals
from services import trayServices

# 서버 오류가 나도 테스트가 중간에 멈추지 않고 응답을 확인하게 한다.
client = TestClient(app, raise_server_exceptions=False)


def _sample_result(person_no: str | None = "12", taken_by_no: str | None = "3") -> TrayInferResponse:
    """실제 추론 없이 API 응답 모양만 확인할 때 쓰는 가짜 결과."""
    return TrayInferResponse(
        person_no=person_no,
        taken_by_no=taken_by_no,
        image="sample.jpg",
        model_repo="kimsungil/hansang-food",
        spoon_found=True,
        bowls=[
            TrayBowlResult(index=1, food="파전", group="단백질", kcal=140.3, bg="#9075C6", fg="#FFFFFF"),
        ],
        totals=TrayTotals(kcal=140.3, carb=18.7, protein=3.9, fat=6.0),
    )


def test_tray_router_uses_prefix_and_tag() -> None:
    """main.py 가 tray 라우터를 /tray 와 tray 태그로 연결했는지 확인한다."""
    main_text = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert 'app.include_router(tray.router, prefix="/tray", tags=["tray"])' in main_text
    schema = client.get("/openapi.json").json()
    assert "/tray/infer" in schema["paths"]
    assert "/tray/people/{person_no}" in schema["paths"]
    assert "/tray/taken-by/{taken_by_no}" in schema["paths"]
    assert "/tray/tray" not in schema["paths"]
    assert schema["paths"]["/tray/infer"]["post"]["tags"] == ["tray"]
    assert schema["paths"]["/tray/people/{person_no}"]["get"]["tags"] == ["tray"]
    assert schema["paths"]["/tray/taken-by/{taken_by_no}"]["get"]["tags"] == ["tray"]
    doubled = client.get("/tray/tray")
    assert doubled.status_code == 404


def test_tray_infer_requires_person_numbers() -> None:
    """식판 주인 번호와 찍은 사람 번호 없이 추론하면 422인지 확인한다."""
    response = client.post("/tray/infer")
    assert response.status_code == 422


def test_tray_infer_rejects_non_numeric_person_no() -> None:
    """식판 주인 번호에 숫자가 아닌 값을 넣으면 422인지 확인한다."""
    response = client.post("/tray/infer", data={"person_no": "kim", "taken_by_no": "3"})
    assert response.status_code == 422
    assert "숫자" in response.json()["message"]


def test_tray_infer_rejects_non_numeric_taken_by_no() -> None:
    """사진을 찍은 사람 번호에 숫자가 아닌 값을 넣으면 422인지 확인한다."""
    response = client.post("/tray/infer", data={"person_no": "12", "taken_by_no": "lee"})
    assert response.status_code == 422
    assert "찍은 사람" in response.json()["message"]
    assert "숫자" in response.json()["message"]


def test_tray_infer_uses_service(monkeypatch) -> None:
    """POST /tray/infer 가 두 번호를 받고 service 결과를 그대로 돌려주는지 확인한다. 실제 모델은 돌리지 않는다."""
    seen = {}

    def fake_infer(image_path, result_id=None, person_no=None, taken_by_no=None):
        """테스트용 가짜 추론. 받은 두 번호를 기록하고 샘플 결과를 돌려준다."""
        seen["person_no"] = person_no
        seen["taken_by_no"] = taken_by_no
        return _sample_result(person_no, taken_by_no)

    monkeypatch.setattr(trayServices, "run_inference", fake_infer)
    response = client.post("/tray/infer", data={"person_no": "12", "taken_by_no": "3"})
    assert response.status_code == 200
    body = response.json()
    assert seen["person_no"] == "12"
    assert seen["taken_by_no"] == "3"
    assert body["person_no"] == "12"
    assert body["taken_by_no"] == "3"
    assert body["bowls"][0]["food"] == "파전"
    assert "q_name" not in body["bowls"][0]


def test_tray_result_reports_missing_spoon(monkeypatch, tmp_path) -> None:
    """숟가락이 없으면 안내 문장만 넣고 그릇 결과와 사진 주소는 빼는지 확인한다."""
    result_id = "20261231T000000_deadbeef"
    folder = tmp_path / "runs" / result_id
    folder.mkdir(parents=True)
    image_file = folder / "input.jpg"
    image_file.write_bytes(b"fake-image")
    result_file = folder / "combined_result.json"
    result_file.write_text(
        json.dumps(
            {
                "image": image_file.as_posix(),
                "model_repo": "kimsungil/hansang-food",
                "person_no": "12",
                "taken_by_no": "3",
                "spoon_found": False,
                "combined_bowls": [{"index": 1, "food": "쌀밥", "group": "곡류"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(trayServices, "class_dir", lambda: tmp_path)
    body = trayServices.public_result(result_id).model_dump(exclude_none=True)
    assert body["spoon_found"] is False
    assert body["person_no"] == "12"
    assert body["taken_by_no"] == "3"
    assert body["spoon_message"] == "숟가락이 없습니다. 숟가락이 있어야 합니다."
    assert body["image"].startswith("/tray/files/runs/")
    assert body["result_id"]
    assert "bowls" not in body
    assert "totals" not in body
    assert "bowls_image_url" not in body
    assert "whole_image_url" not in body


def _write_saved_result(folder: Path, person_no: str, taken_by_no: str) -> None:
    """조회 테스트용 저장 결과를 만든다."""
    folder.mkdir(parents=True)
    image_file = folder / "input.jpg"
    image_file.write_bytes(b"fake-image")
    (folder / "combined_result.json").write_text(
        json.dumps(
            {
                "image": image_file.as_posix(),
                "model_repo": "kimsungil/hansang-food",
                "person_no": person_no,
                "taken_by_no": taken_by_no,
                "spoon_found": True,
                "combined_bowls": [
                    {
                        "index": 1,
                        "food": "쌀밥",
                        "group": "곡류",
                        "kcal": 300,
                        "carb": 60,
                        "protein": 5,
                        "fat": 1,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (folder / "combined_bowls.png").write_bytes(b"png")
    (folder / "combined_whole.png").write_bytes(b"png")


def test_tray_person_results_can_be_found(monkeypatch, tmp_path) -> None:
    """식판 주인 번호로 그 사람의 결과만 다시 찾을 수 있는지 확인한다."""
    runs = tmp_path / "runs"
    _write_saved_result(runs / "20261231T000002_bbbbbbbb", "12", "3")
    _write_saved_result(runs / "20261231T000001_aaaaaaaa", "7", "3")
    monkeypatch.setattr(trayServices, "class_dir", lambda: tmp_path)
    response = client.get("/tray/people/12")
    assert response.status_code == 200
    body = response.json()
    assert body["person_no"] == "12"
    assert len(body["results"]) == 1
    assert body["results"][0]["person_no"] == "12"
    assert body["results"][0]["taken_by_no"] == "3"
    assert body["results"][0]["result_id"] == "20261231T000002_bbbbbbbb"
    missing = client.get("/tray/people/99")
    assert missing.status_code == 404


def test_tray_taken_by_results_can_be_found(monkeypatch, tmp_path) -> None:
    """사진을 찍은 사람 번호로 그 사람이 찍은 결과만 다시 찾을 수 있는지 확인한다."""
    runs = tmp_path / "runs"
    _write_saved_result(runs / "20261231T000002_bbbbbbbb", "12", "3")
    _write_saved_result(runs / "20261231T000001_aaaaaaaa", "7", "8")
    monkeypatch.setattr(trayServices, "class_dir", lambda: tmp_path)
    response = client.get("/tray/taken-by/3")
    assert response.status_code == 200
    body = response.json()
    assert body["taken_by_no"] == "3"
    assert len(body["results"]) == 1
    assert body["results"][0]["taken_by_no"] == "3"
    assert body["results"][0]["person_no"] == "12"
    assert body["results"][0]["result_id"] == "20261231T000002_bbbbbbbb"
    missing = client.get("/tray/taken-by/99")
    assert missing.status_code == 404


def test_tray_infer_rejects_text_upload() -> None:
    """사진이 아닌 파일을 올리면 422와 사진 안내 문장을 돌려주는지 확인한다."""
    response = client.post(
        "/tray/infer",
        data={"person_no": "12", "taken_by_no": "3"},
        files={"image": ("note.txt", BytesIO(b"not-an-image"), "text/plain")},
    )
    assert response.status_code == 422
    assert "사진" in response.json()["message"]
