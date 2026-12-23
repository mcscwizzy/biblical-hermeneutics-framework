from __future__ import annotations

import os
import socket
import threading
import time

import pytest
import requests
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport
from tests.gui.network import gui_test_server_endpoint


VIEWPORTS = [(320, True), (390, True), (768, False), (1440, False)]


@pytest.fixture(scope="module")
def explorer_disabled_base_url(base_url):
    """Serve the same temporary CKL with the Narrative Explorer flag disabled."""

    original_flag = os.environ.get("BHF_NARRATIVE_EXPLORER_ENABLED")
    os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = "0"
    try:
        from bhf_web import app as app_module
        from uvicorn import Config, Server

        app = app_module.create_app()
    finally:
        if original_flag is None:
            os.environ.pop("BHF_NARRATIVE_EXPLORER_ENABLED", None)
        else:
            os.environ["BHF_NARRATIVE_EXPLORER_ENABLED"] = original_flag

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    bind_host, base = gui_test_server_endpoint(port)
    print(f"GUI_TEST_SERVER_BIND={bind_host} URL={base}", flush=True)
    server = Server(Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        access_log=False,
    ))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 45
    while time.time() < deadline:
        try:
            response = requests.get(f"{base}/api/health", timeout=2)
            response.raise_for_status()
            if response.json().get("status") == "ok":
                break
        except requests.RequestException:
            time.sleep(0.25)
    else:
        server.should_exit = True
        thread.join(timeout=10)
        raise RuntimeError("Narrative Explorer disabled test server did not become healthy")

    yield base

    server.should_exit = True
    thread.join(timeout=10)


def test_overview_actions_and_narrative_entry_fit_at_supported_widths_with_explorer_enabled(
    driver, base_url, artifacts_dir
):
    wait = WebDriverWait(driver, 90)
    set_viewport(driver, 320, 844, mobile=True)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    assert driver.execute_script(
        "return window.BHFRuntimeConfig.narrativeExplorerEnabled;"
    ) is True
    _assert_unselected_save_is_disabled(driver)
    _select_jonah_17_and_open_companion(driver, wait, page)

    saved = False
    for width, mobile in VIEWPORTS:
        _set_viewport(driver, width, mobile)
        metrics = _measure_actions(driver, artifacts_dir, width, expected_count=4)
        assert metrics["rowScrollWidth"] <= metrics["rowClientWidth"], metrics
        assert metrics["overviewScrollWidth"] <= metrics["overviewClientWidth"], metrics
        assert metrics["documentScrollWidth"] <= metrics["documentClientWidth"], metrics
        assert metrics["buttons"], metrics
        for button in metrics["buttons"]:
            assert button["insideRow"] and button["insideOverview"] and button["insidePanel"], (width, button)
            assert button["horizontalTextOverflow"] is False, (width, button)
            assert button["verticalTextOverflow"] is False, (width, button)
            assert button["accessibleName"], (width, button)
            assert button["height"] >= (44 if width <= 680 else 38), (width, button)
        save_label = "✓ Passage Saved" if saved else "☆ Save Passage"
        assert metrics["labels"] == [
            "Note", "Highlight", save_label, "Compare Translations"
        ], (width, metrics)
        _assert_keyboard_order(driver, expected_count=4)
        narrative = _measure_narrative_card(driver)
        assert narrative["insideOverview"] and narrative["insidePanel"], (width, narrative)
        assert narrative["horizontalOverflow"] is False, (width, narrative)
        assert narrative["verticalOverflow"] is False, (width, narrative)
        assert narrative["height"] >= (44 if width <= 680 else 38), (width, narrative)
        assert narrative["accessibleName"] == "Open Dig Deeper for the selected passage"

        if width == 320:
            _exercise_note_and_save_actions(driver, wait)
            saved = True

        _open_and_return_to_overview(driver, wait, "narrative_explorer", "companion-narrative-explorer")
        _open_and_return_to_overview(driver, wait, "translation_comparison", "translation_comparison")
        assert driver.execute_script(
            "return window.BHFStudySelection.getState().reference;"
        ) == "Jonah 1:17"


def test_overview_actions_fit_at_supported_widths_with_explorer_disabled(
    driver, explorer_disabled_base_url, artifacts_dir
):
    wait = WebDriverWait(driver, 90)
    set_viewport(driver, 320, 844, mobile=True)
    page = HomePage(driver, wait, explorer_disabled_base_url).open().wait_loaded()
    assert driver.execute_script(
        "return window.BHFRuntimeConfig.narrativeExplorerEnabled;"
    ) is False
    _assert_unselected_save_is_disabled(driver)
    _select_jonah_17_and_open_companion(driver, wait, page)

    for width, mobile in VIEWPORTS:
        _set_viewport(driver, width, mobile)
        metrics = _measure_actions(driver, artifacts_dir, width, expected_count=4, flag="off")
        assert metrics["rowScrollWidth"] <= metrics["rowClientWidth"], metrics
        assert metrics["overviewScrollWidth"] <= metrics["overviewClientWidth"], metrics
        assert metrics["documentScrollWidth"] <= metrics["documentClientWidth"], metrics
        for button in metrics["buttons"]:
            assert button["insideRow"] and button["insideOverview"] and button["insidePanel"], (width, button)
            assert button["horizontalTextOverflow"] is False, (width, button)
            assert button["verticalTextOverflow"] is False, (width, button)
            assert button["accessibleName"], (width, button)
            assert button["height"] >= (44 if width <= 680 else 38), (width, button)
        assert metrics["labels"] == ["Note", "Highlight", "☆ Save Passage", "Compare Translations"], (width, metrics)
        _assert_keyboard_order(driver, expected_count=4)


def _set_viewport(driver, width, mobile):
    set_viewport(driver, width, 844, mobile)
    WebDriverWait(driver, 10).until(
        lambda browser: browser.execute_script("return window.innerWidth") == width
    )


def _assert_unselected_save_is_disabled(driver):
    button = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')
    assert not button.is_enabled()
    assert button.get_attribute("aria-disabled") == "true"
    assert button.get_attribute("aria-label") == "Save Passage unavailable; select a verse or passage"


def _select_jonah_17_and_open_companion(driver, wait, page):
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("Jonah")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === 'Jonah';"
    ))
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("1")
    verse = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="17"] [data-verse-select]',
    ))
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", verse)
    verse.click()
    peek = driver.find_element(By.CSS_SELECTOR, '.companion-peek[data-companion-state-control="study"]')
    if peek.is_displayed():
        page.click('.companion-peek[data-companion-state-control="study"]')
        wait.until(lambda browser: browser.execute_script(
            "const panel=document.querySelector('[data-study-companion]'); "
            "return panel && panel.getAnimations().every(animation => animation.playState !== 'running');"
        ))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.reference === 'Jonah 1:17';"
    ))
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".companion-overview-actions"
    ).is_displayed())
    save = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')
    wait.until(lambda _browser: save.get_attribute("data-save-state") == "not-saved")
    assert save.is_enabled()


def _measure_actions(driver, artifacts_dir, width, expected_count, flag="on"):
    row = driver.find_element(By.CSS_SELECTOR, ".companion-overview-actions")
    driver.execute_script("arguments[0].scrollIntoView({block:'start'});", row)
    assert driver.save_screenshot(str(artifacts_dir / f"ne11d5-actions-{flag}-{width}.png"))
    metrics = driver.execute_script(
        """
        const row = document.querySelector('.companion-overview-actions');
        const overview = row.closest('.companion-overview');
        const panel = row.closest('.study-panel');
        const rect = (element) => {
          const bounds = element.getBoundingClientRect();
          return {left: bounds.left, right: bounds.right, top: bounds.top, bottom: bounds.bottom};
        };
        const rowBounds = rect(row);
        const overviewBounds = rect(overview);
        const panelBounds = rect(panel);
        const overviewLeft = overviewBounds.left + overview.clientLeft;
        const overviewRight = overviewLeft + overview.clientWidth;
        const buttons = [...row.querySelectorAll('button')].filter(button => button.getClientRects().length);
        const measuredButtons = buttons.map(button => {
          const bounds = rect(button);
          return {
            label: button.textContent.trim().replace(/\\s+/g, ' '),
            accessibleName: button.getAttribute('aria-label') || button.textContent.trim(),
            left: bounds.left,
            right: bounds.right,
            top: bounds.top,
            bottom: bounds.bottom,
            height: bounds.bottom - bounds.top,
            insideRow: bounds.left >= rowBounds.left - 0.5 && bounds.right <= rowBounds.right + 0.5,
            insideOverview: bounds.left >= overviewLeft - 0.5 && bounds.right <= overviewRight + 0.5,
            insidePanel: bounds.left >= panelBounds.left - 0.5 && bounds.right <= panelBounds.right + 0.5,
            horizontalTextOverflow: button.scrollWidth > button.clientWidth + 1,
            verticalTextOverflow: button.scrollHeight > button.clientHeight + 1,
          };
        });
        return {
          viewportWidth: innerWidth,
          rowClientWidth: row.clientWidth,
          rowScrollWidth: row.scrollWidth,
          overviewClientWidth: overview.clientWidth,
          overviewScrollWidth: overview.scrollWidth,
          documentClientWidth: document.documentElement.clientWidth,
          documentScrollWidth: document.documentElement.scrollWidth,
          labels: measuredButtons.map(button => button.label),
          buttons: measuredButtons,
          expectedCount: arguments[0],
        };
        """,
        expected_count,
    )
    assert metrics["viewportWidth"] == width, metrics
    assert len(metrics["buttons"]) == expected_count, metrics
    button_bounds = [
        (button["label"], round(button["left"], 1), round(button["right"], 1), round(button["height"], 1))
        for button in metrics["buttons"]
    ]
    print(
        f"NE11D5_ACTION_LAYOUT_{flag}_{width}: "
        f"row={metrics['rowClientWidth']}/{metrics['rowScrollWidth']}px, "
        f"overview={metrics['overviewClientWidth']}/{metrics['overviewScrollWidth']}px, "
        f"document={metrics['documentClientWidth']}/{metrics['documentScrollWidth']}px, "
        f"buttons={button_bounds}",
        flush=True,
    )
    return metrics


def _measure_narrative_card(driver):
    button = driver.find_element(By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", button)
    return driver.execute_script(
        """
        const button = arguments[0];
        const overview = button.closest('.companion-overview');
        const panel = button.closest('.study-panel');
        const bounds = button.getBoundingClientRect();
        const overviewBounds = overview.getBoundingClientRect();
        const panelBounds = panel.getBoundingClientRect();
        const left = overviewBounds.left + overview.clientLeft;
        const right = left + overview.clientWidth;
        return {
          accessibleName: button.getAttribute('aria-label') || button.textContent.trim(),
          height: bounds.height,
          horizontalOverflow: button.scrollWidth > button.clientWidth + 1,
          verticalOverflow: button.scrollHeight > button.clientHeight + 1,
          insideOverview: bounds.left >= left - 0.5 && bounds.right <= right + 0.5,
          insidePanel: bounds.left >= panelBounds.left - 0.5 && bounds.right <= panelBounds.right + 0.5,
        };
        """,
        button,
    )


def _assert_keyboard_order(driver, expected_count):
    buttons = driver.find_element(By.CSS_SELECTOR, ".companion-overview-actions").find_elements(By.CSS_SELECTOR, "button")
    assert len(buttons) == expected_count
    enabled_buttons = [button for button in buttons if button.is_enabled()]
    assert enabled_buttons
    driver.execute_script("arguments[0].focus({preventScroll:true});", enabled_buttons[0])
    ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.TAB).key_up(Keys.SHIFT).perform()
    ActionChains(driver).send_keys(Keys.TAB).perform()
    for index, button in enumerate(enabled_buttons):
        focus = driver.execute_script(
            """
            const button = arguments[0];
            const row = button.closest('.companion-overview-actions');
            const overview = row.closest('.companion-overview');
            const panel = row.closest('.study-panel');
            const bounds = button.getBoundingClientRect();
            const overviewBounds = overview.getBoundingClientRect();
            const panelBounds = panel.getBoundingClientRect();
            const style = getComputedStyle(button);
            const extent = (Number.parseFloat(style.outlineWidth) || 0)
              + Math.max(0, Number.parseFloat(style.outlineOffset) || 0);
            const left = overviewBounds.left + overview.clientLeft;
            const right = left + overview.clientWidth;
            return {
              active: document.activeElement === button,
              visible: button.matches(':focus-visible')
                && style.outlineStyle !== 'none'
                && (Number.parseFloat(style.outlineWidth) || 0) > 0,
              insideOverview: bounds.left - extent >= left - 0.5
                && bounds.right + extent <= right + 0.5,
              insidePanel: bounds.left - extent >= panelBounds.left - 0.5
                && bounds.right + extent <= panelBounds.right + 0.5,
            };
            """,
            button,
        )
        assert focus["active"] and focus["visible"], (index, focus)
        assert focus["insideOverview"] and focus["insidePanel"], (index, focus)
        if index + 1 < len(enabled_buttons):
            ActionChains(driver).send_keys(Keys.TAB).perform()


def _exercise_note_and_save_actions(driver, wait):
    page = HomePage(driver, wait, "")
    selection = "window.BHFStudySelection.getState().reference"
    assert driver.execute_script(f"return {selection};") == "Jonah 1:17"
    page.click('[data-companion-action="note"]')
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'note';"
    ))
    assert driver.execute_script(f"return {selection};") == "Jonah 1:17"
    page.click("[data-companion-back]")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().resource === null;"
    ))

    save = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')
    wait.until(lambda _browser: save.is_enabled())
    page.click('[data-companion-action="save"]')
    wait.until(lambda _browser: save.get_attribute("data-save-state") == "saved")
    assert "Passage Saved" in save.text
    assert not save.is_enabled()
    assert save.get_attribute("aria-disabled") == "true"
    assert driver.execute_script(f"return {selection};") == "Jonah 1:17"


def _open_and_return_to_overview(driver, wait, resource, selector):
    if selector == "translation_comparison":
        trigger_selector = "[data-companion-resource='translation_comparison']"
    else:
        trigger_selector = f"[data-testid='{selector}']"
    trigger = driver.find_element(By.CSS_SELECTOR, trigger_selector)
    HomePage(driver, wait, "").click(trigger_selector)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().resource === arguments[0];", resource
    ))
    HomePage(driver, wait, "").click("[data-companion-back]")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().resource === null"
        " && !document.querySelector('[data-companion-overview]').hidden"
        " && document.activeElement === arguments[0];",
        trigger,
    ))
