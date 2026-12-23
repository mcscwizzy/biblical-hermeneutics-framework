from __future__ import annotations

import json
from pathlib import Path

import pytest
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.gui.pages import HomePage
from tests.gui.viewport import set_viewport


pytestmark = [pytest.mark.gui]

SCREENSHOTS = Path("docs/ui-modernization/ui07a/screenshots")


def _select_jonah_1_17(driver, wait):
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("Jonah")
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().book === 'Jonah';"
    ))
    Select(driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("1")
    wait.until(lambda browser: browser.execute_script(
        "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Jonah' && s.chapter === 1;"
    ))
    driver.find_element(
        By.CSS_SELECTOR,
        '#chapter-reader .reader-pane.is-active [data-verse="17"] [data-verse-select]',
    ).click()
    wait.until(lambda browser: browser.execute_script(
        "return window.BHFStudySelection?.getState?.().reference === 'Jonah 1:17';"
    ))
    wait.until(lambda browser: browser.execute_script(
        "const record=window.BHFStudyCompanion?.getContextRecord?.(); "
        "return record?.status === 'ready' && record.key === window.BHFCompanionContext.requestKey(window.BHFStudySelection.getState());"
    ))


def _set_theme(driver, theme):
    driver.execute_script(
        "document.documentElement.dataset.theme = arguments[0]; "
        "localStorage.setItem('bhf-theme', arguments[0]);",
        theme,
    )


def _contrast_report(driver, selector):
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
        const contrast = (front, back) => {
          const first = luminance(front), second = luminance(back);
          return (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05);
        };
        const visible = element => !!(element.offsetWidth || element.offsetHeight || element.getClientRects().length);
        return Array.from(document.querySelectorAll(arguments[0])).filter(visible).map(element => {
          let background = [255, 255, 255, 1];
          const ancestors = [];
          for (let ancestor = element; ancestor; ancestor = ancestor.parentElement) ancestors.push(ancestor);
          ancestors.reverse().forEach(ancestor => {
            const layer = parse(getComputedStyle(ancestor).backgroundColor);
            if (layer[3] > 0) background = composite(layer, background);
          });
          const foreground = parse(getComputedStyle(element).color);
          const computedBackground = background.slice(0, 3);
          const computedForeground = composite(foreground, computedBackground);
          return {
            text: element.textContent.trim().replace(/\\s+/g, ' ').slice(0, 180),
            color: getComputedStyle(element).color,
            background: `rgb(${computedBackground.join(', ')})`,
            ratio: Number(contrast(computedForeground, computedBackground).toFixed(2)),
            fontSize: getComputedStyle(element).fontSize,
            fontWeight: getComputedStyle(element).fontWeight,
            opacity: getComputedStyle(element).opacity,
          };
        });
        """,
        selector,
    )


def _matched_declarations(driver, selector):
    driver.execute_cdp_cmd("DOM.enable", {})
    driver.execute_cdp_cmd("CSS.enable", {})
    document = driver.execute_cdp_cmd("DOM.getDocument", {})["root"]["nodeId"]
    node_id = driver.execute_cdp_cmd(
        "DOM.querySelector", {"nodeId": document, "selector": selector}
    )["nodeId"]
    matched = driver.execute_cdp_cmd("CSS.getMatchedStylesForNode", {"nodeId": node_id})
    properties = {"color", "background", "background-color", "border", "border-color", "opacity"}
    rules = []
    for item in matched.get("matchedCSSRules", []):
        declarations = [
            {"name": prop["name"], "value": prop["value"], "important": prop.get("important", False)}
            for prop in item["rule"].get("style", {}).get("cssProperties", [])
            if prop.get("name") in properties and prop.get("status") != "overloaded"
        ]
        if declarations:
            rules.append({
                "selectors": [part["text"] for part in item["rule"].get("selectorList", {}).get("selectors", [])],
                "declarations": declarations,
            })
    return rules


def _capture(driver, name):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    path = SCREENSHOTS / name
    assert driver.save_screenshot(str(path))


def _settle_companion_layout(driver, wait):
    driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        requestAnimationFrame(() => requestAnimationFrame(() => done(true)));
        """
    )
    wait.until(lambda browser: browser.execute_script(
        "const panel=document.querySelector('[data-study-companion]'); "
        "return Boolean(panel) && panel.getAnimations()"
        ".every(animation => animation.playState !== 'running');"
    ))


def _open_responsive_companion(driver, wait, page):
    peek = driver.find_element(By.CSS_SELECTOR, '.companion-peek[data-companion-state-control="study"]')
    if peek.is_displayed():
        page.click('.companion-peek[data-companion-state-control="study"]')
        wait.until(lambda browser: browser.find_element(
            By.CSS_SELECTOR, "[data-study-companion]"
        ).get_attribute("data-companion-state") == "study")
    _settle_companion_layout(driver, wait)
    wait.until(lambda browser: browser.execute_script(
        "return Array.from(document.querySelectorAll('[data-companion-dig-deeper] .companion-narrative-card, "
        "[data-companion-dig-deeper] .companion-dig-deeper-subjects button'))"
        ".every(button => button.getBoundingClientRect().width > 0);"
    ))


def _active_focus_state(driver):
    return driver.execute_script(
        """
        const element=document.activeElement, style=getComputedStyle(element);
        const parse=value=>{
          const oklab=value.match(/oklab\\(\\s*([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)(?:\\s*\\/\\s*([\\d.]+))?\\)/i);
          if(oklab){
            const L=Number(oklab[1]),a=Number(oklab[2]),b=Number(oklab[3]);
            const l=(L+0.3963377774*a+0.2158037573*b)**3;
            const m=(L-0.1055613458*a-0.0638541728*b)**3;
            const s=(L-0.0894841775*a-1.291485548*b)**3;
            const linear=[4.0767416621*l-3.3077115913*m+0.2309699292*s,
              -1.2684380046*l+2.6097574011*m-0.3413193965*s,
              -0.0041960863*l-0.7034186147*m+1.707614701*s];
            const encode=channel=>255*Math.max(0,Math.min(1,channel<=0.0031308?12.92*channel:1.055*channel**(1/2.4)-0.055));
            return [...linear.map(encode),Number(oklab[4]??1)];
          }
          const srgb=value.match(/color\\(srgb\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)\\s+([+-]?[\\d.]+)(?:\\s*\\/\\s*([\\d.]+))?\\)/);
          if(srgb)return [Number(srgb[1])*255,Number(srgb[2])*255,Number(srgb[3])*255,Number(srgb[4]??1)];
          const numbers=value.match(/[\\d.]+/g)?.map(Number)||[];
          return [numbers[0]||0,numbers[1]||0,numbers[2]||0,numbers[3]??1];
        };
        const composite=(front,back)=>front.map((value,index)=>index<3?value*front[3]+back[index]*(1-front[3]):1);
        const luminance=([r,g,b])=>{
          const linear=channel=>channel<=0.04045?channel/12.92:((channel+0.055)/1.055)**2.4;
          return 0.2126*linear(r/255)+0.7152*linear(g/255)+0.0722*linear(b/255);
        };
        let background=[255,255,255,1], ancestors=[];
        for(let current=element.parentElement;current;current=current.parentElement)ancestors.push(current);
        ancestors.reverse().forEach(current=>{const color=parse(getComputedStyle(current).backgroundColor);if(color[3]>0)background=composite(color,background);});
        const adjacent=background.slice(0,3), ring=composite(parse(style.outlineColor),adjacent);
        const top=Math.max(luminance(ring),luminance(adjacent)),bottom=Math.min(luminance(ring),luminance(adjacent));
        return {className:element.className,focusVisible:element.matches(':focus-visible'),outlineColor:style.outlineColor,
          outlineStyle:style.outlineStyle,outlineWidth:style.outlineWidth,adjacentBackground:`rgb(${adjacent.join(',')})`,
          contrast:Number(((top+0.05)/(bottom+0.05)).toFixed(2))};
        """
    )


def test_ui07a_dark_and_light_cards_meet_rendered_text_contrast(driver, ne11d1_base_url):
    wait = WebDriverWait(driver, 90)
    driver.set_window_size(1440, 1400)
    HomePage(driver, wait, ne11d1_base_url).open().wait_loaded()
    _select_jonah_1_17(driver, wait)

    contrast_results = {}
    diagnostics = {}
    dig_deeper_selectors = (
        ".companion-narrative-card-copy strong, .companion-narrative-card-copy small, "
        ".companion-narrative-card-icon, .companion-narrative-card-arrow"
    )
    explorer_selectors = (
        ".narrative-explorer-follow-connection, .narrative-explorer-availability, "
        ".narrative-explorer-understand-passage strong, .narrative-explorer-understand-passage span, "
        ".narrative-explorer-category-icon, .narrative-explorer-category-title, "
        ".narrative-explorer-category-description"
    )

    surfaces = {}
    interaction_contrast = {}
    source_control_contrast = {}

    for theme in ("dark", "light"):
        _set_theme(driver, theme)
        ActionChains(driver).move_to_element(driver.find_element(By.CSS_SELECTOR, "h1")).perform()
        _capture(driver, f"after-{theme}-dig-deeper-desktop.png")
        contrast_results[theme] = {
            "dig_deeper": _contrast_report(driver, dig_deeper_selectors),
        }
        surfaces[theme] = driver.execute_script(
            "return Array.from(document.querySelectorAll('.companion-dig-deeper-entry .companion-narrative-card'))"
            ".map(button => { const s=getComputedStyle(button); return {color:s.color,background:s.backgroundColor,"
            "border:s.borderColor,icon:getComputedStyle(button.querySelector('.companion-narrative-card-icon')).color,"
            "arrow:getComputedStyle(button.querySelector('.companion-narrative-card-arrow')).color}; });"
        )
        cards = driver.find_elements(By.CSS_SELECTOR, ".companion-dig-deeper-entry .companion-narrative-card")
        for card in cards:
            ActionChains(driver).move_to_element(card).perform()
            hovered = _contrast_report(driver, dig_deeper_selectors)
            assert hovered and all(item["ratio"] >= 4.5 for item in hovered), hovered
        ActionChains(driver).move_to_element(driver.find_element(By.CSS_SELECTOR, "h1")).perform()
        driver.execute_script("arguments[0].focus();", cards[0])
        cards[0].send_keys(Keys.TAB)
        focused_card = driver.execute_script(
            "return {category:document.activeElement.dataset.companionCategory || '', "
            "visible:document.activeElement.matches(':focus-visible'), "
            "width:getComputedStyle(document.activeElement).outlineWidth};"
        )
        assert focused_card["category"] == "biblical_narrative", focused_card
        assert focused_card["visible"] and focused_card["width"] == "3px", focused_card
        focus_state = _active_focus_state(driver)
        assert focus_state["contrast"] >= 3, focus_state
        ActionChains(driver).move_to_element(driver.find_element(By.CSS_SELECTOR, "h1")).perform()
        if theme == "dark":
            diagnostics["dig_deeper"] = {
                "explore_card": {
                    "computed": driver.execute_script(
                        "const e=document.querySelector('.narrative-explorer-entry'); "
                        "const s=getComputedStyle(e); return {color:s.color, background:s.backgroundColor, "
                        "border:s.borderColor, opacity:s.opacity};"
                    ),
                    "matched_rules": _matched_declarations(driver, ".narrative-explorer-entry"),
                },
                "subject_button": {
                    "computed": driver.execute_script(
                        "const e=document.querySelector('.companion-dig-deeper-subjects button'); "
                        "const s=getComputedStyle(e); return {color:s.color, background:s.backgroundColor, "
                        "border:s.borderColor, opacity:s.opacity};"
                    ),
                    "matched_rules": _matched_declarations(driver, ".companion-dig-deeper-subjects button"),
                },
            }

        driver.find_element(By.CSS_SELECTOR, '[data-testid="companion-narrative-explorer"]').click()
        wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card"))
        ActionChains(driver).move_to_element(driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-header")).perform()
        _capture(driver, f"after-{theme}-narrative-explorer-desktop.png")
        contrast_results[theme]["narrative_explorer"] = _contrast_report(driver, explorer_selectors)
        expected_titles = {
            "Biblical Narrative",
            "Archaeology & Ancient History",
            "Biblical Geography",
            "Divine Council & Cosmic Geography",
            "Themes & Biblical Connections",
            "People, Events & Relationships",
        }
        assert {node.text for node in driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-title")} == expected_titles

        first_category = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-category-card")
        ActionChains(driver).move_to_element(first_category).perform()
        interaction_contrast[theme] = _contrast_report(
            driver,
            ".narrative-explorer-category-title, .narrative-explorer-category-description",
        )
        follow = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection")
        ActionChains(driver).move_to_element(follow).perform()
        follow_hover_contrast = _contrast_report(driver, ".narrative-explorer-follow-connection")
        assert follow_hover_contrast and all(item["ratio"] >= 4.5 for item in follow_hover_contrast), follow_hover_contrast
        ActionChains(driver).move_to_element(driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-header")).perform()

        context_entry = driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-understand-passage")
        driver.execute_script("arguments[0].focus();", context_entry)
        context_entry.send_keys(Keys.TAB)
        focused_follow = driver.execute_script(
            "const e=document.activeElement,s=getComputedStyle(e); return {className:e.className, visible:e.matches(':focus-visible'), "
            "outline:s.outline, outlineWidth:s.outlineWidth};"
        )
        assert "narrative-explorer-follow-connection" in focused_follow["className"]
        assert focused_follow["visible"] and focused_follow["outlineWidth"] == "3px", focused_follow
        focus_state = _active_focus_state(driver)
        assert focus_state["contrast"] >= 3 and focus_state["outlineStyle"] != "none", focus_state
        driver.switch_to.active_element.send_keys(Keys.TAB)
        focused_category = driver.execute_script(
            "const e=document.activeElement,s=getComputedStyle(e); return {className:e.className, visible:e.matches(':focus-visible'), "
            "outline:s.outline, outlineWidth:s.outlineWidth};"
        )
        assert "narrative-explorer-category-card" in focused_category["className"]
        assert focused_category["visible"] and focused_category["outlineWidth"] == "3px", focused_category
        focus_state = _active_focus_state(driver)
        assert focus_state["contrast"] >= 3 and focus_state["outlineStyle"] != "none", focus_state

        driver.find_element(By.CSS_SELECTOR, "[data-section-id='biblical_geography']").click()
        empty_topic = wait.until(lambda browser: browser.find_element(
            By.CSS_SELECTOR,
            ".narrative-explorer-empty-topic[data-section-id='biblical_geography']",
        ))
        assert empty_topic.is_displayed() and empty_topic.text
        contrast_results[theme]["empty_topic"] = _contrast_report(
            driver,
            ".narrative-explorer-empty-topic[data-section-id='biblical_geography']",
        )
        assert contrast_results[theme]["empty_topic"] and all(
            item["ratio"] >= 4.5 for item in contrast_results[theme]["empty_topic"]
        ), contrast_results[theme]["empty_topic"]
        driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-back-topics").click()

        if theme == "dark":
            diagnostics["narrative_category"] = {
                "computed": driver.execute_script(
                    "const e=document.querySelector('.narrative-explorer-category-card'); "
                    "const s=getComputedStyle(e); return {color:s.color, background:s.backgroundColor, "
                    "border:s.borderColor, opacity:s.opacity};"
                ),
                "matched_rules": _matched_declarations(driver, ".narrative-explorer-category-card"),
            }

        driver.execute_script(
            "window.BHFStudyCompanion.showPersonalResource('canonical-browser', 'Canonical Knowledge');"
            "window.BHFStudyActions.openWorkspaceTab('context');"
        )
        search_input = wait.until(lambda browser: browser.find_element(
            By.CSS_SELECTOR,
            '[data-testid="canonical-search-input"]',
        ))
        assert search_input.is_displayed()
        search_input.send_keys("Jonah")
        HomePage(driver, wait, ne11d1_base_url).click('[data-testid="canonical-search-button"]')
        wait.until(lambda browser: int(browser.find_element(By.CSS_SELECTOR, "[data-canonical-browser-count]").text) > 0)
        wait.until(lambda browser: "Jonah" in browser.find_element(
            By.CSS_SELECTOR,
            "[data-canonical-browser-results]",
        ).text)
        search_buttons_selector = '[data-testid="canonical-search-button"], [data-testid="canonical-search-clear"]'
        search_controls = wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, search_buttons_selector))
        assert len(search_controls) == 2 and all(button.is_displayed() for button in search_controls)
        _capture(driver, f"after-{theme}-canonical-library-search-desktop.png")
        source_control_contrast[theme] = _contrast_report(driver, search_buttons_selector)
        search_button, clear_button = search_controls
        driver.execute_script("arguments[0].focus();", search_button)
        ActionChains(driver).send_keys(Keys.TAB).perform()
        assert driver.execute_script(
            "return document.activeElement.matches('[data-testid=\"canonical-search-clear\"]') "
            "&& document.activeElement.matches(':focus-visible');"
        )
        focus_state = _active_focus_state(driver)
        assert focus_state["contrast"] >= 3 and focus_state["focusVisible"] and focus_state["outlineStyle"] != "none", focus_state
        ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.TAB).key_up(Keys.SHIFT).perform()
        assert driver.execute_script(
            "return document.activeElement.matches('[data-testid=\"canonical-search-button\"]') "
            "&& document.activeElement.matches(':focus-visible');"
        )
        focus_state = _active_focus_state(driver)
        assert focus_state["contrast"] >= 3 and focus_state["focusVisible"] and focus_state["outlineStyle"] != "none", focus_state
        driver.back()
        wait.until(lambda browser: browser.execute_script(
            "return window.BHFStudyCompanion.getState().resource === 'narrative_explorer' "
            "&& window.BHFStudySelection.getState().reference === 'Jonah 1:17';"
        ))
        wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card"))
        driver.find_element(By.CSS_SELECTOR, "[data-companion-back]").click()
        wait.until(lambda browser: browser.execute_script(
            "return window.BHFStudyCompanion.getState().resource === null "
            "&& window.BHFStudySelection.getState().reference === 'Jonah 1:17';"
        ))
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-dig-deeper-entry .companion-narrative-card")))

    print("UI-07A rendered minimum contrast:", json.dumps({
        theme: round(min(
            item["ratio"]
            for entries in views.values()
            for item in entries
        ), 2)
        for theme, views in contrast_results.items()
    }))
    representative = {}
    for theme, views in contrast_results.items():
        def select(items, predicate):
            item = next((candidate for candidate in items if predicate(candidate["text"])), None)
            assert item is not None, (theme, items)
            return {key: item[key] for key in ("text", "color", "background", "ratio")}

        explorer = views["narrative_explorer"]
        representative[theme] = {
            "dig_deeper_title": select(views["dig_deeper"], lambda text: text == "Biblical Narrative"),
            "dig_deeper_description": select(views["dig_deeper"], lambda text: text.startswith("Explore passage connections")),
            "follow_button": select(explorer, lambda text: text == "Follow a Connection"),
            "topic_title": select(explorer, lambda text: text == "Biblical Narrative"),
            "topic_description": select(explorer, lambda text: text.startswith("Story, structure, and literary observations.")),
            "empty_topic": select(
                views["empty_topic"],
                lambda text: text in {
                    "Source availability could not be checked just now.",
                    "No findings are assigned to this topic in the completed source lookup; some linked records may not be classified for it.",
                    "No eligible findings are ready to show; results may be incomplete.",
                    "No eligible findings are available for this topic and passage.",
                    "No findings met this topic's reader criteria.",
                },
            ),
            "canonical_library_search": select(
                source_control_contrast[theme],
                lambda text: text == "Search",
            ),
            "source_navigation": [
                {key: item[key] for key in ("text", "color", "background", "ratio")}
                for item in source_control_contrast[theme]
            ],
        }
    print("UI-07A representative composited contrast:", json.dumps(representative, indent=2))
    print("UI-07A dark-mode cascade:", json.dumps(diagnostics, indent=2))
    all_contrast = {
        theme: [entry for entries in views.values() for entry in entries]
        + interaction_contrast[theme] + source_control_contrast[theme]
        for theme, views in contrast_results.items()
    }
    failing = {
        theme: [item for item in entries if item["ratio"] < 4.5]
        for theme, entries in all_contrast.items()
    }
    assert all(not entries for entries in failing.values()), json.dumps(failing, indent=2)
    for theme, cards in surfaces.items():
        assert len(cards) == 1, (theme, cards)
        card = cards[0]
        assert card["color"] and card["background"] and card["border"], (theme, cards)
        assert card["icon"] == card["arrow"], (theme, cards)


def test_ui07a_cards_fit_desktop_tablet_and_chrome_mobile(driver, ne11d1_base_url):
    wait = WebDriverWait(driver, 90)
    driver.set_window_size(1440, 1400)
    page = HomePage(driver, wait, ne11d1_base_url).open().wait_loaded()
    _select_jonah_1_17(driver, wait)

    measurements = {}
    for theme in ("dark", "light"):
        _set_theme(driver, theme)
        for width in (1440, 768, 390):
            if width == 390:
                set_viewport(
                    driver,
                    390,
                    844,
                    mobile=True,
                    screen_width=390,
                    screen_height=844,
                )
            else:
                driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})
                driver.set_window_size(width, 1400)
            wait.until(lambda browser: browser.execute_script("return window.innerWidth") == width)
            _settle_companion_layout(driver, wait)
            if width <= 900:
                _open_responsive_companion(driver, wait, page)
            overview = driver.execute_script(
                """
                const grid=document.querySelector('.companion-dig-deeper-subjects');
                const narrative=document.querySelector('.companion-dig-deeper-entry .companion-narrative-card');
                const subjects=Array.from(grid.querySelectorAll('button'));
                const buttons=[narrative, ...subjects].filter(Boolean);
                const rects=subjects.map(button=>button.getBoundingClientRect());
                const host=document.querySelector('[data-companion-resource-host]');
                return {
                  width:innerWidth,
                  columns:getComputedStyle(grid).gridTemplateColumns,
                  twoColumns:rects.length===6 && Math.abs(rects[0].top-rects[1].top)<2,
                  stacked:rects.length===6 && rects[1].top>=rects[0].bottom-1,
                  cardWidths:buttons.map(button=>Math.round(button.getBoundingClientRect().width)),
                  cardBounds:buttons.map(button=>{const rect=button.getBoundingClientRect(); return {left:rect.left,right:rect.right,bottom:rect.bottom};}),
                  pageOverflow:document.documentElement.scrollWidth-innerWidth,
                  hostOverflow:host ? host.scrollWidth-host.clientWidth : 0,
                  descriptionClipped:buttons.some(button=>Array.from(button.querySelectorAll('strong,small')).some(text=>text.scrollHeight>text.clientHeight+1)),
                };
                """
            )
            measurements[f"{theme}-{width}-overview"] = overview
            assert overview["width"] == width and len(overview["cardWidths"]) == 7, overview
            assert all(card_width > 0 for card_width in overview["cardWidths"]), overview
            assert overview["pageOverflow"] <= 1 and overview["hostOverflow"] <= 1, overview
            assert not overview["descriptionClipped"], overview
            if width == 390:
                assert overview["stacked"], overview
                _capture(driver, f"after-{theme}-dig-deeper-mobile-390.png")
            else:
                assert overview["twoColumns"], overview

            page.click('[data-testid="companion-narrative-explorer"]')
            wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card"))
            if width == 390:
                driver.execute_script("document.querySelector('[data-companion-resource-host]').scrollTop=0;")
                _capture(driver, f"after-{theme}-narrative-explorer-mobile-390.png")
            categories = driver.execute_script(
                """
                const grid=document.querySelector('.narrative-explorer-sections');
                const cards=Array.from(grid.querySelectorAll('.narrative-explorer-category-card'));
                const rects=cards.map(card=>card.getBoundingClientRect());
                const host=document.querySelector('[data-companion-resource-host]');
                const descriptions=cards.map(card=>card.querySelector('.narrative-explorer-category-description'));
                return {
                  width:innerWidth,
                  columns:getComputedStyle(grid).gridTemplateColumns,
                  twoColumns:rects.length===6 && Math.abs(rects[0].top-rects[1].top)<2,
                  oneColumn:rects.length===6 && rects[1].top>=rects[0].bottom-1,
                  cardBounds:rects.map(rect=>({left:rect.left,right:rect.right,bottom:rect.bottom})),
                  pageOverflow:document.documentElement.scrollWidth-innerWidth,
                  hostOverflow:host.scrollWidth-host.clientWidth,
                  clipped:descriptions.some(text=>text.scrollHeight>text.clientHeight+1),
                };
                """
            )
            measurements[f"{theme}-{width}-categories"] = categories
            assert categories["width"] == width and len(categories["cardBounds"]) == 6, categories
            assert categories["pageOverflow"] <= 1 and categories["hostOverflow"] <= 1, categories
            assert not categories["clipped"], categories
            if width == 1440:
                assert categories["twoColumns"], categories
            else:
                assert categories["oneColumn"], categories
            driver.find_element(By.CSS_SELECTOR, ".companion-back").click()
            wait.until(lambda browser: browser.find_elements(By.CSS_SELECTOR, "[data-companion-dig-deeper]"))

    print("UI-07A responsive measurements:", json.dumps(measurements, indent=2))
