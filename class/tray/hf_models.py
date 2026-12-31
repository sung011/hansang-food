"""
Hugging Face kimsungil/hansang-food 가중치를 받는다.

비공개 저장소라서 이 컴퓨터의 Hugging Face 로그인이 필요하다.
토큰은 코드에 적지 않는다. huggingface_hub가 저장된 로그인을 쓴다.
"""

from __future__ import annotations

from pathlib import Path

HF_REPO = "kimsungil/hansang-food"
HF_URL = "https://huggingface.co/kimsungil/hansang-food"

# 추론은 지금 step5b_best 하나만 쓴다. 나중에 모델을 개선하면 여기만 바꾼다.
FOOD_WEIGHT_FILES = {
    "step5b_best": "weights/step5b_best.pt",
}

COCO_FILE = "weights/yolo11n.pt"  # 그릇과 숟가락을 찾는 기본 검출 모델
SPOON_FILE = "weights/spoon_yolo_best.pt"  # 숟가락 전용 검출 모델
QUANTITY_FILE = "weights/best_quantity.pt"  # 숟가락 대비 음식 양을 고르는 모델
NUTRITION_FILE = "nutrition.json"  # 음식별 영양 표

# 식판 추론 한 번에 받아야 하는 파일 목록
PIPELINE_FILES = (
    *FOOD_WEIGHT_FILES.values(),
    COCO_FILE,
    SPOON_FILE,
    QUANTITY_FILE,
    NUTRITION_FILE,
)


def download_file(filename: str) -> Path:
    """저장소 파일 하나를 받아 캐시 경로를 돌려준다."""
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download(repo_id=HF_REPO, filename=filename))


def download_pipeline() -> dict:
    """식판 추론에 필요한 가중치와 표를 모두 받는다."""
    food = {key: download_file(name) for key, name in FOOD_WEIGHT_FILES.items()}
    return {
        "food": food,
        "coco": download_file(COCO_FILE),
        "spoon": download_file(SPOON_FILE),
        "quantity": download_file(QUANTITY_FILE),
        "nutrition": download_file(NUTRITION_FILE),
    }
