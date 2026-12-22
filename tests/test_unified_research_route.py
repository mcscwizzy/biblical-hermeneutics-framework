from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.unified_research import register_unified_research_routes


class StubUnifiedResearchService:
    def __init__(self, *, editorial_preview_enabled: bool) -> None:
        self.editorial_preview_enabled = editorial_preview_enabled
        self.calls: list[dict] = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "schema_version": "1.0",
            "completeness": "complete",
            "total_matching_records": 0,
            "known_matching_records": 0,
            "returned_records": 0,
            "additional_records_available": False,
            "sources": [],
            "facets": {"subjects": [], "sources": [], "evidence_classifications": []},
            "pagination": {"limit": kwargs["limit"], "returned_count": 0, "has_more": False, "next_cursor": None},
            "results": [],
        }


def _client(service: StubUnifiedResearchService) -> TestClient:
    app = FastAPI()
    register_unified_research_routes(app, service=service)
    return TestClient(app)


def test_production_unified_route_fails_closed_for_editorial_preview():
    service = StubUnifiedResearchService(editorial_preview_enabled=False)
    with _client(service) as client:
        response = client.get("/api/research/library", params={"scope": "all", "preview": "true"})

    assert response.status_code == 404
    assert response.json() == {"error": "not_found"}
    assert service.calls == []


def test_enabled_route_is_no_store_and_enforces_bounded_page_size():
    service = StubUnifiedResearchService(editorial_preview_enabled=True)
    with _client(service) as client:
        response = client.get("/api/research/library", params={"scope": "passage", "book": "Psalm", "chapter": 82})
        too_large = client.get("/api/research/library", params={"limit": 999})

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, private, max-age=0"
    assert response.headers["pragma"] == "no-cache"
    assert response.json()["schema_version"] == "1.0"
    assert service.calls[0]["scope"] == "passage"
    assert too_large.status_code == 422


def test_invalid_library_scope_returns_a_bounded_client_error():
    service = StubUnifiedResearchService(editorial_preview_enabled=True)
    with _client(service) as client:
        response = client.get("/api/research/library", params={"scope": "unknown"})

    assert response.status_code == 422
    assert response.json()["error"] == "unsupported research scope"
