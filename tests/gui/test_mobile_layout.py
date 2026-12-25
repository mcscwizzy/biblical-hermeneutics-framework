from __future__ import annotations

import json
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .pages import BibleReaderPage, HomePage, WorkspacePage


pytestmark = [pytest.mark.gui]


def _set_mobile_viewport(driver):
    driver.set_window_size(390, 844)


def _scroll_to_center(driver, element):
    driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", element)


def _hidden_or_absent(driver, selector: str) -> bool:
    elements = driver.find_elements(By.CSS_SELECTOR, selector)
    return not elements or not elements[0].is_displayed()



def test_mobile_branding_and_header_controls_are_compact(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    assert driver.title == "PLAISIO · Scripture in context"
    title = driver.find_element(By.CSS_SELECTOR, '[data-testid="app-title"]')
    assert title.text == "PLAISIO"
    assert "BHF ASV Reader" not in driver.find_element(By.TAG_NAME, "body").text
    subtitle = driver.find_element(By.CSS_SELECTOR, '[data-testid="app-subtitle"]')
    assert not subtitle.is_displayed()
    assert subtitle.get_attribute("textContent").strip() == "Scripture in context."
    assert _hidden_or_absent(driver, '[data-testid="desktop-reader-controls-trigger"]')
    assert _hidden_or_absent(driver, '[data-testid="theme-toggle"]')
    assert _hidden_or_absent(driver, '[data-testid="reader-mode-toggle"]')
    assert _hidden_or_absent(driver, '[data-testid="workspace-expand-toggle"]')
    assert _hidden_or_absent(driver, '[data-testid="workspace-drawer-toggle"]')
    header_height = driver.execute_script(
        "return document.querySelector('[data-testid=\"app-header\"]').getBoundingClientRect().height;"
    )
    assert header_height <= 32


def test_mobile_reader_controls_are_compact_and_search_clear_is_contextual(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    layout = driver.execute_script(
        """
        const book = document.querySelector('[data-testid="book-select"]').getBoundingClientRect();
        const chapter = document.querySelector('[data-testid="chapter-input"]').getBoundingClientRect();
        const selector = document.querySelector('[data-reader-passage-selector]').getBoundingClientRect();
        return {
          bookTop: book.top,
          chapterTop: chapter.top,
          bookLeft: book.left,
          chapterLeft: chapter.left,
          bookRight: book.right,
          chapterRight: chapter.right,
          selectorLeft: selector.left,
          selectorRight: selector.right,
          scrollWidth: document.documentElement.scrollWidth,
          clientWidth: document.documentElement.clientWidth
        };
        """
    )
    assert abs(layout["bookTop"] - layout["chapterTop"]) <= 4
    assert layout["bookLeft"] < layout["chapterLeft"]
    assert layout["selectorLeft"] <= layout["bookLeft"]
    assert layout["chapterRight"] <= layout["selectorRight"]
    assert layout["bookRight"] <= layout["clientWidth"]
    assert layout["chapterRight"] <= layout["clientWidth"]
    assert layout["scrollWidth"] <= layout["clientWidth"]

    search_input = driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-input"]')
    clear_button = driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-clear"]')
    assert search_input.get_attribute("placeholder") == "Search Scripture or enter John 3:16"
    assert not search_input.is_displayed()
    assert not clear_button.is_displayed()
    assert _hidden_or_absent(driver, '[data-testid="translation-import-button"]')
    assert _hidden_or_absent(driver, '[data-reader-tabs-panel]')

    search_toggle = driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-search-toggle"]')
    assert search_toggle.is_displayed()
    search_toggle.click()
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-input"]').is_displayed())
    assert search_toggle.get_attribute("aria-expanded") == "true"

    search_input = driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-input"]')
    clear_button = driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-clear"]')
    search_input.send_keys("beginning")
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-testid="bible-search-clear"]').is_displayed())


def test_mobile_tabs_and_recent_passages_live_in_an_expandable_panel(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    tabs_toggle = driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-tabs-toggle"]')
    assert tabs_toggle.is_displayed()
    assert tabs_toggle.get_attribute("aria-expanded") == "false"
    assert _hidden_or_absent(driver, '[data-reader-tabs-panel]')

    tabs_toggle.click()
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, "[data-reader-tabs-panel]").is_displayed())
    assert tabs_toggle.get_attribute("aria-expanded") == "true"
    panel = driver.find_element(By.CSS_SELECTOR, "[data-reader-tabs-panel]")
    assert panel.find_element(By.CSS_SELECTOR, '[data-testid="reader-new-tab"]').is_displayed()
    assert panel.find_element(By.CSS_SELECTOR, '.reader-tabs [data-reader-tab-select]').is_displayed()

    panel.find_element(By.CSS_SELECTOR, '[data-reader-tabs-close]').click()
    wait.until(lambda _driver: not _driver.find_element(By.CSS_SELECTOR, "[data-reader-tabs-panel]").is_displayed())
    assert tabs_toggle.get_attribute("aria-expanded") == "false"


def test_mobile_reader_settings_sheet_controls_existing_state(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    trigger = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="reader-controls-trigger"]')))
    assert trigger.is_displayed()
    trigger.click()
    sheet = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-controls-sheet[open]")))
    assert "Settings" in sheet.text
    assert "Appearance" in sheet.text
    assert "Reader mode" in sheet.text
    assert "Expand workspace" not in sheet.text

    sheet.find_element(By.CSS_SELECTOR, '[data-testid="mobile-theme-toggle"]').click()
    wait.until(lambda _driver: _driver.execute_script("return document.documentElement.dataset.theme") == "dark")
    wait.until(lambda _driver: not _driver.find_element(By.ID, "reader-controls-sheet").is_displayed())
    assert driver.execute_script("return document.activeElement === arguments[0];", trigger)

    trigger.click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-controls-sheet[open]")))
    driver.find_element(By.CSS_SELECTOR, '[data-testid="mobile-reader-mode-toggle"]').click()
    wait.until(lambda _driver: "reader-mode" in _driver.find_element(By.TAG_NAME, "body").get_attribute("class"))
    driver.find_element(By.TAG_NAME, "body").send_keys("\ue00c")
    wait.until(lambda _driver: "reader-mode" not in _driver.find_element(By.TAG_NAME, "body").get_attribute("class"))


@pytest.mark.parametrize("width", [320, 390])
def test_reader_settings_sheet_does_not_scroll_horizontally(driver, wait, base_url, width):
    driver.set_window_size(width, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()

    wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="reader-controls-trigger"]'))).click()
    sheet = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-controls-sheet[open]")))
    sheet.find_element(By.CSS_SELECTOR, ".vault-sync-details summary").click()

    widths = driver.execute_script(
        """
        return [
          arguments[0],
          arguments[0].querySelector(".reader-controls-sheet-panel"),
          arguments[0].querySelector(".reader-settings-list"),
          ...arguments[0].querySelectorAll(".reader-settings-group, .offline-readiness-details")
        ].map((element) => ({
          className: element.className,
          clientWidth: element.clientWidth,
          scrollWidth: element.scrollWidth,
          widestChild: Array.from(element.querySelectorAll('*'))
            .map((child) => ({className: child.className, scrollWidth: child.scrollWidth, clientWidth: child.clientWidth}))
            .sort((a, b) => (b.scrollWidth - b.clientWidth) - (a.scrollWidth - a.clientWidth))[0]
        }));
        """,
        sheet,
    )

    overflowing = [item for item in widths if item["scrollWidth"] > item["clientWidth"]]
    assert not overflowing, overflowing


def test_mobile_passage_heading_updates_with_translation_badge(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = BibleReaderPage(driver, wait, base_url)
    selected_translation = page.current_translation_abbreviation()

    def active_heading():
        return driver.execute_script(
            "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() || '';"
        )

    wait.until(lambda _driver: active_heading() == "John 1")
    assert not driver.find_element(By.CSS_SELECTOR, ".reader-chapter-header").is_displayed()
    assert not driver.find_element(By.CSS_SELECTOR, ".reader-translation-badge").is_displayed()
    assert page.current_translation_abbreviation() == selected_translation

    page.select_book("Genesis")
    wait.until(lambda _driver: active_heading() == "Genesis 1")
    page.set_chapter(2)
    wait.until(lambda _driver: active_heading() == "Genesis 2")
    assert page.current_translation_abbreviation() == selected_translation


@pytest.mark.parametrize(
    ("width", "height", "is_phone"),
    [
        (320, 740, True),
        (375, 812, True),
        (390, 844, True),
        (430, 932, True),
        (768, 1024, False),
        (1024, 900, False),
        (1366, 900, False),
        (1440, 1000, False),
    ],
)
def test_reader_responsive_widths_do_not_overflow(driver, wait, base_url, width, height, is_phone):
    driver.set_window_size(width, height)
    HomePage(driver, wait, base_url).open().wait_loaded()

    metrics = driver.execute_script(
        """
        const book = document.querySelector('[data-testid="book-select"]').getBoundingClientRect();
        const chapter = document.querySelector('[data-testid="chapter-input"]').getBoundingClientRect();
        const verse = document.querySelector('#chapter-reader [data-verse="1"]').getBoundingClientRect();
        const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
        const header = document.querySelector('[data-testid="app-header"]').getBoundingClientRect();
        const toolbar = document.querySelector('.reader-toolbar').getBoundingClientRect();
        const controls = Array.from(document.querySelectorAll(
          '[data-testid="book-select"], [data-testid="chapter-input"], [data-testid="translation-select"], '
          + '[data-prev-chapter], [data-next-chapter], [data-testid="reader-search-toggle"], '
          + '[data-testid="reader-appearance-toggle"], [data-testid="reader-tabs-toggle"]'
        )).map((element) => ({
          testId: element.dataset.testid || (element.hasAttribute('data-prev-chapter') ? 'prev-chapter' : element.hasAttribute('data-next-chapter') ? 'next-chapter' : element.tagName),
          className: element.className,
          width: element.getBoundingClientRect().width,
          height: element.getBoundingClientRect().height,
          visible: element.getClientRects().length > 0,
        }));
        return {
          scrollWidth: document.documentElement.scrollWidth,
          clientWidth: document.documentElement.clientWidth,
          bookTop: book.top,
          chapterTop: chapter.top,
          bookLeft: book.left,
          chapterLeft: chapter.left,
          verseTop: verse.top,
          dockTop: dock.top,
          chromeHeight: header.height + toolbar.height,
          controls,
          viewportHeight: window.innerHeight
        };
        """
    )
    assert metrics["scrollWidth"] <= metrics["clientWidth"]
    assert metrics["dockTop"] >= 0

    if is_phone:
        assert 100 <= metrics["chromeHeight"] <= 122
        assert abs(metrics["bookTop"] - metrics["chapterTop"]) <= 4
        assert metrics["bookLeft"] < metrics["chapterLeft"]
        assert metrics["verseTop"] < metrics["viewportHeight"]
        for control in metrics["controls"]:
            assert control["visible"], control
            assert control["width"] >= 44, control
            assert control["height"] >= 44, control
        assert _hidden_or_absent(driver, '[data-testid="translation-import-button"]')
        assert _hidden_or_absent(driver, '[data-testid="desktop-reader-controls-trigger"]')
        assert _hidden_or_absent(driver, '[data-testid="theme-toggle"]')
        assert driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-controls-trigger"]').is_displayed()
    else:
        assert _hidden_or_absent(driver, '[data-testid="desktop-reader-controls-trigger"]')
        assert driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-controls-trigger"]').is_displayed()


def test_mobile_scroll_aware_toolbar_hides_reveals_and_honors_locks(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '#chapter-reader [data-verse="1"]')))

    scroll_height = driver.execute_script("return document.documentElement.scrollHeight;")
    assert scroll_height > 1400

    driver.execute_script("window.scrollTo(0, 700);")
    wait.until(lambda _driver: _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))
    assert driver.find_element(By.CSS_SELECTOR, "[data-app-dock]").is_displayed()

    driver.execute_script("window.scrollBy(0, -90);")
    wait.until(lambda _driver: not _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))

    search_toggle = driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-search-toggle"]')
    driver.execute_script("arguments[0].click();", search_toggle)
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-reader-search-panel].is-open")))
    driver.execute_script("window.scrollTo(0, 1000);")
    time.sleep(0.25)
    assert not driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    )
    driver.execute_script("arguments[0].click();", search_toggle)
    wait.until(lambda _driver: not _driver.find_element(By.CSS_SELECTOR, "[data-reader-search-panel]").is_displayed())

    book = driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')
    driver.execute_script("arguments[0].focus();", book)
    driver.execute_script("window.scrollTo(0, 1100);")
    time.sleep(0.25)
    assert not driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    )
    driver.execute_script("document.activeElement && document.activeElement.blur();")
    driver.execute_script("window.scrollTo(0, 1250);")
    wait.until(lambda _driver: _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))

    driver.execute_script("window.scrollTo(0, 0);")
    wait.until(lambda _driver: not _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))

    driver.execute_cdp_cmd(
        "Emulation.setEmulatedMedia",
        {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]},
    )
    try:
        duration = driver.execute_script(
            "return getComputedStyle(document.querySelector('.reader-toolbar')).transitionDuration;"
        )
        assert duration in ("0s", "0ms")
    finally:
        driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"features": []})


def test_mobile_reading_appearance_persists_preserves_position_and_resets(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '#chapter-reader [data-verse="1"]')))

    driver.execute_script("window.scrollTo(0, 380);")
    wait.until(lambda _driver: _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))
    driver.execute_script("window.scrollBy(0, -30);")
    wait.until(lambda _driver: not _driver.execute_script(
        "return document.body.classList.contains('reader-mobile-chrome-hidden');"
    ))
    time.sleep(0.25)
    anchor = driver.execute_script(
        """
        const line = window.innerHeight / 2;
        const verses = Array.from(document.querySelectorAll('#chapter-reader .reader-pane.is-active [data-verse]'));
        const verse = verses.find((candidate) => {
          const rect = candidate.getBoundingClientRect();
          return rect.top <= line && rect.bottom >= line;
        });
        if (!verse) return null;
        const rect = verse.getBoundingClientRect();
        return {verse: verse.dataset.verse, ratio: (line - rect.top) / rect.height};
        """
    )
    assert anchor

    driver.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-toggle"]').click()
    dialog = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-appearance-dialog[open]")))
    assert "Reading appearance" in dialog.text
    assert "Classic Serif" in dialog.text and "Traditional Serif" in dialog.text
    assert "Modern Sans Serif" in dialog.text and "System" in dialog.text
    brand_font_before = driver.execute_script(
        "return getComputedStyle(document.querySelector('[data-testid=\"app-title\"]')).fontFamily;"
    )

    dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-font-modern-sans"]').click()
    font_size = dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-font-size"]')
    driver.execute_script(
        "arguments[0].value = '21'; arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
        font_size,
    )
    line_height = dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-line-height"]')
    driver.execute_script(
        "arguments[0].value = '2'; arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
        line_height,
    )
    wait.until(lambda _driver: _driver.execute_script(
        "return parseFloat(getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text')).fontSize) === 21;"
    ))

    typography = driver.execute_script(
        """
        const chapter = getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text'));
        const preview = getComputedStyle(document.querySelector('[data-reader-appearance-preview]'));
        const brand = getComputedStyle(document.querySelector('[data-testid="app-title"]'));
        return {
          fontFamily: chapter.fontFamily,
          fontSize: parseFloat(chapter.fontSize),
          lineHeight: parseFloat(chapter.lineHeight),
          previewFontSize: parseFloat(preview.fontSize),
          previewFontFamily: preview.fontFamily,
          brandFontFamily: brand.fontFamily,
        };
        """
    )
    assert "Avenir" in typography["fontFamily"]
    assert typography["fontSize"] == 21
    assert typography["lineHeight"] == 42
    assert typography["previewFontSize"] == 21
    assert typography["previewFontFamily"] == typography["fontFamily"]
    assert typography["brandFontFamily"] == brand_font_before

    stored = json.loads(driver.execute_script("return localStorage.getItem('bhf-reader-appearance');"))
    assert stored == {"font": "modern-sans", "fontSize": 21, "lineHeight": 2}

    preserved = driver.execute_script(
        """
        const line = window.innerHeight / 2;
        const verse = document.querySelector(`#chapter-reader .reader-pane.is-active [data-verse="${arguments[0]}"]`);
        if (!verse) return null;
        const rect = verse.getBoundingClientRect();
        return {visible: rect.top <= line && rect.bottom >= line, ratio: (line - rect.top) / rect.height};
        """,
        anchor["verse"],
    )
    assert preserved and preserved["visible"]
    assert abs(preserved["ratio"] - anchor["ratio"]) <= 0.15

    dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-done"]').click()
    wait.until(lambda _driver: not _driver.find_element(By.CSS_SELECTOR, "#reader-appearance-dialog").is_displayed())

    driver.refresh()
    HomePage(driver, wait, base_url).wait_loaded()
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '#chapter-reader [data-verse="1"]')))
    wait.until(lambda _driver: _driver.execute_script(
        "return parseFloat(getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text')).fontSize) === 21;"
    ))
    assert "Avenir" in driver.execute_script(
        "return getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text')).fontFamily;"
    )

    wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="reader-controls-trigger"]'))).click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-controls-sheet[open]")))
    driver.find_element(By.CSS_SELECTOR, '[data-testid="mobile-reader-appearance"]').click()
    dialog = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#reader-appearance-dialog[open]")))
    wait.until(lambda _driver: not _driver.find_element(By.ID, "reader-controls-sheet").is_displayed())
    assert dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-font-size"]').get_attribute("value") == "21"

    dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-reset"]').click()
    wait.until(lambda _driver: _driver.execute_script(
        "return parseFloat(getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text')).fontSize) === 18;"
    ))
    assert driver.execute_script("return localStorage.getItem('bhf-reader-appearance');") is None
    reset_state = driver.execute_script(
        """
        return {
          classic: document.querySelector('[data-testid="reader-appearance-font-classic-serif"]').checked,
          size: document.querySelector('[data-testid="reader-appearance-font-size"]').value,
          lineHeight: document.querySelector('[data-testid="reader-appearance-line-height"]').value,
          chapterLineHeight: parseFloat(getComputedStyle(document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text')).lineHeight),
        };
        """
    )
    assert reset_state["classic"] is True
    assert reset_state["size"] == "18"
    assert abs(float(reset_state["lineHeight"]) - 1.8) < 0.001
    assert abs(reset_state["chapterLineHeight"] - 32.4) < 0.2

    dialog.find_element(By.CSS_SELECTOR, '[data-testid="reader-appearance-done"]').click()
    wait.until(lambda _driver: not _driver.find_element(By.CSS_SELECTOR, "#reader-appearance-dialog").is_displayed())
    wait.until(lambda _driver: _driver.execute_script(
        "return document.activeElement?.dataset?.testid === 'reader-appearance-toggle';"
    ))


def test_app_dock_hides_at_page_bottom_on_mobile(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '#chapter-reader [data-verse="1"]')))

    driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
    wait.until(lambda _driver: _driver.execute_script("return document.body.classList.contains('app-dock-hidden-at-bottom')"))
    wait.until(
        lambda _driver: _driver.execute_script(
            """
            const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
            return dock.top >= window.innerHeight - 1;
            """
        )
    )

    bottom_metrics = driver.execute_script(
        """
        const dock = document.querySelector('[data-app-dock]');
        const dockRect = dock.getBoundingClientRect();
        const verses = Array.from(document.querySelectorAll('#chapter-reader [data-verse]'));
        const lastVerse = verses[verses.length - 1].getBoundingClientRect();
        return {
          dockTop: dockRect.top,
          dockHidden: dock.getAttribute('aria-hidden'),
          dockInert: dock.hasAttribute('inert'),
          lastVerseBottom: lastVerse.bottom,
          viewportHeight: window.innerHeight
        };
        """
    )
    assert bottom_metrics["dockTop"] >= bottom_metrics["viewportHeight"] - 1
    assert bottom_metrics["dockHidden"] == "true"
    assert bottom_metrics["dockInert"] is True
    assert bottom_metrics["lastVerseBottom"] < bottom_metrics["viewportHeight"]

    driver.execute_script("window.scrollTo(0, 0);")
    wait.until(lambda _driver: not _driver.execute_script("return document.body.classList.contains('app-dock-hidden-at-bottom')"))
    wait.until(
        lambda _driver: _driver.execute_script(
            """
            const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
            return dock.bottom <= window.innerHeight + 1;
            """
        )
    )


def test_app_dock_switches_between_bible_and_explore_on_mobile(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    page = WorkspacePage(driver, wait, base_url)
    assert page.find('[data-testid="app-dock-bible"]').is_displayed()

    page.open_app_section("explore")
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    assert page.find("#study-panel").is_displayed()
    assert page.find("[data-companion-overview]").is_displayed()

    page.open_app_section("bible")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "bible")
    wait.until(lambda _driver: not _driver.find_element(By.ID, "study-panel").is_displayed())


@pytest.mark.parametrize(("width", "height"), [(280, 640), (390, 844), (1440, 1000)])
def test_app_dock_uses_labeled_groups(driver, wait, base_url, width, height):
    driver.set_window_size(width, height)
    HomePage(driver, wait, base_url).open().wait_loaded()

    dock = driver.find_element(By.CSS_SELECTOR, "[data-app-dock]")
    note_button = dock.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-notes"]')
    metrics = driver.execute_script(
        """
        const dock = arguments[0].getBoundingClientRect();
        const button = arguments[1].getBoundingClientRect();
        return { dockHeight: dock.height, buttonWidth: button.width };
        """,
        dock,
        note_button,
    )

    assert note_button.get_attribute("aria-label") == "My Study"
    assert note_button.find_element(By.CSS_SELECTOR, "svg.app-dock-icon").is_displayed()
    assert note_button.text == "My Study"
    assert metrics["dockHeight"] <= 78
    assert metrics["buttonWidth"] > 42
    visible_labels = driver.execute_script(
        """
        return Array.from(arguments[0].querySelectorAll('.app-dock-item, .app-dock-utility'))
          .filter((item) => item.getClientRects().length)
          .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left)
          .map((item) => item.querySelector('.app-dock-label')?.textContent.trim());
        """,
        dock,
    )
    assert visible_labels == ["Bible", "My Study", "Explore", "More"]

    if width < 900:
        scroll_metrics = driver.execute_script(
            """
            const dock = arguments[0];
            dock.scrollLeft = dock.scrollWidth;
            return {
              clientWidth: dock.clientWidth,
              scrollLeft: dock.scrollLeft,
              scrollWidth: dock.scrollWidth,
            };
            """,
            dock,
        )
        assert scroll_metrics["scrollWidth"] <= scroll_metrics["clientWidth"]
        assert scroll_metrics["scrollLeft"] == 0


def test_my_study_remembers_group_subtabs_on_mobile(driver, wait, base_url):
    _set_mobile_viewport(driver)
    HomePage(driver, wait, base_url).open().wait_loaded()

    page = WorkspacePage(driver, wait, base_url)
    tab_bar = lambda: driver.find_element(By.CSS_SELECTOR, "[data-workspace-tab-bar]")

    page.open_app_section("notes")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "notes")
    wait.until(lambda _driver: tab_bar().is_displayed())
    page.open_tab("highlights")
    page.open_app_section("bible")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "bible")
    page.open_app_section("notes")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "notes")
    page.assert_tab_visible("highlights")
    page.open_tab("notes")
    page.open_app_section("bible")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "bible")
    page.open_app_section("notes")
    page.assert_tab_visible("notes")

    page.open_tab("saved")
    page.assert_tab_visible("saved")
    page.open_app_section("bible")
    wait.until(lambda _driver: _driver.execute_script("return document.body.dataset.appSection") == "bible")
    page.open_app_section("notes")
    page.assert_tab_visible("saved")
