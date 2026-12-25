from __future__ import annotations

import os
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait, Select

from tests.gui.pages import HomePage


pytestmark = [pytest.mark.gui]

SCREENSHOTS = Path("docs/ui-modernization/ui07/screenshots")


def _select_jonah_1_17(driver, wait):
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("Jonah")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === 'Jonah';"
    ))
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("1")
    wait.until(lambda browser: browser.execute_script(
        "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Jonah' && s.chapter === 1;"
    ))
    driver.execute_script(
        """
        window.__ui07Fetch = window.fetch.bind(window);
        window.__ui07ContextRequests = 0;
        window.fetch = async (input, options) => {
          const raw = input instanceof Request ? input.url : String(input);
          if (new URL(raw, location.href).pathname === '/api/study/companion-context') {
            window.__ui07ContextRequests += 1;
            const verse = new URL(raw, location.href).searchParams.get('verse_start') || '17';
            const reference = `Jonah 1:${verse}`;
            const topics = {
              historical_context: [`Historical setting preserved from the Companion. Passage: ${reference}.`, 'source-historical'],
              original_audience: [`Original audience wording remains attributed. Passage: ${reference}.`, 'source-audience'],
              literary_context: [`Literary summary stays in the context source. Passage: ${reference}.`, 'source-literary'],
              cultural_context: [`Cultural summary keeps its recorded qualification. Passage: ${reference}.`, 'source-cultural'],
              covenant_context: [`Covenant summary remains separately identified. Passage: ${reference}.`, 'source-covenant'],
            };
            const resources = Object.fromEntries(Object.keys(topics).map(id => [id, {state: 'available', available: true, count: 1}]));
            const by_context = Object.fromEntries(Object.entries(topics).map(([id, [text, source]]) => [id, {
              has_content: true,
              source_count: 1,
              lead: {text, certainty: id === 'historical_context' ? 'probable' : 'qualified', dispute_status: 'under_discussion', content_status: 'draft', review_status: 'in_review', human_review_required: true, claim_ids: [`claim-${id}`], source_ids: [source], source_details: [{id: source, title: `Recorded source ${id}`, locator: 'section 2'}]},
              sections: [],
            }]));
            return new Response(JSON.stringify({reference, resources, entities: {}, summaries: {narration: {by_context}}}), {status: 200, headers: {'Content-Type': 'application/json'}});
          }
          return window.__ui07Fetch(input, options);
        };
        """
    )
    driver.execute_script("performance.clearResourceTimings();")
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="17"] [data-verse-select]',
    ).click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().reference === 'Jonah 1:17';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.reference === 'Jonah 1:17';"
    ))


def _save_screenshot(driver, name):
    if os.environ.get("BHF_UI07_CAPTURE_SCREENSHOTS") != "1":
        return
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    driver.save_screenshot(str(SCREENSHOTS / name))


def _minimum_text_contrast(driver, selector):
    return driver.execute_script(
        """
        const parse = value => {
          const oklab = value.match(/oklab\\(\\s*([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)(?:\\s*\\/\\s*([\\d.]+))?\\)/i);
          if (oklab) {
            const L=Number(oklab[1]), a=Number(oklab[2]), b=Number(oklab[3]);
            const l=(L+0.3963377774*a+0.2158037573*b)**3;
            const m=(L-0.1055613458*a-0.0638541728*b)**3;
            const s=(L-0.0894841775*a-1.291485548*b)**3;
            const linear=[4.0767416621*l-3.3077115913*m+0.2309699292*s,
              -1.2684380046*l+2.6097574011*m-0.3413193965*s,
              -0.0041960863*l-0.7034186147*m+1.707614701*s];
            const encode=channel=>255*Math.max(0,Math.min(1,channel<=0.0031308?12.92*channel:1.055*channel**(1/2.4)-0.055));
            return [...linear.map(encode),Number(oklab[4]??1)];
          }
          const srgb = value.match(/color\\(srgb\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)(?:\\s*\\/\\s*([\\d.]+))?\\)/);
          if (srgb) return [Number(srgb[1]) * 255, Number(srgb[2]) * 255, Number(srgb[3]) * 255, Number(srgb[4] ?? 1)];
          const numbers = value.match(/[\\d.]+/g)?.map(Number) || [];
          return [numbers[0] || 0, numbers[1] || 0, numbers[2] || 0, numbers[3] ?? 1];
        };
        const composite = (front, back) => front.map((value, index) =>
          index < 3 ? value * front[3] + back[index] * (1 - front[3]) : 1
        );
        const luminance = ([red, green, blue]) => {
          const linear = channel => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
          return 0.2126 * linear(red / 255) + 0.7152 * linear(green / 255) + 0.0722 * linear(blue / 255);
        };
        const ratio = (left, right) => {
          const first = luminance(left), second = luminance(right);
          return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
        };
        return Array.from(document.querySelectorAll(arguments[0])).filter(element => element.offsetParent !== null).map(element => {
          const foreground = parse(getComputedStyle(element).color);
          let background = [255, 255, 255, 1];
          const ancestors = [];
          for (let ancestor = element; ancestor; ancestor = ancestor.parentElement) {
            ancestors.push(ancestor);
          }
          ancestors.reverse().forEach(ancestor => {
            const layer = parse(getComputedStyle(ancestor).backgroundColor);
            if (layer[3] > 0) background = composite(layer, background);
          });
          const style = getComputedStyle(element);
          return {
            text: element.textContent.trim().slice(0, 60),
            color: style.color,
            background: `rgb(${background.slice(0, 3).join(', ')})`,
            opacity: style.opacity,
            ratio: ratio(foreground, background),
          };
        });
        """,
        selector,
    )


def test_enabled_narrative_hub_keeps_context_summaries_and_reader_state(driver, wait, ne11d1_base_url):
    wait = WebDriverWait(driver, 90)
    driver.set_window_size(1440, 1200)
    page = HomePage(driver, wait, ne11d1_base_url).open().wait_loaded()
    _select_jonah_1_17(driver, wait)

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    overview = driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]")
    assert overview.is_displayed()
    assert len(driver.find_elements(By.CSS_SELECTOR, "[data-companion-dig-deeper] .companion-narrative-card")) == 1
    assert len(driver.find_elements(By.CSS_SELECTOR, "[data-companion-dig-deeper] .companion-dig-deeper-subjects button")) == 6
    assert not driver.find_element(By.CSS_SELECTOR, "[data-companion-explore-catalogue]").is_displayed()
    assert not any(element.is_displayed() for element in driver.find_elements(By.CSS_SELECTOR, ".companion-research-tools, .companion-advanced-links"))
    assert driver.find_element(By.CSS_SELECTOR, '[data-companion-resource="translation_comparison"]').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, '[data-companion-action="note"]').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, '[data-companion-tyndale-card-slot]')
    _save_screenshot(driver, "after-overview-desktop.png")

    page.click('[data-testid="companion-narrative-explorer"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer")))
    assert {node.text for node in driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-title")} == {
        "Biblical Narrative",
        "Archaeology & Ancient History",
        "Biblical Geography",
        "Divine Council & Cosmic Geography",
        "Themes & Biblical Connections",
        "People, Events & Relationships",
    }
    follow = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection")
    assert follow.is_displayed()
    context_entry = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-understand-passage")
    assert context_entry.text == "Understand the Passage"
    assert len(driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-pathways").find_elements(By.TAG_NAME, "button")) == 2

    projection_count = driver.execute_script(
        "return performance.getEntriesByType('resource').filter(entry => entry.name.includes('/api/narrative-explorer/v1/passages/')).length;"
    )
    context_count = driver.execute_script("return window.__ui07ContextRequests;")
    page.click(".narrative-explorer-understand-passage")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-understand-passage]")))
    topic_buttons = driver.find_elements(By.CSS_SELECTOR, "[data-context-topic-id]")
    assert [button.get_attribute("data-context-topic-id") for button in topic_buttons] == [
        "historical_context", "original_audience", "literary_context", "cultural_context", "covenant_context",
    ]
    assert len(driver.find_elements(By.CSS_SELECTOR, "[data-context-topic-panel]")) == 1
    passage_view = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]")
    assert "Historical setting preserved from the Companion." in passage_view.text
    driver.execute_script("arguments[0].open = true;", passage_view.find_element(By.CSS_SELECTOR, "details"))
    passage_view = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]")
    assert "Certainty: probable" in passage_view.text
    assert "Recorded source historical_context · section 2" in passage_view.text
    historical_lead = driver.execute_script(
        "const lead = window.BHFStudyCompanion.getContextRecord()?.context?.summaries?.narration?.by_context?.historical_context?.lead;"
        "return lead ? {certainty: lead.certainty, disputeStatus: lead.dispute_status, contentStatus: lead.content_status, "
        "reviewStatus: lead.review_status, humanReviewRequired: lead.human_review_required, claimIds: lead.claim_ids, "
        "sourceIds: lead.source_ids, sourceDetails: lead.source_details} : null;"
    )
    assert historical_lead == {
        "certainty": "probable",
        "disputeStatus": "under_discussion",
        "contentStatus": "draft",
        "reviewStatus": "in_review",
        "humanReviewRequired": True,
        "claimIds": ["claim-historical_context"],
        "sourceIds": ["source-historical"],
        "sourceDetails": [{"id": "source-historical", "title": "Recorded source historical_context", "locator": "section 2"}],
    }
    assert not any(token in passage_view.text for token in (
        "under discussion", "Status: draft", "Review: in review", "Human review required",
    ))
    assert driver.execute_script(
        "return performance.getEntriesByType('resource').filter(entry => entry.name.includes('/api/narrative-explorer/v1/passages/')).length;"
    ) == projection_count
    assert driver.execute_script("return window.__ui07ContextRequests;") == context_count
    _save_screenshot(driver, "after-understand-passage-desktop.png")

    driver.execute_script(
        "const current=window.BHFStudySelection.getState(); "
        "window.BHFStudySelection.setSelection({...current, startVerse:16, endVerse:16, "
        "selectedVerses:[16], reference:'Jonah 1:16', selectedText:'Jonah 1:16'}, 'ui07-reader-change');"
    )
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Jonah 1:16';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "const record=window.BHFStudyCompanion.getContextRecord(); "
        "return record?.status === 'ready' && record.key === window.BHFCompanionContext.requestKey(window.BHFStudySelection.getState());"
    ))
    wait.until(lambda browser: "Passage: Jonah 1:16." in browser.find_element(
        By.CSS_SELECTOR, "[data-context-topic-panel]"
    ).text)
    assert "Passage: Jonah 1:17." not in driver.find_element(By.CSS_SELECTOR, "[data-context-topic-panel]").text
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.trail?.originSelection?.reference;"
    ) == "Jonah 1:16"
    driver.execute_script(
        "const current=window.BHFStudySelection.getState(); "
        "window.BHFStudySelection.setSelection({...current, startVerse:17, endVerse:17, "
        "selectedVerses:[17], reference:'Jonah 1:17', selectedText:'Jonah 1:17'}, 'ui07-reader-change');"
    )
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Jonah 1:17';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "const record=window.BHFStudyCompanion.getContextRecord(); "
        "return record?.status === 'ready' && record.key === window.BHFCompanionContext.requestKey(window.BHFStudySelection.getState());"
    ))
    wait.until(lambda browser: "Passage: Jonah 1:17." in browser.find_element(
        By.CSS_SELECTOR, "[data-context-topic-panel]"
    ).text)

    driver.back()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Jonah 1:16' "
        "&& window.history.state?.bhfStudyCompanion?.narrativeView?.kind === 'understand_passage';"
    ))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-understand-passage]")))
    assert "Passage: Jonah 1:16." in driver.find_element(By.CSS_SELECTOR, "[data-context-topic-panel]").text
    driver.forward()
    wait.until(lambda browser: browser.execute_script(
        "return document.querySelector(\"[data-context-topic-id='historical_context']\")?.getAttribute('aria-pressed') === 'true';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Jonah 1:17';"
    ))
    wait.until(lambda browser: "Passage: Jonah 1:17." in browser.find_element(
        By.CSS_SELECTOR, "[data-context-topic-panel]"
    ).text)
    wait.until(lambda browser: browser.execute_script(
        "const button = document.querySelector(\"[data-context-topic-id='original_audience']\"); "
        "if (!button || button.disabled) return false; "
        "button.click(); return true;"
    ))
    wait.until(lambda browser: browser.find_element(By.CSS_SELECTOR, "[data-context-topic-panel]").text.find("Original audience wording remains attributed.") >= 0)
    assert "Historical setting preserved from the Companion." not in driver.find_element(By.CSS_SELECTOR, "[data-context-topic-panel]").text

    page.click(".companion-context-return")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-follow-connection")))
    wait.until(lambda browser: browser.execute_script(
        "return document.activeElement?.dataset?.narrativeFocusId === 'understand-passage';"
    ))
    page.click(".narrative-explorer-understand-passage")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-understand-passage]")))
    page.click(".companion-context-return")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-follow-connection")))
    for category in (
        "biblical_narrative",
        "archaeology_ancient_history",
        "biblical_geography",
        "divine_council_cosmic_geography",
        "themes_biblical_connections",
        "people_events_relationships",
    ):
        page.click(f"[data-section-id='{category}']")
        wait.until(lambda browser: browser.execute_script(
            "return window.history.state?.bhfStudyCompanion?.narrativeView?.categoryId === arguments[0];", category
        ))
        page.click(".narrative-explorer-back-topics")
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-follow-connection")))

    page.click(".narrative-explorer-follow-connection")
    route_button = wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR,
        "button[data-narrative-focus-id^='related-passage:']",
    )))
    assert "Matthew 12:40" in route_button.text
    page.click("button[data-narrative-focus-id^='related-passage:']")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Matthew 12:40';"
    ))
    trail = driver.execute_script("return window.history.state?.bhfStudyCompanion?.trail || null;")
    assert trail and trail["activeIndex"] > 0
    assert {node.get("reference") for node in trail["nodes"]} >= {"Jonah 1:17", "Matthew 12:40"}
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-return-origin")))
    page.click(".narrative-explorer-return-origin")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'Jonah 1:17';"
    ))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-follow-connection")))

    driver.execute_script(
        "window.BHFStudyCompanion.showPersonalResource('canonical-browser', 'Canonical Knowledge');"
        "window.BHFStudyActions.openWorkspaceTab('context');"
    )
    search_input = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="canonical-search-input"]')))
    assert "Canonical Knowledge Library" in driver.find_element(By.CSS_SELECTOR, "#canonical-browser-heading").text
    search_input.send_keys("Jonah")
    page.click('[data-testid="canonical-search-button"]')
    wait.until(lambda browser: int(browser.find_element(By.CSS_SELECTOR, "[data-canonical-browser-count]").text) > 0)
    assert "Jonah" in driver.find_element(By.CSS_SELECTOR, "[data-canonical-browser-results]").text

    driver.back()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'narrative_explorer' "
        "&& window.BHFStudySelection.getState().reference === 'Jonah 1:17' "
        "&& window.history.state?.bhfStudyCompanion?.narrativeView?.kind === 'overview';"
    ))
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-follow-connection")))
    driver.set_window_size(390, 844)
    wait.until(lambda browser: browser.execute_script(
        "const panel = document.querySelector('[data-study-companion]');"
        "return window.innerWidth === 390 && panel?.dataset.companionState === 'full';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "const panel = document.querySelector('[data-study-companion]');"
        "return Boolean(panel) && !(panel.getAnimations?.() || []).some(animation => animation.playState === 'running');"
    ))
    _save_screenshot(driver, "after-overview-mobile-390.png")
    overview_contrast = _minimum_text_contrast(
        driver,
        ".narrative-explorer-follow-connection, "
        ".narrative-explorer-understand-passage strong, "
        ".narrative-explorer-understand-passage span, "
        ".narrative-explorer-category-title",
    )
    assert overview_contrast and min(item["ratio"] for item in overview_contrast) >= 4.5, overview_contrast
    overflow = driver.execute_script(
        "return {width: innerWidth, document: document.documentElement.scrollWidth, host: document.querySelector('[data-companion-resource-host]').scrollWidth};"
    )
    assert overflow["document"] <= overflow["width"]
    assert overflow["host"] <= overflow["width"]
    page.click(".narrative-explorer-understand-passage")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-understand-passage]")))
    assert driver.execute_script(
        "return window.history.state?.bhfStudyCompanion?.narrativeView?.kind;"
    ) == "understand_passage"
    driver.execute_script("document.querySelector('[data-companion-resource-host]').scrollTop = 0;")
    _save_screenshot(driver, "after-understand-passage-mobile-390.png")
    context_contrast = _minimum_text_contrast(
        driver,
        "[data-understand-passage] .companion-context-provenance, "
        "[data-understand-passage] .companion-context-topic, "
        "[data-understand-passage] .companion-context-topic-panel h4, "
        "[data-understand-passage] .companion-context-topic-status, "
        "[data-understand-passage] .companion-context-actions button",
    )
    assert context_contrast and min(item["ratio"] for item in context_contrast) >= 4.5, context_contrast
    overflow = driver.execute_script(
        "return {width: innerWidth, document: document.documentElement.scrollWidth, host: document.querySelector('[data-companion-resource-host]').scrollWidth};"
    )
    assert overflow["document"] <= overflow["width"]
    assert overflow["host"] <= overflow["width"]
