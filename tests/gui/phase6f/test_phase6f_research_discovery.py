from __future__ import annotations

import pytest
from selenium.common.exceptions import ElementClickInterceptedException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]

VIEWPORTS = [
    pytest.param(1365, 900, False, "desktop", id="desktop"),
    pytest.param(390, 844, True, "mobile", id="mobile"),
]
DISCOVERY_SECTION = "[data-companion-passage-discovery]"


def _selection(driver):
    return driver.execute_script("return window.BHFStudySelection?.getState?.() || {};")


def _wait_animations(driver):
    driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        const panel = document.querySelector('[data-study-companion]');
        const animations = panel?.getAnimations?.() || [];
        animations.forEach(animation => animation.finished.then(() => {}, () => {}));
        Promise.all(animations.map(animation => animation.finished.catch(() => {})))
          .then(() => requestAnimationFrame(() => done(true)));
        """
    )


def _wait_target_clickable(driver, wait, selector: str) -> None:
    wait.until(lambda browser: browser.execute_script(
        """
        const element = document.querySelector(arguments[0]);
        if (!element || !element.isConnected) return false;
        const panel = document.querySelector('[data-study-companion]');
        if (panel?.getAnimations?.().some(animation => animation.playState === 'running')) return false;
        element.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === element || element.contains(hit)));
        """,
        selector,
    ))


def _select_chapter(driver, wait, book: str, chapter: int) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(str(chapter))
    wait.until(lambda browser: browser.execute_script(
        """
        const state = window.BHFStudySelection?.getState?.();
        return state?.book === arguments[0]
          && String(state.chapter) === String(arguments[1])
          && !(state.selectedVerses || []).length;
        """,
        book,
        str(chapter),
    ))


def _open_explore(driver, wait) -> None:
    page_dock = driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]')
    page_dock.click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
    ))
    _wait_animations(driver)


def _collapse_to_peek(driver, wait) -> None:
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    if panel.get_attribute("data-companion-state") != "peek":
        selector = '.companion-header-actions [data-companion-state-control="peek"]'
        _wait_target_clickable(driver, wait, selector)
        driver.find_element(By.CSS_SELECTOR, selector).click()
        wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "peek")
    _wait_animations(driver)


def _expand_from_peek(driver, wait) -> None:
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    if panel.get_attribute("data-companion-state") == "peek":
        selector = '.companion-peek[data-companion-state-control="study"]'
        _wait_target_clickable(driver, wait, selector)
        driver.find_element(By.CSS_SELECTOR, selector).click()
        wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "study")
    _wait_animations(driver)


def _entry_ids(driver) -> list[str]:
    return driver.execute_script(
        """
        return Array.from(document.querySelectorAll(
          '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
        )).map(entry => entry.dataset.companionDetailId);
        """
    )


def _wait_discovery(driver, wait, expected_ids: list[str]) -> None:
    wait.until(lambda browser: browser.execute_script(
        """
        const section = document.querySelector('[data-companion-passage-discovery]');
        if (!section || section.hidden) return false;
        const ids = Array.from(section.querySelectorAll(
          '.companion-discovery-entry[data-companion-resource="naked_bible"]'
        )).map(entry => entry.dataset.companionDetailId).sort();
        return JSON.stringify(ids) === JSON.stringify(arguments[0]);
        """,
        sorted(expected_ids),
    ))


def _scope_note(driver) -> str:
    return driver.find_element(
        By.CSS_SELECTOR,
        f'{DISCOVERY_SECTION} [data-companion-discovery-scope-note]',
    ).text.strip()


def _click_verse_select(driver, wait, verse: int) -> None:
    selector = (
        f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] [data-verse-select]'
    )
    _wait_target_clickable(driver, wait, selector)
    driver.find_element(By.CSS_SELECTOR, selector).click()


def _click_verse_text(driver, wait, verse: int) -> None:
    selector = f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] .verse-text'
    element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});",
        element,
    )
    try:
        element.click()
    except ElementClickInterceptedException:
        # The verse-number button and verse text perform the same selection
        # action; narrow layouts can place the verse number over the text hit point.
        _click_verse_select(driver, wait, verse)


def _wait_selection(driver, wait, reference: str, selected_verses: list[int]) -> None:
    wait.until(lambda browser: browser.execute_script(
        """
        const state = window.BHFStudySelection?.getState?.();
        return state?.reference === arguments[0]
          && JSON.stringify(state?.selectedVerses || []) === JSON.stringify(arguments[1]);
        """,
        reference,
        selected_verses,
    ))


@pytest.mark.parametrize("width,height,mobile,label", VIEWPORTS)
def test_explore_passage_research_updates_for_chapter_verse_and_noncontiguous_selection(
    driver, wait, base_url, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    _select_chapter(driver, wait, "John", 10)
    _open_explore(driver, wait)

    _wait_discovery(driver, wait, ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"])
    assert _entry_ids(driver) == ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"]
    assert _scope_note(driver) == (
        "Showing chapter-wide research for John 10. Select a verse to narrow results."
    )
    section = driver.find_element(By.CSS_SELECTOR, DISCOVERY_SECTION)
    assert section.is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, f"{DISCOVERY_SECTION} h4").text == (
        "Research for the current passage"
    )
    chapter_text = section.text.lower()
    assert "public beta · ai-assisted · not formally reviewed" in chapter_text
    assert "community review · ai-assisted · not formally reviewed" in chapter_text
    assert "limit: this scripture relationship is proposed and not confirmed." in chapter_text
    assert "transcript reuse permission is not verified" not in chapter_text
    assert "limit: public beta" not in chapter_text
    assert "limit: community review" not in chapter_text

    catalogue = driver.find_element(By.CSS_SELECTOR, "[data-companion-explore-catalogue]")
    assert catalogue.is_displayed()
    assert not driver.find_element(By.CSS_SELECTOR, ".companion-passage-actions").is_displayed()
    assert not driver.find_element(By.CSS_SELECTOR, ".companion-study-notes").is_displayed()
    assert not driver.find_element(
        By.CSS_SELECTOR, "[data-companion-dig-deeper] > .companion-section-heading"
    ).is_displayed()
    assert "Explore research collections" in catalogue.text
    research_library_buttons = [
        button for button in catalogue.find_elements(
            By.CSS_SELECTOR,
            '[data-companion-deeper] button[data-companion-resource="browse_research"]',
        )
        if "Research Library" in button.text
    ]
    assert research_library_buttons
    assert len(catalogue.find_elements(
        By.CSS_SELECTOR,
        '[data-companion-recommended] [data-companion-resource="browse_research"]',
    )) == 7

    layout = driver.execute_script(
        """
        const section = document.querySelector('[data-companion-passage-discovery]');
        const entries = Array.from(section.querySelectorAll('.companion-discovery-entry'));
        return {
          viewportWidth: innerWidth,
          scrollWidth: document.documentElement.scrollWidth,
          section: section.getBoundingClientRect().toJSON(),
          entryHeights: entries.map(entry => entry.getBoundingClientRect().height),
          wrongOverflow: entries.some(entry => entry.scrollWidth > entry.clientWidth + 1),
        };
        """
    )
    assert layout["scrollWidth"] <= layout["viewportWidth"] + 1
    assert layout["section"]["left"] >= -1
    assert layout["section"]["right"] <= layout["viewportWidth"] + 1
    assert all(height >= 44 for height in layout["entryHeights"])
    assert not layout["wrongOverflow"]

    if mobile:
        _collapse_to_peek(driver, wait)
    _click_verse_select(driver, wait, 34)
    _wait_selection(driver, wait, "John 10:34", [34])
    if mobile:
        _expand_from_peek(driver, wait)
    _wait_discovery(driver, wait, ["nbp109-draft-01", "nbp349-draft-01"])
    assert _entry_ids(driver) == ["nbp109-draft-01", "nbp349-draft-01"]
    assert _scope_note(driver) == "Prioritizing research linked to John 10:34."
    verse_text = driver.find_element(By.CSS_SELECTOR, DISCOVERY_SECTION).text.lower()
    assert "naked bible 109" in verse_text
    assert "naked bible 349" in verse_text
    assert "limit:" not in verse_text
    assert "transcript reuse permission is not verified" not in verse_text

    if mobile:
        _collapse_to_peek(driver, wait)
    _click_verse_text(driver, wait, 11)
    _wait_selection(driver, wait, "John 10:11,34", [11, 34])
    if mobile:
        _expand_from_peek(driver, wait)
    _wait_discovery(driver, wait, ["nbp147-draft-01", "nbp109-draft-01", "nbp341-draft-01"])
    assert _scope_note(driver) == (
        "Showing research linked to selected verses 11, 34 in John 10."
    )
    assert "Naked Bible 147" in driver.find_element(By.CSS_SELECTOR, DISCOVERY_SECTION).text

    view_all_selector = "[data-companion-view-all-research]"
    _wait_target_clickable(driver, wait, view_all_selector)
    driver.find_element(By.CSS_SELECTOR, view_all_selector).click()
    wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library",
    )))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".unified-research-library"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda browser: browser.execute_script(
        """
        return Array.from(document.querySelectorAll('.unified-research-record'))
          .some(record => record.textContent.includes('Naked Bible 109'));
        """
    ))
    assert "John 10:11,34" in driver.find_element(
        By.CSS_SELECTOR, ".unified-research-header h3"
    ).text
    bible_records = [
        record for record in driver.find_elements(By.CSS_SELECTOR, ".unified-research-record")
        if "Naked Bible 109" in record.text
    ]
    assert bible_records
    bible_record = bible_records[0]
    record_text = bible_record.text.lower()
    assert "ai-assisted public beta · not formally reviewed scholarship" in record_text
    assert "transcript reuse permission is not verified" not in record_text
    assert "public beta research: ai-assisted observation drafted" not in record_text
    assert not bible_record.find_elements(By.CSS_SELECTOR, ".unified-research-draft")

    detail_selector = ".unified-research-record .unified-research-detail"
    _wait_target_clickable(driver, wait, detail_selector)
    bible_record.find_element(By.CSS_SELECTOR, ".unified-research-detail").click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host]")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .companion-detail-body h3"
    ).text == "Naked Bible 109: John 10, gods or Men?")
    detail_text = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]").text
    assert "Public beta research · AI-assisted · not formally reviewed scholarship" in detail_text
    assert "Public beta disclosure" in detail_text
    assert "Transcript reuse permission is not verified." in detail_text
    assert "Verification status" in detail_text
    assert "Interpretive qualification" in detail_text
    assert "Source locator" in detail_text
    assert "Official transcript" in detail_text
    links = driver.find_elements(By.CSS_SELECTOR, "[data-companion-resource-host] a")
    assert len(links) >= 2
    for link in links:
        assert link.get_attribute("target") == "_blank"
        assert link.get_attribute("rel") == "noopener noreferrer"

    back = driver.find_element(By.CSS_SELECTOR, "[data-companion-back]")
    assert back.is_displayed()
    back.click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getState?.().resource === 'browse_research' "
        "&& Boolean(document.querySelector('.unified-research-library')?.offsetParent);"
    ))
    assert "John 10:11,34" in driver.find_element(
        By.CSS_SELECTOR, ".unified-research-header h3"
    ).text
    assert _selection(driver).get("reference") == "John 10:11,34"
    assert _selection(driver).get("selectedVerses") == [11, 34]
