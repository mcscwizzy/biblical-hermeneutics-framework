from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.common.action_chains import ActionChains

from .pages import BibleReaderPage, HomePage
from .viewport import set_viewport


pytestmark = [pytest.mark.gui]


def _drag_sheet(driver, handle, delta_y):
    driver.execute_script(
        """
        const handle = arguments[0];
        const deltaY = arguments[1];
        const rect = handle.getBoundingClientRect();
        const clientX = rect.left + rect.width / 2;
        const startY = rect.top + rect.height / 2;
        const pointerId = 41;
        handle.dispatchEvent(new PointerEvent('pointerdown', {
          bubbles: true, pointerId, pointerType: 'touch', isPrimary: true,
          button: 0, buttons: 1, clientX, clientY: startY,
        }));
        window.dispatchEvent(new PointerEvent('pointermove', {
          bubbles: true, pointerId, pointerType: 'touch', isPrimary: true,
          button: 0, buttons: 1, clientX, clientY: startY + deltaY,
        }));
        window.dispatchEvent(new PointerEvent('pointerup', {
          bubbles: true, pointerId, pointerType: 'touch', isPrimary: true,
          button: 0, buttons: 0, clientX, clientY: startY + deltaY,
        }));
        """,
        handle,
        delta_y,
    )


def test_mobile_selection_opens_accessible_companion_states(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    assert panel.get_attribute("data-companion-state") == "closed"
    dock_labels = driver.execute_script(
        """
        return Array.from(document.querySelectorAll('[data-app-dock] .app-dock-item, [data-app-dock] .app-dock-utility'))
          .filter((item) => item.getClientRects().length)
          .map((item) => ({label: item.querySelector('.app-dock-label')?.textContent.trim(), left: item.getBoundingClientRect().left}))
          .sort((a, b) => a.left - b.left)
          .map((item) => item.label);
        """
    )
    assert dock_labels == ["Bible", "My Study", "Explore", "More"]

    driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text').click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")

    shared = driver.execute_script("return window.BHFStudySelection.getState();")
    assert shared["book"] == "John"
    assert shared["chapter"] == 1
    assert shared["selectedVerses"] == [1]
    assert shared["reference"] == "John 1:1"
    assert driver.find_element(By.CSS_SELECTOR, "[data-passage-action-strip]").is_displayed()

    driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    overview = driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]")
    overview_debug = driver.execute_script(
        """
        const node = document.querySelector('[data-companion-overview]');
        const panel = document.querySelector('[data-study-companion]');
        return {hidden: node.hidden, display: getComputedStyle(node).display, panelDisplay: getComputedStyle(panel).display, panelVisibility: getComputedStyle(panel).visibility, shellClass: node.parentElement.className};
        """
    )
    assert overview.is_displayed(), overview_debug
    assert driver.find_element(By.CSS_SELECTOR, "#chapter-reader").is_displayed()
    sheet_metrics = driver.execute_script(
        """
        const rect = document.querySelector('[data-study-companion]').getBoundingClientRect();
        return {top: rect.top, bottom: rect.bottom, viewport: window.innerHeight};
        """
    )
    assert sheet_metrics["top"] > 48
    assert sheet_metrics["bottom"] < sheet_metrics["viewport"]

    page.click('[data-companion-state-control="full"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")
    assert all(
        control.get_attribute("aria-pressed") is None
        for control in panel.find_elements(By.CSS_SELECTOR, "[data-companion-state-control]")
    )
    assert driver.find_element(By.CSS_SELECTOR, ".reader-column").get_attribute("aria-hidden") == "true"
    page.click('[data-companion-state-control="closed"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "closed")
    closed_spacing = driver.execute_script(
        """
        const actions = document.querySelector('[data-passage-action-strip]').getBoundingClientRect();
        const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
        return {gap: dock.top - actions.bottom};
        """
    )
    assert 0 <= closed_spacing["gap"] <= 10


def test_mobile_companion_sheet_stays_above_fixed_app_dock(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text',
    ).click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")
    page.click('.companion-peek[data-companion-state-control="study"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    page.click('[data-companion-state-control="full"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")
    wait.until(lambda _driver: driver.execute_script(
        "return document.querySelector('[data-study-companion]').getAnimations()"
        ".every((animation) => animation.playState !== 'running');"
    ))

    full_metrics = driver.execute_script(
        """
        const panel = document.querySelector('[data-study-companion]').getBoundingClientRect();
        const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
        return {
          viewport: {width: innerWidth, height: innerHeight},
          panel: {top: panel.top, bottom: panel.bottom},
          dock: {top: dock.top, bottom: dock.bottom},
        };
        """
    )
    print(f"MOBILE_COMPANION_FULL_DOCK_GEOMETRY={full_metrics}", flush=True)
    assert full_metrics["panel"]["top"] >= 0, full_metrics
    assert full_metrics["panel"]["bottom"] <= full_metrics["dock"]["top"], full_metrics
    page.click('[data-companion-state-control="closed"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "closed")


def test_mobile_maps_explorer_opens_visible_map_workspace(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()

    driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text').click()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")
    # The peek sheet slides up over the dock during its transition. Wait for
    # the sheet to settle before clicking the dock so the click cannot land on
    # the moving sheet instead of Explore.
    wait.until(lambda _driver: _driver.execute_script(
        "return document.querySelector('[data-study-companion]').getAnimations()"
        ".every((animation) => animation.playState !== 'running');"
    ))
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    page.click('[data-companion-deeper] button[data-companion-resource="browse_research"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")))
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    maps_entry = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        "//*[contains(@class, 'unified-research-collections')]//button[normalize-space()='Biblical Geography']",
    )))
    maps_entry.click()
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-workspace-tab="maps"]').get_attribute("aria-selected") == "true")
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, "#map-panel").is_displayed())
    assert panel.get_attribute("data-companion-state") == "full"

    page.click('[data-companion-state-control="closed"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "closed")


def test_explore_opens_general_research_overview(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(lambda _driver: _driver.execute_script(
        "return typeof window.BHFStudyCompanion?.getState === 'function';"
    ))
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion?.getContextRecord?.()?.status === 'ready';"
    ))

    driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]').click()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))

    catalogue = wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR, "[data-companion-explore-catalogue]"
    )))
    assert "Browse the available research by subject or collection." in catalogue.text
    assert "Subjects" in catalogue.text and "Collections and tools" in catalogue.text
    subjects = catalogue.find_elements(
        By.CSS_SELECTOR, "[data-companion-recommended] [data-companion-resource=\"browse_research\"]"
    )
    assert len(subjects) == 7
    assert all(subject.get_attribute("data-companion-research-subject") for subject in subjects)
    assert catalogue.find_element(
        By.XPATH, ".//button[.//strong[normalize-space()='Research Library']]"
    ).is_displayed()
    assert catalogue.find_element(By.CSS_SELECTOR, 'a[href="/research/naked-bible"]').is_displayed()
    assert driver.execute_script("return document.body.dataset.appSection;") == "explore"
    assert not driver.find_elements(By.CSS_SELECTOR, "#companion-question, .ask-form")


def test_desktop_companion_is_docked_and_routes_resource_details(driver, wait, base_url):
    driver.set_window_size(1440, 1000)
    page = HomePage(driver, wait, base_url).open().wait_loaded()

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    assert driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]").is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, "#chapter-reader").is_displayed()
    assert not driver.find_elements(By.CSS_SELECTOR, '[data-testid="app-dock-ask"]')
    assert not driver.find_elements(By.CSS_SELECTOR, '[data-testid="app-dock-archaeology"]')

    metrics = driver.execute_script(
        """
        const reader = document.querySelector('.reader-column').getBoundingClientRect();
        const companion = document.querySelector('[data-study-companion]').getBoundingClientRect();
        return {reader: reader.width, companion: companion.width};
        """
    )
    assert metrics["companion"] > metrics["reader"]

    expand = driver.find_element(By.CSS_SELECTOR, '[data-companion-state-control="full"]')
    page.click('[data-companion-state-control="full"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")
    expanded_metrics = driver.execute_script(
        """
        const panel = document.querySelector('[data-study-companion]');
        const rect = panel.getBoundingClientRect();
        return {
          position: getComputedStyle(panel).position,
          left: rect.left,
          top: rect.top,
          width: rect.width,
          viewportWidth: window.innerWidth,
          bodyOverflow: getComputedStyle(document.body).overflow,
        };
        """
    )
    assert expanded_metrics["position"] == "fixed"
    assert expanded_metrics["left"] <= 12
    assert expanded_metrics["top"] <= 12
    assert expanded_metrics["width"] >= expanded_metrics["viewportWidth"] - 24
    assert expanded_metrics["bodyOverflow"] == "hidden"
    assert expand.get_attribute("aria-label") == "Collapse Study Companion"

    page.click('[data-companion-state-control="full"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    assert driver.execute_script(
        "return getComputedStyle(document.querySelector('[data-study-companion]')).position;"
    ) == "sticky"
    assert expand.get_attribute("aria-label") == "Expand Study Companion"

    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    page.click('[data-companion-deeper] button[data-companion-resource="browse_research"]')
    library = wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"))
    )
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")
    assert library.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research library"
    archaeology = library.find_element(
        By.XPATH,
        ".//nav[contains(@class, 'unified-research-collections')]//button[normalize-space()='Archaeology collection']",
    )
    archaeology.click()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'archaeology';"
    ))
    host = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]")
    canonical_heading = WebDriverWait(driver, 90).until(lambda browser: next((heading for heading in browser.find_elements(
        By.CSS_SELECTOR, "[data-companion-resource-host] h3"
    ) if heading.text == "Archaeology & Ancient History"), False))
    assert canonical_heading.is_displayed()
    assert host.get_attribute("aria-busy") == "false"
    back = driver.find_element(By.CSS_SELECTOR, "[data-companion-back]")
    assert back.is_displayed()
    assert back.get_attribute("tabindex") != "-1"
    assert driver.find_element(By.CSS_SELECTOR, "#chapter-reader").is_displayed()

    back.click()
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-companion-resource-host] .unified-research-header h3').text == "Research library")
    driver.find_element(By.CSS_SELECTOR, "[data-companion-back]").click()
    wait.until(lambda _driver: "is-resource-detail" not in _driver.find_element(By.CSS_SELECTOR, ".study-companion").get_attribute("class"))
    assert driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]").is_displayed()


def test_recommendations_differ_by_biblical_genre(driver, wait, base_url):
    driver.set_window_size(1366, 900)
    HomePage(driver, wait, base_url).open().wait_loaded()

    ranked = driver.execute_script(
        """
        const engine = window.BHFStudyRecommendations;
        const available = Object.fromEntries(
          Object.keys(engine.resources).map((id) => [id, {state: 'available', available: true, count: 1}])
        );
        return {
          genesis: engine.rank({book: 'Genesis', hasPassageSelection: true}, available).recommended.map((item) => item.id),
          psalms: engine.rank({book: 'Psalms', hasPassageSelection: true}, available).recommended.map((item) => item.id),
          romans: engine.rank({book: 'Romans', hasPassageSelection: true}, available).recommended.map((item) => item.id),
          explicitOnly: engine.rank(
            {book: 'John', hasPassageSelection: true},
            {resources: {
              commentary: {state: 'available', available: true, count: 2},
              maps: {state: 'unavailable', available: false, count: 0},
            }}
          ).all.map((item) => item.id),
        };
        """
    )
    assert ranked["genesis"] != ranked["psalms"]
    assert ranked["psalms"] != ranked["romans"]
    assert "literary_context" in ranked["psalms"]
    assert "original_audience" in ranked["romans"]
    assert ranked["explicitOnly"] == ["commentary"]


def test_chapter_companion_uses_one_compact_context_request(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()

    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.scope === 'chapter';"
    ))
    chapter_context = driver.execute_script("return window.BHFStudyCompanion.getContext();")
    assert chapter_context["reference"] == "John 1"
    assert all("state" in value and "count" in value for value in chapter_context["resources"].values())

    driver.execute_script(
        """
        window.__companionRequests = [];
        document.addEventListener('bhf:companion-context-request', (event) => {
          window.__companionRequests.push(event.detail.url);
        });
        """
    )
    driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="2"] .verse-text').click()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.reference === 'John 1:2';"
    ))
    requests = driver.execute_script("return window.__companionRequests;")
    translation = str(driver.execute_script(
        "return window.BHFStudySelection.getState().translation;"
    )).lower()
    assert requests == [
        "/api/study/companion-context?book=John&chapter=1&verse_start=2&verse_end=2&selected_verses=2"
        f"&translation={translation}"
    ]
    assert "passage_text" not in requests[0]


def test_bible_reference_follows_selection_while_explore_is_open(driver, wait, base_url):
    driver.set_window_size(1440, 1000)
    HomePage(driver, wait, base_url).open().wait_loaded()

    first_verse = driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text',
    )
    first_verse.click()
    reference = driver.find_element(By.CSS_SELECTOR, "[data-passage-action-reference]")
    wait.until(lambda _driver: reference.text == "John 1:1")

    driver.execute_script(
        "window.BHFStudyCompanion.showOverview({mode: 'explore', focus: false, history: false});"
    )
    wait.until(
        lambda _driver: _driver.execute_script(
            "return window.BHFStudyCompanion.getState().mode === 'explore';"
        )
    )

    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="2"] .verse-text',
    ).click()

    wait.until(lambda _driver: reference.text == "John 1:1-2")
    assert driver.execute_script(
        "return window.BHFStudySelection.getState().reference;"
    ) == "John 1:1-2"


def test_explore_browses_resources_without_a_verse_selection(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    assert driver.execute_script("return window.BHFStudySelection.getState().level;") == "chapter"

    driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]').click()
    people = wait.until(EC.element_to_be_clickable((
        By.CSS_SELECTOR,
        '[data-companion-recommended] [data-companion-research-subject="people_events_relationships"]',
    )))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", people)
    wait.until(
        lambda _driver: _driver.execute_script(
            """
            const resource = arguments[0].getBoundingClientRect();
            const dock = document.querySelector('[data-app-dock]').getBoundingClientRect();
            return resource.bottom <= dock.top;
            """,
            people,
        )
    )
    people.click()
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")))
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library"
    ).get_attribute("aria-busy") == "false")

    shell_class = driver.find_element(By.CSS_SELECTOR, ".study-companion").get_attribute("class")
    assert "is-native-resource" in shell_class
    library = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")
    assert library.find_element(By.CSS_SELECTOR, ".unified-research-header h3").text == "Research library"
    assert library.find_element(By.CSS_SELECTOR, 'select[name="subject"]').get_attribute("value") == "people_events_relationships"
    selection = driver.execute_script("return window.BHFStudySelection.getState();")
    assert selection["level"] == "chapter"
    assert selection["selectedVerses"] == []


def test_mobile_sheet_drag_snap_and_non_gesture_controls(driver, wait, base_url):
    from selenium.webdriver.common.keys import Keys

    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text').click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")

    peek = driver.find_element(By.CSS_SELECTOR, ".companion-peek")
    _drag_sheet(driver, peek, -430)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    page.click(".companion-collapse-button")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")

    peek = driver.find_element(By.CSS_SELECTOR, ".companion-peek")
    _drag_sheet(driver, peek, -10)
    assert panel.get_attribute("data-companion-state") == "peek"

    page.click(".companion-peek")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    page.click('[data-companion-state-control="full"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")

    handle = driver.find_element(By.CSS_SELECTOR, ".companion-sheet-handle")
    _drag_sheet(driver, handle, 300)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    overview = driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]")
    scroll_style = driver.execute_script(
        "const style = getComputedStyle(arguments[0]); return {overflowY: style.overflowY, touchAction: style.touchAction};",
        overview,
    )
    assert scroll_style["overflowY"] == "auto"
    assert scroll_style["touchAction"] != "none"

    driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")


def test_stale_context_response_cannot_replace_newer_selection(driver, wait, base_url):
    wait = WebDriverWait(driver, 90)
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion?.getContext?.()?.scope === 'chapter';"
    ))

    driver.execute_script(
        """
        window.__originalCompanionFetch = window.fetch;
        window.__delayedCompanionRequests = [];
        window.fetch = async function(url, options = {}) {
          const value = String(url);
          if (!value.includes('/api/study/companion-context')) {
            return window.__originalCompanionFetch(url, options);
          }
          const parsed = new URL(value, window.location.origin);
          const verse = Number(parsed.searchParams.get('verse_start'));
          window.__delayedCompanionRequests.push(verse);
          await new Promise((resolve) => setTimeout(resolve, verse === 3 ? 500 : 20));
          return new Response(JSON.stringify({
            reference: `John 1:${verse}`,
            scope: 'passage',
            resources: {commentary: {state: 'available', available: true, count: verse}},
            entities: {people: [], places: [], themes: []},
            summaries: {},
            subsystems: {},
          }), {status: 200, headers: {'Content-Type': 'application/json'}});
        };
        """
    )
    try:
        driver.execute_script(
            "window.BHFStudySelection.setSelection({book: 'John', chapter: 1, startVerse: 3, endVerse: 3, selectedVerses: [3], selectedText: 'All things were made through him.', translation: 'asv'}, 'race-test');"
        )
        wait.until(lambda _driver: 3 in _driver.execute_script("return window.__delayedCompanionRequests;"))
        driver.execute_script(
            "window.BHFStudySelection.setSelection({book: 'John', chapter: 1, startVerse: 14, endVerse: 14, selectedVerses: [14], selectedText: 'The Word became flesh.', translation: 'asv'}, 'race-test');"
        )
        wait.until(lambda _driver: _driver.execute_script(
            "return window.BHFStudyCompanion.getContext()?.reference === 'John 1:14';"
        ))
        driver.execute_async_script("const done = arguments[0]; setTimeout(done, 650);")
        assert driver.execute_script("return window.BHFStudyCompanion.getContext().reference;") == "John 1:14"
    finally:
        driver.execute_script("window.fetch = window.__originalCompanionFetch;")


def test_native_resource_never_renders_previous_selection_context(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()

    driver.execute_script(
        """
        window.__ui05OriginalFetch = window.fetch;
        window.__ui05MapRequests = [];
        window.__ui05DelayedMapRequests = [];
        const mapResponse = (path, verse) => {
          const reference = `John 1:${verse}`;
          const body = path.endsWith('/places-for-passage')
            ? {
                reference,
                passage_text: '',
                markers: [{
                  id: `place-${verse}`,
                  name: verse === 4 ? 'A stale place' : 'B current place',
                  title: verse === 4 ? 'A stale place' : 'B current place',
                  latitude: 31.7,
                  longitude: 35.2,
                  aliases: [],
                  periods: [],
                }],
                matched_place_ids: [`place-${verse}`],
                matched_terms: {},
                match_count: 1,
                empty_state: false,
              }
            : {
                reference,
                passage_text: '',
                routes: [],
                matched_route_ids: [],
                matched_terms: {},
                match_count: 0,
                empty_state: true,
              };
          return new Response(JSON.stringify(body), {
            status: 200,
            headers: {'Content-Type': 'application/json'},
          });
        };
        window.fetch = async function(url, options = {}) {
          const value = String(url);
          const parsed = new URL(value, window.location.origin);
          const isPlaceRequest = parsed.pathname === '/api/maps/places-for-passage';
          const isRouteRequest = parsed.pathname === '/api/maps/routes-for-passage';
          if (!isPlaceRequest && !isRouteRequest) return window.__ui05OriginalFetch(url, options);
          const verse = Number(parsed.searchParams.get('verse_start'));
          window.__ui05MapRequests.push({path: parsed.pathname, verse});
          if (verse === 4) {
            return await new Promise((resolve) => {
              window.__ui05DelayedMapRequests.push({
                resolve,
                response: mapResponse(parsed.pathname, verse),
              });
            });
          }
          return mapResponse(parsed.pathname, verse);
        };
        """
    )
    try:
        driver.execute_script(
            """
            window.BHFStudySelection.setSelection({book: 'John', chapter: 1, startVerse: 4, endVerse: 4, selectedVerses: [4], selectedText: 'Selection A', translation: 'kjv'}, 'stale-resource-test');
            window.__ui05FirstMapOpen = window.BHFStudyCompanion.openResource('maps', {
              mapFocus: {kind: 'place', targetId: 'place-4'},
            });
            """
        )
        wait.until(lambda _driver: _driver.execute_script("return window.__ui05DelayedMapRequests.length === 2;"))

        driver.execute_script(
            """
            window.BHFStudySelection.setSelection({book: 'John', chapter: 1, startVerse: 5, endVerse: 5, selectedVerses: [5], selectedText: 'Selection B', translation: 'kjv'}, 'stale-resource-test');
            """
        )
        latest_map_open = driver.execute_async_script(
            """
            const done = arguments[0];
            window.BHFStudyCompanion.openResource('maps', {
              mapFocus: {kind: 'place', targetId: 'place-5'},
            })
              .then(() => done({ok: true}))
              .catch((error) => done({ok: false, error: String(error)}));
            """
        )
        assert latest_map_open == {"ok": True}, latest_map_open
        wait.until(lambda _driver: "B current place" in _driver.find_element(By.CSS_SELECTOR, "#map-details").text)
        assert driver.find_element(By.CSS_SELECTOR, "#map-panel-reference").text == "John 1:5"

        first_map_open = driver.execute_async_script(
            """
            const done = arguments[0];
            window.__ui05DelayedMapRequests.forEach((request) => request.resolve(request.response));
            window.__ui05FirstMapOpen
              .then(() => done({ok: true}))
              .catch((error) => done({ok: false, error: String(error)}));
            """
        )
        assert first_map_open == {"ok": True}, first_map_open
        assert "A stale place" not in driver.find_element(By.CSS_SELECTOR, "#map-details").text
        assert "B current place" in driver.find_element(By.CSS_SELECTOR, "#map-details").text
        assert driver.find_element(By.CSS_SELECTOR, "#map-panel-reference").text == "John 1:5"
    finally:
        driver.execute_script("window.fetch = window.__ui05OriginalFetch;")


def test_save_passage_state_follows_exact_current_selection(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    button = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')

    def select(verse, text):
        driver.execute_script(
            """
            window.BHFStudySelection.setSelection({
              book: 'John', chapter: 1,
              startVerse: arguments[0], endVerse: arguments[0], selectedVerses: [arguments[0]],
              selectedText: arguments[1], translation: 'asv'
            }, 'save-state-test');
            window.BHFStudyCompanion.showOverview({state: 'study', focus: false, reload: false, history: false});
            """,
            verse,
            text,
        )
        wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
        wait.until(lambda _driver: _driver.execute_script(
            "return document.querySelector('[data-study-companion]').getAnimations().every(animation => animation.playState !== 'running');"
        ))

    select(33, "Selection A")
    wait.until(lambda _driver: button.is_enabled())
    driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", button)
    wait.until(lambda _driver: _driver.execute_script(
        "const button=arguments[0], rect=button.getBoundingClientRect(); const hit=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2); return hit===button || button.contains(hit);",
        button,
    ))
    button.click()
    wait.until(lambda _driver: button.get_attribute("data-saved") == "true")
    assert "Passage Saved" in button.text
    assert button.get_attribute("aria-label") == "John 1:33 is saved"

    select(34, "Selection B")
    wait.until(lambda _driver: button.is_enabled() and button.get_attribute("data-saved") == "false")
    assert button.text == "☆ Save Passage"
    assert "John 1:34 is saved" not in button.get_attribute("aria-label")

    select(33, "Selection A")
    wait.until(lambda _driver: button.get_attribute("data-saved") == "true")
    assert "Passage Saved" in button.text


def test_save_passage_requires_a_verse_or_range_selection(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    button = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')

    assert driver.execute_script(
        "return window.BHFStudySelection.getState().hasPassageSelection;"
    ) is False
    assert not button.is_enabled()
    assert button.get_attribute("aria-disabled") == "true"
    assert button.get_attribute("aria-label") == "Save Passage unavailable; select a verse or passage"

    driver.execute_script(
        """
        window.BHFStudySelection.setSelection({
          book: 'John', chapter: 1,
          startVerse: 45, endVerse: 45, selectedVerses: [45],
          selectedText: 'Single verse', translation: 'asv'
        }, 'save-selection-test');
        """
    )
    wait.until(lambda _driver: button.get_attribute("data-save-state") == "not-saved")
    assert button.is_enabled()
    assert button.get_attribute("aria-disabled") == "false"

    driver.execute_script(
        """
        window.BHFStudySelection.setSelection({
          book: 'John', chapter: 1,
          startVerse: 45, endVerse: 46, selectedVerses: [45, 46],
          selectedText: 'Verse range', translation: 'asv'
        }, 'save-selection-test');
        """
    )
    wait.until(lambda _driver: button.get_attribute("data-save-state") == "not-saved")
    assert button.is_enabled()
    assert button.get_attribute("aria-label") == "Save John 1:45-46"

    driver.execute_script(
        "window.BHFStudySelection.setChapter({book: 'John', chapter: 1, translation: 'asv'}, 'save-selection-test');"
    )
    wait.until(lambda _driver: not button.is_enabled())
    assert driver.execute_script(
        "return window.BHFStudySelection.getState().hasPassageSelection;"
    ) is False
    assert button.get_attribute("data-save-state") == "not-saved"
    assert button.get_attribute("aria-disabled") == "true"
    assert button.get_attribute("aria-label") == "Save Passage unavailable; select a verse or passage"


def test_saved_passage_empty_and_unavailable_states_are_distinct(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    button = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')

    driver.execute_script(
        """
        window.BHFStudySelection.setSelection({
          book: 'John', chapter: 2,
          startVerse: 1, endVerse: 1, selectedVerses: [1],
          selectedText: 'Successful empty lookup', translation: 'asv'
        }, 'saved-lookup-test');
        """
    )
    wait.until(lambda _driver: button.get_attribute("data-save-state") == "not-saved")
    assert button.is_enabled()
    assert button.get_attribute("data-saved") == "false"
    assert button.get_attribute("aria-label") == "Save John 2:1"

    driver.execute_script(
        """
        window.__originalSavedLookupRead = window.BHFOfflineDB.readApiResponse;
        window.BHFOfflineDB.readApiResponse = function(url) {
          if (String(url).includes('/api/saved-studies?') && String(url).includes('chapter=3')) {
            return Promise.reject(new Error('lookup unavailable'));
          }
          return window.__originalSavedLookupRead.call(this, url);
        };
        window.BHFStudySelection.setSelection({
          book: 'John', chapter: 3,
          startVerse: 1, endVerse: 1, selectedVerses: [1],
          selectedText: 'Failed lookup', translation: 'asv'
        }, 'saved-lookup-test');
        """
    )
    try:
        wait.until(lambda _driver: button.get_attribute("data-save-state") == "unavailable")
        assert not button.is_enabled()
        assert button.get_attribute("data-saved") == "unknown"
        assert button.get_attribute("aria-busy") == "false"
        assert button.get_attribute("aria-disabled") == "true"
        assert "saved status could not be confirmed" in button.get_attribute("aria-label")
    finally:
        driver.execute_script(
            "window.BHFOfflineDB.readApiResponse = window.__originalSavedLookupRead;"
        )


def test_successful_save_reloads_saved_studies_once(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    button = driver.find_element(By.CSS_SELECTOR, '[data-companion-action="save"]')

    driver.execute_script(
        """
        window.BHFStudySelection.setSelection({
          book: 'John', chapter: 1,
          startVerse: 49, endVerse: 49, selectedVerses: [49],
          selectedText: 'Single reload regression', translation: 'asv'
        }, 'save-reload-test');
        window.BHFStudyCompanion.showOverview({
          state: 'study', focus: false, reload: false, history: false
        });
        """
    )
    wait.until(
        lambda _driver: button.is_displayed()
        and button.is_enabled()
        and button.get_attribute("data-save-state") == "not-saved"
    )

    driver.execute_script(
        """
        window.__originalSavedStudyRead = window.BHFOfflineDB.readApiResponse;
        window.__originalSavedStudyUpsert = window.BHFOfflineDB.upsertOfflineSavedStudy;
        window.__savedStudyReadCount = 0;
        window.__savedStudyUpsertCount = 0;
        window.BHFOfflineDB.readApiResponse = function(url) {
          if (String(url).startsWith('/api/saved-studies?')) window.__savedStudyReadCount += 1;
          return window.__originalSavedStudyRead.call(this, url);
        };
        window.BHFOfflineDB.upsertOfflineSavedStudy = function(payload) {
          window.__savedStudyUpsertCount += 1;
          return window.__originalSavedStudyUpsert.call(this, payload);
        };
        """
    )
    try:
        page.click('[data-companion-action="save"]')
        wait.until(lambda _driver: button.get_attribute("data-save-state") == "saved")
        assert "Passage Saved" in button.text
        counts = driver.execute_script(
            "return {reads: window.__savedStudyReadCount, upserts: window.__savedStudyUpsertCount};"
        )
        assert counts == {"reads": 1, "upserts": 1}
    finally:
        driver.execute_script(
            """
            window.BHFOfflineDB.readApiResponse = window.__originalSavedStudyRead;
            window.BHFOfflineDB.upsertOfflineSavedStudy = window.__originalSavedStudyUpsert;
            """
        )


def test_browser_back_unwinds_resource_then_companion_overview(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")

    driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text').click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")
    selection = driver.execute_script("return window.BHFStudySelection.getState().reference;")
    driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    driver.execute_script("window.BHFStudyCompanion.openResource('maps');")
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'maps';"
    ))

    driver.back()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === null;"
    ))
    assert panel.get_attribute("data-companion-state") == "study"
    assert driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]").is_displayed()

    driver.back()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "peek")
    assert driver.current_url.startswith(base_url)
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;") == selection

    driver.forward()
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    assert driver.execute_script("return window.BHFStudyCompanion.getState().resource;") is None
    driver.forward()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'maps';"
    ))
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;") == selection


def test_discovery_keeps_nonconsecutive_scope_relationship_and_browser_history(driver, wait, ne11d1_base_url):
    HomePage(driver, wait, ne11d1_base_url).open().wait_loaded()
    driver.execute_script(
        """
        const context = {
          reference: 'Isaiah 6:1-3',
          passage_discovery: {
            status: 'complete',
            records: [{
              id: 'connection:temple-vision',
              domain: 'ckl',
              record_kind: 'curated_relationship',
              title: 'Temple vision',
              summary: 'Isaiah describes the Holy One enthroned in a temple setting.',
              evidence_category: 'interpretive_association',
              caution: 'This is an interpretive connection, not proof of a specific event.',
              curation: {
                curation_status: 'curated_for_explorer',
                textual_observation: 'Isaiah describes the Holy One enthroned in a temple setting.',
                why: 'The temple setting shapes the vision imagery.',
                uncertainty: 'This is an interpretation, not proof of a specific historical event.',
                supporting_ckl_sources: [{object_id: 'temple-theme', source_id: 'isaiah-study'}]
              },
              applicable_passage_anchors: [{
                reference: 'Isaiah 6:1-8',
                relationship: 'interpretive_association',
                scope: 'verse',
                relationship_scope: 'partial_chapter'
              }],
              navigation: {kind: 'canonical_object', target_id: 'temple-theme'},
              supporting_ckl_sources: [{
                id: 'isaiah-study', object_id: 'temple-theme', title: 'Isaiah Study',
                author: 'A. Scholar', year: 2001, locator: 'pp. 2–4'
              }]
            }]
          }
        };
        const canonical = {
          id: 'temple-theme', title: 'Temple', summary: 'Temple imagery in Isaiah.',
          scripture_references: ['Isaiah 6:1-8'], sources: [], evidence_items: [], claims: []
        };
        const originalRequest = window.BHFApi.requestJson.bind(window.BHFApi);
        window.BHFCompanionContext.clear();
        window.BHFApi.requestJson = async (url, ...args) => {
          if (String(url).startsWith('/api/study/companion-context?')) return context;
          if (url === '/api/canonical/objects/temple-theme') return canonical;
          return originalRequest(url, ...args);
        };
        window.BHFStudySelection.setSelection({
          book: 'Isaiah', chapter: 6, startVerse: 1, endVerse: 3,
          selectedVerses: [1, 3], selectedText: 'Selected verses', translation: 'asv',
        }, 'discovery-test');
        window.BHFStudyCompanion.showOverview({focus: false});
        """
    )
    entry = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".companion-discovery-entry",
    ))
    scope_note = driver.find_element(By.CSS_SELECTOR, "[data-companion-discovery-scope-note]")
    assert scope_note.text == "Showing research linked to selected verses 1, 3 in Isaiah 6."
    entry.click()

    relationship = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".companion-discovery-relationship",
    ))
    assert "Partial-chapter relationship" in relationship.text
    assert "Isaiah 6:1-8" in relationship.text
    assert "Textual observation" in relationship.text
    assert "Interpretive connection" in relationship.text
    assert "your selected verses are 1, 3" in relationship.text
    assert "Isaiah Study" in relationship.text
    assert "interpretive connection, not proof" in relationship.text

    selection = driver.execute_script("return window.BHFStudySelection.getState();")
    assert selection["selectedVerses"] == [1, 3]
    driver.back()
    wait.until(lambda browser: not browser.find_elements(
        By.CSS_SELECTOR, ".companion-discovery-relationship",
    ))
    driver.forward()
    relationship = wait.until(lambda browser: browser.find_element(
        By.CSS_SELECTOR, ".companion-discovery-relationship",
    ))
    assert "Isaiah 6:1-8" in relationship.text
    assert driver.execute_script("return window.BHFStudySelection.getState().selectedVerses.join(',');") == "1,3"


def test_breakpoint_and_orientation_transitions_preserve_resource_and_selection(driver, wait, base_url):
    driver.set_window_size(1024, 768)
    HomePage(driver, wait, base_url).open().wait_loaded()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    driver.set_window_size(768, 1024)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "closed")
    driver.set_window_size(1024, 768)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")

    driver.execute_script(
        "window.BHFStudySelection.setSelection({book: 'John', chapter: 1, startVerse: 7, endVerse: 7, selectedVerses: [7], selectedText: 'Selection remains', translation: 'asv'}, 'resize-test');"
    )
    driver.execute_script("window.BHFStudyCompanion.openResource('canonical');")
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'canonical';"
    ))

    driver.set_window_size(768, 1024)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;") == "John 1:7"
    assert driver.execute_script("return window.BHFStudyCompanion.getState().resource;") == "canonical"

    driver.set_window_size(1024, 768)
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "study")
    assert driver.execute_script("return window.BHFStudyCompanion.getState().resource;") == "canonical"
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;") == "John 1:7"


def test_companion_context_cache_refreshes_after_explicit_invalidation(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()

    result = driver.execute_async_script(
        """
        const done = arguments[0];
        const selection = {book: 'Romans', chapter: 16, startVerse: 1, endVerse: 1, translation: 'asv'};
        const originalFetch = window.fetch;
        let calls = 0;
        window.fetch = async function(url, options = {}) {
          const parsed = new URL(String(url), window.location.origin);
          if (
            parsed.pathname !== '/api/study/companion-context'
            || parsed.searchParams.get('book') !== selection.book
            || Number(parsed.searchParams.get('chapter')) !== selection.chapter
          ) return originalFetch(url, options);
          calls += 1;
          return new Response(JSON.stringify({
            reference: 'Romans 16:1', scope: 'passage',
            resources: {commentary: {state: 'available', available: true, count: calls}},
            entities: {people: [], places: [], themes: []}, summaries: {}, subsystems: {}
          }), {status: 200, headers: {'Content-Type': 'application/json'}});
        };
        (async () => {
          window.BHFCompanionContext.clear();
          const first = await window.BHFCompanionContext.load(selection);
          const cached = await window.BHFCompanionContext.load(selection);
          window.BHFCompanionContext.invalidate(selection);
          const refreshed = await window.BHFCompanionContext.load(selection);
          window.fetch = originalFetch;
          done({calls, first: first.resources.commentary.count, cached: cached.resources.commentary.count, refreshed: refreshed.resources.commentary.count});
        })().catch((error) => {
          window.fetch = originalFetch;
          done({error: String(error)});
        });
        """
    )
    assert result == {"calls": 2, "first": 1, "cached": 1, "refreshed": 2}


def test_explore_canonical_entity_detail_stays_native(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    page.click('[data-testid="app-dock-explore"]')
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().mode === 'explore';"
    ))
    page.click('[data-companion-explore-catalogue] [data-companion-deeper] button[data-companion-resource="browse_research"]')
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library")))
    from selenium.webdriver.support.ui import Select
    wait.until(EC.presence_of_element_located((
        By.CSS_SELECTOR,
        '[data-companion-resource-host] select[name="source"] option[value="canonical_knowledge_library"]',
    )))
    select = driver.find_element(By.CSS_SELECTOR, '[data-companion-resource-host] select[name="source"]')
    Select(select).select_by_value("canonical_knowledge_library")
    page.click("[data-companion-resource-host] .unified-research-record .unified-research-detail")
    host = driver.find_element(By.CSS_SELECTOR, "[data-companion-resource-host]")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] h3")))
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getState().resource === 'canonical';"
    ))
    assert "is-native-resource" in driver.find_element(By.CSS_SELECTOR, ".study-companion").get_attribute("class")
    assert host.find_element(By.CSS_SELECTOR, "[data-canonical-object-id]").get_attribute("data-canonical-object-id")
    assert host.find_element(By.CSS_SELECTOR, "h3").text.strip()
    assert not host.find_elements(By.CSS_SELECTOR, ".unified-research-library")
    assert not driver.find_element(By.CSS_SELECTOR, "#workspace-pane-context").is_displayed()

    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    page.click('[data-companion-state-control="closed"]')
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "closed")


def test_archaeology_passage_card_shows_its_curated_evidence_and_provenance(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script(
        """
        window.BHFStudySelection.setSelection({
          book: "John", chapter: 9, startVerse: 7, endVerse: 11,
          selectedVerses: [7, 8, 9, 10, 11], selectedText: "John 9:7-11",
          translation: "KJV", reference: "John 9:7-11", hasPassageSelection: true,
        }, "archaeology-detail-test");
        """
    )
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection.getState().reference === 'John 9:7-11';"
    ))
    driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        window.BHFStudyCompanion.openResource("archaeology", {state: "full"})
          .then(() => done())
          .catch((error) => done(String(error)));
        """
    )
    card = wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR,
        '[data-companion-resource-host] .companion-archaeology-passage-card[data-archaeology-scope="passage_linked"]',
    )))
    assert card.find_element(By.CSS_SELECTOR, "h4").text == "Pool of Siloam"
    card_text = card.text
    assert "John 9:7-11 · Direct passage context" in card_text
    assert "The record identifies the place, object, or setting named in the passage." in card_text
    assert "Direct passage evidence" in card_text
    assert "It is direct topographical context for John 9:7–11" in card_text
    assert "Source record" in card_text
    assert "External evidence sources" in card_text
    assert "Uncertainty" in card_text


def test_word_study_choice_updates_and_restores_shared_selection(driver, wait, base_url):
    driver.set_window_size(390, 844)
    HomePage(driver, wait, base_url).open().wait_loaded()
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="1"] .verse-text',
    ).click()

    result = driver.execute_async_script(
        """
        const done = arguments[0];
        window.BHFStudyCompanion.openResource('word_study')
          .then(() => done({ok: true}))
          .catch((error) => done({ok: false, error: String(error)}));
        """
    )
    assert result["ok"], result
    choice = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-word-study-position]")))
    choice.click()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudySelection.getState().level === 'word';"
    ))
    selected_word = driver.execute_script("return window.BHFStudySelection.getState().selectedWord;")
    assert selected_word["wordPosition"] > 0
    assert selected_word["surfaceForm"]

    wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-word-study-back]"))).click()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudySelection.getState().level === 'verse';"
    ))
    assert driver.execute_script("return window.BHFStudySelection.getState().selectedWord;") is None


def test_my_study_consolidates_personal_material(driver, wait, base_url):
    driver.set_window_size(390, 844)
    page = HomePage(driver, wait, base_url).open().wait_loaded()
    driver.execute_script(
        """
        const updatedAt = new Date().toISOString();
        localStorage.setItem("bhf-recent-passages", JSON.stringify({
          version: 1,
          updatedAt,
          passages: [{book: "Psalms", chapter: 82, verseStart: 1, verseEnd: 1,
            selectedVerses: [1], reference: "Psalms 82:1", updatedAt}],
        }));
        """
    )
    driver.refresh()
    page.wait_loaded()

    driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-notes"]').click()
    panel = driver.find_element(By.CSS_SELECTOR, "[data-study-companion]")
    wait.until(lambda _driver: panel.get_attribute("data-companion-state") == "full")
    wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#workspace-pane-notes")))

    visible_tabs = [
        tab.text
        for tab in driver.find_elements(By.CSS_SELECTOR, "[data-workspace-tab]")
        if tab.is_displayed()
    ]
    assert visible_tabs == ["Notes", "Highlights", "Saved", "Recent passages"]
    assert driver.find_element(By.CSS_SELECTOR, '[data-testid="new-note-panel-button"]').is_displayed()
    driver.find_element(By.CSS_SELECTOR, '[data-testid="recent-tab"]').click()
    wait.until(lambda _driver: _driver.find_element(
        By.CSS_SELECTOR, "#workspace-pane-recent"
    ).is_displayed())
    recent = driver.find_element(
        By.CSS_SELECTOR, "#workspace-pane-recent [data-recent-passages]"
    )
    assert recent.is_displayed()
    assert [item.text for item in recent.find_elements(
        By.CSS_SELECTOR, "[data-recent-passage]"
    )] == ["Psalms 82:1"]


def test_tyndale_companion_tab_remains_independent_and_follows_chapter_and_selection(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().assert_shell_visible()
    wait.until(lambda _driver: driver.execute_script("return Boolean(window.BHFCommentary);"))
    wait.until(lambda _driver: "John 1" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    driver.execute_script(
        """
        const originalRequest = window.BHFApi.requestJson.bind(window.BHFApi);
        window.__tyndaleRequests = [];
        window.BHFApi.requestJson = async (url, options, fallback) => {
          const value = String(url);
          if (!value.startsWith('/api/commentary/')) return originalRequest(url, options, fallback);
          window.__tyndaleRequests.push(value);
          if (value.endsWith('/12')) return {available: false, reason: 'commentary_not_installed'};
          const chapter = Number(value.match(/\\/(\\d+)$/)?.[1] || 1);
          return {
            available: true, book: 'Mark', chapter,
            entries: [{
              id: `tyndale-${chapter}`, title: `Tyndale note ${chapter}`,
              kind: 'study_note', body: `Published Tyndale text for ${chapter}.`,
              anchor: {book: 'Mark', start_chapter: chapter, start_verse: 4, end_chapter: chapter, end_verse: 4},
            }],
            source: {name: 'Tyndale Open Study Notes', attribution: 'Published secondary study notes'},
          };
        };
        """
    )
    tab = driver.find_element(By.CSS_SELECTOR, '[data-workspace-tab="commentary"]')
    driver.execute_script("window.BHFStudyActions.openWorkspaceTab('commentary');")
    wait.until(lambda _driver: tab.get_attribute("aria-selected") == "true")
    result = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          await window.BHFCommentary.loadChapter('Mark', 10);
          window.BHFCommentary.focusSelection({book: 'Mark', chapter: 10, startVerse: 4, endVerse: 4});
          const focused = document.querySelector('[data-commentary-body] .commentary-entry')?.classList.contains('is-focused');
          await window.BHFCommentary.loadChapter('Mark', 11);
          const chapterTwo = document.querySelector('[data-commentary-body]').textContent;
          await window.BHFCommentary.loadChapter('Mark', 12);
          const missingDatabase = document.querySelector('[data-commentary-body]').textContent;
          done({focused, chapterTwo, missingDatabase, requests: window.__tyndaleRequests});
        })().catch((error) => done({error: String(error)}));
        """
    )

    assert "error" not in result, result
    assert result["focused"] is True
    assert "Published Tyndale text for 11." in result["chapterTwo"]
    assert "not installed" in result["missingDatabase"].lower()
    assert "/api/commentary/Mark/10" in result["requests"]
    assert "/api/commentary/Mark/11" in result["requests"]
    assert "/api/commentary/Mark/12" in result["requests"]
    assert result["requests"].count("/api/commentary/Mark/11") == 1
    assert tab.get_attribute("data-workspace-tab") == "commentary"
    assert driver.find_element(By.CSS_SELECTOR, "[data-commentary-panel]").get_attribute("aria-label") == "Tyndale Study Notes"


def test_reader_chapter_change_starts_tyndale_loading_before_scripture_response(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().assert_shell_visible()
    wait.until(lambda _driver: "John 1" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    page = BibleReaderPage(driver, wait, base_url)
    driver.execute_script(
        """
        const originalRequest = window.BHFApi.requestJson.bind(window.BHFApi);
        window.BHFApi.requestJson = (url, options, fallback) => {
          if (String(url) === '/api/commentary/Genesis/1') {
            return Promise.resolve({
              available: true, book: 'Genesis', chapter: 1,
              entries: [{
                id: 'genesis-introduction', kind: 'book_introduction',
                title: 'Genesis introduction', body: 'Old Genesis introduction.',
                anchor: {book: 'Genesis', start_chapter: null, start_verse: null, end_chapter: null, end_verse: null},
              }],
              source: {name: 'Tyndale Open Study Notes', attribution: 'Published attribution.'},
            });
          }
          return originalRequest(url, options, fallback);
        };
        """
    )
    page.select_book("Genesis")
    wait.until(lambda _driver: "Genesis 1" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    wait.until(lambda _driver: "Old Genesis introduction." in _driver.find_element(By.CSS_SELECTOR, "[data-companion-tyndale-card-slot]").text)

    fixture = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          const translation = document.querySelector('[data-testid="translation-select"]')?.value || 'asv';
          const bibleUrl = `/api/bible/Genesis/4?translation=${encodeURIComponent(translation)}`;
          const response = await fetch(bibleUrl);
          if (!response.ok) throw new Error(`Genesis 4 fixture returned HTTP ${response.status}`);
          window.__genesisChapterTwoFixture = await response.json();
          const originalRequest = window.BHFApi.requestJson.bind(window.BHFApi);
          window.__bibleStarted = false;
          window.__tyndaleStarted = false;
          window.BHFApi.requestJson = (url, options, fallback) => {
            const value = String(url);
            if (value === bibleUrl) {
              window.__bibleStarted = true;
              return new Promise((resolve) => {
                window.__resolveBible = () => resolve(window.__genesisChapterTwoFixture);
              });
            }
          if (value === '/api/commentary/Genesis/4') {
              window.__tyndaleStarted = true;
              return new Promise((resolve) => {
                window.__resolveTyndale = () => resolve({
                  available: true, book: 'Genesis', chapter: 4,
                  entries: [{
                    id: 'genesis-chapter-four', kind: 'range_note',
                    title: 'Genesis 4 chapter note', body: 'New Genesis chapter four note.',
                    anchor: {book: 'Genesis', start_chapter: 4, start_verse: 1, end_chapter: 4, end_verse: 26},
                  }],
                  source: {name: 'Tyndale Open Study Notes', attribution: 'Published attribution.'},
                });
              });
            }
            return originalRequest(url, options, fallback);
          };
          done({translation, bibleUrl});
        })().catch((error) => done({error: String(error)}));
        """
    )
    assert "error" not in fixture, fixture

    page.set_chapter(4)
    wait.until(lambda _driver: _driver.execute_script("return window.__bibleStarted === true;"))
    before_scripture_response = driver.execute_script(
        """
        return {
          bibleStarted: window.__bibleStarted,
          tyndaleStarted: window.__tyndaleStarted,
          cardText: document.querySelector('[data-companion-tyndale-card-slot]')?.textContent || '',
        };
        """
    )
    try:
        assert before_scripture_response["tyndaleStarted"] is True
        assert "Old Genesis introduction." not in before_scripture_response["cardText"]
        assert "Loading Tyndale Study Notes for Genesis 4" in before_scripture_response["cardText"]
    finally:
        driver.execute_script("window.__resolveBible?.(); window.__resolveTyndale?.();")
        driver.execute_async_script(
            "const done = arguments[0]; setTimeout(() => { window.__resolveTyndale?.(); done(); }, 300);"
        )

    wait.until(lambda _driver: "Genesis 4" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    note = wait.until(EC.visibility_of_element_located((
        By.CSS_SELECTOR,
        '.companion-tyndale-card .tyndale-note[data-tyndale-entry-id="genesis-chapter-four"]',
    )))
    assert "Genesis 4 chapter note" in note.text
    note.find_element(By.CSS_SELECTOR, ".tyndale-note-details > summary").click()
    wait.until(lambda _driver: note.find_element(By.CSS_SELECTOR, ".tyndale-note-details").get_attribute("open") is not None)
    assert "New Genesis chapter four note." in note.text


def test_tyndale_context_card_tracks_selection_accessibility_and_restored_tabs(driver, wait, base_url):
    driver.set_window_size(1440, 1100)
    HomePage(driver, wait, base_url).open().assert_shell_visible()
    wait.until(lambda _driver: driver.execute_script("return Boolean(window.BHFCommentary && window.BHFStudySelection);"))
    wait.until(lambda _driver: "John 1" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    driver.execute_script(
        """
        const originalRequest = window.BHFApi.requestJson.bind(window.BHFApi);
        const source = {name: 'Tyndale Open Study Notes', attribution: 'Published by Tyndale House Publishers. CC BY-SA 4.0.'};
        const entry = (id, kind, title, body, book, startChapter, startVerse, endChapter, endVerse) => ({
          id, kind, title, body,
          anchor: {book, start_chapter: startChapter, start_verse: startVerse, end_chapter: endChapter, end_verse: endVerse},
        });
        const makePayload = (book, chapter, entries) => ({available: true, book, chapter, entries, source});
        const fixtures = {
          'Genesis/1': makePayload('Genesis', 1, [
            entry('genesis-summary', 'book_introduction_summary', 'Genesis summary', 'Published Genesis summary preview.', 'Genesis', null, null, null, null),
            entry('genesis-intro', 'book_introduction', 'Genesis introduction', 'Published full Genesis introduction for the selected book.', 'Genesis', null, null, null, null),
            entry('ruth-intro-cross-book', 'book_introduction', 'Ruth introduction', 'Wrong Ruth introduction must not appear in Genesis.', 'Ruth', null, null, null, null),
          ]),
          'Ruth/1': makePayload('Ruth', 1, [
            entry('ruth-intro', 'book_introduction', 'Ruth introduction', 'Published Ruth introduction for the selected book.', 'Ruth', null, null, null, null),
            entry('genesis-intro-cross-book', 'book_introduction', 'Genesis introduction', 'Wrong Genesis introduction must not appear in Ruth.', 'Genesis', null, null, null, null),
            entry('ruth-verse-four', 'verse_note', 'Ruth 1:4 note', 'Restored Ruth verse four note.', 'Ruth', 1, 4, 1, 4),
          ]),
          'Genesis/2': makePayload('Genesis', 2, [
            entry('genesis-chapter-two', 'range_note', 'Genesis 2 chapter note', 'Published Genesis chapter two note.', 'Genesis', 2, 1, 2, 25),
            entry('genesis-v1', 'verse_note', 'Genesis 2:1 note', 'Verse one only note.', 'Genesis', 2, 1, 2, 1),
            entry('genesis-v2', 'verse_note', 'Genesis 2:2 note', 'Verse two matching note.', 'Genesis', 2, 2, 2, 2),
            entry('genesis-v3', 'verse_note', 'Genesis 2:3 note', 'Verse three matching note.', 'Genesis', 2, 3, 2, 3),
            entry('genesis-v1-3', 'range_note', 'Genesis 2:1-3 note', 'Broader note spanning verses one through three.', 'Genesis', 2, 1, 2, 3),
            entry('genesis-other-intro', 'book_introduction', 'Genesis introduction', 'Introduction must not appear in chapter two.', 'Genesis', null, null, null, null),
          ]),
          'Genesis/4': makePayload('Genesis', 4, [
            entry('genesis-four', 'range_note', 'Genesis 4 chapter note', 'Newest Genesis four note.', 'Genesis', 4, 1, 4, 26),
          ]),
          'Ruth/4': makePayload('Ruth', 4, [
            entry('ruth-four', 'range_note', 'Ruth 4 chapter note', 'Newest Ruth four note.', 'Ruth', 4, 1, 4, 22),
          ]),
        };
        window.__tyndalePending = {};
        window.__tyndaleRequests = [];
        window.BHFApi.requestJson = (url, options, fallback) => {
          const value = String(url);
          if (!value.startsWith('/api/commentary/')) return originalRequest(url, options, fallback);
          window.__tyndaleRequests.push(value);
          const key = value.replace('/api/commentary/', '');
          if (key === 'Esther/1') {
            return new Promise((resolve) => { window.__tyndalePending.esther = resolve; });
          }
          if (key === 'Genesis/3') return Promise.reject(new Error('offline fixture'));
          if (key === 'Genesis/5') return Promise.resolve({available: false, reason: 'commentary_not_installed', entries: [], source});
          return Promise.resolve(fixtures[key] || makePayload(...key.split('/').slice(0, 1), Number(key.split('/')[1]), []));
        };
        """
    )

    page = BibleReaderPage(driver, wait, base_url)
    page.select_book("Genesis")
    slot = driver.find_element(By.CSS_SELECTOR, "[data-companion-tyndale-card-slot]")
    try:
        wait.until(lambda _driver: "Published full Genesis introduction" in _driver.execute_script("return arguments[0].textContent;", slot))
    except Exception as exc:
        detail = driver.execute_script(
            """
            return {
              requests: window.__tyndaleRequests,
              state: window.BHFStudySelection?.getState?.(),
              heading: document.querySelector('#chapter-reader h3')?.textContent,
              hidden: document.querySelector('[data-companion-tyndale-card-slot]')?.hidden,
              card: document.querySelector('[data-companion-tyndale-card-slot]')?.textContent,
            };
            """
        )
        raise AssertionError(f"Genesis contextual card did not load: {detail}") from exc
    card = driver.find_element(By.CSS_SELECTOR, ".companion-tyndale-card")
    assert "Published Genesis summary preview." in driver.execute_script("return arguments[0].textContent;", card)
    assert "Wrong Ruth introduction" not in driver.execute_script("return arguments[0].textContent;", card)
    assert "CC BY-SA 4.0" in driver.execute_script("return arguments[0].textContent;", card)
    assert card.get_attribute("aria-labelledby") == "companion-tyndale-title"
    assert driver.find_element(By.ID, "companion-tyndale-title").text == "Tyndale Study Notes"
    status = slot.find_element(By.CSS_SELECTOR, '[role="status"]')
    assert status.get_attribute("aria-live") == "polite"

    summary = card.find_element(By.CSS_SELECTOR, "details summary")
    assert summary.get_attribute("tabindex") in (None, "0")
    summary.send_keys(Keys.ENTER)
    wait.until(lambda _driver: _driver.execute_script("return document.querySelector('.tyndale-introduction details').open;"))
    assert "Published full Genesis introduction" in driver.execute_script("return arguments[0].textContent;", card)

    page.select_book("Ruth")
    wait.until(lambda _driver: "Published Ruth introduction" in _driver.execute_script("return arguments[0].textContent;", slot))
    assert "Wrong Genesis introduction" not in driver.execute_script("return arguments[0].textContent;", slot)

    page.select_book("Genesis").set_chapter(2)
    wait.until(lambda _driver: "Published Genesis chapter two note." in _driver.execute_script("return arguments[0].textContent;", slot))
    assert "Introduction must not appear" not in driver.execute_script("return arguments[0].textContent;", slot)

    verse_two = driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="2"] [data-verse-select]')
    verse_two.click()
    wait.until(lambda _driver: _driver.execute_script("return window.BHFStudySelection.getState().reference === 'Genesis 2:2';"))
    wait.until(lambda _driver: "Verse two matching note." in _driver.execute_script("return arguments[0].textContent;", slot))
    assert "Verse one only note." not in driver.execute_script("return arguments[0].textContent;", slot)
    assert "Published Genesis chapter two note." in driver.execute_script("return arguments[0].textContent;", slot)
    selected_card_text = driver.execute_script("return arguments[0].textContent;", slot)
    assert selected_card_text.index("Verse two matching note.") < selected_card_text.index("Published Genesis chapter two note.")
    assert driver.execute_script("return document.activeElement.matches('.verse-number');") is True

    verse_three = driver.find_element(By.CSS_SELECTOR, '#chapter-reader .reader-pane.is-active [data-verse="3"] [data-verse-select]')
    ActionChains(driver).key_down(Keys.SHIFT).click(verse_three).key_up(Keys.SHIFT).perform()
    wait.until(lambda _driver: _driver.execute_script("return window.BHFStudySelection.getState().reference === 'Genesis 2:2-3';"))
    wait.until(lambda _driver: "Verse three matching note." in _driver.execute_script("return arguments[0].textContent;", slot))
    card_text = driver.execute_script("return arguments[0].textContent;", slot)
    assert "Verse two matching note." in card_text
    assert "Broader note spanning verses one through three." in card_text
    assert "Verse one only note." not in card_text
    assert driver.execute_script("return document.activeElement.matches('.verse-number');") is True

    page.select_book("Esther")
    page.select_book("Genesis").set_chapter(4)
    wait.until(lambda _driver: "Newest Genesis four note." in _driver.execute_script("return arguments[0].textContent;", slot))
    driver.execute_script(
        """
        window.__tyndalePending.esther?.({
          available: true, book: 'Esther', chapter: 1,
          entries: [{id: 'stale-esther', kind: 'book_introduction', title: 'Esther introduction', body: 'Stale Esther response.', anchor: {book: 'Esther', start_chapter: null, start_verse: null, end_chapter: null, end_verse: null}}],
          source: {name: 'Tyndale Open Study Notes', attribution: 'Published attribution.'},
        });
        """
    )
    wait.until(lambda _driver: "Newest Genesis four note." in _driver.execute_script("return arguments[0].textContent;", slot))
    assert "Stale Esther response." not in driver.execute_script("return arguments[0].textContent;", slot)

    page.set_chapter(3)
    wait.until(lambda _driver: "Tyndale Study Notes are unavailable" in _driver.execute_script("return arguments[0].textContent;", slot))
    page.set_chapter(5)
    wait.until(lambda _driver: "not installed" in _driver.execute_script("return arguments[0].textContent;", slot).lower())

    for width in (390, 768, 1440):
        set_viewport(driver, width, 1000, width <= 600)
        driver.execute_script("window.BHFStudyCompanion.setState('full', {focus: false, history: false});")
        wait.until(lambda _driver: driver.execute_script("return document.querySelector('[data-study-companion]').getAttribute('data-companion-state') === 'full';"))
        dimensions = driver.execute_script(
            """
            const card = document.querySelector('.companion-tyndale-card');
            const rect = card.getBoundingClientRect();
            return {
              width: window.innerWidth,
              documentWidth: document.documentElement.scrollWidth,
              cardWidth: rect.width,
              cardRight: rect.right,
              clientWidth: card.clientWidth,
              scrollWidth: card.scrollWidth,
              overflowY: getComputedStyle(card).overflowY,
              slotLabel: card.parentElement.getAttribute('aria-label'),
              statusRole: card.parentElement.querySelector('[role="status"]')?.getAttribute('aria-live'),
            };
            """
        )
        assert dimensions["documentWidth"] <= dimensions["width"] + 1, dimensions
        assert dimensions["cardWidth"] > 0 and dimensions["cardRight"] <= dimensions["width"] + 1, dimensions
        assert dimensions["scrollWidth"] <= dimensions["clientWidth"] + 1, dimensions
        assert dimensions["overflowY"] not in {"auto", "scroll"}, dimensions
        assert dimensions["slotLabel"] == "Tyndale Study Notes"
        assert dimensions["statusRole"] == "polite"

    # Exercise the existing local tab restoration path with a selected verse.
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
              (() => {
                let api;
                Object.defineProperty(window, 'BHFApi', {
                  configurable: true,
                  get: () => api,
                  set: (value) => {
                    api = value;
                    const original = value.requestJson.bind(value);
                    value.requestJson = (url, options, fallback) => {
                      if (String(url) === '/api/commentary/Ruth/1') {
                        return Promise.resolve({
                          available: true, book: 'Ruth', chapter: 1,
                          entries: [{id: 'restored-ruth-four', kind: 'verse_note', title: 'Ruth 1:4 restored note', body: 'Restored Ruth verse four note.', anchor: {book: 'Ruth', start_chapter: 1, start_verse: 4, end_chapter: 1, end_verse: 4}}],
                          source: {name: 'Tyndale Open Study Notes', attribution: 'Published attribution.'},
                        });
                      }
                      return original(url, options, fallback);
                    };
                  },
                });
              })();
            """
        },
    )
    driver.execute_script(
        """
        localStorage.setItem('bhf-reader-tabs', JSON.stringify({
          version: 1,
          activeTabId: 'restored-ruth-tab',
          updatedAt: new Date(Date.now() + 3600000).toISOString(),
          tabs: [{
            id: 'restored-ruth-tab', book: 'Ruth', chapter: 1, translation: 'asv', verse: 4,
            updatedAt: new Date(Date.now() + 3600000).toISOString(),
            selection: {book: 'Ruth', chapter: 1, startVerse: 4, endVerse: 4, selectedVerses: [4], text: 'restored selection'},
          }],
        }));
        """
    )
    driver.refresh()
    wait.until(lambda _driver: "Ruth 1" in _driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text)
    wait.until(lambda _driver: "Restored Ruth verse four note." in _driver.execute_script(
        "return document.querySelector('[data-companion-tyndale-card-slot]').textContent;"
    ))
    assert driver.execute_script("return window.BHFStudySelection.getState().reference;") == "Ruth 1:4"
    driver.find_element(By.CSS_SELECTOR, ".companion-tyndale-card .tyndale-workspace-action").click()
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-workspace-tab="commentary"]').get_attribute("aria-selected") == "true")
    wait.until(lambda _driver: _driver.find_element(By.CSS_SELECTOR, '[data-workspace-pane="commentary"]').is_displayed())
    assert driver.find_element(By.CSS_SELECTOR, "[data-commentary-body]").is_displayed()
    assert "Restored Ruth verse four note." in driver.find_element(By.CSS_SELECTOR, "[data-commentary-body]").text
    assert driver.find_element(By.CSS_SELECTOR, "[data-commentary-panel]").get_attribute("aria-label") == "Tyndale Study Notes"


def test_translation_comparison_reads_cached_bible_text_offline(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().wait_loaded().assert_shell_visible()
    wait.until(lambda _driver: driver.execute_script("return Boolean(window.BHFOfflineDB && window.BHFStudySelection);"))
    result = driver.execute_async_script(
        """
        const done = arguments[0];
        (async () => {
          const installed = [{id: 'kjv', abbreviation: 'KJV', name: 'King James Version', installed: true}];
          await window.BHFOfflineDB.cacheApiResponse('/api/translations/installed', {
            translations: installed, sections: {installed}, default_translation: 'kjv',
          });
          Object.defineProperty(navigator, 'onLine', {configurable: true, value: false});
          window.BHFStudySelection.setSelection({
            book: 'John', chapter: 1, translation: 'kjv', selectedVerses: [1],
            startVerse: 1, endVerse: 1, reference: 'John 1:1',
          }, 'offline-comparison-test');
          window.BHFStudyCompanion.showOverview({state: 'study', focus: false, reload: false, history: false});
          await window.BHFStudyActions.perform('compare_translations');
          done({online: navigator.onLine});
        })().catch((error) => done({error: String(error)}));
        """
    )
    assert "error" not in result, result
    wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .translation-comparison-verse-text"))
    )
    comparison = driver.find_element(By.CSS_SELECTOR, ".translation-comparison")
    assert comparison.find_element(By.CSS_SELECTOR, "[data-comparison-reference]").text == "John 1:1"
    assert comparison.find_element(By.CSS_SELECTOR, "[data-comparison-translation='kjv']").text.strip().startswith("KJV")
    assert "Install or import another translation" in comparison.text


def test_compare_translations_opens_translation_comparison_resource(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().assert_shell_visible()
    wait.until(
        lambda _driver: driver.execute_script("return Boolean(window.BHFStudySelection);")
    )
    driver.execute_script(
        "window.BHFStudySelection.setChapter({book: 'John', chapter: 1, translation: 'kjv'}, 'comparison-test');"
    )
    selected_tab = driver.find_element(
        By.CSS_SELECTOR, "[data-workspace-tab][aria-selected='true']"
    ).get_attribute("data-workspace-tab")

    driver.execute_script(
        "window.BHFStudyCompanion.showOverview({state: 'study', focus: false, reload: false, history: false});"
    )
    driver.find_element(
        By.CSS_SELECTOR, '[data-companion-resource="translation_comparison"]'
    ).click()
    wait.until(
        lambda _driver: driver.execute_script(
            "return window.BHFStudyCompanion.getState().resource === 'translation_comparison';"
        )
    )

    assert driver.find_element(
        By.CSS_SELECTOR, "[data-workspace-tab][aria-selected='true']"
    ).get_attribute("data-workspace-tab") == selected_tab


def _prepare_translation_comparison(driver, selection, translations, *, defer_context=False):
    driver.execute_script(
        """
        const selection = arguments[0];
        const translations = arguments[1];
        const deferContext = arguments[2];
        const requests = [];
        const originalRequestJson = window.BHFApi.requestJson.bind(window.BHFApi);
        window.__translationComparisonRequests = requests;
        window.BHFApi.requestJson = async (url, options = {}, fallbackMessage) => {
          requests.push(String(url));
          if (String(url).startsWith('/api/translations/installed')) {
            return {translations, sections: {installed: translations}, default_translation: selection.translation};
          }
          if (String(url).startsWith('/api/translations/catalog')) {
            return {translations, sections: {installed: translations}, default_translation: selection.translation};
          }
          if (String(url).startsWith('/api/bible/')) {
            const translationId = new URL(String(url), location.origin).searchParams.get('translation');
            const entry = translations.find((item) => item.id.toLowerCase() === translationId);
            if (!entry?.installed) throw new Error('translation is not installed');
            return {
              book: selection.book,
              chapter: selection.chapter,
              translation: {id: entry.abbreviation || entry.id.toUpperCase(), name: entry.name},
              verses: Array.from({length: 7}, (_item, index) => ({
                book: selection.book, chapter: selection.chapter, verse: index + 1,
                text: `${entry.abbreviation || entry.id.toUpperCase()} verse ${index + 1}`,
              })),
            };
          }
          if (deferContext && String(url).startsWith('/api/study/companion-context')) {
            window.__translationComparisonContextState = 'pending';
            return new Promise((resolve, reject) => {
              window.__releaseTranslationComparisonContext = async () => {
                try {
                  const value = await originalRequestJson(url, options, fallbackMessage);
                  window.__translationComparisonContextState = 'ready';
                  resolve(value);
                } catch (error) {
                  window.__translationComparisonContextState = 'error';
                  reject(error);
                }
              };
            });
          }
          return originalRequestJson(url, options, fallbackMessage);
        };
        window.BHFStudySelection.setSelection(selection, 'translation-comparison-test');
        """,
        selection,
        translations,
        defer_context,
    )


def test_translation_comparison_preserves_selected_range_and_reads_unique_installed_text(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().assert_shell_visible().wait_loaded()
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudySelection?.getState?.().reference === 'John 1';"
    ))
    selection = {
        "book": "John", "chapter": 4, "startVerse": 4, "endVerse": 6,
        "selectedVerses": [4, 5, 6], "selectedText": "selected source text",
        "translation": "kjv", "reference": "John 4:4-6",
    }
    translations = [
        {"id": "asv", "abbreviation": "ASV", "name": "American Standard Version", "installed": True},
        {"id": "kjv", "abbreviation": "KJV", "name": "King James Version", "installed": True},
        {"id": "asv", "abbreviation": "ASV", "name": "Duplicate ASV", "installed": True},
        {"id": "niv", "abbreviation": "NIV", "name": "Not installed", "installed": False},
    ]
    _prepare_translation_comparison(driver, selection, translations)
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudySelection.getState().reference === 'John 4:4-6';"
    ))
    before = driver.execute_script("return window.BHFStudySelection.getState();")
    driver.execute_script(
        "window.BHFStudyCompanion.showOverview({state: 'study', focus: false, reload: false, history: false});"
    )
    driver.find_element(
        By.CSS_SELECTOR, '[data-companion-resource="translation_comparison"]'
    ).click()

    wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .translation-comparison"))
    )
    rendered = driver.execute_script(
        """
        const root = document.querySelector('.translation-comparison');
        return {
          reference: root.querySelector('[data-comparison-reference]')?.textContent,
          translations: Array.from(root.querySelectorAll('[data-comparison-translation]')).map((node) => ({
            id: node.dataset.comparisonTranslation,
            title: node.querySelector('h4')?.textContent,
            verses: Array.from(node.querySelectorAll('[data-comparison-verse]')).map((verse) => Number(verse.dataset.comparisonVerse)),
          })),
          selection: window.BHFStudySelection.getState(),
          requests: window.__translationComparisonRequests,
        };
        """
    )
    assert rendered["reference"] == "John 4:4-6"
    assert [item["id"] for item in rendered["translations"]] == ["kjv", "asv"]
    assert all(item["verses"] == [4, 5, 6] for item in rendered["translations"])
    assert "King James Version" in rendered["translations"][0]["title"]
    assert "Not installed" not in str(rendered["translations"])
    assert rendered["selection"] == before
    assert any("/api/bible/John/4?translation=kjv" in url for url in rendered["requests"])
    assert any("/api/bible/John/4?translation=asv" in url for url in rendered["requests"])


def test_translation_comparison_shows_chapter_and_single_translation_management_action(driver, wait, base_url):
    HomePage(driver, wait, base_url).open().assert_shell_visible().wait_loaded()
    wait.until(lambda _driver: driver.execute_script("return Boolean(window.BHFStudySelection);"))
    selection = {
        "book": "John", "chapter": 4, "translation": "kjv", "selectedVerses": [],
        "reference": "John 4", "level": "chapter",
    }
    translations = [
        {"id": "kjv", "abbreviation": "KJV", "name": "King James Version", "installed": True},
    ]
    _prepare_translation_comparison(driver, selection, translations, defer_context=True)
    before = driver.execute_script("return window.BHFStudySelection.getState();")
    driver.execute_script("window.BHFStudyActions.perform('compare_translations');")
    rendered = wait.until(lambda _driver: _driver.execute_script(
        """
        const root = document.querySelector('[data-companion-resource-host] .translation-comparison');
        if (!root) return false;
        return {
          reference: root.querySelector('[data-comparison-reference]')?.textContent.trim(),
          verseCount: root.querySelectorAll('[data-comparison-verse]').length,
          text: root.innerText,
        };
        """
    ))
    assert rendered["reference"] == "John 4", rendered
    assert rendered["verseCount"] == 7, rendered
    assert "Install or import another translation" in rendered["text"]
    wait.until(lambda _driver: _driver.execute_script(
        "return window.__translationComparisonContextState === 'pending';"
    ))
    driver.execute_script(
        "window.__translationComparisonRootBeforeContext = document.querySelector('.translation-comparison');"
    )
    context_release = driver.execute_async_script(
        """
        const done = arguments[0];
        Promise.resolve(window.__releaseTranslationComparisonContext())
          .then(() => done({state: window.__translationComparisonContextState}))
          .catch(error => done({error: String(error)}));
        """
    )
    assert context_release == {"state": "ready"}, context_release
    wait.until(lambda _driver: _driver.execute_script(
        "return window.BHFStudyCompanion.getContextRecord()?.status === 'ready';"
    ))
    assert driver.execute_script(
        "return document.querySelector('.translation-comparison') === window.__translationComparisonRootBeforeContext;"
    )
    driver.find_element(By.CSS_SELECTOR, "[data-open-translation-management]").click()
    assert driver.find_element(By.CSS_SELECTOR, "[data-translation-selector]").is_displayed()
    assert driver.execute_script("return window.BHFStudySelection.getState();") == before


def test_translation_comparison_mobile_layout_back_navigation_and_focus(driver, wait, base_url):
    driver.set_window_size(390, 844)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": """
      const originalFetch = window.fetch.bind(window);
      window.fetch = async (input, init) => {
        const url = new URL(input instanceof Request ? input.url : String(input), location.origin);
        const json = (payload) => new Response(JSON.stringify(payload), {
          status: 200, headers: {'Content-Type': 'application/json'},
        });
        if (url.pathname === '/api/translations') {
          const installed = [{id: 'kjv', abbreviation: 'KJV', name: 'King James Version', installed: true}];
          return json({translations: installed, catalog: installed, sections: {installed}, default_translation: 'kjv'});
        }
        if (url.pathname === '/api/bible/John/1') {
          return json({
            book: 'John', chapter: 1, translation: {id: 'KJV', name: 'King James Version'},
            verses: Array.from({length: 7}, (_value, index) => ({
              book: 'John', chapter: 1, verse: index + 1, text: `Reader verse ${index + 1}`,
            })),
          });
        }
        return originalFetch(input, init);
      };
    """})
    HomePage(driver, wait, base_url).open().wait_loaded()
    wait.until(lambda _driver: driver.execute_script("return Boolean(window.BHFStudySelection);"))
    selection = {
        "book": "John", "chapter": 4, "translation": "kjv", "selectedVerses": [4],
        "startVerse": 4, "endVerse": 4, "reference": "John 4:4",
    }
    translations = [
        {"id": "kjv", "abbreviation": "KJV", "name": "King James Version", "installed": True},
    ]
    _prepare_translation_comparison(driver, selection, translations)
    companion_state_before = driver.execute_script(
        "return window.BHFStudyCompanion.getState().state;"
    )
    driver.execute_script(
        """
        window.BHFStudyCompanion.showOverview({state: 'study', focus: false, reload: false, history: false});
        const action = document.querySelector('[data-companion-resource="translation_comparison"]');
        window.__comparisonAction = action;
        action.focus();
        window.__comparisonTriggerHadFocus = document.activeElement === action;
        action.click();
        """
    )
    wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-companion-resource-host] .translation-comparison"))
    )
    wait.until(
        EC.presence_of_element_located((By.CSS_SELECTOR, ".translation-comparison-verse-text"))
    )

    layout = driver.execute_script(
        """
        const host = document.querySelector('[data-companion-resource-host]');
        const text = document.querySelector('.translation-comparison-verse-text');
        return {
          viewportWidth: window.innerWidth,
          documentWidth: document.documentElement.scrollWidth,
          hostOverflowY: getComputedStyle(host).overflowY,
          hostOverflowX: getComputedStyle(host).overflowX,
          textWrap: getComputedStyle(text).overflowWrap,
          verseNumbers: Array.from(document.querySelectorAll('.translation-comparison-verse')).map((verse) => Number(verse.dataset.comparisonVerse)),
          heading: document.querySelector('.translation-comparison-section h4')?.textContent,
        };
        """
    )
    assert layout["documentWidth"] <= layout["viewportWidth"]
    assert layout["hostOverflowY"] == "auto"
    assert layout["hostOverflowX"] == "hidden"
    assert layout["textWrap"] == "anywhere"
    assert layout["verseNumbers"] == [4]
    assert layout["heading"].startswith("KJV")

    driver.find_element(By.CSS_SELECTOR, "[data-companion-back]").click()
    wait.until(
        lambda _driver: driver.execute_script(
            "return window.BHFStudyCompanion.getState().resource === null;"
        )
    )
    assert driver.execute_script(
        "return window.BHFStudyCompanion.getState().state;"
    ) == companion_state_before
    wait.until(
        lambda _driver: driver.execute_script(
            """
            const trigger = window.__comparisonAction;
            const canReturnToTrigger = trigger?.isConnected
              && !trigger.closest('[hidden], [inert]')
              && trigger.getClientRects().length > 0;
            return canReturnToTrigger
              ? document.activeElement === trigger
              : window.BHFStudyCompanion.getState().state === 'peek'
                ? document.activeElement.matches('[data-companion-state-control="study"]')
                : document.activeElement.matches('[data-companion-reference]');
            """
        ),
        message=str(driver.execute_script(
            "return {triggerHadFocus: window.__comparisonTriggerHadFocus, triggerConnected: window.__comparisonAction?.isConnected, activeTag: document.activeElement?.tagName, activeAction: document.activeElement?.dataset?.bhfCommentaryPersonalAction, state: window.BHFStudyCompanion.getState()};"
        )),
    )
