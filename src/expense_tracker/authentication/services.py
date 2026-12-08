from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.authentication.models import User
from expense_tracker.authentication.schemas import UserLogin, UserRegister
from expense_tracker.config import settings

password_hasher = PasswordHash.recommended()


class UserAlreadyExistsError(Exception):
    """Raised when registering with an email or username that is already taken."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials do not match an existing user."""


class InactiveUserError(Exception):
    """Raised when an inactive user attempts to authenticate."""


class InvalidTokenError(Exception):
    """Raised when an access token is invalid or expired."""


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored password hash."""
    return password_hasher.verify(plain_password, hashed_password)


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """Fetch a user by primary key ID."""
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    """Fetch a user by normalized email address."""
    normalized_email = email.strip().lower()
    stmt = select(User).where(User.email == normalized_email)
    return db.scalar(stmt)


def get_user_by_username(db: Session, username: str) -> User | None:
    """Fetch a user by username."""
    stmt = select(User).where(User.username == username.strip())
    return db.scalar(stmt)


def register_user(db: Session, user_data: UserRegister) -> User:
    """Create and persist a new user account with a hashed password."""
    normalized_email = str(user_data.email).strip().lower()
    normalized_username = user_data.username.strip()

    if get_user_by_email(db, normalized_email) is not None:
        raise UserAlreadyExistsError("Email is already registered")

    if get_user_by_username(db, normalized_username) is not None:
        raise UserAlreadyExistsError("Username is already taken")

    user = User(
        username=normalized_username,
        email=normalized_email,
        hashed_password=hash_password(user_data.password),
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserAlreadyExistsError(
            "A user with this email or username already exists"
        ) from exc

    db.refresh(user)
    return user


def authenticate_user(db: Session, login_data: UserLogin) -> User:
    """Authenticate a user by email and password."""
    user = get_user_by_email(db, str(login_data.email))
    if user is None or not verify_password(login_data.password, user.hashed_password):
        raise InvalidCredentialsError("Invalid email or password")

    if not user.is_active:
        raise InactiveUserError("User account is inactive")

    return user


def create_access_token(
    subject: str | int,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token for the given subject."""
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> int:
    """Validate a JWT access token and return the integer user ID subject."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired access token") from exc

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise InvalidTokenError("Invalid token subject")

    try:
        return int(subject)
    except ValueError as exc:
        raise InvalidTokenError("Invalid token subject") from exc
