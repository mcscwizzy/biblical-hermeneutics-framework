from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC


pytestmark = [pytest.mark.gui]


@pytest.mark.parametrize("width,height,mobile", [(1365, 900, False), (390, 844, True)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_local_editorial_preview_collections_render_in_both_themes(
    driver, wait, base_url, artifacts_dir, width, height, mobile, theme
):
    driver.set_window_size(width, height)
    driver.get(f"{base_url}/research/naked-bible/editorial-preview")
    driver.execute_script(
        "localStorage.setItem('bhf-theme', arguments[0]); document.documentElement.dataset.theme = arguments[0];",
        theme,
    )
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-preview-collection='hermeneutical_principles'] .preview-card")))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-preview-collection='general_research'] .preview-card")))
    for summary in driver.find_elements(By.CSS_SELECTOR, ".preview-card > summary"):
        summary.click()
    principles = driver.find_element(By.CSS_SELECTOR, "[data-preview-collection='hermeneutical_principles']")
    general = driver.find_element(By.CSS_SELECTOR, "[data-preview-collection='general_research']")
    assert "Hermeneutical Principles" in principles.text
    assert "root does not settle a word’s meaning" in principles.text
    assert "Prophecy" in principles.text
    assert "Divine and human authorship" in principles.text
    assert "Keener on contemporary miracle reports" in general.text
    assert "unpublished research drafts" in driver.find_element(By.CSS_SELECTOR, ".preview-notice").text
    assert driver.execute_script("return document.documentElement.dataset.theme") == theme
    assert driver.execute_script("return matchMedia('(max-width: 600px)').matches") is mobile
    screenshot = artifacts_dir / f"naked-bible-editorial-preview-{theme}-{width}.png"
    assert driver.save_screenshot(str(screenshot))
