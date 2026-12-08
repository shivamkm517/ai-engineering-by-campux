from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.authentication.models import User
from expense_tracker.authentication.schemas import UserRegister

password_hasher = PasswordHash.recommended()


class UserAlreadyExistsError(Exception):
    """Raised when registering with an email or username that is already taken."""


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored password hash."""
    return password_hasher.verify(plain_password, hashed_password)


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
