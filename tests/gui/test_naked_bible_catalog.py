from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .pages import HomePage


pytestmark = [pytest.mark.gui]


@pytest.mark.parametrize("width,height,mobile", [(1365, 900, False), (390, 844, True)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_naked_bible_catalog_acceptance(driver, wait, base_url, width, height, mobile, theme):
    driver.set_window_size(width, height)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        theme,
    )
    assert driver.execute_script("return document.documentElement.dataset.theme") == theme

    selected_verse = driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"]',
    )
    selected_number = selected_verse.get_attribute("data-verse")
    selected_verse.find_element(By.CSS_SELECTOR, ".verse-text").click()
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    page.click('[data-companion-explore-catalogue] [data-companion-deeper] button[data-companion-resource="browse_research"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")))
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    catalogue_link = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        "//*[contains(@class, 'unified-research-collections')]//button[normalize-space()='Naked Bible episode catalogue']",
    )))
    wait.until(lambda _driver: _driver.execute_script(
        """
        const button = arguments[0];
        const rect = button.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return hit === button || Boolean(hit && button.contains(hit));
        """,
        catalogue_link,
    ))
    catalogue_link.click()

    wait.until(EC.text_to_be_present_in_element((By.ID, "count"), "479 of 479 episodes"))
    assert driver.execute_script("return document.documentElement.dataset.theme") == theme
    assert driver.execute_script("return matchMedia('(max-width: 600px)').matches") is mobile
    search = driver.find_element(By.ID, "search")
    search.send_keys("249")
    wait.until(EC.text_to_be_present_in_element((By.ID, "count"), "1 of 479 episodes"))
    episode = driver.find_element(By.CSS_SELECTOR, "#episodes li")
    assert "Did Israelites View Their Judges as Gods?" in episode.text
    assert "2018-12-02" in episode.text
    assert "Dr. Michael S. Heiser" in episode.text
    assert "Public beta research available · AI-assisted and not formally reviewed scholarship" in episode.text

    source_links = episode.find_elements(By.CSS_SELECTOR, "a")
    assert [(link.text, link.get_attribute("href")) for link in source_links] == [
        (
            "Official episode",
            "https://nakedbiblepodcast.com/podcast/naked-bible-249-did-israelites-view-their-judges-as-gods/",
        ),
        (
            "Official transcript",
            "https://nakedbiblepodcast.com/wp-content/uploads/2018/12/NB-249-Transcript.pdf",
        ),
    ]
    assert source_links[0].get_attribute("rel") == "noopener noreferrer"
    assert source_links[1].get_attribute("rel") == "noopener noreferrer"

    # The catalogue is a distinct page; its return control must restore the
    # exact reader selection that was active before opening the library.
    page.click("#return-scripture")
    wait.until(lambda _driver: _driver.find_elements(By.CSS_SELECTOR, "#chapter-reader [data-verse].selected"))
    assert driver.current_url.rstrip("/") == base_url.rstrip("/")
    selected_after_return = driver.find_elements(By.CSS_SELECTOR, "#chapter-reader [data-verse].selected")
    assert len(selected_after_return) == 1
    assert selected_after_return[0].get_attribute("data-verse") == selected_number
    assert driver.execute_script("return localStorage.getItem('bhf-theme');") == theme

    # The separate catalogue page reads the saved theme directly. The reader
    # shell under BHFTestMode intentionally boots in light mode on a full
    # reload, so reload explicitly instead of depending on bfcache state.
    expected_reader_theme = "light" if driver.execute_script(
        "return Boolean(window.BHFTestMode);"
    ) else theme
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(lambda _driver: _driver.execute_script(
        "return document.documentElement.dataset.theme;"
    ) == expected_reader_theme)
