from datetime import timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.deps import CurrentUser, require_role
from app.core.error_handlers import register_exception_handlers
from app.core.security import create_access_token, create_refresh_token, create_token
from app.main import app
from app.models.user import User, UserRole
from app.scripts.create_admin import create_admin_user


@pytest.fixture
def client(db_session):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def rbac_client(db_session):
    """App de prueba aislada con rutas de ejemplo protegidas por rol."""
    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.dependency_overrides[get_db] = lambda: db_session

    @test_app.get("/only-admin")
    def admin_route(user: Annotated[User, Depends(require_role(UserRole.ADMIN))]):
        return {"email": user.email, "role": user.role.value}

    @test_app.get("/seller-or-admin")
    def seller_route(
        user: Annotated[User, Depends(require_role(UserRole.SELLER, UserRole.ADMIN))],
    ):
        return {"email": user.email, "role": user.role.value}
    
    @test_app.get("/any-authenticated")
    def any_user_route(user: CurrentUser):
        return {"email": user.email, "role": user.role.value}

    with TestClient(test_app) as c:
        yield c


def _create_user_and_token(
    client: TestClient,
    db_session,
    email: str,
    role: UserRole = UserRole.BUYER,
) -> tuple[User, str]:
    if role == UserRole.ADMIN:
        user = create_admin_user(db_session, email=email, password="password123")
    else:
        resp = client.post(
            "/auth/register",
            json={"email": email, "password": "password123", "role": role.value},
        )
        assert resp.status_code == 201
        user = db_session.get(User, resp.json()["id"])

    token = create_access_token(subject=str(user.id), role=user.role.value)
    return user, token


def test_users_me_success(client, db_session):
    user, token = _create_user_and_token(client, db_session, "me@ejemplo.com", UserRole.BUYER)

    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(user.id)
    assert data["email"] == "me@ejemplo.com"
    assert data["role"] == "buyer"
    assert "hashed_password" not in data


def test_users_me_missing_token_returns_401(client):
    response = client.get("/users/me")
    assert response.status_code == 401


def test_users_me_invalid_token_returns_401(client):
    response = client.get("/users/me", headers={"Authorization": "Bearer token.invalido"})
    assert response.status_code == 401


def test_users_me_expired_token_returns_401(client, db_session):
    user, _ = _create_user_and_token(client, db_session, "exp@ejemplo.com")
    expired_token = create_token(
        subject=str(user.id),
        role=user.role.value,
        token_type="access",
        expires_delta=timedelta(minutes=-1),
    )

    response = client.get("/users/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401


def test_users_me_with_refresh_token_returns_401(client, db_session):
    user, _ = _create_user_and_token(client, db_session, "ref@ejemplo.com")
    refresh_token = create_refresh_token(subject=str(user.id), role=user.role.value)

    response = client.get("/users/me", headers={"Authorization": f"Bearer {refresh_token}"})
    assert response.status_code == 401


def test_users_me_inactive_user_returns_403(client, db_session):
    user, token = _create_user_and_token(client, db_session, "inac@ejemplo.com")
    user.is_active = False
    db_session.commit()

    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_require_role_buyer_seller_admin(client, rbac_client, db_session):
    _, buyer_token = _create_user_and_token(client, db_session, "b@ejemplo.com", UserRole.BUYER)
    _, seller_token = _create_user_and_token(client, db_session, "s@ejemplo.com", UserRole.SELLER)
    _, admin_token = _create_user_and_token(client, db_session, "a@ejemplo.com", UserRole.ADMIN)

    # Ruta exclusiva de admin
    assert rbac_client.get("/only-admin", headers={"Authorization": f"Bearer {buyer_token}"}).status_code == 403
    assert rbac_client.get("/only-admin", headers={"Authorization": f"Bearer {seller_token}"}).status_code == 403
    assert rbac_client.get("/only-admin", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 200

    # Ruta permitida para seller o admin
    assert rbac_client.get("/seller-or-admin", headers={"Authorization": f"Bearer {buyer_token}"}).status_code == 403
    assert rbac_client.get("/seller-or-admin", headers={"Authorization": f"Bearer {seller_token}"}).status_code == 200
    assert rbac_client.get("/seller-or-admin", headers={"Authorization": f"Bearer {admin_token}"}).status_code == 200

    # Ruta para cualquier autenticado
    assert rbac_client.get("/any-authenticated", headers={"Authorization": f"Bearer {buyer_token}"}).status_code == 200


def test_create_admin_script_success_and_duplicate(db_session):
    admin = create_admin_user(db_session, email="Admin@Ejemplo.com", password="adminpassword123")
    assert admin.email == "admin@ejemplo.com"
    assert admin.role == UserRole.ADMIN

    with pytest.raises(ValueError, match="Ya existe un usuario"):
        create_admin_user(db_session, email="admin@ejemplo.com", password="otra_password123")