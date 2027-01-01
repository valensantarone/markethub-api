import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.user import User


@pytest.fixture
def client(db_session):
    with TestClient(app) as c:
        yield c
        
def test_register_buyer_success(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "Comprador@Ejemplo.com",
            "password": "contraseña123",
            "role": "buyer",
        },
    )
    
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "comprador@ejemplo.com"
    assert data["role"] == "buyer"
    assert "id" in data
    assert "created_at" in data
    assert "password" not in data
    assert "hashed_password" not in data

def test_register_duplicate_email_case_sensitive_returns_409(client):
    payload = {
        "email": "repetido@ejemplo.com",
        "password": "contraseña123",
        "role": "buyer",
    }
    first_response = client.post("/auth/register", json=payload)
    assert first_response.status_code == 201
    
    duplicate_response = client.post(
        "/auth/register",
        json={
            "email": "REPETIDO@ejemplo.com",
            "password": "otra_constraseña123",
            "role": "seller",
        },
    )
    assert duplicate_response.status_code == 409
    
def test_register_admin_role_not_allowed_returns_422(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "hacker@ejemplo.com",
            "password": "password123",
            "role": "admin",
        },
    )
    assert response.status_code == 422


def test_register_invalid_email_returns_422(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "esto-no-es-un-email",
            "password": "password123",
            "role": "buyer",
        },
    )
    assert response.status_code == 422


def test_register_short_password_returns_422(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "corto@ejemplo.com",
            "password": "123",
            "role": "buyer",
        },
    )
    assert response.status_code == 422

def test_register_seller_success_and_password_is_hashed(client, db_session):
    response = client.post(
        "/auth/register",
        json={
            "email": "Vendedor@Ejemplo.com",
            "password": "password123",
            "role": "seller",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "vendedor@ejemplo.com"
    assert data["role"] == "seller"
    user_in_db = db_session.get(User, data["id"])
    assert user_in_db is not None
    assert user_in_db.hashed_password != "password123"
    assert user_in_db.hashed_password.startswith("$argon2")