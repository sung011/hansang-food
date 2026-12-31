"""
앱 설정.

환경 변수와 .env 파일에서 값을 읽는다.
상대 경로는 프로젝트 루트 기준으로 푼다.
서버에서는 TRAY_PYTHON 을 torch 가 있는 Python 으로 바꾼다.
"""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

# 이 파일(config.py)이 있는 폴더 = 프로젝트 루트
PROJECT_ROOT = Path(__file__).resolve().parent


def resolve_project_path(value: Path | str, *, follow_symlinks: bool = True) -> Path:
    """상대 경로를 프로젝트 루트 기준 절대 경로로 바꾼다."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if follow_symlinks:
        return path.resolve()
    # Python 실행 파일은 가상환경 링크를 유지해야 그 환경의 패키지를 쓴다.
    return path.absolute()


class Settings(BaseSettings):
    """실행 설정. 환경 변수가 .env 파일보다 우선한다."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "hansang-food"  # 로그와 앱 이름
    debug: bool = True  # 개발 중인지. .env 의 DEBUG 로 바꿀 수 있다
    project_root: Path = PROJECT_ROOT  # 프로젝트 루트 경로
    log_dir: Path = PROJECT_ROOT / "logs"  # 로그 파일을 두는 폴더
    # torch 가 있는 Python. 이 저장소 .venv 는 FastAPI용이라 서버에서는 .env 로 바꾼다.
    tray_python: Path = PROJECT_ROOT / ".venv" / "bin" / "python"
    tray_default_image: Path = PROJECT_ROOT / "class" / "default.jpg"  # 사진을 안 올리면 쓰는 기본 식판 사진

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """설정 값을 읽는 순서를 정한다. 앞에 있는 값이 이긴다."""
        # 서버에 넘긴 환경 변수가 .env 파일보다 우선한다.
        return (init_settings, env_settings, dotenv_settings, file_secret_settings)

    @field_validator("project_root", "log_dir", "tray_default_image", mode="before")
    @classmethod
    def resolve_paths(cls, value: Path | str | None) -> Path | str | None:
        """일반 경로 설정을 프로젝트 루트 기준 절대 경로로 바꾼다."""
        if value in (None, ""):
            return value
        return resolve_project_path(value)

    @field_validator("tray_python", mode="before")
    @classmethod
    def resolve_python(cls, value: Path | str | None) -> Path | str | None:
        """추론용 Python 경로를 푼다. 가상환경 링크는 따라가지 않는다."""
        if value in (None, ""):
            return value
        return resolve_project_path(value, follow_symlinks=False)


# 다른 파일은 이 객체만 가져다 쓴다.
settings = Settings()
