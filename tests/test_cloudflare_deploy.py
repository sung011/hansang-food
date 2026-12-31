"""Cloudflare pywrangler 배포 설정이 바로 멈추지 않는지 확인하는 테스트."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_requirements_txt_is_removed() -> None:
    """pywrangler 가 거부하는 requirements.txt 가 없는지 확인한다."""
    assert not (ROOT / "requirements.txt").exists()


def test_pyproject_has_worker_dependencies() -> None:
    """배포 의존성이 pyproject.toml 에 있고, Workers 가 못 받는 extra 는 개발용인지 확인한다."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"fastapi"' in text
    assert '"pydantic-settings"' in text
    assert '"python-multipart"' in text
    assert "workers-py" in text
    project_block = text.split("[dependency-groups]", 1)[0]
    assert '"fastapi[standard]"' not in project_block
    assert '"fastapi[standard]"' in text
    assert "[tool.setuptools]" in text
    assert "packages = []" in text


def test_wrangler_marks_python_worker() -> None:
    """wrangler.jsonc 가 Python Worker 와 main.py 를 가리키는지 확인한다."""
    text = (ROOT / "wrangler.jsonc").read_text(encoding="utf-8")
    assert '"name": "hansang-food"' in text
    assert '"main": "main.py"' in text
    assert "python_workers" in text


def test_main_imports_without_workers_module() -> None:
    """로컬에는 workers 모듈이 없어도 main.py 가 켜지는지 확인한다."""
    text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "from workers import asgi" in text
    assert "except ImportError:" in text
    assert "Default = asgi.entrypoint(app)" in text

    from main import app

    assert app.title
