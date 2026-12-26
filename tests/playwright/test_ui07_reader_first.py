from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.playwright.support import (
    DEFAULT_RESEARCH_TIMEOUT_MS,
    open_home,
    select_passage,
    set_viewport,
)


playwright_sync = pytest.importorskip(
    "playwright.sync_api",
    reason="Playwright Chromium tests require the optional playwright dependency.",
)
expect = playwright_sync.expect

pytestmark = [pytest.mark.playwright]

SCREENSHOTS = Path("docs/ui-modernization/ui07/screenshots")


def _select_jonah_1_17(page):
    select_passage(page, "Jonah", "1")
    page.evaluate(
        """
        () => {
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
              const resources = Object.fromEntries(
                Object.keys(topics).map(id => [id, {state: 'available', available: true, count: 1}])
              );
              const by_context = Object.fromEntries(
                Object.entries(topics).map(([id, [text, source]]) => [id, {
                  has_content: true,
                  source_count: 1,
                  lead: {
                    text,
                    certainty: id === 'historical_context' ? 'probable' : 'qualified',
                    dispute_status: 'under_discussion',
                    content_status: 'draft',
                    review_status: 'in_review',
                    human_review_required: true,
                    claim_ids: [`claim-${id}`],
                    source_ids: [source],
                    source_details: [{
                      id: source,
                      title: `Recorded source ${id}`,
                      locator: 'section 2',
                    }],
                  },
                  sections: [],
                }])
              );
              return new Response(JSON.stringify({
                reference,
                resources,
                entities: {},
                summaries: {narration: {by_context}},
              }), {status: 200, headers: {'Content-Type': 'application/json'}});
            }
            return window.__ui07Fetch(input, options);
          };
        }
        """
    )
    page.evaluate("() => performance.clearResourceTimings()")
    page.locator(
        '#chapter-reader .reader-pane.is-active [data-verse="17"] [data-verse-select]'
    ).click()
    page.wait_for_function(
        "() => window.BHFStudySelection?.getState?.().reference === 'Jonah 1:17'"
    )
    page.wait_for_function(
        "() => window.BHFStudyCompanion?.getContext?.()?.reference === 'Jonah 1:17'"
    )


def _save_screenshot(page, name):
    if os.environ.get("BHF_UI07_CAPTURE_SCREENSHOTS") != "1":
        return
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SCREENSHOTS / name))


def _minimum_text_contrast(page, selector):
    return page.evaluate(
        r"""
        (selector) => {
          const parse = value => {
            const oklab = value.match(/oklab\(\s*([+-]?[\d.]+)\s+([+-]?[\d.]+)\s+([+-]?[\d.]+)(?:\s*\/\s*([\d.]+))?\)/i);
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
            const srgb = value.match(/color\(srgb\s+([+-]?[\d.]+)\s+([+-]?[\d.]+)\s+([+-]?[\d.]+)(?:\s*\/\s*([\d.]+))?\)/);
            if (srgb) return [Number(srgb[1]) * 255, Number(srgb[2]) * 255, Number(srgb[3]) * 255, Number(srgb[4] ?? 1)];
            const numbers = value.match(/[\d.]+/g)?.map(Number) || [];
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
          return Array.from(document.querySelectorAll(selector)).filter(element => element.offsetParent !== null).map(element => {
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
        }
        """,
        selector,
    )


def test_enabled_narrative_hub_keeps_context_summaries_and_reader_state(
    page, explorer_app_base_url
):
    set_viewport(page, 1440, 1200, False)
    open_home(page, explorer_app_base_url)
    _select_jonah_1_17(page)

    overview = page.locator("[data-companion-overview]")
    expect(overview).to_be_visible()
    expect(
        page.locator("[data-companion-dig-deeper] .companion-narrative-card")
    ).to_have_count(1)
    expect(
        page.locator(
            "[data-companion-dig-deeper] .companion-dig-deeper-subjects button"
        )
    ).to_have_count(6)
    expect(page.locator("[data-companion-explore-catalogue]")).not_to_be_visible()
    assert page.evaluate(
        """
        () => Array.from(document.querySelectorAll(
          '.companion-research-tools, .companion-advanced-links'
        )).filter(element => element.offsetParent !== null).length
        """
    ) == 0
    expect(
        page.locator('[data-companion-resource="translation_comparison"]')
    ).to_be_visible()
    expect(page.locator('[data-companion-action="note"]')).to_be_visible()
    expect(page.locator("[data-companion-tyndale-card-slot]")).to_be_attached()
    _save_screenshot(page, "after-overview-desktop.png")

    page.locator('[data-testid="companion-narrative-explorer"]').click()
    explorer = page.locator(".narrative-explorer")
    expect(explorer).to_be_visible()
    assert set(
        page.locator(".narrative-explorer-category-title").all_inner_texts()
    ) == {
        "Biblical Narrative",
        "Archaeology & Ancient History",
        "Biblical Geography",
        "Divine Council & Cosmic Geography",
        "Themes & Biblical Connections",
        "People, Events & Relationships",
    }
    expect(page.locator(".narrative-explorer-follow-connection")).to_be_visible()
    context_entry = page.locator(".narrative-explorer-understand-passage")
    expect(context_entry).to_have_text("Understand the Passage")
    expect(page.locator(".narrative-explorer-pathways button")).to_have_count(2)

    projection_count = page.evaluate(
        """
        () => performance.getEntriesByType('resource')
          .filter(entry => entry.name.includes('/api/narrative-explorer/v1/passages/')).length
        """
    )
    context_count = page.evaluate("() => window.__ui07ContextRequests")
    context_entry.click()
    expect(page.locator("[data-understand-passage]")).to_be_visible()
    assert page.locator("[data-context-topic-id]").evaluate_all(
        "buttons => buttons.map(button => button.dataset.contextTopicId)"
    ) == [
        "historical_context",
        "original_audience",
        "literary_context",
        "cultural_context",
        "covenant_context",
    ]
    expect(page.locator("[data-context-topic-panel]")).to_have_count(1)
    passage_view = page.locator("[data-companion-resource-host]")
    expect(passage_view).to_contain_text(
        "Historical setting preserved from the Companion."
    )
    passage_view.locator("details").first.evaluate(
        "(details) => { details.open = true; }"
    )
    expect(passage_view).to_contain_text("Certainty: probable")
    expect(passage_view).to_contain_text(
        "Recorded source historical_context · section 2"
    )
    historical_lead = page.evaluate(
        """
        () => {
          const lead = window.BHFStudyCompanion.getContextRecord()
            ?.context?.summaries?.narration?.by_context?.historical_context?.lead;
          return lead ? {
            certainty: lead.certainty,
            disputeStatus: lead.dispute_status,
            contentStatus: lead.content_status,
            reviewStatus: lead.review_status,
            humanReviewRequired: lead.human_review_required,
            claimIds: lead.claim_ids,
            sourceIds: lead.source_ids,
            sourceDetails: lead.source_details,
          } : null;
        }
        """
    )
    assert historical_lead == {
        "certainty": "probable",
        "disputeStatus": "under_discussion",
        "contentStatus": "draft",
        "reviewStatus": "in_review",
        "humanReviewRequired": True,
        "claimIds": ["claim-historical_context"],
        "sourceIds": ["source-historical"],
        "sourceDetails": [
            {
                "id": "source-historical",
                "title": "Recorded source historical_context",
                "locator": "section 2",
            }
        ],
    }
    passage_text = passage_view.inner_text()
    assert not any(
        token in passage_text
        for token in (
            "under discussion",
            "Status: draft",
            "Review: in review",
            "Human review required",
        )
    )
    assert page.evaluate(
        """
        () => performance.getEntriesByType('resource')
          .filter(entry => entry.name.includes('/api/narrative-explorer/v1/passages/')).length
        """
    ) == projection_count
    assert page.evaluate("() => window.__ui07ContextRequests") == context_count
    _save_screenshot(page, "after-understand-passage-desktop.png")

    page.evaluate(
        """
        () => {
          const current = window.BHFStudySelection.getState();
          window.BHFStudySelection.setSelection({
            ...current,
            startVerse: 16,
            endVerse: 16,
            selectedVerses: [16],
            reference: 'Jonah 1:16',
            selectedText: 'Jonah 1:16',
          }, 'ui07-reader-change');
        }
        """
    )
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().reference === 'Jonah 1:16'"
    )
    page.wait_for_function(
        """
        () => {
          const record = window.BHFStudyCompanion.getContextRecord();
          return record?.status === 'ready'
            && record.key === window.BHFCompanionContext.requestKey(
              window.BHFStudySelection.getState()
            );
        }
        """,
        timeout=DEFAULT_RESEARCH_TIMEOUT_MS,
    )
    expect(page.locator("[data-context-topic-panel]")).to_contain_text(
        "Passage: Jonah 1:16.", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    assert "Passage: Jonah 1:17." not in page.locator(
        "[data-context-topic-panel]"
    ).inner_text()
    assert page.evaluate(
        """
        () => window.history.state?.bhfStudyCompanion?.trail
          ?.originSelection?.reference
        """
    ) == "Jonah 1:16"
    page.evaluate(
        """
        () => {
          const current = window.BHFStudySelection.getState();
          window.BHFStudySelection.setSelection({
            ...current,
            startVerse: 17,
            endVerse: 17,
            selectedVerses: [17],
            reference: 'Jonah 1:17',
            selectedText: 'Jonah 1:17',
          }, 'ui07-reader-change');
        }
        """
    )
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().reference === 'Jonah 1:17'"
    )
    page.wait_for_function(
        """
        () => {
          const record = window.BHFStudyCompanion.getContextRecord();
          return record?.status === 'ready'
            && record.key === window.BHFCompanionContext.requestKey(
              window.BHFStudySelection.getState()
            );
        }
        """,
        timeout=DEFAULT_RESEARCH_TIMEOUT_MS,
    )
    expect(page.locator("[data-context-topic-panel]")).to_contain_text(
        "Passage: Jonah 1:17.", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )

    page.go_back()
    page.wait_for_function(
        """
        () => window.BHFStudySelection.getState().reference === 'Jonah 1:16'
          && window.history.state?.bhfStudyCompanion?.narrativeView?.kind
            === 'understand_passage'
        """
    )
    expect(page.locator("[data-understand-passage]")).to_be_visible()
    assert "Passage: Jonah 1:16." in page.locator(
        "[data-context-topic-panel]"
    ).inner_text()
    page.go_forward()
    expect(
        page.locator("[data-context-topic-id='historical_context']")
    ).to_have_attribute("aria-pressed", "true")
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().reference === 'Jonah 1:17'"
    )
    expect(page.locator("[data-context-topic-panel]")).to_contain_text(
        "Passage: Jonah 1:17.", timeout=DEFAULT_RESEARCH_TIMEOUT_MS
    )
    page.locator("[data-context-topic-id='original_audience']").click()
    expect(page.locator("[data-context-topic-panel]")).to_contain_text(
        "Original audience wording remains attributed.",
        timeout=DEFAULT_RESEARCH_TIMEOUT_MS,
    )
    assert "Historical setting preserved from the Companion." not in page.locator(
        "[data-context-topic-panel]"
    ).inner_text()

    page.locator(".companion-context-return").click()
    expect(page.locator(".narrative-explorer-follow-connection")).to_be_visible()
    page.wait_for_function(
        """
        () => document.activeElement?.dataset?.narrativeFocusId
          === 'understand-passage'
        """
    )
    page.locator(".narrative-explorer-understand-passage").click()
    expect(page.locator("[data-understand-passage]")).to_be_visible()
    page.locator(".companion-context-return").click()
    expect(page.locator(".narrative-explorer-follow-connection")).to_be_visible()
    for category in (
        "biblical_narrative",
        "archaeology_ancient_history",
        "biblical_geography",
        "divine_council_cosmic_geography",
        "themes_biblical_connections",
        "people_events_relationships",
    ):
        page.locator(f"[data-section-id='{category}']").click()
        page.wait_for_function(
            """
            (category) => window.history.state?.bhfStudyCompanion
              ?.narrativeView?.categoryId === category
            """,
            arg=category,
        )
        page.locator(".narrative-explorer-back-topics").click()
        expect(
            page.locator(".narrative-explorer-follow-connection")
        ).to_be_visible()

    page.locator(".narrative-explorer-follow-connection").click()
    route_button = page.locator(
        "button[data-narrative-focus-id^='related-passage:']"
    ).first
    expect(route_button).to_be_visible()
    assert "Matthew 12:40" in route_button.inner_text()
    route_button.click()
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().reference === 'Matthew 12:40'"
    )
    trail = page.evaluate(
        "() => window.history.state?.bhfStudyCompanion?.trail || null"
    )
    assert trail and trail["activeIndex"] > 0
    assert {node.get("reference") for node in trail["nodes"]} >= {
        "Jonah 1:17",
        "Matthew 12:40",
    }
    expect(page.locator(".narrative-explorer-return-origin")).to_be_visible()
    page.locator(".narrative-explorer-return-origin").click()
    page.wait_for_function(
        "() => window.BHFStudySelection.getState().reference === 'Jonah 1:17'"
    )
    expect(page.locator(".narrative-explorer-follow-connection")).to_be_visible()

    page.evaluate(
        """
        () => {
          window.BHFStudyCompanion.showPersonalResource(
            'canonical-browser', 'Canonical Knowledge'
          );
          window.BHFStudyActions.openWorkspaceTab('context');
        }
        """
    )
    search_input = page.locator('[data-testid="canonical-search-input"]')
    expect(search_input).to_be_visible()
    expect(page.locator("#canonical-browser-heading")).to_contain_text(
        "Canonical Knowledge Library"
    )
    search_input.fill("Jonah")
    page.locator('[data-testid="canonical-search-button"]').click()
    page.wait_for_function(
        """
        () => Number(
          document.querySelector('[data-canonical-browser-count]')?.textContent
        ) > 0
        """
    )
    expect(page.locator("[data-canonical-browser-results]")).to_contain_text(
        "Jonah"
    )

    page.go_back()
    page.wait_for_function(
        """
        () => {
          const companion = window.BHFStudyCompanion;
          return companion.getState().resource === 'narrative_explorer'
            && window.BHFStudySelection.getState().reference === 'Jonah 1:17'
            && window.history.state?.bhfStudyCompanion?.narrativeView?.kind
              === 'overview';
        }
        """
    )
    expect(page.locator(".narrative-explorer-follow-connection")).to_be_visible()
    set_viewport(page, 390, 844, True)
    page.wait_for_function(
        """
        () => {
          const panel = document.querySelector('[data-study-companion]');
          return window.innerWidth === 390
            && panel?.dataset.companionState === 'full';
        }
        """
    )
    page.wait_for_function(
        """
        () => {
          const panel = document.querySelector('[data-study-companion]');
          return Boolean(panel)
            && !(panel.getAnimations?.() || [])
              .some(animation => animation.playState === 'running');
        }
        """
    )
    _save_screenshot(page, "after-overview-mobile-390.png")
    overview_contrast = _minimum_text_contrast(
        page,
        ".narrative-explorer-follow-connection, "
        ".narrative-explorer-understand-passage strong, "
        ".narrative-explorer-understand-passage span, "
        ".narrative-explorer-category-title",
    )
    assert (
        overview_contrast
        and min(item["ratio"] for item in overview_contrast) >= 4.5
    ), overview_contrast
    overflow = page.evaluate(
        """
        () => ({
          width: innerWidth,
          document: document.documentElement.scrollWidth,
          host: document.querySelector('[data-companion-resource-host]').scrollWidth,
        })
        """
    )
    assert overflow["document"] <= overflow["width"]
    assert overflow["host"] <= overflow["width"]
    page.locator(".narrative-explorer-understand-passage").click()
    expect(page.locator("[data-understand-passage]")).to_be_visible()
    assert (
        page.evaluate(
            """
            () => window.history.state?.bhfStudyCompanion
              ?.narrativeView?.kind
            """
        )
        == "understand_passage"
    )
    page.evaluate(
        """
        () => {
          document.querySelector('[data-companion-resource-host]').scrollTop = 0;
        }
        """
    )
    _save_screenshot(page, "after-understand-passage-mobile-390.png")
    context_contrast = _minimum_text_contrast(
        page,
        "[data-understand-passage] .companion-context-provenance, "
        "[data-understand-passage] .companion-context-topic, "
        "[data-understand-passage] .companion-context-topic-panel h4, "
        "[data-understand-passage] .companion-context-topic-status, "
        "[data-understand-passage] .companion-context-actions button",
    )
    assert (
        context_contrast
        and min(item["ratio"] for item in context_contrast) >= 4.5
    ), context_contrast
    overflow = page.evaluate(
        """
        () => ({
          width: innerWidth,
          document: document.documentElement.scrollWidth,
          host: document.querySelector('[data-companion-resource-host]').scrollWidth,
        })
        """
    )
    assert overflow["document"] <= overflow["width"]
    assert overflow["host"] <= overflow["width"]
