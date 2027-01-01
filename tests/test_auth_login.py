import uuid
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import ALGORITHM, create_token, decode_token
from app.main import app
from app.models.user import User


@pytest.fixture
def client(db_session):
    with TestClient(app) as c:
        yield c


def _register_user(client, email: str = "user@ejemplo.com", password: str = "password123") -> dict:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": password, "role": "buyer"},
    )
    assert response.status_code == 201
    return response.json()


def test_login_success(client):
    user_data = _register_user(client)

    response = client.post(
        "/auth/login",
        json={"email": "USER@ejemplo.com", "password": "password123"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert "access_token" in body
    assert "refresh_token" in body

    access_payload = decode_token(body["access_token"])
    refresh_payload = decode_token(body["refresh_token"])

    assert access_payload["sub"] == user_data["id"]
    assert access_payload["role"] == "buyer"
    assert access_payload["type"] == "access"
    assert "exp" in access_payload

    assert refresh_payload["sub"] == user_data["id"]
    assert refresh_payload["role"] == "buyer"
    assert refresh_payload["type"] == "refresh"
    assert "exp" in refresh_payload


def test_login_wrong_password_returns_401(client):
    _register_user(client)

    response = client.post(
        "/auth/login",
        json={"email": "user@ejemplo.com", "password": "wrong_password"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.json()["message"] == "Credenciales inválidas."


def test_login_nonexistent_email_returns_401_with_generic_message(client):
    response = client.post(
        "/auth/login",
        json={"email": "noexiste@ejemplo.com", "password": "password123"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.json()["message"] == "Credenciales inválidas."


def test_login_inactive_user_returns_403(client, db_session):
    user_data = _register_user(client, email="inactivo@ejemplo.com")
    user = db_session.get(User, user_data["id"])
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={"email": "inactivo@ejemplo.com", "password": "password123"},
    )

    assert response.status_code == 403


def test_refresh_token_success(client):
    _register_user(client)
    login_resp = client.post(
        "/auth/login",
        json={"email": "user@ejemplo.com", "password": "password123"},
    )
    refresh_token = login_resp.json()["refresh_token"]

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    payload = decode_token(body["access_token"])
    assert payload["type"] == "access"


def test_refresh_with_expired_token_returns_401(client):
    user_data = _register_user(client)
    expired_refresh = create_token(
        subject=user_data["id"],
        role="buyer",
        token_type="refresh",
        expires_delta=timedelta(minutes=-1),
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": expired_refresh},
    )

    assert response.status_code == 401


def test_refresh_with_access_token_returns_401(client):
    _register_user(client)
    login_resp = client.post(
        "/auth/login",
        json={"email": "user@ejemplo.com", "password": "password123"},
    )
    access_token = login_resp.json()["access_token"]

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": access_token},
    )

    assert response.status_code == 401


def test_refresh_with_invalid_token_returns_401(client):
    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "token.totalmente.invalido"},
    )

    assert response.status_code == 401
    
def test_login_invalid_email_format_returns_422(client):
    response = client.post(
        "/auth/login",
        json={"email": "no-es-un-email", "password": "password123"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
def test_refresh_with_tampered_token_returns_401(client):
    _register_user(client)
    login_resp = client.post(
        "/auth/login",
        json={"email": "user@ejemplo.com", "password": "password123"},
    )
    refresh_token = login_resp.json()["refresh_token"]
    # Alteramos el último carácter de la firma JWT
    tampered_token = refresh_token[:-1] + ("a" if refresh_token[-1] != "a" else "b")
    response = client.post("/auth/refresh", json={"refresh_token": tampered_token})
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
def test_refresh_with_wrong_secret_returns_401(client):
    user_data = _register_user(client)
    forged_token = jwt.encode(
        {"sub": user_data["id"], "role": "buyer", "type": "refresh"},
        "clave-falsa-del-atacante",
        algorithm=ALGORITHM,
    )
    response = client.post("/auth/refresh", json={"refresh_token": forged_token})
    assert response.status_code == 401
def test_refresh_with_invalid_sub_or_missing_user_returns_401(client):
    settings = get_settings()
    no_sub_token = jwt.encode({"type": "refresh"}, settings.SECRET_KEY, algorithm=ALGORITHM)
    bad_uuid_token = jwt.encode(
        {"sub": "no-es-uuid", "type": "refresh"},
        settings.SECRET_KEY,
        algorithm=ALGORITHM,
    )
    ghost_user_token = create_token(
        subject=str(uuid.uuid4()),
        role="buyer",
        token_type="refresh",
        expires_delta=timedelta(days=1),
    )
    for token in (no_sub_token, bad_uuid_token, ghost_user_token):
        resp = client.post("/auth/refresh", json={"refresh_token": token})
        assert resp.status_code == 401
def test_refresh_inactive_user_returns_403(client, db_session):
    user_data = _register_user(client, email="inac_ref@ejemplo.com")
    login_resp = client.post(
        "/auth/login",
        json={"email": "inac_ref@ejemplo.com", "password": "password123"},
    )
    refresh_token = login_resp.json()["refresh_token"]
    user = db_session.get(User, user_data["id"])
    user.is_active = False
    db_session.commit()
    response = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"