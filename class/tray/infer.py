"""
식판 사진 한 장을 추론한다.

FastAPI 가 사진 한 장을 추론할 때 쓴다.
학습은 하지 않는다. 모델은 Hugging Face kimsungil/hansang-food 에서 받는다.
"""

from __future__ import annotations

import importlib
import json
import math
import os
import sys
import unicodedata
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

tray_constants = importlib.import_module("class.tray.constants")
tray_draw = importlib.import_module("class.tray.draw")
hf_models = importlib.import_module("class.tray.hf_models")

Q_NAMES = ["Q1", "Q2", "Q3", "Q4", "Q5"]  # 양 단계 이름. API 응답에는 넣지 않는다
Q_RATIO = [0.25, 0.5, 0.75, 1.0, 1.25]  # 각 양 단계가 영양 표 기준량에 곱하는 비율
# 검출 이름과 영양 표 이름이 다를 때 맞춰 주는 별칭
ALIASES = {
    "감자튀김(스틱형)": "감자튀김",
    "감자튀김(웨지감자)": "감자튀김",
    "김밥": "일반김밥",
    "물회": "생선물회",
    "영양돌솥밥": "돌솥밥",
    "오므라이스(사각배달)": "오므라이스",
    "오므라이스(접시)": "오므라이스",
}
CONF = 0.25  # 전체 사진에서 음식을 찾을 때 쓰는 최소 점수
BOWL_CONF = 0.25  # 그릇을 찾을 때 쓰는 최소 점수
CROP_CONF = 0.05  # 그릇을 잘라 이름을 고를 때 쓰는 최소 점수
PAD_RATIO = 0.08  # 그릇 상자를 조금 넓혀 자르는 비율
TOPK = 4  # 후보 이름을 몇 개까지 남길지


class QuantityMLP(nn.Module):
    """숟가락과 음식 상자 크기로 양 단계 5개 중 하나를 고르는 작은 신경망."""

    def __init__(self, in_dim=10):
        """입력 숫자 개수를 받아 층을 만든다."""
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, 64),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(64, 64),
            nn.ReLU(),
            nn.Linear(64, 5),
        )

    def forward(self, x):
        """입력 숫자를 양 단계 점수로 바꾼다."""
        return self.net(x)


def nfc(text: str) -> str:
    """한글 이름을 같은 글자 모양으로 맞춘다."""
    return unicodedata.normalize("NFC", str(text))


def norm_name(text: str) -> str:
    """영양 표를 찾을 수 있게 음식 이름의 공백과 괄호 모양을 맞춘다."""
    return nfc(text).strip().replace(" ", "").replace("（", "(").replace("）", ")")


def nutrition_lookup(table_by_norm: dict, food: str):
    """음식 이름으로 영양 표 한 줄을 찾는다. 없으면 별칭으로 한 번 더 찾는다."""
    key = norm_name(food)
    if key in table_by_norm:
        return table_by_norm[key]
    alias = ALIASES.get(nfc(food))
    if alias and norm_name(alias) in table_by_norm:
        return table_by_norm[norm_name(alias)]
    return None


def load_image(path: str | Path) -> Image.Image:
    """사진 파일을 열어 RGB 이미지로 바꾼다."""
    return Image.open(path).convert("RGB")


def yolo_area(box) -> float:
    """가운데 좌표와 너비·높이로 된 상자의 넓이를 구한다."""
    return max(box[2], 1e-8) * max(box[3], 1e-8)


def spoon_features(spoon, food):
    """숟가락 대비 음식 크기 숫자 10개를 만든다. 양 추정 모델의 입력이다."""
    fa, sa = yolo_area(food), yolo_area(spoon)
    return [
        fa / sa,
        food[2] / max(spoon[2], 1e-8),
        food[3] / max(spoon[3], 1e-8),
        math.sqrt(fa) / max(math.sqrt(sa), 1e-8),
        fa,
        sa,
        food[2],
        food[3],
        spoon[2],
        spoon[3],
    ]


def xyxy_to_cxcywh_norm(xyxy, w, h):
    """왼쪽위·오른쪽아래 좌표를 사진 크기로 나눈 가운데 좌표와 너비·높이로 바꾼다."""
    x1, y1, x2, y2 = xyxy
    bw, bh = max(x2 - x1, 1.0), max(y2 - y1, 1.0)
    return ((x1 + x2) / 2 / w, (y1 + y2) / 2 / h, bw / w, bh / h)


def detect_boxes_yolo(image: Image.Image, device_name: str, weights: str, classes: list, conf: float):
    """YOLO 모델로 지정한 종류의 상자를 찾고, 점수가 높은 순서로 돌려준다."""
    from ultralytics import YOLO

    model = YOLO(weights)
    result = model.predict(source=image, device=device_name, verbose=False, conf=conf, classes=classes)[0]
    boxes = []
    if result.boxes is None:
        return boxes
    for b in result.boxes:
        boxes.append((b.xyxy[0].detach().cpu().tolist(), float(b.conf[0].detach().cpu())))
    boxes.sort(key=lambda x: x[1], reverse=True)
    return boxes


def detect_spoon_with(image: Image.Image, device_name: str, weights: str, classes: list):
    """숟가락 상자를 찾는다. 점수가 0.15 이상인 것만 남긴다."""
    return detect_boxes_yolo(image, device_name, weights, classes, conf=0.15)


def load_quantity_mlp(path: Path, device_t):
    """저장된 양 추정 모델과 입력 평균·표준편차를 불러온다."""
    blob = torch.load(path, map_location=device_t, weights_only=False)
    model = QuantityMLP(in_dim=int(blob.get("feature_dim", 10))).to(device_t)
    model.load_state_dict(blob["model"])
    model.eval()
    return model, blob["mean"].to(device_t), blob["std"].to(device_t)


@torch.no_grad()
def predict_q_from_boxes(model, mean, std, spoon_xyxy, food_xyxy, image_size, device_t):
    """숟가락과 음식 상자로 양 단계 번호와 그 단계의 점수를 고른다."""
    w, h = image_size
    feat = torch.tensor(
        spoon_features(xyxy_to_cxcywh_norm(spoon_xyxy, w, h), xyxy_to_cxcywh_norm(food_xyxy, w, h)),
        dtype=torch.float32,
        device=device_t,
    )
    prob = torch.softmax(model(((feat - mean) / std).unsqueeze(0)), dim=1)[0]
    idx = int(prob.argmax())
    return idx, float(prob[idx])


def box_iou(a, b) -> float:
    """두 상자가 겹친 비율을 구한다. 1에 가까울수록 같은 자리다."""
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def box_area(box) -> float:
    """왼쪽위·오른쪽아래 좌표 상자의 넓이를 구한다."""
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def contained_ratio(inner, outer) -> float:
    """안쪽 상자가 바깥 상자 안에 얼마나 들어가 있는지 비율로 구한다."""
    ix1, iy1, ix2, iy2 = max(inner[0], outer[0]), max(inner[1], outer[1]), min(inner[2], outer[2]), min(inner[3], outer[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    area = box_area(inner)
    return inter / area if area > 0 else 0.0


def drop_duplicate_food_rows(rows: list) -> list:
    """같은 음식 이름이 겹친 상자로 다시 나오면 더 작은 상자만 남긴다."""
    kept = []
    for row in sorted(rows, key=lambda item: item.get("score") or 0, reverse=True):
        food = row.get("food")
        replace_at = None
        duplicate = False
        for index, prev in enumerate(kept):
            if not food or prev.get("food") != food:
                continue
            same_place = box_iou(prev["box"], row["box"]) >= 0.3
            smaller, larger = (row, prev) if box_area(row["box"]) <= box_area(prev["box"]) else (prev, row)
            nested = contained_ratio(smaller["box"], larger["box"]) >= 0.6
            if same_place or nested:
                duplicate = True
                if box_area(row["box"]) < box_area(prev["box"]):
                    replace_at = index
                break
        if replace_at is not None:
            kept[replace_at] = row
        elif not duplicate:
            kept.append(row)
    ordered = sorted(kept, key=lambda item: (item["box"][1], item["box"][0]))
    for index, row in enumerate(ordered, 1):
        row["index"] = index
    return ordered


def crop_bowl(image: Image.Image, box, pad_ratio: float):
    """그릇 상자 주변을 조금 넓혀 사진을 자른다."""
    w, h = image.size
    x1, y1, x2, y2 = box
    pad = int(pad_ratio * max(x2 - x1, y2 - y1))
    return image.crop((max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)))


def jsonable(obj):
    """결과 값을 JSON 파일에 적을 수 있는 형태로 바꾼다."""
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, tuple):
        return [jsonable(x) for x in obj]
    if isinstance(obj, list):
        return [jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def _device_name() -> str:
    """추론에 쓸 장치를 고른다. TEST_DEVICE 가 있으면 그 값을 쓰고, 없으면 mps, cuda, cpu 순이다."""
    return os.environ.get("TEST_DEVICE") or (
        "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    )


def run_tray_inference(image_path: str | Path, root: Path | None = None, out_dir: str | Path | None = None) -> dict:
    """사진 한 장을 추론하고 결과를 저장한 뒤 전체 결과를 돌려준다."""
    from ultralytics import RTDETR, YOLO

    root = Path(root or PROJECT_ROOT)
    class_dir = Path(out_dir) if out_dir else root / "class"
    class_dir.mkdir(parents=True, exist_ok=True)

    image_path = Path(image_path)
    if not image_path.is_file():
        raise FileNotFoundError(f"입력 사진이 없습니다: {image_path}")

    # Hugging Face 에서 음식, 그릇, 숟가락, 양, 영양 표를 받는다.
    pipeline = hf_models.download_pipeline()
    weights = pipeline["food"]
    model_order = {key: i for i, key in enumerate(weights)}
    model_keys = [key for key, path in weights.items() if path.exists()]
    if not model_keys:
        raise FileNotFoundError("Hugging Face 음식 검출 가중치를 받지 못했습니다.")

    coco_weights = str(pipeline["coco"])
    spoon_weights = pipeline["spoon"]
    quantity_weights = pipeline["quantity"]
    nutri_rows = json.loads(pipeline["nutrition"].read_text(encoding="utf-8"))
    nutri_by_name = {norm_name(row["name"]): row for row in nutri_rows}

    device = _device_name()
    device_t = torch.device(device)
    image = load_image(image_path)
    width, height = image.size

    # COCO 모델의 그릇 번호 45로 그릇 상자를 찾는다.
    coco = YOLO(coco_weights)
    bowl_res = coco.predict(source=image, device=device, verbose=False, conf=BOWL_CONF, classes=[45])[0]
    bowls = []
    if bowl_res.boxes is not None:
        for box in bowl_res.boxes:
            bowls.append(
                {
                    "box": tuple(int(v) for v in box.xyxy[0].tolist()),
                    "det_score": float(box.conf[0]),
                }
            )
    kept = []
    for row in sorted(bowls, key=lambda item: item["det_score"], reverse=True):
        if all(box_iou(prev["box"], row["box"]) < 0.7 for prev in kept):
            kept.append(row)
    bowls = kept
    # 위에서 아래, 왼쪽에서 오른쪽 순서로 그릇 번호를 붙인다.
    bowls.sort(key=lambda item: (item["box"][1] // max(height // 4, 1), item["box"][0]))
    for index, bowl in enumerate(bowls, 1):
        bowl["index"] = index

    # 전용 숟가락 모델을 먼저 쓰고, 없으면 COCO 숟가락 번호 44를 쓴다.
    spoon_ref = detect_spoon_with(image, device, str(spoon_weights), [0]) if spoon_weights.exists() else []
    spoon_coco = detect_spoon_with(image, device, coco_weights, [44])
    if spoon_ref:
        spoon_boxes = spoon_ref
        spoon_used = "4단계 ref_spoon"
    elif spoon_coco:
        spoon_boxes = spoon_coco
        spoon_used = "COCO spoon"
    else:
        spoon_boxes = []
        spoon_used = None
    best_spoon = spoon_boxes[0][0] if spoon_boxes else None

    q_pack = load_quantity_mlp(quantity_weights, device_t) if quantity_weights.exists() else None

    def rank_crop(det, crop):
        """자른 그릇 사진에서 음식 이름 후보를 점수 순으로 모은다."""
        res = det.predict(source=crop, device=device, conf=CROP_CONF, verbose=False)[0]
        score = {}
        if res.boxes is not None:
            for box in res.boxes:
                name = nfc(det.names[int(box.cls[0])])
                score[name] = max(score.get(name, 0.0), float(box.conf[0]))
        ranked_all = sorted(score.items(), key=lambda item: -item[1])
        ranked_db = [(name, value) for name, value in ranked_all if nutrition_lookup(nutri_by_name, name)]
        return ranked_all, ranked_db

    def pick_winner(cands: list):
        """후보 중 점수가 가장 높은 이름을 고른다. 점수가 같으면 나중 모델을 고른다."""
        if not cands:
            return None, False, []
        best_score = max(item["score"] for item in cands)
        tied = [item for item in cands if abs(item["score"] - best_score) < 1e-12]
        tied.sort(key=lambda item: model_order.get(item["model"], -1))
        return tied[-1], len(tied) > 1, tied

    def amount_and_nutri(food, box):
        """숟가락이 있으면 양을 추정하고, 영양 표 값에 그 비율을 곱한다."""
        row = {
            "q_name": None,
            "ratio": None,
            "q_score": None,
            "q_note": "",
            "amount_source": "",
            "db_weight": None,
            "kcal": None,
            "carb": None,
            "protein": None,
            "fat": None,
            "weight": None,
            "nutri_found": False,
        }
        nutri = nutrition_lookup(nutri_by_name, food) if food else None
        if food and nutri is None:
            row["q_note"] = f"영양 표에 없음: {food}"
            return row
        if nutri is not None:
            row["nutri_found"] = True
            row["db_weight"] = nutri["weight"]
        if best_spoon is None:
            row["q_note"] = "숟가락을 찾지 못해 양을 추정하지 않음"
            row["amount_source"] = "양 없음"
            return row
        if q_pack is None:
            row["q_note"] = "best_quantity.pt가 없어 양을 추정하지 않음"
            row["amount_source"] = "양 없음"
            return row
        q_model, q_mean, q_std = q_pack
        q_idx, q_prob = predict_q_from_boxes(q_model, q_mean, q_std, best_spoon, box, (width, height), device_t)
        row.update(
            {
                "q_name": Q_NAMES[q_idx],
                "ratio": Q_RATIO[q_idx],
                "q_score": q_prob,
                "q_note": "",
                "amount_source": "숟가락 대비 면적비",
            }
        )
        if nutri is not None:
            row.update({key: nutri[key] * row["ratio"] for key in ("weight", "kcal", "carb", "protein", "fat")})
        return row

    loaded = {}
    used_models = []
    for key in model_keys:
        loaded[key] = RTDETR(str(weights[key]))
        used_models.append(key)

    # 그릇마다 잘라서 음식 이름을 고른다.
    bowl_model = {bowl["index"]: {} for bowl in bowls}
    for key in used_models:
        det = loaded[key]
        for bowl in bowls:
            crop = crop_bowl(image, bowl["box"], PAD_RATIO)
            ranked_all, ranked_db = rank_crop(det, crop)
            if ranked_db:
                food, score = ranked_db[0]
            elif ranked_all:
                food, score = ranked_all[0]
            else:
                food, score = None, 0.0
            bowl_model[bowl["index"]][key] = {
                "food": food,
                "score": float(score),
                "ranked_db": ranked_db[:TOPK],
                "ranked_all": ranked_all[:TOPK],
            }

    combined_rows = []
    for bowl in bowls:
        cands = []
        for key, rec in bowl_model[bowl["index"]].items():
            if rec["food"] is None:
                continue
            cands.append({"model": key, "food": rec["food"], "score": rec["score"], "ranked_db": rec["ranked_db"]})
        winner, tied, tied_list = pick_winner(cands)
        row = {
            "index": bowl["index"],
            "box": bowl["box"],
            "bowl_score": bowl["det_score"],
            "spoon_found": bool(spoon_boxes),
            "spoon_used": spoon_used,
            "per_model": bowl_model[bowl["index"]],
        }
        if winner is None:
            row.update({"food": None, "score": 0.0, "model": None, "alts": [], "tie": False, "tie_note": "이름 후보 없음"})
            row.update(amount_and_nutri(None, bowl["box"]))
            row["group"] = tray_constants.food_group(None)
            combined_rows.append(row)
            continue
        tie_note = ""
        if tied:
            names = ", ".join(f"{item['model']} {item['food']}" for item in tied_list)
            tie_note = f"동점 → 나중 모델 {winner['model']} 선택 ({names})"
        alts = winner["ranked_db"][1:TOPK] if winner.get("ranked_db") else []
        row.update(
            {
                "food": winner["food"],
                "score": winner["score"],
                "model": winner["model"],
                "alts": alts,
                "tie": tied,
                "tie_note": tie_note,
                "group": tray_constants.food_group(winner["food"]),
            }
        )
        row.update(amount_and_nutri(winner["food"], bowl["box"]))
        combined_rows.append(row)

    drawn = tray_draw.draw_boxes(image, combined_rows, spoon_boxes)
    drawn.save(class_dir / "combined_bowls.png")

    def merge_same_box(rows: list, iou_thr: float = 0.7) -> list:
        """전체 사진에서 같은 자리로 겹친 상자는 하나로 합친다."""
        kept_rows = []
        for row in sorted(rows, key=lambda item: item["score"], reverse=True):
            for prev in kept_rows:
                if box_iou(prev["box"], row["box"]) >= iou_thr:
                    prev["alts"].append((row["food"], row["score"]))
                    break
            else:
                row["alts"] = []
                kept_rows.append(row)
        return kept_rows

    # 그릇을 자르지 않고 전체 사진에서도 음식을 찾는다.
    pooled = []
    for key in used_models:
        det = loaded[key]
        det_res = det.predict(source=image, device=device, conf=CONF, verbose=False)[0]
        rows = []
        if det_res.boxes is not None:
            for box in det_res.boxes:
                cls = int(box.cls[0].item())
                food = nfc(det.names[cls]) if cls in det.names else None
                if food is None:
                    continue
                xyxy = tuple(int(v) for v in box.xyxy[0].detach().cpu().tolist())
                rows.append({"food": food, "score": float(box.conf[0].detach().cpu()), "box": xyxy, "model": key})
        pooled.extend(merge_same_box(rows))

    clusters = []
    for row in sorted(pooled, key=lambda item: item["score"], reverse=True):
        placed = False
        for cluster in clusters:
            if box_iou(cluster["box"], row["box"]) >= 0.5:
                cluster["members"].append(row)
                placed = True
                break
        if not placed:
            clusters.append({"box": row["box"], "members": [row]})

    whole_rows = []
    for index, cluster in enumerate(
        sorted(clusters, key=lambda item: (item["box"][1] // max(height // 4, 1), item["box"][0])),
        1,
    ):
        cands = [
            {"model": member["model"], "food": member["food"], "score": member["score"], "box": member["box"]}
            for member in cluster["members"]
        ]
        winner, tied, tied_list = pick_winner(cands)
        box = winner["box"] if winner else cluster["box"]
        tie_note = ""
        if tied:
            names = ", ".join(f"{item['model']} {item['food']}" for item in tied_list)
            tie_note = f"동점 → 나중 모델 {winner['model']} 선택 ({names})"
        row = {
            "index": index,
            "box": box,
            "food": winner["food"] if winner else None,
            "score": winner["score"] if winner else 0.0,
            "model": winner["model"] if winner else None,
            "tie": tied,
            "tie_note": tie_note,
            "spoon_found": bool(spoon_boxes),
            "members": cluster["members"],
            "alts": [
                (member["food"], member["score"])
                for member in sorted(cluster["members"], key=lambda item: -item["score"])
                if not (winner and member["food"] == winner["food"] and member["model"] == winner["model"])
            ][:TOPK],
            "group": tray_constants.food_group(winner["food"] if winner else None),
        }
        row.update(amount_and_nutri(row["food"], box))
        whole_rows.append(row)

    whole_rows = drop_duplicate_food_rows(whole_rows)
    whole_drawn = tray_draw.draw_boxes(image, whole_rows, spoon_boxes)
    whole_drawn.save(class_dir / "combined_whole.png")

    payload = {
        "image": str(image_path),
        "device": device,
        "model_repo": hf_models.HF_REPO,
        "models_used": used_models,
        "class_style": tray_constants.CLASS_STYLE,
        "spoon_found": bool(spoon_boxes),
        "spoon_message": tray_constants.spoon_message(bool(spoon_boxes)),
        "combined_bowls": combined_rows,
        "combined_whole": whole_rows,
    }
    (class_dir / "combined_result.json").write_text(
        json.dumps(jsonable(payload), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload
