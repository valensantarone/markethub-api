import uuid

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import Conflict, Forbidden, Unauthorized
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest, RegisterRequest


class EmailAlreadyExistsError(Conflict):
    pass

class InvalidCredentialsError(Unauthorized):
    pass

class InactiveUserError(Forbidden):
    pass

class InvalidTokenError(Unauthorized):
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

def authenticate_user(db: Session, data: LoginRequest) -> tuple[str, str]:
    normalized_email = data.email.lower().strip()
    user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    
    if user is None or not verify_password(data.password, user.hashed_password):
        raise InvalidCredentialsError("Credenciales inválidas.")
    
    if not user.is_active:
        raise InactiveUserError("La cuenta de usuario está inactiva.")
    
    access_token = create_access_token(subject=str(user.id), role=user.role.value)
    refresh_token = create_refresh_token(subject=str(user.id), role=user.role.value)
    return access_token, refresh_token

def refresh_access_token(db: Session, refresh_token: str) -> str:
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Token inválido o expirado.") from exc
    
    if payload.get("type") != "refresh":
        raise InvalidTokenError("El token proporcionado no es un refresh token.")
    
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise InvalidTokenError("Token inválido.")
    
    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError as exc:
        raise InvalidTokenError("Token inválido.") from exc
    
    user = db.get(User, user_id)
    if user is None:
        raise InvalidTokenError("Usuario no encontrado.")
    
    if not user.is_active:
        raise InactiveUserError("La cuenta de usuario está inactiva.")
    
    return create_access_token(subject=str(user.id), role=user.role.value)