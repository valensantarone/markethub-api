import logging
import uuid

from fastapi.testclient import TestClient

from app.core.exceptions import (
    BusinessRuleViolation,
    Conflict,
    Forbidden,
    NotFound,
    Unauthorized,
)
from app.main import app


def test_custom_exceptions_response_format():
    @app.get("/_test-errors/{kind}")
    def trigger_error(kind: str):
        if kind == "not_found":
            raise NotFound("Recurso no encontrado.")
        if kind == "conflict":
            raise Conflict("El recurso ya existe.")
        if kind == "unauthorized":
            raise Unauthorized("Token requerido.")
        if kind == "forbidden":
            raise Forbidden("Acceso denegado.")
        if kind == "business":
            raise BusinessRuleViolation("Regla violada.", details={"field": "stock"})
        return {"ok": True}

    expected = {
        "not_found": (404, "NOT_FOUND"),
        "conflict": (409, "CONFLICT"),
        "unauthorized": (401, "UNAUTHORIZED"),
        "forbidden": (403, "FORBIDDEN"),
        "business": (422, "BUSINESS_RULE_VIOLATION"),
    }

    with TestClient(app) as client:
        for kind, (status_code, code) in expected.items():
            resp = client.get(f"/_test-errors/{kind}")
            assert resp.status_code == status_code
            body = resp.json()
            assert body["code"] == code
            assert "message" in body
            assert "X-Request-ID" in resp.headers


def test_validation_error_422_format():
    with TestClient(app) as client:
        resp = client.post(
            "/auth/register",
            json={"email": "invalido", "password": "123", "role": "admin"},
        )
        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "VALIDATION_ERROR"
        assert "message" in body
        assert isinstance(body["details"], list)
        assert len(body["details"]) >= 1
        assert "X-Request-ID" in resp.headers


def test_unhandled_500_hides_stack_trace_and_logs_request_id(caplog):
    @app.get("/_test-boom")
    def trigger_boom():
        raise RuntimeError("Fallo secreto de base de datos")

    with (
        caplog.at_level(logging.INFO),
        TestClient(app, raise_server_exceptions=False) as client,
    ):
        resp = client.get("/_test-boom", headers={"X-Request-ID": "req-500-test"})

    assert resp.status_code == 500
    assert resp.headers["X-Request-ID"] == "req-500-test"
    body = resp.json()
    assert body == {
        "code": "INTERNAL_ERROR",
        "message": "Ocurrió un error interno inesperado.",
    }
    assert "Fallo secreto" not in resp.text
    assert any(
        getattr(rec, "request_id", None) == "req-500-test" and rec.levelno == logging.ERROR
        for rec in caplog.records
    )


def test_request_id_generated_when_missing_and_404_route():
    with TestClient(app) as client:
        resp = client.get("/ruta-inexistente-123")

    assert resp.status_code == 404
    assert resp.json()["code"] == "NOT_FOUND"
    req_id = resp.headers.get("X-Request-ID")
    assert req_id is not None
    uuid.UUID(req_id)