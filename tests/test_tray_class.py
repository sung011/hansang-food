"""식판 추론 class 코드의 색, 묶음, 모델 파일, 설정을 확인하는 테스트."""

import importlib
from pathlib import Path

constants = importlib.import_module("class.tray.constants")
hf_models = importlib.import_module("class.tray.hf_models")

ROOT = Path(__file__).resolve().parents[1]


def test_crop_folders_are_not_kept() -> None:
    """그릇 번호 폴더 1~6을 만들지 않는지 확인한다."""
    assert not hasattr(constants, "CLASS_FOLDERS")
    assert not hasattr(constants, "CLASS_COUNT")
    for name in ("1", "2", "3", "4", "5", "6"):
        assert not (ROOT / "class" / name).exists()
    infer_text = (ROOT / "class" / "tray" / "infer.py").read_text(encoding="utf-8")
    assert "CLASS_FOLDERS" not in infer_text
    assert 'folder / f"{index}_{group}_{food}.jpg"' not in infer_text


def test_label_colors() -> None:
    """곡류, 국, 단백질, 채소, 수저 상자 색이 정해진 값인지 확인한다."""
    assert constants.CLASS_STYLE["곡류"] == {"bg": "#FDBB60", "fg": "#0B2150"}
    assert constants.CLASS_STYLE["국"] == {"bg": "#F0807A", "fg": "#0B2150"}
    assert constants.CLASS_STYLE["단백질"] == {"bg": "#9075C6", "fg": "#FFFFFF"}
    assert constants.CLASS_STYLE["채소"] == {"bg": "#4F9A55", "fg": "#FFFFFF"}
    assert constants.CLASS_STYLE["수저"] == {"bg": "#0B2150", "fg": "#FFFFFF"}


def test_food_group_for_tray_foods() -> None:
    """대표 음식 이름이 곡류, 국, 단백질, 채소, 수저로 나뉘는지 확인한다."""
    assert constants.food_group("쌀밥") == "곡류"
    assert constants.food_group("호박죽") == "곡류"
    assert constants.food_group("라면") == "곡류"
    assert constants.food_group("배추된장국") == "국"
    assert constants.food_group("파전") == "단백질"
    assert constants.food_group("돼지고기볶음") == "단백질"
    assert constants.food_group("두부구이") == "단백질"
    assert constants.food_group("배추김치") == "채소"
    assert constants.food_group("상추겉절이") == "채소"
    assert constants.food_group("미나리나물") == "채소"
    assert constants.food_group("호박볶음") == "채소"
    assert constants.food_group("어묵볶음") == "단백질"
    assert constants.food_group("숟가락") == "수저"


def test_hf_pipeline_files() -> None:
    """Hugging Face 에서 받는 파일이 step5b_best 와 숟가락, 양, 영양 표인지 확인한다."""
    assert hf_models.HF_REPO == "kimsungil/hansang-food"
    assert hf_models.HF_URL == "https://huggingface.co/kimsungil/hansang-food"
    assert hf_models.FOOD_WEIGHT_FILES == {
        "step5b_best": "weights/step5b_best.pt",
    }
    assert hf_models.COCO_FILE == "weights/yolo11n.pt"
    assert hf_models.SPOON_FILE == "weights/spoon_yolo_best.pt"
    assert hf_models.QUANTITY_FILE == "weights/best_quantity.pt"
    assert hf_models.NUTRITION_FILE == "nutrition.json"
    assert set(hf_models.PIPELINE_FILES) == {
        *hf_models.FOOD_WEIGHT_FILES.values(),
        hf_models.COCO_FILE,
        hf_models.SPOON_FILE,
        hf_models.QUANTITY_FILE,
        hf_models.NUTRITION_FILE,
    }


def test_box_labels_hide_percent_and_quantity_stage() -> None:
    """상자 이름표에 번호, 묶음, 음식 이름만 있고 퍼센트와 Q단계가 없는지 확인한다."""
    label = constants.food_label({"index": 1, "group": "단백질", "food": "파전", "score": 0.73, "q_name": "Q2"})
    assert label == "1 단백질 파전"
    assert "%" not in label
    assert "Q" not in label
    assert constants.spoon_label() == "수저"
    assert constants.spoon_message(True) is None
    assert constants.spoon_missing_message() == "숟가락이 없습니다. 숟가락이 있어야 합니다."
    assert constants.spoon_message(False) == "숟가락이 없습니다. 숟가락이 있어야 합니다."


def test_whole_image_drops_duplicate_food_names() -> None:
    """전체 사진에서 같은 음식 이름이 겹치면 하나만 남기는 코드가 있는지 확인한다."""
    text = (ROOT / "class" / "tray" / "infer.py").read_text(encoding="utf-8")
    assert "def drop_duplicate_food_rows" in text
    assert "whole_rows = drop_duplicate_food_rows(whole_rows)" in text


def test_config_paths_are_not_tied_to_this_mac() -> None:
    """설정 경로가 이 맥의 사용자 폴더에 묶여 있지 않은지 확인한다."""
    text = (ROOT / "config.py").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "/Users/gimseong-il" not in text
    assert "tray_test_images" not in text
    assert "TRAY_PYTHON=.venv/bin/python" in example
    assert "TRAY_DEFAULT_IMAGE=class/default.jpg" in example
    assert (ROOT / "class" / "default.jpg").is_file()

    from config import PROJECT_ROOT, Settings, settings

    assert settings.tray_default_image == (PROJECT_ROOT / "class" / "default.jpg").resolve()
    assert settings.tray_default_image.is_file()
    relative = Settings(tray_python=".venv/bin/python", tray_default_image="class/default.jpg")
    assert relative.tray_python == (PROJECT_ROOT / ".venv" / "bin" / "python").absolute()
    assert relative.tray_python.is_symlink() or relative.tray_python.is_file()
    assert relative.tray_default_image == (PROJECT_ROOT / "class" / "default.jpg").resolve()
    assert settings.tray_python.is_file()


def test_draw_uses_project_korean_font() -> None:
    """결과 사진 한글 이름표가 프로젝트 글꼴을 쓰는지 확인한다."""
    font = ROOT / "assets" / "fonts" / "NanumGothic-Regular.ttf"
    license_file = ROOT / "assets" / "fonts" / "OFL.txt"
    draw_text = (ROOT / "class" / "tray" / "draw.py").read_text(encoding="utf-8")
    assert font.is_file()
    assert font.stat().st_size > 100_000
    assert license_file.is_file()
    assert "NanumGothic-Regular.ttf" in draw_text
    assert "/System/Library/Fonts" not in draw_text
    assert "AppleSDGothicNeo" not in draw_text


def test_infer_loads_huggingface_models() -> None:
    """추론 코드가 Hugging Face 모델을 받고, 예전 학습 폴더 경로를 쓰지 않는지 확인한다."""
    text = (ROOT / "class" / "tray" / "infer.py").read_text(encoding="utf-8")
    assert "class.tray.hf_models" in text
    assert "hf_models.download_pipeline()" in text
    assert "step5b_best" in (ROOT / "class" / "tray" / "hf_models.py").read_text(encoding="utf-8")
    assert "baseline30_best.pt" not in (ROOT / "class" / "tray" / "hf_models.py").read_text(encoding="utf-8")
    assert "My Passport" not in text
    assert "index00.json" not in text
    assert "runs00" not in text
