from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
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
FEEDBACK_TEMPLATES = {
    "app-bug.yml",
    "scripture-association.yml",
    "source-attribution.yml",
    "research-inaccuracy.yml",
}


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


def _click_button_by_text(driver, wait, selector: str, label: str) -> None:
    def matching_button(browser):
        for element in browser.find_elements(By.CSS_SELECTOR, selector):
            if element.is_displayed() and element.text.strip() == label:
                return element
        return None

    wait.until(lambda browser: matching_button(browser) is not None)
    wait.until(lambda browser: browser.execute_script(
        """
        const buttons = Array.from(document.querySelectorAll(arguments[0]));
        const button = buttons.find(item => item.textContent.trim() === arguments[1]);
        if (!button || !button.isConnected) return false;
        button.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === button || button.contains(hit)));
        """,
        selector,
        label,
    ))
    matching_button(driver).click()


def _assert_feedback_links(driver) -> None:
    links = driver.find_elements(By.CSS_SELECTOR, "[data-app-feedback] a[href*='issues/new?template=']")
    assert len(links) == 4
    templates = set()
    for link in links:
        href = link.get_attribute("href")
        assert "issues/new?template=" in href
        templates.add(parse_qs(urlparse(href).query)["template"][0])
        assert link.get_attribute("target") == "_blank"
        assert link.get_attribute("rel") == "noopener noreferrer"
    assert templates == FEEDBACK_TEMPLATES


def _select_passage(driver, wait, book: str, chapter: int, verse: int) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(str(chapter))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === arguments[0] "
        "&& String(window.BHFStudySelection.getState().chapter) === arguments[1];",
        book,
        str(chapter),
    ))
    verse_selector = f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] [data-verse-select]'
    _wait_target_clickable(driver, wait, verse_selector)
    driver.find_element(By.CSS_SELECTOR, verse_selector).click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(arguments[0]) "
        "&& window.BHFStudySelection.getState().reference === arguments[1];",
        verse,
        f"{book} {chapter}:{verse}",
    ))


def _open_passage_study(driver, wait, book: str, chapter: int, verse: int) -> None:
    _select_passage(driver, wait, book, chapter, verse)
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") in {"peek", "study"})
    if panel.get_attribute("data-companion-state") == "peek":
        selector = '.companion-peek[data-companion-state-control="study"]'
        _wait_target_clickable(driver, wait, selector)
        driver.find_element(By.CSS_SELECTOR, selector).click()
        wait.until(lambda _browser: panel.get_attribute("data-companion-state") == "study")
    wait.until(lambda browser: browser.execute_script(
        "return !document.querySelector('[data-study-companion]')?.getAnimations?.()"
        ".some(animation => animation.playState === 'running');"
    ))
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#companion-deeper-title")))
    wait.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, "#companion-deeper-title"), "Dig Deeper"))


def _open_discovery_detail(driver, wait, entry_selector: str, expected_title: str) -> str:
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, entry_selector)))
    _wait_target_clickable(driver, wait, entry_selector)
    driver.find_element(By.CSS_SELECTOR, entry_selector).click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host]")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .companion-detail-body h3"
    ).text == expected_title)
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).get_attribute("aria-busy") == "false")
    return driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]").text


def _return_to_overview(driver, wait, reference: str) -> None:
    _wait_target_clickable(driver, wait, "[data-companion-back]")
    back = driver.find_element(By.CSS_SELECTOR, "[data-companion-back]")
    assert back.is_displayed()
    back.click()
    wait.until(lambda browser: "is-resource-detail" not in browser.find_element(
        By.CSS_SELECTOR, ".study-companion"
    ).get_attribute("class"))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-overview]")))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === arguments[0];",
        reference,
    ))


def _open_research_library(driver, wait, base_url: str) -> HomePage:
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
    ))
    page.click('[data-companion-deeper] button[data-companion-resource="browse_research"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    return page


@pytest.mark.parametrize("width,height,mobile,label", VIEWPORTS)
def test_community_beta_dig_deeper_labels_and_existing_public_beta_access(
    driver, wait, base_url, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    _assert_feedback_links(driver)
    _open_passage_study(driver, wait, "Genesis", 17, 23)

    review_entry = (
        '.companion-discovery-entry[data-companion-resource="naked_bible"]'
        '[data-companion-detail-id="nbp004-draft-01"]'
    )
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, review_entry)))
    _wait_target_clickable(driver, wait, review_entry)
    review_text = driver.find_element(By.CSS_SELECTOR, review_entry).text.lower()
    assert "community review · ai-assisted · not formally reviewed" in review_text
    assert "disputed association · not formally reviewed" in review_text
    assert "previously withheld from the public beta" in review_text
    assert "transcript reuse permission is not verified" in review_text

    review_detail = _open_discovery_detail(
        driver, wait, review_entry, "Naked Bible 004: Baptism: Contradictions in Creeds Part 3",
    )
    assert "Community review research · AI-assisted · not formally reviewed scholarship" in review_detail
    assert "Review label" in review_detail
    assert "Community review · AI-assisted · not formally reviewed scholarship" in review_detail
    assert "Community review disclosure" in review_detail
    assert "Community review reasons" in review_detail
    assert "Automated source grounding is not confirmed" in review_detail
    assert "Scripture relationship" in review_detail
    assert "Genesis 17:23-27" in review_detail
    assert "disputed" in review_detail.lower()
    assert "not found in transcript" in review_detail.lower()
    assert "Transcript reuse permission is not verified." in review_detail
    _return_to_overview(driver, wait, "Genesis 17:23")

    public_beta_entry = (
        '.companion-discovery-entry[data-companion-resource="naked_bible"]'
        '[data-companion-detail-id="nbp286-draft-01"]'
    )
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, public_beta_entry)))
    _wait_target_clickable(driver, wait, public_beta_entry)
    public_beta_text = driver.find_element(By.CSS_SELECTOR, public_beta_entry).text.lower()
    assert "public beta · ai-assisted · not formally reviewed" in public_beta_text
    assert "community review" not in public_beta_text

    public_beta_detail = _open_discovery_detail(
        driver, wait, public_beta_entry, "Naked Bible 286: Exodus 19",
    )
    assert "Public beta research · AI-assisted · not formally reviewed scholarship" in public_beta_detail
    assert "Public beta disclosure" in public_beta_detail
    assert "Public beta · AI-assisted · not formally reviewed scholarship" in public_beta_detail
    assert "Transcript reuse permission is not verified." in public_beta_detail
    assert "Exodus 19:4-6" in public_beta_detail
    _return_to_overview(driver, wait, "Genesis 17:23")


@pytest.mark.parametrize("width,height,mobile,label", VIEWPORTS)
def test_confirmed_proposed_and_disputed_associations_are_visibly_differentiated(
    driver, wait, base_url, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    HomePage(driver, wait, base_url).open().wait_loaded()
    _open_passage_study(driver, wait, "1 Corinthians", 3, 16)

    entries = {
        "disputed": '.companion-discovery-entry[data-companion-detail-id="nbp069-draft-01"]',
        "proposed": '.companion-discovery-entry[data-companion-detail-id="nbp157-draft-01"]',
        "confirmed": '.companion-discovery-entry[data-companion-detail-id="nbp245-draft-01"]',
    }
    for selector in entries.values():
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
        _wait_target_clickable(driver, wait, selector)
    texts = {
        status: driver.find_element(By.CSS_SELECTOR, selector).text.lower()
        for status, selector in entries.items()
    }
    assert "disputed association · not formally reviewed" in texts["disputed"]
    assert "proposed association" not in texts["disputed"]
    assert "proposed association · literary-theological connection" in texts["proposed"]
    assert "disputed association" not in texts["proposed"]
    assert "confirmed association (automated transcript check) · supporting scripture" in texts["confirmed"]
    assert "disputed association" not in texts["confirmed"]
    assert "proposed association" not in texts["confirmed"]
    assert "community review · ai-assisted · not formally reviewed" in texts["disputed"]
    assert "limit:" in texts["disputed"]

    detail = _open_discovery_detail(
        driver, wait, entries["disputed"], "Naked Bible 69: Leviticus 6-7",
    )
    assert "1 Corinthians 3:16 · explicit cross reference · disputed · " \
        "Disputed association · not found in transcript · not formally reviewed" in detail
    assert "Community review research · AI-assisted · not formally reviewed scholarship" in detail


@pytest.mark.parametrize("width,height,mobile,label", VIEWPORTS)
def test_research_library_review_filter_and_community_beta_trails(
    driver, wait, base_url, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    page = _open_research_library(driver, wait, base_url)
    _click_button_by_text(driver, wait, ".unified-research-collections button", "Community Review")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    wait.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, "[data-research-status]"), "276 matching research records"))
    records = driver.find_elements(By.CSS_SELECTOR, ".unified-research-record")
    assert records
    metas = [item.find_element(By.CSS_SELECTOR, ".unified-research-meta").text for item in records]
    assert all("AI-assisted community review · not formally reviewed scholarship" in meta for meta in metas)
    assert all("AI-assisted public beta" not in meta for meta in metas)
    notices = [item.find_element(By.CSS_SELECTOR, ".unified-research-draft").text for item in records]
    assert all("Community review research · AI-assisted · not formally reviewed scholarship" in notice for notice in notices)
    references = records[0].find_element(By.CSS_SELECTOR, ".unified-research-references").text
    assert "Proposed or interpretive association · not formally reviewed" in references

    page = HomePage(driver, wait, base_url).open().wait_loaded()
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
    ))
    trail_button = wait.until(lambda browser: next((
        item for item in browser.find_elements(By.CSS_SELECTOR, "[data-companion-deeper] button")
        if "Research Trails" in item.text and item.is_displayed()
    ), False))
    wait.until(lambda browser: browser.execute_script(
        """
        const button = arguments[0];
        const panel = document.querySelector('[data-study-companion]');
        if (!panel || panel.getAnimations().some(animation => animation.playState === 'running')) return false;
        button.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === button || button.contains(hit)));
        """,
        trail_button,
    ))
    trail_button.click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".unified-research-library")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".unified-research-library"
    ).get_attribute("aria-busy") == "false")

    form = driver.find_element(By.CSS_SELECTOR, ".unified-research-filters")
    search = form.find_element(By.CSS_SELECTOR, 'input[type="search"]')
    search.clear()
    search.send_keys("Greek Bible")
    form.find_element(By.CSS_SELECTOR, ".unified-research-submit").click()
    wait.until(lambda browser: len(browser.find_elements(
        By.CSS_SELECTOR, ".unified-research-trail-record"
    )) == 1)
    trail_record = driver.find_element(By.CSS_SELECTOR, ".unified-research-trail-record")
    trail_record_text = trail_record.text
    assert "The Greek Bible of the apostles" in trail_record_text
    assert "Community beta · AI-assisted · not formally reviewed scholarship" in trail_record_text
    assert "8 of 8 ordered steps available" in trail_record_text
    trail_record.find_element(By.CSS_SELECTOR, ".unified-research-detail").click()

    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".research-trail-reader")))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".research-trail-reader"
    ).get_attribute("aria-busy") == "false")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "1 of 8")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")
    assert driver.find_element(By.CSS_SELECTOR, ".research-trail-title").text == "The Greek Bible of the apostles"
    meta = driver.find_element(By.CSS_SELECTOR, ".research-trail-meta").text
    assert "8 of 8 available in community beta" in meta
    assert "Community beta · AI-assisted · not formally reviewed scholarship" in meta
    assert "Community beta" in driver.find_element(By.CSS_SELECTOR, ".research-trail-status").text
    step_text = driver.find_element(By.CSS_SELECTOR, ".research-trail-step").text
    assert "Review label: Community review step · AI-assisted · not formally reviewed scholarship" in step_text
    assert "Proposed or interpretive association · not formally reviewed" in step_text
    assert "Community review research · AI-assisted · not formally reviewed scholarship" in step_text
    assert "Community review reasons" in step_text
    deferred = driver.find_element(By.CSS_SELECTOR, ".research-trail-deferred").text
    assert "Deferred steps not linked in this trail" in deferred
    assert "Placeholder · archived content cannot responsibly be exposed pending editorial review" in deferred
    assert len(driver.find_elements(By.CSS_SELECTOR, ".research-trail-step-link")) == 8

    driver.find_element(By.CSS_SELECTOR, ".research-trail-next").click()
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".research-trail-position"
    ).text == "2 of 8")
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".research-trail-step"
    ).get_attribute("aria-busy") == "false")


@pytest.mark.parametrize("width,height,mobile,label", VIEWPORTS)
def test_community_review_catalogue_label_and_feedback_links(
    driver, wait, base_url, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    page = HomePage(driver, wait, base_url)
    page.open_path("/research/naked-bible")
    wait.until(EC.text_to_be_present_in_element((By.ID, "count"), "479 of 479 episodes"))
    _assert_feedback_links(driver)

    search = driver.find_element(By.ID, "search")
    search.send_keys("Contradictions in Creeds Part 3")
    wait.until(EC.text_to_be_present_in_element((By.ID, "count"), "1 of 479 episodes"))
    episode = driver.find_element(By.CSS_SELECTOR, "#episodes li")
    assert "Episode 4: Baptism: Contradictions in Creeds Part 3" in episode.text
    assert "Community review research available · AI-assisted and not formally reviewed scholarship" in episode.text
    assert "Public beta research available" not in episode.text
