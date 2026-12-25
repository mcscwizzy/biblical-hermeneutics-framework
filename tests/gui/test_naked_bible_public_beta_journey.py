from __future__ import annotations

from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]

OBSERVATION_ID = "nbp109-draft-01"
EPISODE_TITLE = "Naked Bible 109: John 10, gods or Men?"
SPEAKER = "Dr. Michael S. Heiser"
EXPLANATION = (
    "Heiser argues that Jesus quotes Psalm 82 in John 10 to defend, rather than retreat from, "
    "his claims about unity with the Father. He reads Psalm 82’s elohim as divine-council beings, "
    "not Israelite judges or elders, and says the human readings depend on importing Exodus 18 or "
    "Sinai into a psalm whose own setting is the divine council. On this reading, Jesus’ quotation "
    "makes sense as an argument about his relation to God."
)
DISCLOSURE = (
    "Public beta research: AI-assisted observation drafted from the episode and not formally "
    "reviewed scholarship. Transcript reuse permission is not verified. Interpretive "
    "qualifications, competing interpretations, and official source links are retained."
)


def _select_john_10_34(driver, wait, page: HomePage) -> None:
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("John")
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("10")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === 'John' "
        "&& String(window.BHFStudySelection.getState().chapter) === '10';"
    ))
    page.click('#chapter-reader .reader-pane.is-active [data-verse="34"] [data-verse-select]')
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().selectedVerses.includes(34) "
        "&& window.BHFStudySelection.getState().reference === 'John 10:34';"
    ))


def _open_passage_overview(driver, wait) -> None:
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _browser: panel.get_attribute("data-companion-state") in {"peek", "study"})
    if panel.get_attribute("data-companion-state") == "peek":
        peek = wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR,
            '.companion-peek[data-companion-state-control="study"]',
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


def _wait_target_clickable(driver, wait, selector: str) -> None:
    wait.until(lambda browser: browser.execute_script(
        """
        const element = document.querySelector(arguments[0]);
        if (!element || !element.isConnected) return false;
        const panel = element.closest('.companion-overview') || document.body;
        if (panel.getAnimations?.().some(animation => animation.playState === 'running')) return false;
        element.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === element || element.contains(hit)));
        """,
        selector,
    ))


@pytest.mark.parametrize(
    "width,height,mobile,label",
    [(1365, 900, False, "desktop"), (390, 844, True, "mobile")],
    ids=["desktop", "mobile"],
)
def test_public_beta_research_journey(
    driver, wait, base_url, artifacts_dir, width, height, mobile, label,
):
    set_viewport(driver, width, height, mobile)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    feedback_links = driver.find_elements(By.CSS_SELECTOR, "[data-app-feedback] a[data-testid^='feedback-']")
    assert len(feedback_links) == 4
    assert all("issues/new?template=" in link.get_attribute("href") for link in feedback_links)
    _select_john_10_34(driver, wait, page)
    _open_passage_overview(driver, wait)

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda browser: browser.execute_script(
        "return !document.querySelector('[data-study-companion]')?.getAnimations?.()"
        ".some(animation => animation.playState === 'running');"
    ))
    heading = wait.until(EC.presence_of_element_located((
        By.CSS_SELECTOR, "#companion-deeper-title",
    )))
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
        heading,
    )
    wait.until(lambda browser: browser.execute_script(
        "return arguments[0].textContent.trim() === 'Dig Deeper';",
        heading,
    ))
    assert heading.text == "Dig Deeper"
    entry_selector = (
        '.companion-discovery-entry[data-companion-resource="naked_bible"]'
        f'[data-companion-detail-id="{OBSERVATION_ID}"]'
    )
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, entry_selector)))
    _wait_target_clickable(driver, wait, entry_selector)
    entry = driver.find_element(By.CSS_SELECTOR, entry_selector)
    normalized_entry = entry.text.lower()
    assert "public beta · ai-assisted · not formally reviewed" in normalized_entry
    assert "heiser argues that jesus quotes psalm 82" in normalized_entry
    assert "transcript reuse permission is not verified" not in normalized_entry
    assert "psalm 82" in normalized_entry

    artifacts = Path(artifacts_dir) / "public-beta-journey"
    artifacts.mkdir(parents=True, exist_ok=True)
    driver.save_screenshot(str(artifacts / f"{label}-dig-deeper.png"))

    _wait_target_clickable(driver, wait, entry_selector)
    driver.find_element(By.CSS_SELECTOR, entry_selector).click()

    host = wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR, "[data-companion-resource-host]",
    )))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .companion-detail-body h3"
    ).text == EPISODE_TITLE)
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host]"
    ).get_attribute("aria-busy") == "false")

    detail_text = host.text
    assert EPISODE_TITLE in detail_text
    assert "Public beta research · AI-assisted · not formally reviewed scholarship" in detail_text
    assert "Public beta disclosure" in detail_text
    assert DISCLOSURE in detail_text
    assert "Observation" in detail_text
    assert EXPLANATION in detail_text
    assert "Speaker" in detail_text
    assert SPEAKER in detail_text
    assert "Episode" in detail_text
    assert "Episode 109" in detail_text
    assert "Source locator" in detail_text
    assert "Official transcript, pp. 4–8" in detail_text
    assert "Evidence classification" in detail_text
    assert "theological interpretation" in detail_text
    assert "Verification status" in detail_text
    assert "Public beta · AI-assisted · not formally reviewed scholarship" in detail_text
    assert "Interpretive qualification" in detail_text
    assert "Heiser's divine-council reading contests the mortal interpretation" in detail_text
    assert "Transcript reuse permission is not verified." in detail_text

    links = host.find_elements(By.CSS_SELECTOR, "a")
    assert [(item.text, item.get_attribute("href")) for item in links] == [
        (
            "Open official episode ↗",
            "https://nakedbiblepodcast.com/podcast/naked-bible-109-john-10-gods-or-men/",
        ),
        (
            "Open official transcript ↗",
            "https://nakedbiblepodcast.com/wp-content/uploads/2016/07/Transcript-109-John-10-gods-or-Men.pdf",
        ),
    ]
    assert all(item.get_attribute("rel") == "noopener noreferrer" for item in links)
    assert all(item.get_attribute("target") == "_blank" for item in links)

    geometry = driver.execute_script(
        """
        const host = document.querySelector('[data-companion-resource-host]');
        const panel = document.querySelector('[data-study-companion]');
        return {
          host: host.getBoundingClientRect().toJSON(),
          panel: panel.getBoundingClientRect().toJSON(),
          viewport: {width: innerWidth, height: innerHeight},
          selected: window.BHFStudySelection.getState().reference,
        };
        """
    )
    assert geometry["selected"] == "John 10:34"
    assert geometry["host"]["left"] >= -1
    assert geometry["host"]["right"] <= geometry["viewport"]["width"] + 1
    assert geometry["host"]["width"] > 0 and geometry["host"]["height"] > 0

    record_button_selector = "[data-discovery-general-record]"
    _wait_target_clickable(driver, wait, record_button_selector)
    record_button = driver.find_element(By.CSS_SELECTOR, record_button_selector)
    assert record_button.text == "Open the full research record"
    record_button.click()
    record_heading = wait.until(EC.presence_of_element_located((
        By.CSS_SELECTOR, "[data-discovery-general-record-heading]",
    )))
    wait.until(lambda browser: browser.execute_script(
        "return arguments[0].textContent.trim() === 'Full research record' "
        "&& document.activeElement === arguments[0];",
        record_heading,
    ))
    geometry = driver.execute_script(
        """
        const heading = document.querySelector('[data-discovery-general-record-heading]');
        const panel = document.querySelector('[data-study-companion]');
        const rect = heading.getBoundingClientRect();
        const host = document.querySelector('[data-companion-resource-host]');
        return {
          heading: rect.toJSON(),
          host: host.getBoundingClientRect().toJSON(),
          panel: panel.getBoundingClientRect().toJSON(),
          viewport: {width: innerWidth, height: innerHeight},
        };
        """
    )
    assert geometry["heading"]["width"] > 0 and geometry["heading"]["height"] > 0
    assert geometry["heading"]["top"] >= geometry["host"]["top"] - 1
    assert geometry["heading"]["bottom"] <= geometry["viewport"]["height"] + 1

    driver.save_screenshot(str(artifacts / f"{label}-research-detail.png"))

    back = driver.find_element(By.CSS_SELECTOR, "[data-companion-back]")
    assert back.is_displayed()
    assert back.get_attribute("aria-label") == "Back to John 10:34 overview"
    back.click()
    wait.until(lambda _browser: "is-resource-detail" not in panel.find_element(
        By.CSS_SELECTOR, ".study-companion"
    ).get_attribute("class"))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-overview]")))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'John 10:34' "
        "&& window.BHFStudySelection.getState().selectedVerses.includes(34);"
    ))
    selected_after_return = driver.find_elements(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="34"].selected',
    )
    assert len(selected_after_return) == 1
    assert driver.find_element(By.CSS_SELECTOR, "#chapter-reader").is_displayed()
    assert driver.execute_script(
        "return window.BHFStudySelection.getState().book === 'John' "
        "&& String(window.BHFStudySelection.getState().chapter) === '10';"
    )
    assert driver.execute_script(
        "return document.querySelector('#companion-deeper-title')?.textContent.trim();"
    ) == "Dig Deeper"
    returned_entry_selector = (
        f'.companion-discovery-entry[data-companion-detail-id="{OBSERVATION_ID}"]'
    )
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, returned_entry_selector)))
    _wait_target_clickable(driver, wait, returned_entry_selector)
    assert driver.find_element(By.CSS_SELECTOR, returned_entry_selector).is_displayed()

    driver.save_screenshot(str(artifacts / f"{label}-returned-to-passage.png"))
