from __future__ import annotations

from pathlib import Path

import pytest
import requests
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _select_passage(driver, wait, book: str, chapter: str) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(chapter)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === arguments[0] "
        "&& String(window.BHFStudySelection.getState().chapter) === arguments[1];",
        book,
        chapter,
    ))


def _open_passage_library(driver, wait, base_url: str) -> None:
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_passage(driver, wait, "Psalms", "82")
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]',
    ).click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") in {"peek", "study"})
    if panel.get_attribute("data-companion-state") == "peek":
        peek = wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR, '.companion-peek[data-companion-state-control="study"]',
        )))
        wait.until(lambda browser: browser.execute_script(
            """
            const peek = arguments[0];
            const rect = peek.getBoundingClientRect();
            const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
            return hit === peek || Boolean(hit && peek.contains(hit));
            """,
            peek,
        ))
        peek.click()
        wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "study")
    wait.until(lambda browser: browser.execute_script(
        """
        const panel = document.querySelector('[data-study-companion]');
        if (!panel || panel.getAnimations().some(animation => animation.playState === 'running')) return false;
        const button = document.querySelector('[data-companion-view-all-research]');
        if (!button || !button.isConnected || button.disabled) return false;
        button.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === button || button.contains(hit)));
        """
    ))
    driver.find_element(By.CSS_SELECTOR, "[data-companion-view-all-research]").click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".unified-research-library")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".unified-research-library"
    ).get_attribute("aria-busy") == "false")


@pytest.mark.parametrize("width,height", [(320, 780), (390, 844), (768, 1024), (1440, 1000)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_unified_passage_library_responsive_screens(
    driver, wait, base_url, artifacts_dir, width: int, height: int, theme: str,
):
    mobile = width <= 600
    set_viewport(driver, width, height, mobile)
    _open_passage_library(driver, wait, base_url)
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        theme,
    )
    wait.until(lambda browser: browser.execute_script("return document.documentElement.dataset.theme") == theme)
    heading = driver.find_element(By.CSS_SELECTOR, ".unified-research-header h3")
    assert "82" in heading.text
    layout = driver.execute_script(
        "const element = document.querySelector('.unified-research-library').getBoundingClientRect(); "
        "return {left: element.left, right: element.right, width: innerWidth};"
    )
    assert layout["left"] >= -1 and layout["right"] <= layout["width"] + 1, layout

    directory = Path(artifacts_dir) / "phase5d5"
    directory.mkdir(parents=True, exist_ok=True)
    assert driver.save_screenshot(str(directory / f"research-library-{width}-{theme}.png"))
    if width == 320 and theme == "light":
        driver.find_element(By.CSS_SELECTOR, ".unified-research-return").click()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-overview]")))
        assert driver.execute_script("return window.BHFStudySelection.getState().selectedVerses.includes(1);")


@pytest.mark.parametrize("book,chapter,start,end", [
    ("Psalm", 82, 1, 8),
    ("Deuteronomy", 32, 8, 9),
    ("Exodus", 21, 1, 36),
    ("Exodus", 22, 1, 31),
    ("Isaiah", 6, 1, 8),
    ("Hebrews", 7, 1, 28),
    ("Revelation", 4, 1, 11),
    ("Revelation", 5, 1, 14),
])
def test_representative_passages_return_a_source_aware_library_projection(
    base_url, book: str, chapter: int, start: int, end: int,
):
    response = requests.get(
        f"{base_url}/api/research/library",
        params={"scope": "passage", "book": book, "chapter": chapter, "verse_start": start, "verse_end": end},
        timeout=90,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["query"]["scope"] == "passage"
    assert payload["returned_records"] == len(payload["results"])
    assert {source["id"] for source in payload["sources"]} >= {
        "canonical_knowledge_library", "archaeology", "biblical_geography", "naked_bible_podcast",
    }
    assert payload["completeness"] in {"complete", "partial", "unknown"}


def test_no_match_and_local_preview_collections_keep_their_scope(base_url):
    empty = requests.get(
        f"{base_url}/api/research/library",
        params={
            "scope": "passage", "book": "Obadiah", "chapter": 1,
            "reference": "Obadiah 1:8", "source": "naked_bible_podcast",
        },
        timeout=90,
    )
    assert empty.status_code == 200
    assert empty.json()["results"] == []

    for collection in ("general_research", "hermeneutical_principles"):
        response = requests.get(
            f"{base_url}/api/research/library",
            params={"scope": collection, "preview": "true", "limit": 5},
            timeout=90,
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["results"]
        assert all(record.get("collection") == collection for record in payload["results"])
        assert all(
            record.get("draft_only") is True
            or (record.get("community_review") is True and record.get("review_status") == "draft")
            for record in payload["results"]
        )
        bible_source = next(source for source in payload["sources"] if source["id"] == "naked_bible_podcast")
        assert bible_source["draft_only"] is True
        assert payload["query"]["draft_only"] is True

        public = requests.get(
            f"{base_url}/api/research/library",
            params={"scope": collection, "limit": 5},
            timeout=90,
        )
        assert public.status_code == 200
        assert public.json()["results"] == []
        assert public.json()["total_matching_records"] is None
