from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from bhf_web.routes.naked_bible import register_naked_bible_routes


ROOT = Path(__file__).resolve().parents[1]
FEEDBACK_TEMPLATES = (
    "app-bug.yml",
    "scripture-association.yml",
    "source-attribution.yml",
    "research-inaccuracy.yml",
)
ISSUE_TEMPLATE_BASE = (
    "https://github.com/mcscwizzy/biblical-hermeneutics-framework/issues/new?template="
)


def test_github_issue_forms_cover_public_beta_feedback_with_privacy_checks():
    template_dir = ROOT / ".github/ISSUE_TEMPLATE"
    for name in FEEDBACK_TEMPLATES:
        text = (template_dir / name).read_text(encoding="utf-8")
        assert "description:" in text
        assert "labels:" in text
        assert "privacy" in text
        assert "required: true" in text
        assert "GitHub" in text or "public" in text


def test_app_shell_and_catalogue_expose_feedback_template_links():
    index_html = (ROOT / "bhf_web/templates/index.html").read_text(encoding="utf-8")
    for name in FEEDBACK_TEMPLATES:
        assert f"{ISSUE_TEMPLATE_BASE}{name}" in index_html
    assert 'data-testid="feedback-app-bug"' in index_html
    assert 'data-testid="feedback-scripture-association"' in index_html
    assert 'data-testid="feedback-source-attribution"' in index_html
    assert 'data-testid="feedback-research-inaccuracy"' in index_html
    assert "public GitHub issue" in index_html

    app = FastAPI()
    register_naked_bible_routes(app)
    with TestClient(app) as client:
        response = client.get("/research/naked-bible")
        assert response.status_code == 200
        page = response.text
    for name in FEEDBACK_TEMPLATES:
        assert f"{ISSUE_TEMPLATE_BASE}{name}" in page
    assert 'rel="noopener noreferrer"' in page
    assert "public GitHub issue" in page
    assert "AI-assisted" in page
