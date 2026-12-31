"""시작 주소 GET / 를 확인하는 테스트."""

from fastapi.testclient import TestClient

from main import app

# 서버 오류가 나도 테스트가 중간에 멈추지 않고 응답을 확인하게 한다.
client = TestClient(app, raise_server_exceptions=False)


def test_root() -> None:
    """GET / 가 Hello World 와 요청 ID 헤더를 돌려주는지 확인한다."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"Hello": "World"}
    assert response.headers["x-request-id"]
