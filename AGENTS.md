# hansang-food 공통 하네스

이 파일이 이 저장소의 유일한 작업 기준이다. Cursor, Codex, Copilot, Claude, Gemini, Windsurf 등 어떤 도구로 작업하든 이 내용을 따른다. 다른 지침 파일과 어긋나면 이 파일을 따른다.

개인 PC에서만 쓸 예외는 `AGENTS.override.md`에 적는다. 그 파일은 커밋하지 않는다.

## 이 프로젝트가 하는 일

브라우저나 클라이언트의 요청을 FastAPI가 받아 JSON을 돌려준다. 시작용 API와 오류 로그가 있다. 식판 추론은 `class/`, `/tray` API에서 한다. 음식·주문 같은 실제 기능은 요청받은 뒤에만 추가한다.

## 폴더 구조

```
hansang-food/
  main.py                 서버 시작. 라우터를 여기에 연결한다
  pyproject.toml          배포 패키지 목록. requirements.txt 는 두지 않는다
  wrangler.jsonc          Cloudflare Python Worker 설정
  config.py               앱 설정 (.env)
  logging_setup.py        로그 파일 설정
  exception_handlers.py   입력·HTTP·서버 오류 응답과 로그
  routers/                주소
  schemas/                요청·응답 형식. 필요할 때 만든다
  services/               업무 규칙. 필요할 때 만든다
  repositories/           DB 조회·저장. 필요할 때 만든다
  models/                 테이블. 필요할 때 만든다
  templates/              HTML. 필요할 때 만든다
  assets/                 CSS, JS, 이미지, 글꼴. 필요할 때 만든다
  utils/                  로그 문구, 요청 ID처럼 공통 도우미
  class/                  식판 추론. 결과 저장과 색·그리기는 class/tray/
  tests/                  pytest
  docs/                   학습용 HTML. 동작 코드를 두지 않는다
  logs/                   실행 로그. 직접 수정하지 않는다
```

요청은 `routers` → `schemas` → `services` → `repositories` → `models` 순서로만 흐른다. 아직 없는 폴더는 그 기능이 필요할 때 만든다.

## 코드를 넣는 곳

요청은 아래 순서로만 흐른다.

1. `routers/` — URL. 요청을 받아 service로 넘긴다.
2. `schemas/` — 요청·응답 형식. 검증에 실패하면 422.
3. `services/` — 업무 규칙.
4. `repositories/` — DB 조회·저장.
5. `models/` — 테이블 설계. 긴 업무 로직을 넣지 않는다.

화면이 생기면 `templates/`(HTML)와 `assets/`(CSS, JS, 이미지)에 둔다.

| 하려는 일 | 위치 |
|---|---|
| 새 URL/API | `routers/` |
| 업무 규칙 | `services/` |
| DB 조회·저장 | `repositories/` |
| 테이블·컬럼 | `models/` |
| 입출력 필드 | `schemas/` |
| HTML | `templates/` |
| 버튼·스타일 | `assets/js/`, `assets/css/` |
| 로그·요청 ID처럼 여러 기능이 공유하는 도우미 | `utils/` |
| 식판 추론, 그릇 칸, 상자 색 | `class/` |
| 테스트 | `tests/` |
| 학습 설명 | `docs/` |

새 최상위 폴더를 만들지 않는다. `.venv/`, `.git/`, `__pycache__/`, `logs/`는 수정하지 않는다.

## class/

`class/`는 식판 추론 전용이다. 폴더 이름 `class`는 파이썬 예약어라서 `from class.tray import ...`는 쓸 수 없다.

```python
from importlib import import_module

constants = import_module("class.tray.constants")
```

| 위치 | 내용 |
|---|---|
| `class/runs/{result_id}` | API 추론 한 번의 입력 사진, 결과 JSON, 결과 사진 |
| `class/tray/constants.py` | 칸 번호, 음식 묶음, 상자 배경색과 글자색 |
| `class/tray/draw.py` | 지정한 색으로 상자를 그림. 한글 글꼴은 `assets/fonts/NanumGothic-Regular.ttf` |
| `assets/fonts/` | 결과 사진 이름표용 한글 글꼴 |
| `class/tray/hf_models.py` | Hugging Face `kimsungil/hansang-food`에서 가중치와 영양 표를 받음 |
| `class/tray/infer.py` | 사진 한 장 추론. FastAPI가 씀 |
| `class/tray/run_infer.py` | FastAPI가 ML용 Python으로 추론을 실행할 때 부름 |

상자 색은 아래만 쓴다.

- 곡류: 배경 `#FDBB60`, 글자 `#0B2150`. 밥, 죽, 면
- 국: 배경 `#F0807A`, 글자 `#0B2150`
- 단백질: 배경 `#9075C6`, 글자 `#FFFFFF`. 고기, 생선, 달걀, 두부
- 채소: 배경 `#4F9A55`, 글자 `#FFFFFF`. 나물, 김치
- 수저: 배경 `#0B2150`, 글자 `#FFFFFF`

## 이름

같은 기능은 접미사를 맞춘다.

- `foodServices.py`, `foodRepositories.py`, `foodModel.py`, `foodSchemas.py`
- 화면 JS는 HTML과 짝을 맞춘다. 예: `templates/menu.html` ↔ `assets/js/menu.js`

router 함수는 얇게 유지한다. DB 세션과 스키마 객체를 service에 넘기고, SQL과 업무 판단은 service/repository에 둔다.

## 기능 하나를 넣을 때

1. 필요하면 `models/`에 컬럼·테이블
2. `schemas/`에 입출력
3. 필요하면 `repositories/`에 저장·조회
4. `services/`에 규칙
5. `routers/`에서 연결 (`main.py`에 라우터 등록이 필요하면 그때만)
6. 화면이 있으면 `templates/`와 `assets/`
7. `docs/<이름>.html`에 학습 설명. `docs/index.html`에 링크
8. `tests/`에 검증

## 학습용 HTML

기능을 새로 만들거나 고칠 때마다 `docs/<이름>.html`을 만들거나 고친다. 목록은 `docs/index.html`에 링크한다. 브라우저에서 그 파일을 열면 된다. 서버 주소에 붙이지 않는다.

“API를 만들었다”만 쓰지 않는다. 학습자가 각 부분이 왜 있는지 알 수 있게, 파일·단계마다 아래를 한국어로 적는다.

- 한 줄로 하는 일
- 무엇을 받는지
- 무엇을 하는지
- 무엇을 돌려주는지
- 하지 않는 일
- 헷갈리기 쉬운 점

비밀값과 토큰은 문서에 적지 않는다.

## 기능 명세서

아래는 이미 있는 기능이다. 새 최상위 기능을 스스로 만들지 않는다. 요청받은 항목만 고치고, 고칠 때는 그 기능의 API·로그·테스트가 한 세트로 맞는지 확인한다.

**시작 API**

- `GET /` → `main.py`에서 `{"Hello": "World"}`

**식판 추론**

- 사진 한 장을 추론한다. 학습하지 않는다. 사진이 없으면 `class/default.jpg`를 쓴다.
- 모델은 `https://huggingface.co/kimsungil/hansang-food`에서 받는다. 받는 코드는 `class/tray/hf_models.py`다.
- 음식 이름은 `weights/step5b_best.pt` 하나만 쓴다. 나중에 모델을 개선하면 이 가중치만 바꾼다.
- 비공개 저장소라서 이 컴퓨터의 Hugging Face 로그인이 필요하다. 토큰은 코드에 적지 않는다.
- 그릇 번호는 결과 JSON과 결과 사진 이름표에만 적는다. `class/1` … `class/6` 폴더는 만들지 않는다.
- 상자 색은 `class/tray/constants.py`의 곡류, 국, 단백질, 채소, 수저 값을 쓴다. 곡류는 밥, 죽, 면이다.
- 상자 이름표는 번호, 묶음, 음식 이름만 적는다. 퍼센트와 Q단계는 적지 않는다.
- 이름표 한글은 `assets/fonts/NanumGothic-Regular.ttf`로 그린다. 맥 시스템 글꼴 경로를 쓰지 않는다.
- 사진에 숟가락이 없으면 결과 사진과 API에 `숟가락이 없습니다. 숟가락이 있어야 합니다.`를 적는다.
- 추론 실행 Python은 `config.py`의 `tray_python`이다. `.env`의 `TRAY_PYTHON`으로 바꾼다. 이 저장소 `.venv`는 FastAPI용이고 torch가 없다. ML용 Python에는 torch, ultralytics, `huggingface_hub`가 있어야 한다. 서버에서는 그 서버의 Python 경로를 `TRAY_PYTHON`에 넣는다.

**식판 추론 API**

- `main.py`는 `tray.router`를 `prefix="/tray"`, `tags=["tray"]`로 연결한다. `routers/tray.py`의 주소에는 `/tray`를 다시 붙이지 않는다.
- `POST /tray/infer` → 식판 주인 번호 `person_no`, 사진을 찍은 사람 번호 `taken_by_no`, 사진을 받는다. 사진이 없으면 기본 사진을 추론한다. 결과는 `class/runs/{result_id}`에 저장하고, 누구의 식판인지와 누가 찍었는지를 같이 적는다.
- `GET /tray/people/{person_no}` → 그 식판 주인 번호로 저장된 추론 결과를 최근 것부터 다시 찾는다.
- `GET /tray/taken-by/{taken_by_no}` → 그 사람이 찍은 사진의 추론 결과를 최근 것부터 다시 찾는다.
- 응답의 `image`는 `/tray/files/runs/{result_id}/input.jpg` 같은 주소다.
- FastAPI 프로세스는 torch를 직접 불러오지 않는다. `services/trayServices.py`가 ML용 Python으로 `class/tray/run_infer.py`를 실행한다.
- 응답에는 퍼센트와 Q단계를 넣지 않는다.
- 숟가락이 없으면 `spoon_found`는 false이고, `spoon_message`에 `숟가락이 없습니다. 숟가락이 있어야 합니다.`를 넣는다. 이때 `bowls`, `totals`, 결과 사진 주소는 응답에 넣지 않는다.
- 식판 추론용 HTML 화면은 두지 않는다.

**Cloudflare 배포 설정**

- `requirements.txt`는 두지 않는다. `pywrangler`는 그 파일이 있으면 배포를 멈춘다.
- 실행 패키지는 `pyproject.toml`의 `fastapi`, `pydantic-settings`, `python-multipart`다. `fastapi[standard]`는 개발용이다.
- `pyproject.toml`의 `[tool.setuptools] packages = []`는 Cloudflare의 `pip install .`이 앱 폴더를 패키지로 묶지 않게 한다.
- `wrangler.jsonc`는 `main.py`와 `python_workers`를 가리킨다.
- `main.py`는 `workers` 모듈이 있을 때만 `Default = asgi.entrypoint(app)`를 만든다. 로컬 서버는 그 모듈이 없어도 켜진다.
- 이 설정은 배포 명령의 설정 오류를 막는다. 식판 추론은 Workers에서 실행하지 않는다.

**오류 로그**

- 모든 요청은 `logs/app.log`
- 입력값 오류는 `logs/validation.log`
- 서버 오류는 `logs/error.log`. 파일, 함수, 줄, 코드를 남긴다
- 오류 응답에는 `request_id`와 로그 파일 위치를 넣는다

## 구현 체크리스트

기능을 만들거나 고친 뒤 해당하는 항목을 확인한다. 빈 칸은 남은 할 일이 아니다.

- 어느 기능인지 정했다.
- URL은 `routers/`, 입출력은 `schemas/`, 규칙은 `services/`, DB는 `repositories/`, 테이블은 `models/`에 두었다.
- 화면을 바꿨으면 `templates/`와 `assets/`를 같이 고쳤다.
- 비밀번호·토큰을 응답이나 로그에 넣지 않았다.
- 입력 오류는 422, 그 외 서버 오류는 기존 예외 처리로 남긴다.
- `pytest`와, 화면을 바꿨으면 그 화면의 조회·저장을 확인했다.
- `docs/<이름>.html`에 각 부분 설명을 넣었고, `docs/index.html`에 링크했다.

## 하지 말 것

- router에 SQL이나 긴 업무 로직을 쓰지 않는다.
- service에 HTML/CSS를 넣지 않는다.
- 비밀값(DB 비밀번호, `SECRET_KEY`, API 키)을 코드, 로그, 커밋, 채팅 응답에 적지 않는다. 설정은 `config.py`의 `Settings`와 `.env`로만 읽는다. `.env`는 커밋하지 않고, 키 이름이 바뀌면 `.env.example`만 갱신한다.
- 요청받지 않은 커밋·푸시·포맷 전체 수정·무관한 리팩터를 하지 않는다.
- 기존 파일의 문체를 유지한다. 독스트링·주석은 그 파일이 한국어이면 한국어로 쓴다.

## 확인

앱 진입점은 `main.py`다. 테스트는 `pytest`. 화면을 바꿨으면 해당 페이지에서 조회·저장이 되는지 확인한다. 오류가 나면 `logs/validation.log` 또는 `logs/error.log`를 본다.
