from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User, UserRole
from app.schemas.auth import RegisterRequest


class EmailAlreadyExistsError(Exception):
    pass

def register_user(db: Session, data: RegisterRequest) -> User:
    normalized_email = data.email.lower().strip()
    
    existing_user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    
    if existing_user is not None:
        raise EmailAlreadyExistsError("Ya existe un usuario registrado con ese email.")
    
    user = User(
        email=normalized_email,
        hashed_password=hash_password(data.password),
        role=UserRole(data.role),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user