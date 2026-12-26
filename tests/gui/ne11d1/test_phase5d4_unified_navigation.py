from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _theme(driver, name: str) -> None:
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        name,
    )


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
