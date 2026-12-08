from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from expense_tracker.authentication.models import User
from expense_tracker.authentication.services import create_access_token
from expense_tracker.database import Base, get_db
from expense_tracker.main import app


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_login.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _register_sample_user(client: TestClient) -> dict[str, object]:
    response = client.post(
        "/auth/register",
        json={
            "username": "alice_dev",
            "email": "alice@example.com",
            "password": "strongpassword123",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_login_and_fetch_current_user(client: TestClient) -> None:
    created = _register_sample_user(client)

    login_response = client.post(
        "/auth/login",
        json={
            "email": "ALICE@Example.com",
            "password": "strongpassword123",
        },
    )

    assert login_response.status_code == 200
    token_data = login_response.json()
    assert token_data["token_type"] == "bearer"
    assert isinstance(token_data["access_token"], str)
    assert len(token_data["access_token"]) > 0

    me_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_response.status_code == 200
    profile = me_response.json()
    assert profile["id"] == created["id"]
    assert profile["username"] == "alice_dev"
    assert profile["email"] == "alice@example.com"
    assert profile["is_active"] is True


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    _register_sample_user(client)

    response = client.post(
        "/auth/login",
        json={
            "email": "alice@example.com",
            "password": "wrongpassword",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_unknown_email_returns_401(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        json={
            "email": "missing@example.com",
            "password": "strongpassword123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_login_inactive_user_returns_403(
    client: TestClient,
    db_session: Session,
) -> None:
    _register_sample_user(client)
    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "alice@example.com",
            "password": "strongpassword123",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive"


def test_me_requires_valid_bearer_token(client: TestClient) -> None:
    missing_response = client.get("/auth/me")
    assert missing_response.status_code == 401

    invalid_response = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert invalid_response.status_code == 401


def test_me_rejects_expired_and_missing_user_tokens(client: TestClient) -> None:
    created = _register_sample_user(client)

    expired_token = create_access_token(
        created["id"],
        expires_delta=timedelta(seconds=-1),
    )
    expired_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_response.status_code == 401

    unknown_user_token = create_access_token(999999)
    unknown_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {unknown_user_token}"},
    )
    assert unknown_response.status_code == 401


def test_me_rejects_deactivated_user(
    client: TestClient,
    db_session: Session,
) -> None:
    created = _register_sample_user(client)
    token = create_access_token(created["id"])

    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    user.is_active = False
    db_session.commit()

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "User account is inactive"


def test_frontend_assets_served(client: TestClient) -> None:
    index_response = client.get("/")
    assert index_response.status_code == 200
    assert "text/html" in index_response.headers["content-type"]
    assert "Expense Tracker" in index_response.text

    css_response = client.get("/static/styles.css")
    assert css_response.status_code == 200
    assert "text/css" in css_response.headers["content-type"]

    js_response = client.get("/static/app.js")
    assert js_response.status_code == 200
    assert "/auth/login" in js_response.text
