"""
식판 칸 번호, 음식 묶음, 상자 색.

- CLASS_STYLE: 곡류, 국, 단백질, 채소, 수저 상자의 배경색과 글자색
"""

from __future__ import annotations

import unicodedata

# 배경색, 글자색. 주황은 곡류, 빨강은 국, 보라는 단백질, 초록은 채소다.
CLASS_STYLE = {
    "곡류": {"bg": "#FDBB60", "fg": "#0B2150"},
    "국": {"bg": "#F0807A", "fg": "#0B2150"},
    "단백질": {"bg": "#9075C6", "fg": "#FFFFFF"},
    "채소": {"bg": "#4F9A55", "fg": "#FFFFFF"},
    "수저": {"bg": "#0B2150", "fg": "#FFFFFF"},
}

# 아래 단어로 끝나면 국으로 본다. 맛탕은 국이 아니다.
SOUP_ENDS = ("국", "탕", "찌개", "전골", "개장", "스프")
# 밥, 죽, 면, 롤로 끝나면 곡류로 본다.
GRAIN_ENDS = ("밥", "죽", "면", "롤")
GRAIN_KEYS = (
    "김밥", "초밥", "주먹밥", "비빔밥", "볶음밥", "덮밥", "국밥",
    "오므라이스", "라이스", "자장", "짜장", "칼국수", "콩국수", "라면",
    "우동", "냉면", "국수", "스파게티", "수제비", "쫄면", "짬뽕",
    "떡볶이", "라볶이",
)
RICE_CAKES = (
    "가래떡", "경단", "꿀떡", "시루떡", "메밀전병", "찰떡", "무지개떡",
    "백설기", "송편", "수수부꾸미", "수수팥떡", "쑥떡", "약식", "인절미",
    "절편", "증편", "찹쌀떡", "매작과", "다식", "약과", "유과", "산자", "깨강정",
)
PROTEIN_KEYS = (
    "고기", "돼지", "소고기", "소불고기", "닭", "오리", "생선", "오징어", "낙지",
    "새우", "멸치", "어묵", "햄", "소세지", "순대", "달걀", "계란", "두부",
    "참치", "연어", "명란", "게장", "게살", "조개", "해물", "육회", "육사",
    "갈비", "곱창", "족발", "만두", "가스", "치킨", "탕수", "깐풍", "장어",
    "문어", "주꾸미", "미꾸라지", "쥐포", "북어", "코다리", "동태", "갈치",
    "고등어", "꽁치", "조기", "가자미", "삼치", "도미", "대구", "아귀", "굴",
    "꼬막", "골뱅이", "홍어", "육전", "불고기", "수육", "찜닭", "돈가스",
    "스테이크", "빈대떡", "회무침", "물회",
)
COOKED_PROTEIN_ENDS = ("전", "부침", "말이", "구이", "볶음", "조림", "튀김", "찜", "숙회")
VEG_KEYS = (
    "김치", "깍두기", "겉절이", "나물", "무침", "생채", "샐러드",
    "장아찌", "피클", "단무지", "냉채", "묵", "동치미", "고들빼기",
    "오이지", "잡채", "탕평채", "쥐치채", "무말랭이", "오이소박이",
    "감자", "고구마", "호박", "버섯", "우엉", "더덕", "양배추", "채소",
    "김말이", "땅콩",
)
SPOON_KEYS = ("숟가락", "젓가락", "수저", "spoon")


def nfc(text: str) -> str:
    """한글 이름을 같은 글자 모양으로 맞춘다. 저장 방식이 달라도 같은 이름으로 본다."""
    return unicodedata.normalize("NFC", str(text))


def hex_rgb(value: str) -> tuple[int, int, int]:
    """#FDBB60 같은 색 코드를 그림에 쓰는 (빨강, 초록, 파랑) 숫자로 바꾼다."""
    raw = value.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def food_group(name: str | None) -> str:
    """음식 이름을 곡류, 국, 단백질, 채소, 수저 중 하나로 나눈다."""
    if not name:
        return "단백질"
    text = nfc(name).replace(" ", "")
    lower = text.lower()
    if any(key in text or key in lower for key in SPOON_KEYS):
        return "수저"
    if text.endswith(SOUP_ENDS) and not text.endswith("맛탕"):
        return "국"
    if "무침" not in text and (
        text in RICE_CAKES
        or text.endswith(GRAIN_ENDS)
        or any(key in text for key in GRAIN_KEYS)
    ):
        return "곡류"
    if any(key in text for key in PROTEIN_KEYS):
        return "단백질"
    if any(key in text for key in VEG_KEYS):
        return "채소"
    if text.endswith(COOKED_PROTEIN_ENDS):
        return "단백질"
    return "단백질"


def style_for(name: str | None, group: str | None = None) -> dict:
    """음식 이름이나 묶음에 맞는 상자 배경색과 글자색을 돌려준다."""
    key = group or food_group(name)
    if key == "밥":
        key = "곡류"
    return CLASS_STYLE.get(key, CLASS_STYLE["단백질"])


def food_label(row: dict) -> str:
    """상자 이름표. 번호, 묶음, 음식 이름만 적는다."""
    group = row.get("group") or food_group(row.get("food"))
    if group == "밥":
        group = "곡류"
    index = row.get("index", "")
    food = row.get("food") or "-"
    return f"{index} {group} {food}".strip()


def spoon_label() -> str:
    """수저 이름표. 점수 없이 수저만 적는다."""
    return "수저"


def spoon_missing_message() -> str:
    """사진에 숟가락이 없을 때 보여 줄 문장."""
    return "숟가락이 없습니다. 숟가락이 있어야 합니다."


def spoon_message(found: bool) -> str | None:
    """숟가락이 있으면 문장을 비우고, 없으면 있어야 한다는 문장을 돌려준다."""
    if found:
        return None
    return spoon_missing_message()
