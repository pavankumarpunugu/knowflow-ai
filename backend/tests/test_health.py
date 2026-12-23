from fastapi import HTTPException


class HealthyDatabase:
    def execute(self, statement):
        return 1


class UnavailableDatabase:
    def execute(self, statement):
        raise RuntimeError("database unavailable")


def test_health_contract():
    from app.main import health

    assert health(HealthyDatabase()) == {"status": "ok", "service": "knowflow-api"}


def test_health_reports_database_outage():
    from app.main import health

    try:
        health(UnavailableDatabase())
    except HTTPException as exc:
        assert exc.status_code == 503
        assert "Database" in exc.detail
    else:
        raise AssertionError("Expected health check to fail when the database is unavailable.")


def test_security_headers_are_applied_to_api_responses():
    from fastapi import Response
    from app.main import apply_security_headers

    response = apply_security_headers(Response(), api_request=True, production=True)
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Strict-Transport-Security"].startswith("max-age=")


def test_upload_route_and_token_limits_are_twenty_per_hour():
    from app.main import _ROUTE_LIMITS

    assert _ROUTE_LIMITS[("POST", "/api/documents")] == (20, 3600)
