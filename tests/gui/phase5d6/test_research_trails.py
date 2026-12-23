from __future__ import annotations

import time
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]

TRAILS = {
    "greek": ("Greek Bible", "The Greek Bible of the apostles", 8),
    "jude": ("Second Temple", "Jude and Second Temple sources", 6),
    "gog": ("Gog", "Hermon, Bashan, Zaphon and Gog", 3),
    "deuteronomy": ("Deuteronomy 32", "Deuteronomy 32 and the allotted nations", 16),
}
TRAIL_IDS = {
    "greek": "discovery-trail-01-greek-bible-of-the-apostles",
    "jude": "opus-trail-08-jude-second-temple",
    "gog": "discovery-trail-08-gog-bashan-and-the-far-north",
    "deuteronomy": "opus-trail-01-deuteronomy32-worldview",
}


def _theme(driver, name: str) -> None:
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        name,
    )


def _capture(driver, artifacts_dir, name: str) -> None:
    directory = Path(artifacts_dir) / "phase5d6"
    directory.mkdir(parents=True, exist_ok=True)
    assert driver.save_screenshot(str(directory / name))


def _select_passage(driver, wait, book: str, chapter: str) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(chapter)
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection?.getState?.().book === arguments[0] "
        "&& String(window.BHFStudySelection.getState().chapter) === arguments[1];",
        book,
        chapter,
    ))


def _open_passage_study(driver, wait, base_url: str) -> None:
    HomePage(driver, wait, base_url).open().wait_loaded()
    _select_passage(driver, wait, "Psalms", "82")
    wait.until(lambda page: page.find_elements(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]',
    ))
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] [data-verse-select]',
    ).click()
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _page: panel.get_attribute("data-companion-state") in {"peek", "study"})
    if panel.get_attribute("data-companion-state") == "peek":
        wait.until(EC.element_to_be_clickable((
            By.CSS_SELECTOR,
            '.companion-peek[data-companion-state-control="study"]',
        ))).click()
        wait.until(lambda _page: panel.get_attribute("data-companion-state") == "study")


def _open_research_trails_library(driver, wait, base_url: str) -> None:
    HomePage(driver, wait, base_url).open().wait_loaded()
    driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]').click()
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
    ))
    button = wait.until(lambda page: next((
        item for item in page.find_elements(By.CSS_SELECTOR, "[data-companion-deeper] button")
        if "Research Trails" in item.text and item.is_displayed()
    ), False))
    wait.until(lambda page: page.execute_script(
        """
        const button = arguments[0];
        const panel = document.querySelector('[data-study-companion]');
        if (!panel || panel.getAnimations().some(animation => animation.playState === 'running')) return false;
        button.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === button || button.contains(hit)));
        """,
        button,
    ))
    button.click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".unified-research-library")))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".unified-research-library"
    ).get_attribute("aria-busy") == "false")


def _search_and_open_trail(driver, wait, query: str, expected_title: str, expected_steps: int) -> None:
    form = driver.find_element(By.CSS_SELECTOR, ".unified-research-filters")
    search = form.find_element(By.CSS_SELECTOR, 'input[type="search"]')
    search.clear()
    search.send_keys(query)
    form.find_element(By.CSS_SELECTOR, ".unified-research-submit").click()
    wait.until(lambda page: len(page.find_elements(
        By.CSS_SELECTOR, ".unified-research-trail-record"
    )) == 1)
    wait.until(lambda page: expected_title in page.find_element(
        By.CSS_SELECTOR, ".unified-research-trail-record"
    ).text)
    driver.find_element(
        By.CSS_SELECTOR, ".unified-research-trail-record .unified-research-detail"
    ).click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".research-trail-reader")))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == f"1 of {expected_steps}")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")


def test_phase5d6_dig_deeper_round_trip_history_and_reader_controls(driver, wait, base_url, artifacts_dir):
    set_viewport(driver, 1440, 1000, False)
    _open_passage_study(driver, wait, base_url)
    _theme(driver, "light")
    wait.until(lambda page: page.execute_script("return document.documentElement.dataset.theme === 'light';"))
    research_wait = WebDriverWait(driver, 90)

    # Featured passage research keeps its existing maximum of three cards.
    featured = driver.find_elements(
        By.CSS_SELECTOR, "[data-companion-passage-discovery] .companion-discovery-entry"
    )
    assert len(featured) <= 3

    research_wait.until(lambda page: page.execute_script(
        "const section = document.querySelector('[data-companion-trail-discovery]');"
        "return section && !section.hidden && section.querySelectorAll('.companion-trail-choice').length > 0;"
    ))
    section = driver.find_element(By.CSS_SELECTOR, "[data-companion-trail-discovery]")
    assert section.is_displayed()
    choices = section.find_elements(By.CSS_SELECTOR, ".companion-trail-choice")
    assert 1 <= len(choices) <= 3
    assert "Follow a research trail" in section.text
    assert "local preview" in section.text
    assert all(choice.get_attribute("data-companion-trail-preview") == "true" for choice in choices)
    assert all(len(choice.text) > 10 for choice in choices)
    _capture(driver, artifacts_dir, "trail-discovery-1440-light.png")

    greek = next(choice for choice in choices if "Greek Bible" in choice.text)
    greek.click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".research-trail-reader")))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "1 of 8")
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-title").text == "The Greek Bible of the apostles"
    assert driver.find_element(By.CSS_SELECTOR, "[data-trail-step-heading]").text == "Step 1 of 8"
    assert len(driver.find_elements(By.CSS_SELECTOR, ".research-trail-step-link")) == 8
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-previous").get_attribute("disabled") is not None
    overview_links = driver.find_elements(By.CSS_SELECTOR, ".research-trail-step-link")
    assert all(link.get_attribute("aria-label") for link in overview_links)
    assert "research pathway, not a prescribed theological conclusion" in driver.find_element(
        By.CSS_SELECTOR, ".research-trail-disclosure"
    ).text
    assert "Interpretive caveats" in driver.find_element(By.CSS_SELECTOR, ".research-trail-extras").text
    assert "Deferred steps not linked in this trail" in driver.find_element(
        By.CSS_SELECTOR, ".research-trail-extras"
    ).text
    detail_text = driver.find_element(By.CSS_SELECTOR, ".research-trail-observation-detail").text
    assert "Episode" in detail_text and "Speaker" in detail_text
    assert "Source locator" in detail_text and "Evidence classification" in detail_text
    assert "Interpretive qualification" in detail_text
    assert "Open official episode" in detail_text and "Open official transcript" in detail_text
    assert driver.execute_script("return window.history.state?.bhfStudyCompanion?.resource") == "research_trail"
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trailReader?.stepOrder"
    ) == 1
    _capture(driver, artifacts_dir, "trail-reader-greek-1440-light.png")

    # Direct step navigation keeps an accessible current step and position.
    overview_links[1].click()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "2 of 8")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, "[data-trail-step-heading]").text == "Step 2 of 8"
    assert driver.find_element(
        By.CSS_SELECTOR, '.research-trail-step-link[data-trail-step-order="2"]'
    ).get_attribute("aria-current") == "step"

    # Browser Back and Forward restore the exact trail step.
    driver.back()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "1 of 8")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trailReader?.trailId;"
    ) == TRAIL_IDS["greek"]
    driver.forward()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "2 of 8")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")

    # Rapid step changes under network latency must not show a stale step.
    expected_step_four = __import__("requests").get(
        f"{base_url}/api/research/trails/{TRAIL_IDS['greek']}/steps/4",
        params={"preview": "true"},
        timeout=30,
    ).json()["step"]["observation_id"]
    driver.execute_cdp_cmd("Network.enable", {})
    driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
        "offline": False,
        "latency": 150,
        "downloadThroughput": -1,
        "uploadThroughput": -1,
    })
    try:
        driver.execute_script(
            "document.querySelector('.research-trail-step-link[data-trail-step-order=\"3\"]').click();"
        )
        time.sleep(0.05)
        driver.execute_script(
            "document.querySelector('.research-trail-step-link[data-trail-step-order=\"4\"]').click();"
        )
        wait.until(lambda page: page.find_element(
            By.CSS_SELECTOR, ".research-trail-position"
        ).text == "4 of 8")
        wait.until(lambda page: page.find_element(
            By.CSS_SELECTOR, ".research-trail-step"
        ).get_attribute("aria-busy") == "false")
        time.sleep(0.4)
        assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"
        assert driver.find_element(By.CSS_SELECTOR, "[data-trail-step-heading]").text == "Step 4 of 8"
        assert driver.find_element(
            By.CSS_SELECTOR, "[data-trail-observation-id]"
        ).get_attribute("data-trail-observation-id") == expected_step_four
    finally:
        driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": False,
            "latency": 0,
            "downloadThroughput": -1,
            "uploadThroughput": -1,
        })

    # Previous and Next controls operate on the ordered step list.
    driver.find_element(By.CSS_SELECTOR, ".research-trail-previous").click()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "3 of 8")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    driver.find_element(By.CSS_SELECTOR, ".research-trail-next").click()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "4 of 8")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")

    # Connected Scripture, Return to trail, Return to original passage, and
    # browser history preserve trail, step, passage, and exact verse selection.
    connected_button = driver.find_elements(By.CSS_SELECTOR, ".research-trail-open-scripture")[0]
    connected_reference = connected_button.get_attribute("data-trail-open-scripture")
    connected_button.click()
    wait.until(lambda page: page.execute_script(
        "const banner = document.querySelector('[data-trail-connected]'); return banner && !banner.hidden;"
    ))
    assert driver.execute_script(
        "return window.BHFStudySelection.getState().reference;"
    ) == connected_reference
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"
    assert connected_reference in driver.find_element(By.CSS_SELECTOR, "[data-trail-connected]").text
    driver.find_element(By.CSS_SELECTOR, "[data-trail-connected] [data-trail-return]").click()
    wait.until(lambda page: page.execute_script(
        "const banner = document.querySelector('[data-trail-connected]'); return banner && banner.hidden;"
    ))
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"

    driver.find_element(By.CSS_SELECTOR, "[data-trail-return-original]").click()
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Psalms 82:1' "
        "&& window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    wait.until(lambda page: "Returned to Psalms 82:1" in page.find_element(
        By.CSS_SELECTOR, "[data-trail-status]"
    ).text)
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"

    driver.back()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).is_displayed())
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.resource;"
    ) == "research_trail"
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trailReader?.trailId;"
    ) == TRAIL_IDS["greek"]
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trailReader?.stepOrder;"
    ) == 4
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;")

    # The prior connected passage entry is restored with the same trail step.
    driver.back()
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection.getState().reference === arguments[0];",
        connected_reference,
    ))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-position").text == "4 of 8"
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trailReader?.stepOrder;"
    ) == 4
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.selection?.reference;"
    ) == connected_reference
    driver.forward()
    driver.forward()
    wait.until(lambda page: page.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Psalms 82:1' "
        "&& window.BHFStudySelection.getState().selectedVerses.includes(1);"
    ))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "4 of 8")


def test_phase5d6_explore_trail_library_search_detail_and_return(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    _open_research_trails_library(driver, wait, base_url)
    _theme(driver, "dark")
    wait.until(lambda page: page.execute_script("return document.documentElement.dataset.theme === 'dark';"))
    library = driver.find_element(By.CSS_SELECTOR, ".unified-research-library")
    assert driver.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research Trails"
    assert "20 matching research trails" in library.text
    assert len(driver.find_elements(By.CSS_SELECTOR, ".unified-research-trail-record")) == 20
    assert "Local editorial preview" in library.text

    form = driver.find_element(By.CSS_SELECTOR, ".unified-research-filters")
    search = form.find_element(By.CSS_SELECTOR, 'input[type="search"]')
    search.clear()
    search.send_keys("Second Temple")
    form.find_element(By.CSS_SELECTOR, ".unified-research-submit").click()
    wait.until(lambda page: len(page.find_elements(
        By.CSS_SELECTOR, ".unified-research-trail-record"
    )) == 1)
    card = driver.find_element(By.CSS_SELECTOR, ".unified-research-trail-record")
    assert "Jude and Second Temple sources" in card.text
    assert "6 of 6 ordered steps available" in card.text
    assert "Draft" in card.text and "Local draft" in card.text
    assert card.find_elements(By.CSS_SELECTOR, ".unified-research-references")

    card.find_element(By.CSS_SELECTOR, ".unified-research-detail").click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".research-trail-reader")))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "1 of 6")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-title").text == "Jude and Second Temple sources"
    assert "Interpretive caveats" in driver.find_element(By.CSS_SELECTOR, ".research-trail-extras").text
    assert "Deferred steps not linked in this trail" in driver.find_element(
        By.CSS_SELECTOR, ".research-trail-extras"
    ).text

    driver.find_element(By.CSS_SELECTOR, '.research-trail-step-link[data-trail-step-order="5"]').click()
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "5 of 6")
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    detail = driver.find_element(By.CSS_SELECTOR, ".research-trail-observation-detail")
    assert "Competing interpretation" in detail.text
    assert "Interpretive qualification" in detail.text
    assert "Recorded relationship type" in driver.find_element(
        By.CSS_SELECTOR, ".research-trail-rationale"
    ).text

    driver.find_element(By.CSS_SELECTOR, "[data-trail-return-research]").click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".unified-research-library")))
    wait.until(lambda page: page.find_element(
        By.CSS_SELECTOR, ".unified-research-library"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research Trails"
    assert driver.find_element(
        By.CSS_SELECTOR, ".unified-research-filters input[type=\"search\"]"
    ).get_attribute("value") == "Second Temple"
    wait.until(lambda page: len(page.find_elements(
        By.CSS_SELECTOR, ".unified-research-trail-record"
    )) == 1)


SCREENSHOT_TRAILS = [
    ("greek", "light"),
    ("jude", "dark"),
    ("gog", "light"),
    ("deuteronomy", "dark"),
    ("deuteronomy", "light"),
    ("jude", "dark"),
    ("greek", "light"),
    ("gog", "dark"),
]


@pytest.mark.parametrize("width,height", [(320, 780), (390, 844), (768, 1024), (1440, 1000)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_phase5d6_research_trail_responsive_screens(
    driver, wait, base_url, artifacts_dir, width: int, height: int, theme: str
):
    mobile = width <= 600
    set_viewport(driver, width, height, mobile)
    index = ([320, 390, 768, 1440].index(width) * 2 + (0 if theme == "light" else 1)) % len(SCREENSHOT_TRAILS)
    trail_key, _screen_theme = SCREENSHOT_TRAILS[index]
    query, title, steps = TRAILS[trail_key]
    _open_research_trails_library(driver, wait, base_url)
    _theme(driver, theme)
    wait.until(lambda page: page.execute_script("return document.documentElement.dataset.theme;") == theme)
    _search_and_open_trail(driver, wait, query, title, steps)
    assert driver.execute_script("return document.documentElement.dataset.theme;") == theme
    assert driver.execute_script("return matchMedia('(max-width: 600px)').matches;") is mobile
    layout = driver.execute_script(
        "const reader = document.querySelector('.research-trail-reader');"
        "const bounds = reader.getBoundingClientRect();"
        "const step = document.querySelector('.research-trail-step-link').getBoundingClientRect();"
        "const previous = document.querySelector('.research-trail-previous').getBoundingClientRect();"
        "return {left: bounds.left, right: bounds.right, width: innerWidth,"
        "scrollWidth: document.documentElement.scrollWidth, stepHeight: step.height, previousHeight: previous.height};"
    )
    assert layout["left"] >= -1 and layout["right"] <= layout["width"] + 1, layout
    assert layout["scrollWidth"] <= layout["width"], layout
    assert layout["stepHeight"] >= 44 and layout["previousHeight"] >= 44, layout
    _capture(driver, artifacts_dir, f"trail-reader-{trail_key}-{width}-{theme}.png")

    # Focus indicators and keyboard navigation remain available at every size.
    first_step = driver.find_element(By.CSS_SELECTOR, ".research-trail-step-link")
    driver.execute_script("arguments[0].focus();", first_step)
    assert driver.switch_to.active_element == first_step
    first_step.send_keys(Keys.TAB)
    assert driver.switch_to.active_element.get_attribute("aria-label") is not None
