from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from expense_tracker.authentication.models import User
from expense_tracker.authentication.services import verify_password
from expense_tracker.database import Base, get_db
from expense_tracker.main import app


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_registration.db"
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


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_register_user_success(client: TestClient, db_session: Session) -> None:
    payload = {
        "username": "  alice_dev  ",
        "email": "Alice@Example.com",
        "password": "strongpassword123",
    }

    response = client.post("/auth/register", json=payload)

    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["username"] == "alice_dev"
    assert data["email"] == "alice@example.com"
    assert data["is_active"] is True
    assert "created_at" in data
    assert "password" not in data
    assert "hashed_password" not in data

    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    assert user is not None
    assert user.username == "alice_dev"
    assert user.hashed_password != payload["password"]
    assert user.hashed_password.startswith("$argon2id$")
    assert verify_password(payload["password"], user.hashed_password)


def test_register_duplicate_email_returns_conflict(client: TestClient) -> None:
    first_payload = {
        "username": "alice",
        "email": "alice@example.com",
        "password": "strongpassword123",
    }
    duplicate_email_payload = {
        "username": "alice_two",
        "email": "ALICE@example.com",
        "password": "anotherpassword123",
    }

    assert client.post("/auth/register", json=first_payload).status_code == 201
    response = client.post("/auth/register", json=duplicate_email_payload)

    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"


def test_register_duplicate_username_returns_conflict(client: TestClient) -> None:
    first_payload = {
        "username": "alice",
        "email": "alice@example.com",
        "password": "strongpassword123",
    }
    duplicate_username_payload = {
        "username": "alice",
        "email": "different@example.com",
        "password": "anotherpassword123",
    }

    assert client.post("/auth/register", json=first_payload).status_code == 201
    response = client.post("/auth/register", json=duplicate_username_payload)

    assert response.status_code == 409
    assert response.json()["detail"] == "Username is already taken"


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "ab", "email": "user@example.com", "password": "strongpassword123"},
        {"username": "   ", "email": "user@example.com", "password": "strongpassword123"},
        {"username": "valid_user", "email": "not-an-email", "password": "strongpassword123"},
        {"username": "valid_user", "email": "user@example.com", "password": "short"},
        {"username": "valid_user", "email": "user@example.com", "password": "        "},
    ],
)
def test_register_invalid_payload_returns_422(
    client: TestClient,
    payload: dict[str, str],
) -> None:
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 422


def test_register_integrity_error_raises_user_already_exists(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.exc import IntegrityError

    from expense_tracker.authentication.schemas import UserRegister
    from expense_tracker.authentication.services import (
        UserAlreadyExistsError,
        register_user,
    )

    def raise_integrity_error() -> None:
        raise IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))

    monkeypatch.setattr(db_session, "commit", raise_integrity_error)

    with pytest.raises(UserAlreadyExistsError):
        register_user(
            db_session,
            UserRegister(
                username="race_user",
                email="race@example.com",
                password="strongpassword123",
            ),
        )

