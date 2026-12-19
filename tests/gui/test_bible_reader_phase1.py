from __future__ import annotations

import json
import time

import pytest
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

from tests.gui.pages import BibleReaderPage, HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]

PANE = "#chapter-reader .reader-pane.is-active"


def _state(driver):
    return driver.execute_script("return window.BHFStudySelection?.getState?.() || {};")


def _verse_selector(verse):
    return f'{PANE} [data-verse="{verse}"]'


def _verse_classes(driver, verse):
    return driver.find_element(By.CSS_SELECTOR, _verse_selector(verse)).get_attribute("class") or ""


def _wait_state(driver, wait, **expected):
    def matches(browser):
        state = _state(browser)
        for key, value in expected.items():
            if state.get(key) != value:
                return False
        return True

    wait.until(matches)
    return _state(driver)


def _click_verse_text(driver, verse):
    element = driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(verse)} .verse-text')
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});",
        element,
    )
    element.click()
    return element


def _clear_selection(driver, wait):
    driver.execute_script(
        """
        if (window.getSelection) {
          window.getSelection().removeAllRanges();
          document.dispatchEvent(new Event('selectionchange'));
        }
        """
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        selected = _state(driver).get("selectedVerses") or []
        if not selected:
            return
        _click_verse_text(driver, selected[0])
        time.sleep(0.08)
    raise AssertionError(f"Selection did not clear: {_state(driver)}")


def _dispatch_pointer(
    driver,
    verse,
    event_type,
    *,
    pointer_id=1,
    is_primary=True,
    dx=0,
    dy=0,
    with_click=False,
):
    driver.execute_script(
        """
        const verse = document.querySelector(arguments[0]);
        const target = verse.querySelector('.verse-text') || verse;
        const rect = target.getBoundingClientRect();
        const x = rect.left + Math.min(32, Math.max(8, rect.width / 3));
        const y = rect.top + Math.min(18, Math.max(4, rect.height / 2));
        const event = new PointerEvent(arguments[1], {
          bubbles: true,
          cancelable: true,
          pointerId: arguments[2],
          pointerType: 'touch',
          isPrimary: arguments[3],
          button: 0,
          buttons: arguments[1] === 'pointerup' || arguments[1] === 'pointercancel' ? 0 : 1,
          clientX: x + arguments[4],
          clientY: y + arguments[5],
        });
        if (arguments[1] === 'pointermove' || arguments[1] === 'pointerup' || arguments[1] === 'pointercancel') {
          window.dispatchEvent(event);
        } else {
          target.dispatchEvent(event);
        }
        if (arguments[6]) {
          // Browsers dispatch click synchronously after pointerup in the same task.
          target.dispatchEvent(new MouseEvent('click', {
            bubbles: true,
            cancelable: true,
            detail: 1,
            view: window,
            clientX: x + arguments[4],
            clientY: y + arguments[5],
          }));
        }
        """,
        _verse_selector(verse),
        event_type,
        pointer_id,
        is_primary,
        dx,
        dy,
        with_click,
    )
    if with_click:
        time.sleep(0.08)


def _set_translation(driver, value):
    # Trigger the change event without WebDriver scrolling the toolbar into view,
    # which would change the reading position before the switch is handled.
    driver.execute_script(
        """
        const select = document.querySelector('[data-testid="translation-select"]');
        select.value = arguments[0];
        select.dispatchEvent(new Event('change', {bubbles: true}));
        """,
        value,
    )


def _selected_translation(driver):
    return driver.execute_script(
        "return document.querySelector('[data-testid=\"translation-select\"]').value.toLowerCase();"
    )


def _keyboard_focus_verse_number(driver):
    driver.execute_script(
        """
        if (!document.body.hasAttribute('tabindex')) {
          document.body.setAttribute('tabindex', '-1');
        }
        document.body.focus();
        """
    )
    focused = None
    for _ in range(120):
        ActionChains(driver).send_keys(Keys.TAB).perform()
        info = driver.execute_script(
            """
            const active = document.activeElement;
            return {
              verseNumber: Boolean(active && active.matches('.verse-number')),
              verse: active?.closest?.('[data-verse]')?.dataset?.verse || null,
              focusVisible: Boolean(active && active.matches(':focus-visible')),
              outlineWidth: active ? getComputedStyle(active).outlineWidth : '',
              outlineStyle: active ? getComputedStyle(active).outlineStyle : '',
              outlineColor: active ? getComputedStyle(active).outlineColor : '',
            };
            """
        )
        if info["verseNumber"]:
            focused = info
            break
    assert focused, "Keyboard tabbing did not reach a verse number button"
    assert focused["focusVisible"] is True, focused
    assert focused["outlineStyle"] in ("solid", "auto"), focused
    assert float(focused["outlineWidth"].removesuffix("px")) >= 3, focused
    assert focused["outlineColor"] not in ("rgba(0, 0, 0, 0)", "transparent"), focused
    return focused


def _contrast_ratio(foreground, background):
    def channels(value):
        raw = value[value.find("(") + 1 : value.find(")")].split(",")
        return [float(part.strip().removesuffix("%")) for part in raw[:3]]

    def luminance(value):
        rgb = [channel / 255 for channel in channels(value)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_reader_taps_ranges_gestures_text_selection_keyboard_and_highlights(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script("window.scrollTo(0, 0);")

    # Normal verse text tap and deselection.
    _click_verse_text(driver, 2)
    _wait_state(driver, wait, selectedVerses=[2], reference="John 1:2")
    assert "selected" in _verse_classes(driver, 2)
    _click_verse_text(driver, 2)
    _wait_state(driver, wait, selectedVerses=[])
    assert "selected" not in _verse_classes(driver, 2)

    # Nonconsecutive selection by tapping verse text and verse numbers.
    _click_verse_text(driver, 1)
    _wait_state(driver, wait, selectedVerses=[1])
    for verse in (3, 5):
        driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(verse)} [data-verse-select]').click()
        time.sleep(0.08)
    _wait_state(driver, wait, selectedVerses=[1, 3, 5], reference="John 1:1,3,5")
    assert driver.execute_script(
        "return Array.from(document.querySelectorAll('#chapter-reader .reader-pane.is-active .verse.selected')).map(v => Number(v.dataset.verse));"
    ) == [1, 3, 5]
    driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(3)} [data-verse-select]').click()
    _wait_state(driver, wait, selectedVerses=[1, 5], reference="John 1:1,5")
    _clear_selection(driver, wait)

    # Continuous shift-click range selection.
    driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(2)} [data-verse-select]').click()
    _wait_state(driver, wait, selectedVerses=[2])
    verse_five = driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(5)} [data-verse-select]')
    ActionChains(driver).key_down(Keys.SHIFT).click(verse_five).key_up(Keys.SHIFT).perform()
    _wait_state(driver, wait, selectedVerses=[2, 3, 4, 5], reference="John 1:2-5")
    _clear_selection(driver, wait)

    # A dragged scroll gesture must not toggle the verse under the pointer.
    driver.execute_script(
        "document.querySelector(arguments[0]).scrollIntoView({block: 'center', behavior: 'instant'});",
        _verse_selector(8),
    )
    _dispatch_pointer(driver, 8, "pointerdown")
    _dispatch_pointer(driver, 8, "pointermove", dy=120)
    _dispatch_pointer(driver, 8, "pointerup", dy=120, with_click=True)
    assert _state(driver).get("selectedVerses") == []
    # A fresh tap after the suppressed drag works.
    _click_verse_text(driver, 8)
    _wait_state(driver, wait, selectedVerses=[8])
    _clear_selection(driver, wait)

    # Long press, pointer cancellation, and multi-touch are not verse taps.
    for verse, case in ((9, "long"), (10, "cancel"), (11, "multi")):
        driver.execute_script(
            "document.querySelector(arguments[0]).scrollIntoView({block: 'center', behavior: 'instant'});",
            _verse_selector(verse),
        )
        if case == "long":
            _dispatch_pointer(driver, verse, "pointerdown")
            time.sleep(0.72)
            _dispatch_pointer(driver, verse, "pointerup", with_click=True)
        elif case == "cancel":
            _dispatch_pointer(driver, verse, "pointerdown", pointer_id=4)
            _dispatch_pointer(driver, verse, "pointercancel", pointer_id=4, with_click=True)
        else:
            _dispatch_pointer(driver, verse, "pointerdown", pointer_id=5, is_primary=True)
            _dispatch_pointer(driver, verse, "pointerdown", pointer_id=6, is_primary=False, dx=24)
            _dispatch_pointer(driver, verse, "pointerup", pointer_id=6, is_primary=False, dx=24)
            _dispatch_pointer(driver, verse, "pointerup", pointer_id=5, is_primary=True, with_click=True)
        assert _state(driver).get("selectedVerses") == [], (case, _state(driver))
        _click_verse_text(driver, verse)
        _wait_state(driver, wait, selectedVerses=[verse])
        _clear_selection(driver, wait)

    # Selecting text creates a text-scoped context; the drag ending click must not toggle it away.
    verse_12 = driver.find_element(By.CSS_SELECTOR, f'{_verse_selector(12)} .verse-text')
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
        verse_12,
    )
    driver.execute_script(
        """
        const verse = document.querySelector(arguments[0]);
        const text = verse.querySelector('.verse-text');
        const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT);
        let node = walker.nextNode();
        while (node && !node.textContent.trim()) node = walker.nextNode();
        const range = document.createRange();
        range.setStart(node, 0);
        range.setEnd(node, Math.min(14, node.textContent.length));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        document.dispatchEvent(new Event('selectionchange'));
        """,
        _verse_selector(12),
    )
    wait.until(lambda browser: (browser.execute_script("return window.BHFStudySelection.getState().selectedVerses;") or []) == [12])
    text_state = _state(driver)
    assert text_state.get("selectedText"), text_state
    _dispatch_pointer(driver, 12, "pointerdown")
    _dispatch_pointer(driver, 12, "pointermove", dx=70)
    _dispatch_pointer(driver, 12, "pointerup", dx=70, with_click=True)
    after_drag = _state(driver)
    assert after_drag.get("selectedVerses") == [12], after_drag
    assert after_drag.get("selectedText") == text_state.get("selectedText"), after_drag
    _clear_selection(driver, wait)

    # Keyboard focus and activation keep native detail=0 clicks and show focus.
    focused = _keyboard_focus_verse_number(driver)
    focused_verse = int(focused["verse"])
    assert focused_verse > 0
    ActionChains(driver).send_keys(Keys.ENTER).perform()
    _wait_state(driver, wait, selectedVerses=[focused_verse])
    assert driver.execute_script("return document.activeElement.matches('.verse-number');") is True
    ActionChains(driver).send_keys(Keys.ENTER).perform()
    _wait_state(driver, wait, selectedVerses=[])
    _clear_selection(driver, wait)

    # Highlighted verses still select, and highlight + selection remain distinguishable.
    driver.execute_script(
        "document.querySelector(arguments[0]).scrollIntoView({block: 'center', behavior: 'instant'});",
        _verse_selector(14),
    )
    _click_verse_text(driver, 14)
    _wait_state(driver, wait, selectedVerses=[14])
    highlight_button = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, '[data-passage-action="highlight"]'))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", highlight_button)
    highlight_button.click()
    wait.until(lambda browser: "highlight-yellow" in _verse_classes(browser, 14))
    wait.until(lambda browser: _state(browser).get("selectedVerses") == [])
    try:
        _click_verse_text(driver, 14)
        _wait_state(driver, wait, selectedVerses=[14])
        _click_verse_text(driver, 15)
        _wait_state(driver, wait, selectedVerses=[14, 15], reference="John 1:14-15")
        colors = driver.execute_script(
            """
            const get = (n) => {
              const verse = document.querySelector(`${arguments[0]} [data-verse="${n}"]`);
              const style = getComputedStyle(verse);
              return {
                selected: verse.classList.contains('selected'),
                highlighted: Array.from(verse.classList).filter((name) => name.startsWith('highlight-')),
                background: style.backgroundColor,
                boxShadow: style.boxShadow,
                outlineStyle: style.outlineStyle,
                outlineWidth: style.outlineWidth,
              };
            };
            return {highlighted: get(14), selectedOnly: get(15)};
            """,
            PANE,
        )
        highlighted = colors["highlighted"]
        selected_only = colors["selectedOnly"]
        assert highlighted["selected"] is True
        assert highlighted["highlighted"] == ["highlight-yellow"]
        assert selected_only["selected"] is True
        assert selected_only["highlighted"] == []
        assert highlighted["background"] != selected_only["background"], colors
        assert selected_only["boxShadow"] != "none" or selected_only["outlineStyle"] != "none", colors
        assert highlighted["outlineStyle"] != "none" or highlighted["outlineWidth"] != "0px" or highlighted["boxShadow"] != "none", colors
    finally:
        _clear_selection(driver, wait)


def test_translation_switch_preserves_reading_position_selection_and_tabs(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = BibleReaderPage(driver, wait, base_url)
    page.select_book("Psalms")
    page.set_chapter(119)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
        "&& window.BHFStudySelection?.getState?.().chapter === 119;"
    ))
    wait.until(lambda browser: browser.execute_script(
        "return !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');"
    ))
    _clear_selection(driver, wait)

    # No selection: restore the actual visible reading position, not just the passage.
    driver.execute_script(
        """
        document.querySelector(`#chapter-reader .reader-pane.is-active [data-verse="60"]`)
          .scrollIntoView({block: 'center', behavior: 'instant'});
        """
    )
    time.sleep(0.15)
    pre_anchor = driver.execute_script("return getVisibleReaderVerse();")
    assert pre_anchor and 57 <= pre_anchor <= 63, pre_anchor
    pre_scroll = driver.execute_script(
        "return (window.scrollY || 0) + (document.querySelector('#chapter-reader .reader-pane.is-active').scrollTop || 0);"
    )
    assert pre_scroll > 100

    original_translation = _selected_translation(driver)
    target_translation = "kjv" if original_translation != "kjv" else "asv"
    _set_translation(driver, target_translation)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().translation === arguments[0] "
        "&& document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
        target_translation,
    ))
    time.sleep(0.15)
    post_anchor = driver.execute_script("return getVisibleReaderVerse();")
    assert post_anchor and abs(post_anchor - pre_anchor) <= 1, (pre_anchor, post_anchor)
    position = driver.execute_script(
        """
        const verse = document.querySelector(`#chapter-reader .reader-pane.is-active [data-verse="${arguments[0]}"]`);
        const rect = verse.getBoundingClientRect();
        return {
          scrolled: (window.scrollY || 0) + (document.querySelector('#chapter-reader .reader-pane.is-active').scrollTop || 0),
          top: rect.top,
          bottom: rect.bottom,
          readingLine: window.innerHeight / 2,
        };
        """,
        post_anchor,
    )
    assert position["scrolled"] > 100, position
    assert position["top"] <= position["readingLine"] <= position["bottom"], position
    assert _state(driver).get("selectedVerses") == []

    # Nonconsecutive selection restores the selected passage reference and verse numbers.
    for verse in (10, 12, 15):
        _click_verse_text(driver, verse)
        time.sleep(0.08)
    _wait_state(driver, wait, selectedVerses=[10, 12, 15], reference="Psalms 119:10,12,15")
    # Scroll far away: switching must restore the selected passage anchor, not that unrelated position.
    driver.execute_script(
        "document.querySelector(`#chapter-reader .reader-pane.is-active [data-verse='90']`).scrollIntoView({block: 'center', behavior: 'instant'});"
    )
    time.sleep(0.1)
    _set_translation(driver, original_translation)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().translation === arguments[0] "
        "&& window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '10,12,15' "
        "&& document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
        original_translation,
    ))
    state = _state(driver)
    assert state.get("selectedVerses") == [10, 12, 15]
    assert state.get("reference") == "Psalms 119:10,12,15"
    assert driver.execute_script(
        "return Array.from(document.querySelectorAll('#chapter-reader .reader-pane.is-active .verse.selected')).map(v => Number(v.dataset.verse));"
    ) == [10, 12, 15]
    passage_position = driver.execute_script(
        """
        const rect = document.querySelector('#chapter-reader .reader-pane.is-active [data-verse="10"]').getBoundingClientRect();
        return {top: rect.top, bottom: rect.bottom, readingLine: window.innerHeight / 2};
        """
    )
    assert passage_position["top"] <= passage_position["readingLine"] <= passage_position["bottom"], passage_position

    # A second tab keeps its own passage, selection and translation while tab 1 switches.
    page.new_reading_tab()
    wait.until(lambda browser: len(browser.find_elements(By.CSS_SELECTOR, "[data-reader-tab-select]")) == 2)
    page.set_chapter(118)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 118' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');"
    ))
    _click_verse_text(driver, 3)
    _wait_state(driver, wait, selectedVerses=[3], reference="Psalms 118:3")
    tab_two_translation = _selected_translation(driver)
    tab_two_target = "kjv" if tab_two_translation != "kjv" else "asv"
    _set_translation(driver, tab_two_target)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().translation === arguments[0] "
        "&& window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '3' "
        "&& window.BHFStudySelection?.getState?.().reference === 'Psalms 118:3' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
        tab_two_target,
    ))

    page.select_reader_tab(0)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
        "&& window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '10,12,15' "
        "&& window.BHFStudySelection?.getState?.().reference === 'Psalms 119:10,12,15' "
        "&& document.querySelector('[data-testid=\"translation-select\"]').value === arguments[0];",
        original_translation,
    ))
    assert driver.execute_script(
        "return Array.from(document.querySelectorAll('#chapter-reader .reader-pane.is-active .verse.selected')).map(v => Number(v.dataset.verse));"
    ) == [10, 12, 15]

    page.select_reader_tab(1)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 118' "
        "&& window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '3' "
        "&& document.querySelector('[data-testid=\"translation-select\"]').value === arguments[0];",
        tab_two_target,
    ))


def test_translation_switch_falls_back_when_anchor_verse_is_unavailable(driver, wait, base_url):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()
    page = BibleReaderPage(driver, wait, base_url)
    page.select_book("Psalms")
    page.set_chapter(119)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');"
    ))
    _clear_selection(driver, wait)

    _click_verse_text(driver, 50)
    _wait_state(driver, wait, selectedVerses=[50], reference="Psalms 119:50")
    original_translation = _selected_translation(driver)
    target_translation = "kjv" if original_translation != "kjv" else "asv"

    driver.execute_script(
        """
        const targetTranslation = arguments[0];
        window.__phase1OriginalRequestJson = window.__phase1OriginalRequestJson || window.BHFApi.requestJson;
        window.BHFApi.requestJson = async function(url, options, fallbackMessage) {
          const data = await window.__phase1OriginalRequestJson.call(this, url, options, fallbackMessage);
          if (String(url).includes('/api/bible/Psalms/119?') && String(url).includes('translation=' + targetTranslation)) {
            return {...data, verses: (data.verses || []).filter((verse) => Number(verse.verse) !== 50)};
          }
          return data;
        };
        """,
        target_translation,
    )
    try:
        _set_translation(driver, target_translation)
        wait.until(lambda browser: browser.execute_script(
            "return window.BHFStudySelection?.getState?.().translation === arguments[0] "
            "&& document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
            "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
            "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
            target_translation,
        ))
        time.sleep(0.1)
        state = _state(driver)
        assert state.get("selectedVerses") == [50]
        assert state.get("reference") == "Psalms 119:50"
        assert driver.find_elements(By.CSS_SELECTOR, _verse_selector(50)) == []
        assert driver.find_elements(By.CSS_SELECTOR, f"{PANE} .verse.selected") == []
        fallback_position = driver.execute_script(
            """
            const pane = document.querySelector('#chapter-reader .reader-pane.is-active');
            const nearest = pane.querySelector('[data-verse="49"]');
            const rect = nearest.getBoundingClientRect();
            return {
              visible: getVisibleReaderVerse(),
              scrolled: (window.scrollY || 0) + (pane.scrollTop || 0),
              top: rect.top,
              bottom: rect.bottom,
              readingLine: window.innerHeight / 2,
            };
            """
        )
        assert fallback_position["visible"] == 49, fallback_position
        assert fallback_position["scrolled"] > 100, fallback_position
        assert fallback_position["top"] <= fallback_position["readingLine"] <= fallback_position["bottom"], fallback_position

        driver.execute_script("window.BHFApi.requestJson = window.__phase1OriginalRequestJson;")
        _set_translation(driver, original_translation)
        wait.until(lambda browser: browser.execute_script(
            "return window.BHFStudySelection?.getState?.().translation === arguments[0] "
            "&& window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '50' "
            "&& document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 119' "
            "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
            "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');",
            original_translation,
        ))
        assert driver.execute_script(
            "return Array.from(document.querySelectorAll('#chapter-reader .reader-pane.is-active .verse.selected')).map(v => Number(v.dataset.verse));"
        ) == [50]
    finally:
        driver.execute_script("if (window.__phase1OriginalRequestJson) window.BHFApi.requestJson = window.__phase1OriginalRequestJson;")
        _clear_selection(driver, wait)


def test_reader_stylesheet_loads_in_normal_navigation_and_offline_reload(driver, wait, base_url, artifacts_dir):
    set_viewport(driver, 1440, 1000, False)
    HomePage(driver, wait, base_url).open().wait_loaded()

    def stylesheet_state(browser):
        return browser.execute_script(
            """
            const chapter = document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text');
            const style = chapter ? getComputedStyle(chapter) : null;
            return {
              readerMeasure: getComputedStyle(document.documentElement).getPropertyValue('--reader-measure').trim(),
              readerCssResources: performance.getEntriesByType('resource')
                .map((entry) => entry.name)
                .filter((name) => name.includes('/static/styles/reader.css?v=')),
              fontSize: style ? parseFloat(style.fontSize) : 0,
              lineHeight: style ? parseFloat(style.lineHeight) : 0,
              readerScripts: performance.getEntriesByType('resource')
                .map((entry) => entry.name)
                .filter((name) => name.includes('/static/htmx-lite.js?v=')),
            };
            """
        )

    online = stylesheet_state(driver)
    assert online["readerMeasure"] == "68ch", online
    assert any("v=20261219passagenav1" in name for name in online["readerCssResources"]), online
    assert online["fontSize"] >= 16 and online["lineHeight"] / online["fontSize"] >= 1.7, online
    assert any("v=20261219passagenav1" in name for name in online["readerScripts"]), online

    result = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          if (!('serviceWorker' in navigator)) {
            done('service workers unavailable');
            return;
          }
          await navigator.serviceWorker.ready;
          if (!navigator.serviceWorker.controller) {
            location.reload();
            done('reload');
            return;
          }
          done(true);
        })().catch((error) => done(String(error && error.message || error)));
        """
    )
    if result == "reload":
        HomePage(driver, wait, base_url).wait_loaded()
    elif result is not True:
        pytest.skip(f"Service worker is unavailable: {result}")
    wait.until(lambda browser: browser.execute_script(
        "return Boolean(navigator.serviceWorker && navigator.serviceWorker.controller)"
    ))
    # Let the controlled navigation response populate the static cache.
    driver.refresh()
    HomePage(driver, wait, base_url).wait_loaded()

    driver.execute_cdp_cmd("Network.enable", {})
    driver.execute_cdp_cmd(
        "Network.emulateNetworkConditions",
        {"offline": True, "latency": 0, "downloadThroughput": 0, "uploadThroughput": 0},
    )
    try:
        driver.refresh()
        HomePage(driver, wait, base_url).wait_loaded()
        offline = stylesheet_state(driver)
        assert offline["readerMeasure"] == "68ch", offline
        assert offline["readerCssResources"], offline
        assert any("v=20261219passagenav1" in name for name in offline["readerCssResources"]), offline
        assert any("v=20261219passagenav1" in name for name in offline["readerScripts"]), offline
        assert offline["fontSize"] >= 16 and offline["lineHeight"] / offline["fontSize"] >= 1.7, offline
        screenshot_path = artifacts_dir / "bible-reader-phase1-offline.png"
        driver.save_screenshot(str(screenshot_path))
        assert screenshot_path.exists() and screenshot_path.stat().st_size > 1000
    finally:
        driver.execute_cdp_cmd(
            "Network.emulateNetworkConditions",
            {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1},
        )


VISUAL_CASES = [
    (320, 844, True),
    (390, 844, True),
    (768, 1024, False),
    (1440, 1100, False),
]


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("width,height,mobile", VISUAL_CASES)
def test_reader_visual_acceptance(driver, wait, base_url, artifacts_dir, width, height, mobile, theme):
    set_viewport(driver, width, height, mobile)
    HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script("applyTheme(arguments[0], {persist: false});", theme)
    page = BibleReaderPage(driver, wait, base_url)
    page.select_book("Psalms")
    page.set_chapter(23)
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector('#chapter-reader .reader-pane.is-active h3')?.textContent?.trim() === 'Psalms 23' "
        "&& !document.querySelector('#chapter-reader').getAttribute('aria-busy') "
        "&& !document.querySelector('#chapter-reader .reader-pane.is-active')?.classList?.contains('reader-pane-loading');"
    ))
    _clear_selection(driver, wait)

    try:
        _click_verse_text(driver, 2)
        _wait_state(driver, wait, selectedVerses=[2])
        highlight_button = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, '[data-passage-action="highlight"]'))
        driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", highlight_button)
        highlight_button.click()
        wait.until(lambda browser: "highlight-yellow" in _verse_classes(browser, 2))
        _wait_state(driver, wait, selectedVerses=[])
        _click_verse_text(driver, 2)
        _wait_state(driver, wait, selectedVerses=[2])
        _click_verse_text(driver, 3)
        _wait_state(driver, wait, selectedVerses=[2, 3], reference="Psalms 23:2-3")

        metrics = driver.execute_script(
            """
            const visible = (element) => {
              const rect = element.getBoundingClientRect();
              const style = getComputedStyle(element);
              return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
            };
            const rectInfo = (selector) => {
              const element = document.querySelector(selector);
              if (!element || !visible(element)) return null;
              const rect = element.getBoundingClientRect();
              return {
                left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom,
                width: rect.width, height: rect.height,
                scrollWidth: element.scrollWidth, clientWidth: element.clientWidth,
              };
            };
            const controls = [
              '.reader-toolbar', '#chapter-reader', '.reader-tabs',
              '[data-testid="book-select"]', '[data-testid="chapter-input"]',
              '[data-testid="translation-select"]', '[data-reader-translation-import]',
              '.reader-search input', '[data-passage-action="explore"]',
              '[data-passage-action="highlight"]', '[data-app-dock]',
            ];
            const controlRects = Object.fromEntries(controls.map((selector) => [selector, rectInfo(selector)]));
            const touchSelectors = [
              '[data-testid="book-select"]', '[data-testid="chapter-input"]',
              '[data-testid="translation-select"]', '[data-reader-translation-import]',
              '[data-reader-tab-select]', '[data-reader-tab-close]',
              '.reader-new-tab, [data-testid="reader-new-tab"]',
              '[data-passage-action="explore"]', '[data-passage-action="highlight"]',
            ];
            const touchTargets = touchSelectors.flatMap((selector) => Array.from(document.querySelectorAll(selector)))
              .filter((element) => visible(element) && !element.disabled)
              .map((element) => {
                const rect = element.getBoundingClientRect();
                return {selector: element.dataset.testid || element.dataset.passageAction || element.className || element.tagName, width: rect.width, height: rect.height};
              });
            const chapter = document.querySelector('#chapter-reader .reader-pane.is-active .chapter-text');
            const chapterStyle = getComputedStyle(chapter);
            const chapterRect = chapter.getBoundingClientRect();
            const reference = document.querySelector('[data-passage-action-reference]');
            const referenceStyle = reference ? getComputedStyle(reference) : null;
            const referenceRect = reference ? reference.getBoundingClientRect() : null;
            const effectiveBackground = (element) => {
              let current = element;
              while (current) {
                const background = getComputedStyle(current).backgroundColor;
                const match = background.match(/rgba?\\(([^)]+)\\)/);
                if (match) {
                  const parts = match[1].split(',').map((part) => Number(part.trim()));
                  if (parts.length < 4 || parts[3] > 0.9) return background;
                }
                current = current.parentElement;
              }
              return 'rgb(255, 255, 255)';
            };
            const verseInfo = (verse) => {
              const element = document.querySelector(`#chapter-reader .reader-pane.is-active [data-verse="${verse}"]`);
              const style = getComputedStyle(element);
              return {
                classes: Array.from(element.classList),
                background: style.backgroundColor,
                boxShadow: style.boxShadow,
                outlineStyle: style.outlineStyle,
                outlineWidth: style.outlineWidth,
                outlineColor: style.outlineColor,
              };
            };
            const verseNumber = document.querySelector('#chapter-reader .reader-pane.is-active [data-verse="2"] .verse-number');
            const numberRect = verseNumber.getBoundingClientRect();
            const pseudoStyle = getComputedStyle(verseNumber, '::before');
            const insetTop = Math.abs(parseFloat(pseudoStyle.top) || 0);
            const insetBottom = Math.abs(parseFloat(pseudoStyle.bottom) || 0);
            const insetLeft = Math.abs(parseFloat(pseudoStyle.left) || 0);
            const insetRight = Math.abs(parseFloat(pseudoStyle.right) || 0);
            const dock = document.querySelector('[data-app-dock]');
            const dockVisible = dock ? visible(dock) : false;
            const companionExplore = document.querySelector('[data-passage-action="explore"]');
            return {
              innerWidth: window.innerWidth,
              documentWidth: document.documentElement.scrollWidth,
              bodyWidth: document.body.scrollWidth,
              readerMeasure: getComputedStyle(document.documentElement).getPropertyValue('--reader-measure').trim(),
              readerCssResource: performance.getEntriesByType('resource').some((entry) => entry.name.includes('/static/styles/reader.css')),
              theme: document.documentElement.dataset.theme || 'light',
              controlRects,
              touchTargets,
              chapter: {
                fontSize: parseFloat(chapterStyle.fontSize),
                lineHeight: parseFloat(chapterStyle.lineHeight),
                width: chapterRect.width,
                maxWidth: chapterStyle.maxWidth,
                left: chapterRect.left,
                right: chapterRect.right,
              },
              reference: reference && referenceRect && referenceStyle ? {
                text: reference.textContent.trim(),
                display: referenceStyle.display,
                color: referenceStyle.color,
                background: effectiveBackground(reference),
                fontSize: parseFloat(referenceStyle.fontSize),
                left: referenceRect.left,
                right: referenceRect.right,
                top: referenceRect.top,
                bottom: referenceRect.bottom,
                width: referenceRect.width,
                height: referenceRect.height,
              } : null,
              highlighted: verseInfo(2),
              selectedOnly: verseInfo(3),
              verseNumber: {
                width: numberRect.width,
                height: numberRect.height,
                pseudoContent: pseudoStyle.content,
                effectiveWidth: numberRect.width + insetLeft + insetRight,
                effectiveHeight: numberRect.height + insetTop + insetBottom,
              },
              dockVisible,
              dockButtons: Array.from(document.querySelectorAll('[data-app-dock] button, [data-app-dock] a'))
                .filter((element) => visible(element) && !element.hidden)
                .map((element) => {
                  const style = getComputedStyle(element);
                  return {
                    testid: element.dataset.testid || element.getAttribute('aria-label') || element.tagName,
                    active: element.classList.contains('is-active') || element.getAttribute('aria-pressed') === 'true',
                    color: style.color,
                    background: effectiveBackground(element),
                  };
                }),
              companionActionVisible: Boolean(companionExplore && visible(companionExplore) && !companionExplore.disabled),
              activeStylesheets: document.styleSheets.length,
            };
            """
        )
        assert metrics["theme"] == theme, metrics
        assert metrics["readerMeasure"] == "68ch", metrics
        assert metrics["readerCssResource"] is True, metrics
        assert metrics["activeStylesheets"] >= 1
        assert metrics["documentWidth"] <= metrics["innerWidth"] + 1, metrics
        assert metrics["bodyWidth"] <= metrics["innerWidth"] + 1, metrics

        for selector, rect in metrics["controlRects"].items():
            if rect is None:
                continue
            assert rect["left"] >= -1 and rect["right"] <= width + 1, (selector, rect)
            assert rect["width"] > 0 and rect["height"] > 0, (selector, rect)
            if selector in (".reader-toolbar", ".reader-tabs", "#chapter-reader"):
                assert rect["scrollWidth"] <= rect["clientWidth"] + 2, (selector, rect)

        assert metrics["chapter"]["fontSize"] >= 16.0, metrics["chapter"]
        assert metrics["chapter"]["lineHeight"] / metrics["chapter"]["fontSize"] >= 1.7, metrics["chapter"]
        assert metrics["chapter"]["left"] >= -1 and metrics["chapter"]["right"] <= width + 1, metrics["chapter"]
        if width >= 768:
            assert metrics["chapter"]["width"] <= 760, metrics["chapter"]

        reference = metrics["reference"]
        assert reference, metrics
        assert reference["text"] == "Psalms 23:2-3", reference
        assert reference["width"] > 0 and reference["height"] > 0, reference
        assert reference["left"] >= -1 and reference["right"] <= width + 1, reference
        assert reference["top"] >= -1 and reference["bottom"] <= height + 1, reference
        assert reference["fontSize"] >= 11.5, reference
        contrast = _contrast_ratio(reference["color"], reference["background"])
        assert contrast >= 4.5, (reference, contrast)

        highlighted = metrics["highlighted"]
        selected_only = metrics["selectedOnly"]
        assert "selected" in highlighted["classes"] and "highlight-yellow" in highlighted["classes"], highlighted
        assert "selected" in selected_only["classes"] and "highlight-yellow" not in selected_only["classes"], selected_only
        assert highlighted["background"] != selected_only["background"], metrics
        assert selected_only["boxShadow"] != "none" or selected_only["outlineStyle"] != "none", selected_only
        assert highlighted["outlineStyle"] != "none" or highlighted["outlineWidth"] != "0px" or highlighted["boxShadow"] != "none", highlighted

        verse_number = metrics["verseNumber"]
        assert verse_number["pseudoContent"] not in ("none", "normal"), verse_number
        # Verse numbers keep compact typography with an expanded hit area above WCAG 2.5.8's 24px minimum.
        assert verse_number["effectiveWidth"] >= 24 and verse_number["effectiveHeight"] >= 24, verse_number
        if width <= 430:
            for target in metrics["touchTargets"]:
                assert target["height"] >= 44 and target["width"] >= 44, target
        else:
            for target in metrics["touchTargets"]:
                assert target["height"] >= 34, target

        assert metrics["dockVisible"] is True, metrics
        assert metrics["dockButtons"], metrics
        for button in metrics["dockButtons"]:
            assert _contrast_ratio(button["color"], button["background"]) >= 4.5, button
            if theme == "dark":
                assert _contrast_ratio(button["background"], "rgb(255, 255, 255)") >= 4.5, button
        assert metrics["companionActionVisible"] is True, metrics

        focused = _keyboard_focus_verse_number(driver)
        metrics["focus"] = focused
        screenshot_path = artifacts_dir / f"bible-reader-phase1-{width}-{theme}.png"
        driver.save_screenshot(str(screenshot_path))
        metrics["screenshot"] = str(screenshot_path)
        metrics["browser"] = {
            "name": driver.capabilities.get("browserName"),
            "version": driver.capabilities.get("browserVersion"),
        }
        metrics_path = artifacts_dir / f"bible-reader-phase1-{width}-{theme}.json"
        metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        assert screenshot_path.exists() and screenshot_path.stat().st_size > 1000
    finally:
        _clear_selection(driver, wait)
