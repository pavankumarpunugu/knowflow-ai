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
