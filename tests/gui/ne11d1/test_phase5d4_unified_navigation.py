from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _capture(driver, artifacts_dir, name: str) -> None:
    directory = artifacts_dir / "phase5d4"
    directory.mkdir(parents=True, exist_ok=True)
    assert driver.save_screenshot(str(directory / name))


def _theme(driver, name: str) -> None:
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        name,
    )


def _select_passage(driver, wait, book: str, chapter: str) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(chapter)
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection?.getState?.().book === arguments[0] "
        "&& String(window.BHFStudySelection.getState().chapter) === arguments[1];",
        book,
        chapter,
    ))


def test_phase5d4_representative_navigation_screens(
    driver, base_url, wait, artifacts_dir
):
    research_wait = WebDriverWait(driver, 90)
    set_viewport(driver, 1440, 1100, False)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    _theme(driver, "light")
    _capture(driver, artifacts_dir, "bible-reader-navigation.png")

    _select_passage(driver, wait, "Psalms", "82")
    page.click('[data-testid="app-dock-notes"]')
    wait.until(lambda browser: browser.execute_script(
        "return document.body.dataset.appSection === 'notes';"
    ))
    page.click('[data-testid="recent-tab"]')
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "#workspace-pane-recent"
    ).is_displayed())
    wait.until(lambda browser: browser.find_elements(
        By.CSS_SELECTOR, "#workspace-pane-recent [data-recent-passage]"
    ))
    _capture(driver, artifacts_dir, "my-study.png")

    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, "[data-companion-explore-catalogue]"))
    _capture(driver, artifacts_dir, "explore-research-library.png")

    page.click('[data-testid="app-dock-bible"]')
    wait.until(lambda browser: browser.execute_script(
        "return document.body.dataset.appSection === 'bible';"
    ))
    set_viewport(driver, 390, 844, True)
    _select_passage(driver, wait, "1 Kings", "2")
    verse = driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]',
    )
    verse.click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "peek")
    page.click('.companion-peek[data-companion-state-control="study"]')
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "study")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-overview]"
    ).is_displayed())
    _theme(driver, "light")
    _capture(driver, artifacts_dir, "study-companion.png")

    page.click('[data-testid="companion-narrative-explorer"]')
    def dig_deeper_state(browser):
        categories = browser.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")
        if categories:
            return {"state": "ready", "categories": len(categories)}
        host = browser.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]")
        errors = host.find_elements(By.CSS_SELECTOR, ".companion-detail-error, [role='alert']")
        if errors:
            return {"state": "error", "text": host.text, "ariaBusy": host.get_attribute("aria-busy")}
        return False

    deeper_state = research_wait.until(dig_deeper_state)
    assert deeper_state["state"] == "ready", deeper_state
    _capture(driver, artifacts_dir, "dig-deeper.png")

    page.click("[data-companion-back]")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-overview]"
    ).is_displayed())
    page.click('[data-companion-state-control="closed"]')
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "closed")
    _select_passage(driver, wait, "Psalms", "82")
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]',
    ).click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "peek")
    page.click('.companion-peek[data-companion-state-control="study"]')
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "study")
    browse_drafts = research_wait.until(lambda browser: next((button for button in browser.find_elements(
        By.CSS_SELECTOR, "[data-editorial-preview-browse]"
    ) if button.is_displayed()), False))
    _theme(driver, "dark")
    browse_drafts.click()
    draft_entry = research_wait.until(lambda browser: next((button for button in browser.find_elements(
        By.CSS_SELECTOR, '[data-companion-detail-source="editorial_preview"]'
    ) if button.is_displayed()), False))
    draft_entry.click()
    research_wait.until(lambda browser: "Local editorial draft" in browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).text)
    _capture(driver, artifacts_dir, "naked-bible-draft-observation.png")


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_phase5d4_primary_navigation_order_and_targets(
    driver, base_url, width, theme
):
    mobile = width < 900
    set_viewport(driver, width, 900, mobile)
    page = HomePage(driver, WebDriverWait(driver, 30), base_url).open().wait_loaded()
    _theme(driver, theme)
    metrics = driver.execute_script(
        """
        const nav = document.querySelector('[data-app-dock]');
        const items = [...nav.querySelectorAll('.app-dock-item, .app-dock-utility')]
          .filter(item => item.getClientRects().length)
          .map(item => {
            const bounds = item.getBoundingClientRect();
            return {label: item.querySelector('.app-dock-label')?.textContent.trim(),
              left: bounds.left, width: bounds.width, height: bounds.height,
              pressed: item.getAttribute('aria-pressed')};
          })
          .sort((a,b) => a.left-b.left);
        return {width: innerWidth, scrollWidth: document.documentElement.scrollWidth, items};
        """
    )
    assert metrics["width"] == width, metrics
    assert metrics["scrollWidth"] <= width, metrics
    assert [item["label"] for item in metrics["items"]] == [
        "Bible", "My Study", "Explore", "More",
    ], metrics
    assert all(item["width"] >= 44 and item["height"] >= 44 for item in metrics["items"]), metrics
    assert metrics["items"][0]["pressed"] == "true", metrics
    assert driver.execute_script("return document.documentElement.dataset.theme") == theme

    first = driver.find_element(By.CSS_SELECTOR, '[data-app-dock] [data-app-section="bible"]')
    driver.execute_script("arguments[0].focus()", first)
    keyboard_order = []
    for index in range(4):
        active = driver.switch_to.active_element
        keyboard_order.append(active.get_attribute("aria-label"))
        if index < 3:
            active.send_keys(Keys.TAB)
    assert keyboard_order == ["Bible", "My Study", "Explore", "More"], keyboard_order
