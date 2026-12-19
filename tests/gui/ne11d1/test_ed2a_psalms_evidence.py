from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.ui import Select

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]


CASES = [
    (
        "Psalm 145 textual witness",
        145,
        [13],
        "psalm-145-nun-verse-witness",
        "archaeology_ancient_history",
        "Psalm 145:13",
        "sanders-11qpsa-1965",
        "Manuscript and text",
        "scholars disagree about how to explain the difference.",
    ),
    (
        "Psalm 44 communal lament",
        44,
        [23],
        "psalm-44-communal-lament-and-book-context",
        "themes_biblical_connections",
        "Psalm 44:1-26",
        "verde-psalms-trauma-2022",
        "Scholarly interpretation",
        "Scholars disagree about this interpretation.",
    ),
]


def _select_passage_verses(driver, wait, book, chapter, verses):
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value(book)
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === arguments[0];",
        book,
    ))
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value(str(chapter))
    wait.until(lambda browser: browser.execute_script(
        "const s=window.BHFStudySelection?.getState?.(); "
        "return s?.book === arguments[0] && s.chapter === Number(arguments[1]);",
        book,
        chapter,
    ))
    for verse in verses:
        element = driver.find_element(
            By.CSS_SELECTOR,
            f'#chapter-reader .reader-pane.is-active [data-verse="{verse}"] [data-verse-select]',
        )
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();",
            element,
        )
    expected = ",".join(str(verse) for verse in verses)
    wait.until(lambda browser: browser.execute_script(
        "const s=window.BHFStudySelection?.getState?.(); "
        "return s?.book === arguments[0] && s.chapter === Number(arguments[1]) "
        "&& s.selectedVerses?.join(',') === arguments[2];",
        book,
        chapter,
        expected,
    ))


@pytest.mark.parametrize(
    ("width", "height", "mobile", "device"),
    [(1440, 1200, False, "desktop"), (390, 844, True, "mobile")],
    ids=["desktop", "mobile"],
)
@pytest.mark.parametrize(
    ("case", "chapter", "verses", "evidence_id", "section_id", "anchor", "source_id", "label", "uncertainty"),
    CASES,
    ids=["psalm145", "psalm44"],
)
def test_psalms_evidence_is_contextual_scoped_traceable_and_readable(
    driver,
    ne11d1_base_url,
    artifacts_dir,
    width,
    height,
    mobile,
    device,
    case,
    chapter,
    verses,
    evidence_id,
    section_id,
    anchor,
    source_id,
    label,
    uncertainty,
):
    set_viewport(driver, width, height, mobile)
    wait = WebDriverWait(driver, 90)
    page = HomePage(driver, wait, ne11d1_base_url).open().wait_loaded()
    _select_passage_verses(driver, wait, "Psalms", chapter, verses)
    peek = driver.find_element(By.CSS_SELECTOR, '.companion-peek[data-companion-state-control="study"]')
    if peek.is_displayed():
        page.click('.companion-peek[data-companion-state-control="study"]')
    wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        ".companion-overview-actions",
    ).is_displayed())
    explorer_button = wait.until(lambda browser: next(
        (button for button in browser.find_elements(
            By.CSS_SELECTOR,
            '[data-testid="companion-narrative-explorer"]',
        ) if button.is_displayed()),
        False,
    ))
    page.click('[data-testid="companion-narrative-explorer"]')
    explorer = wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, ".narrative-explorer"))
    section_card = explorer.find_element(By.CSS_SELECTOR, f'[data-section-id="{section_id}"]')
    assert section_card.is_displayed(), case
    page.click(f'.narrative-explorer [data-section-id="{section_id}"]')

    section = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        f'.narrative-explorer-section[data-section-id="{section_id}"]',
    ))
    projected_id = f"ckl:psalms#evidence:{evidence_id}"
    selector = f'button[data-narrative-focus-id="item:{projected_id}"]'
    evidence_button = wait.until(lambda browser: next(
        (item for item in browser.find_elements(By.CSS_SELECTOR, selector) if item.is_displayed()),
        False,
    ))
    record = evidence_button.find_element(
        By.XPATH,
        "./ancestor::article[contains(@class, 'narrative-explorer-item')]",
    )
    item_buttons = driver.find_elements(By.CSS_SELECTOR, selector)
    assert len([item for item in item_buttons if item.is_displayed()]) == 1
    assert label in record.find_element(By.CSS_SELECTOR, ".narrative-explorer-item-kind").text
    assert uncertainty in record.text

    item_record = driver.execute_async_script(
        """
        const recordId = arguments[0];
        const done = arguments[arguments.length - 1];
        window.BHFNarrativeExplorer.load(window.BHFStudySelection.getState())
          .then(projection => {
            const item = projection.items.find(candidate => candidate.id === recordId);
            done(item ? {
              id: item.id,
              sourceIds: item.source_ids || [],
              sources: (item.sources || []).map(source => ({
                id: source.id,
                title: source.bibliographic_details?.title || source.title || '',
                locator: source.bibliographic_details?.locator || source.locator || '',
              })),
              anchors: (item.applicable_passage_anchors || []).map(anchor => anchor.reference),
              confidence: item.confidence || '',
              disputeStatus: item.dispute_status || '',
              reviewStatus: item.review_status || '',
              contentStatus: item.content_status || '',
              humanReviewRequired: item.human_review_required,
              rationale: item.rationale || {},
            } : null);
          }).catch(error => done({error: String(error)}));
        """,
        projected_id,
    )
    assert item_record["id"] == projected_id, item_record
    assert source_id in item_record["sourceIds"], item_record
    assert anchor in item_record["anchors"], item_record
    assert item_record["confidence"], item_record
    assert item_record["disputeStatus"], item_record
    assert item_record["reviewStatus"] == "in_review", item_record
    assert item_record["contentStatus"] == "draft", item_record
    assert item_record["humanReviewRequired"] is True, item_record
    assert item_record["rationale"].get("primary_observation"), item_record
    scholarly_interpretation = (
        item_record["rationale"].get("scholarly_interpretation")
        or item_record["rationale"].get("interpretation")
    )
    assert scholarly_interpretation, item_record

    assert evidence_button.text == "Open record"
    evidence_button.click()
    detail = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR,
        ".narrative-explorer-evidence-detail",
    ))
    details_text = detail.text
    assert "What the text or source describes" in details_text
    assert "What a scholar proposes" in details_text
    sources = detail.find_element(By.CSS_SELECTOR, ".narrative-explorer-detail-sources")
    sources.find_element(By.CSS_SELECTOR, "summary").click()
    source_text = sources.text
    assert anchor in source_text
    source_title = next(source["title"] for source in item_record["sources"] if source["id"] == source_id)
    assert source_title in source_text, (source_title, source_text)
    assert "The source is cited, but its support for this claim was not independently checked." in source_text

    if chapter == 145:
        assert "rahlfs-hanhart-septuaginta-2006" in item_record["sourceIds"]
        assert "gentry-textual-criticism-2020" in item_record["sourceIds"]
        assert "column XVII, lines 2–4" in source_text
        assert "Psalm 145:13b" in source_text
    else:
        assert any("pp. 347–349" in source["locator"] for source in item_record["sources"])
        assert "Persian-period" in details_text
        assert "does not identify one original battle" in details_text

    layout = driver.execute_script(
        """
        const detail = arguments[0];
        const bounds = detail.getBoundingClientRect();
        return {
          viewportWidth: document.documentElement.clientWidth,
          documentWidth: document.documentElement.scrollWidth,
          detailLeft: bounds.left,
          detailRight: bounds.right,
          detailWidth: bounds.width,
        };
        """,
        detail,
    )
    assert layout["documentWidth"] <= layout["viewportWidth"], layout
    assert layout["detailLeft"] >= 0 and layout["detailRight"] <= layout["viewportWidth"], layout
    assert layout["detailWidth"] <= layout["viewportWidth"], layout
    print(
        f"ED2A_PSALMS_READER_{device}: {case}, anchor={anchor!r}, "
        f"source_id={source_id!r}, document_width="
        f"{layout['documentWidth']}/{layout['viewportWidth']}px",
        flush=True,
    )
    assert driver.save_screenshot(
        str(artifacts_dir / f"ed2a-psalm-{chapter}-{device}.png")
    )
