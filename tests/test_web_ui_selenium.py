from __future__ import annotations

import asyncio
import os
import shutil
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.request import urlopen
from unittest.mock import patch

from bhf_agent import translation_registry, translation_settings
from bhf_agent.study_db import initialize_database

try:
    from uvicorn import Config, Server

    HAS_UVICORN = True
except ModuleNotFoundError:
    Config = None
    Server = None
    HAS_UVICORN = False

try:
    from bhf_web import app as web_app_module

    HAS_WEB_DEPS = True
except ModuleNotFoundError:
    web_app_module = None
    HAS_WEB_DEPS = False

try:
    from selenium import webdriver
    from selenium.common.exceptions import WebDriverException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import Select, WebDriverWait

    HAS_SELENIUM = True
except ImportError:  # pragma: no cover - optional local dependency
    webdriver = None
    WebDriverException = None
    By = None
    EC = None
    WebDriverWait = None
    HAS_SELENIUM = False


BROWSER_NAME = os.environ.get("BHF_BROWSER", "firefox").strip().lower() or "firefox"
_CHROME_BINARIES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")


def _browser_available() -> bool:
    if BROWSER_NAME == "firefox":
        return shutil.which("firefox") is not None
    if BROWSER_NAME == "chrome":
        return any(shutil.which(name) for name in _CHROME_BINARIES)
    return False


def _browser_skip_reason() -> str:
    label = {"chrome": "Chrome/Chromium", "firefox": "Firefox"}.get(BROWSER_NAME, BROWSER_NAME)
    return f"{label}, selenium, uvicorn, and the web app dependencies are required for browser smoke tests."


def _start_browser():
    if BROWSER_NAME == "chrome":
        from selenium.webdriver.chrome.options import Options as ChromeOptions
        from selenium.webdriver.chrome.service import Service as ChromeService

        options = ChromeOptions()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=390,844")
        driver_path = shutil.which("chromedriver")
        service = ChromeService(executable_path=driver_path) if driver_path else None
        if service is not None:
            return webdriver.Chrome(service=service, options=options)
        return webdriver.Chrome(options=options)
    if BROWSER_NAME != "firefox":
        raise ValueError(f"Unsupported BHF_BROWSER value: {BROWSER_NAME!r}")
    from selenium.webdriver.firefox.options import Options as FirefoxOptions
    from selenium.webdriver.firefox.service import Service as FirefoxService

    options = FirefoxOptions()
    options.add_argument("-headless")
    driver_path = shutil.which("geckodriver")
    service = FirefoxService(executable_path=driver_path) if driver_path else None
    if service is not None:
        return webdriver.Firefox(service=service, options=options)
    return webdriver.Firefox(options=options)


def _free_port() -> int:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]
    except PermissionError as exc:
        raise unittest.SkipTest(f"Browser smoke tests require socket access: {exc}") from exc


def _wait_for_url(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2):
                return
        except Exception as exc:  # pragma: no cover - network timing varies
            last_error = exc
            time.sleep(0.2)
    raise AssertionError(f"Timed out waiting for {url}") from last_error


def _wait_for_clickable_target(driver, selector: str, timeout: float = 30.0) -> None:
    wait = WebDriverWait(driver, timeout)
    wait.until(lambda browser: browser.execute_script(
        """
        const element = document.querySelector(arguments[0]);
        if (!element || !element.isConnected) return false;
        const panel = document.querySelector('[data-study-companion]');
        if (panel?.getAnimations?.().some(animation => animation.playState === 'running')) return false;
        element.scrollIntoView({block: 'center', inline: 'nearest'});
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === element || element.contains(hit)));
        """,
        selector,
    ))


def _wait_for_visible_reader_control(driver, selector: str, timeout: float = 20.0) -> None:
    wait = WebDriverWait(driver, timeout)
    wait.until(lambda browser: browser.execute_script(
        """
        const element = document.querySelector(arguments[0]);
        if (!element || !element.isConnected) return false;
        if (document.body.classList.contains('reader-mobile-chrome-hidden')) return false;
        const toolbar = document.querySelector('[data-reader-toolbar]');
        if (toolbar?.getAnimations?.().some(animation => animation.playState === 'running')) return false;
        const rect = element.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) return false;
        if (rect.top < 0 || rect.bottom > window.innerHeight) return false;
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return Boolean(hit && (hit === element || element.contains(hit)));
        """,
        selector,
    ))


def _reveal_reader_toolbar(driver) -> None:
    driver.execute_script("window.scrollTo(0, 0);")
    _wait_for_visible_reader_control(driver, "[data-reader-toolbar]")


@unittest.skipUnless(
    HAS_SELENIUM and HAS_WEB_DEPS and HAS_UVICORN and _browser_available(),
    _browser_skip_reason(),
)
class WebUiSeleniumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._db_path = Path(cls._tmpdir.name) / "study.sqlite"
        initialize_database(cls._db_path)
        commentary_db = Path(__file__).resolve().parents[1] / ".bhf" / "commentary.sqlite"
        cls._commentary_db_patch = None
        if commentary_db.is_file():
            cls._commentary_db_path = Path(cls._tmpdir.name) / "commentary.sqlite"
            shutil.copy2(commentary_db, cls._commentary_db_path)
            cls._commentary_db_patch = patch.object(
                web_app_module,
                "COMMENTARY_DB_PATH",
                cls._commentary_db_path,
            )
            cls._commentary_db_patch.start()
        else:
            cls._commentary_db_path = None
        cls._reader_settings_patch = patch.object(
            translation_settings,
            "SETTINGS_PATH",
            Path(cls._tmpdir.name) / "reader-settings.json",
        )
        cls._reader_settings_patch.start()
        cls._translation_registry_patch = patch(
            "bhf_agent.translation_registry.registry_path",
            return_value=Path(cls._tmpdir.name) / "translations.sqlite",
        )
        cls._translation_registry_patch.start()
        cls._patch = patch.object(web_app_module, "STUDY_DB_PATH", cls._db_path)
        cls._patch.start()
        cls._app = web_app_module.create_app()
        cls._port = _free_port()
        cls._base_url = f"http://127.0.0.1:{cls._port}"
        cls._server = Config(
            cls._app,
            host="127.0.0.1",
            port=cls._port,
            log_level="warning",
            access_log=False,
        )
        cls._server_runner = Server(cls._server)
        cls._thread = threading.Thread(target=cls._server_runner.run, daemon=True)
        cls._thread.start()
        _wait_for_url(f"{cls._base_url}/api/health")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "_server_runner", None) is not None:
            cls._server_runner.should_exit = True
        if getattr(cls, "_thread", None) is not None:
            cls._thread.join(timeout=10)
        if getattr(cls, "_patch", None) is not None:
            cls._patch.stop()
        if getattr(cls, "_commentary_db_patch", None) is not None:
            cls._commentary_db_patch.stop()
        if getattr(cls, "_translation_registry_patch", None) is not None:
            cls._translation_registry_patch.stop()
        if getattr(cls, "_reader_settings_patch", None) is not None:
            cls._reader_settings_patch.stop()
        if getattr(cls, "_tmpdir", None) is not None:
            cls._tmpdir.cleanup()

    def setUp(self):
        try:
            self.driver = _start_browser()
        except Exception as exc:  # pragma: no cover - depends on local browser setup
            raise unittest.SkipTest(f"{BROWSER_NAME.title()} WebDriver could not start: {exc}") from exc
        self.driver.set_page_load_timeout(30)
        self.driver.set_window_size(390, 844)

    def tearDown(self):
        self.driver.quit()

    def open_home(self, *, wait_for_reader: bool = True, wait_for_companion: bool = True):
        self.driver.get(self._base_url + "/")
        WebDriverWait(self.driver, 20).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '[data-testid="reader-passage"]'))
        )
        if wait_for_reader:
            WebDriverWait(self.driver, 20).until(
                lambda driver: driver.execute_script(
                    "const state = window.BHFStudySelection?.getState?.(); "
                    "return Boolean(state?.book && state?.chapter && "
                    "document.querySelector('#chapter-reader h3')?.textContent?.trim());"
                )
            )
            self.wait_for_reader_ready()
            if wait_for_companion:
                self.wait_for_companion_context()

    def wait_for_reader_ready(self, wait=None):
        waiter = wait or WebDriverWait(self.driver, 30)
        waiter.until(lambda driver: driver.execute_script(
            "const book=document.querySelector('[data-reader-book]'); "
            "const chapter=document.querySelector('[data-reader-chapter]'); "
            "return document.documentElement.dataset.readerReady === 'true' "
            "&& Boolean(book && chapter) && !book.disabled && !chapter.disabled;"
        ))

    def wait_for_companion_context(self):
        WebDriverWait(self.driver, 90).until(
            lambda driver: driver.execute_script("""
              const selection = window.BHFStudySelection?.getState?.() || {};
              if (!selection.book || !selection.chapter) return true;
              const record = window.BHFStudyCompanion?.getContextRecord?.();
              const key = window.BHFCompanionContext?.requestKey?.(selection);
              return Boolean(record && record.key === key &&
                (record.status === 'ready' || record.status === 'error'));
            """)
        )

    def open_mobile_workspace(
        self,
        section: str = "notes",
        *,
        wait_for_reader: bool = True,
        wait_for_companion: bool = True,
    ):
        self.open_home(wait_for_reader=wait_for_reader, wait_for_companion=wait_for_companion)
        if section == "bible":
            return
        self.driver.find_element(By.CSS_SELECTOR, f'[data-testid="app-dock-{section}"]').click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script("return document.body.dataset.appSection") == section
        )

    def test_retired_commentary_and_coverage_are_gone_and_reader_has_no_generated_ui(self):
        self.open_home(wait_for_companion=False)
        browser_state = self.driver.execute_async_script("""
            const done = arguments[0];
            const paths = [
              '/api/bhf-commentary/diagnostics',
              '/api/bhf-commentary/search?q=Abraham',
              '/api/bhf-commentary/Genesis/1',
              '/api/bhf-commentary/Genesis/1/evidence',
              '/api/internal/bhf-commentary/coverage?scope=Genesis',
              '/internal/commentary-coverage',
            ];
            Promise.all(paths.map(async (path) => {
              const response = await fetch(path);
              return {path, status: response.status, body: await response.json()};
            })).then((responses) => done({
              responses,
              hasGeneratedCard: Boolean(document.querySelector('[data-bhf-commentary-card]')),
              hasCoverageUi: Boolean(document.querySelector('[data-commentary-coverage]')),
              bodyHasGeneratedTitle: document.body.innerText.includes('BHF Context'),
              commentaryRelease: window.BHFRuntimeConfig?.commentaryRelease ?? null,
              scriptSources: Array.from(document.scripts).map((script) => script.src),
            }));
        """)

        self.assertEqual(len(browser_state["responses"]), 6)
        for response in browser_state["responses"]:
            self.assertEqual(response["status"], 410, response["path"])
            self.assertEqual(response["body"]["reason"], "feature_retired", response["path"])
        self.assertFalse(browser_state["hasGeneratedCard"])
        self.assertFalse(browser_state["hasCoverageUi"])
        self.assertFalse(browser_state["bodyHasGeneratedTitle"])
        self.assertIsNone(browser_state["commentaryRelease"])
        self.assertFalse(any("bhf-commentary-card.js" in src for src in browser_state["scriptSources"]))
        self.assertFalse(any("commentary-coverage.js" in src for src in browser_state["scriptSources"]))

    def test_cold_reader_initializes_without_eager_optional_offline_packs(self):
        self.open_home()
        WebDriverWait(self.driver, 15).until(
            lambda driver: driver.execute_script("""
              return performance.getEntriesByType('resource').some((entry) =>
                entry.name.includes('/api/offline/manifest')
              );
            """)
        )

        state = self.driver.execute_script("""
            const chapterRequest = performance.getEntriesByType('resource').find((entry) =>
              entry.name.includes('/api/bible/John/1?translation=kjv')
            );
            const selection = window.BHFStudySelection?.getState?.() || {};
            return {
              heading: document.querySelector('#chapter-reader h3')?.textContent?.trim() || '',
              selection: {
                book: selection.book || '',
                chapter: selection.chapter || null,
                translation: selection.translation || '',
              },
              chapterRequestCompleted: Boolean(chapterRequest && chapterRequest.responseEnd > 0),
              autoInstallOfflinePacks: window.BHFRuntimeConfig?.autoInstallOfflinePacks,
              optionalPackRequests: performance.getEntriesByType('resource')
                .filter((entry) => entry.name.includes('/api/offline/packs/'))
                .map((entry) => entry.name),
              explorerRequests: performance.getEntriesByType('resource')
                .filter((entry) => entry.name.includes('/api/narrative-explorer/'))
                .map((entry) => entry.name),
            };
        """)

        self.assertEqual(state["heading"], "John 1")
        self.assertFalse(state["autoInstallOfflinePacks"])
        self.assertEqual(
            state["selection"],
            {"book": "John", "chapter": 1, "translation": "kjv"},
        )
        self.assertTrue(state["chapterRequestCompleted"])
        self.assertEqual(state["optionalPackRequests"], [])
        self.assertEqual(state["explorerRequests"], [])

    def test_reader_translation_range_and_chapter_return(self):
        self.driver.set_window_size(1280, 900)
        self.open_home()
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Genesis")
        WebDriverWait(self.driver, 20).until(
            lambda driver: "Genesis 1" in driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text
        )
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("2")
        WebDriverWait(self.driver, 20).until(
            lambda driver: "Genesis 2" in driver.find_element(By.CSS_SELECTOR, "#chapter-reader h3").text
        )

        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-translation]")).select_by_value("asv")
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "return window.BHFStudySelection?.getState?.().translation === 'asv' "
                "&& document.querySelector('#chapter-reader h3')?.textContent?.trim() === 'Genesis 2';"
            )
        )
        for verse in (8, 9, 10):
            verse_button = self.driver.find_element(
                By.CSS_SELECTOR, f'#chapter-reader [data-verse="{verse}"] [data-verse-select]'
            )
            self.driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
                verse_button,
            )
            verse_button.click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const state = window.BHFStudySelection?.getState?.(); "
                "return state?.selectedVerses?.join(',') === '8,9,10' && state.translation === 'asv';"
            )
        )
        range_state = self.driver.execute_script("return window.BHFStudySelection.getState()")
        self.assertEqual(range_state["reference"], "Genesis 2:8-10")

        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("3")
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const state = window.BHFStudySelection?.getState?.(); "
                "return document.querySelector('#chapter-reader h3')?.textContent?.trim() === 'Genesis 3' "
                "&& state?.book === 'Genesis' && state.chapter === 3 && state.translation === 'asv';"
            )
        )
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("2")
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const state = window.BHFStudySelection?.getState?.(); "
                "return document.querySelector('#chapter-reader h3')?.textContent?.trim() === 'Genesis 2' "
                "&& state?.book === 'Genesis' && state.chapter === 2 && state.translation === 'asv' "
                "&& /ASV/i.test(document.querySelector('#chapter-reader')?.textContent || '');"
            )
        )

    def test_tyndale_notes_and_translation_comparison_preserve_reading_context(self):
        if self._commentary_db_path is None:
            raise unittest.SkipTest("The local Tyndale Study Notes database is not available.")

        self.open_home()
        notes = WebDriverWait(self.driver, 30).until(
            lambda driver: driver.find_element(By.CSS_SELECTOR, "[data-commentary-body]")
            if driver.find_elements(By.CSS_SELECTOR, "[data-commentary-body] .commentary-entry")
            else False
        )
        self.assertTrue(notes.find_elements(By.CSS_SELECTOR, ".commentary-entry"))
        self.driver.find_element(
            By.CSS_SELECTOR, '#chapter-reader [data-verse="1"] [data-verse-select]'
        ).click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const state = window.BHFStudySelection?.getState?.(); "
                "return state?.book === 'John' && state.chapter === 1 "
                "&& state.selectedVerses?.join(',') === '1';"
            )
        )
        self.driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "study"
        )
        self.driver.find_element(
            By.CSS_SELECTOR, '[data-companion-resource="translation_comparison"]'
        ).click()
        comparison = WebDriverWait(self.driver, 30).until(
            lambda driver: driver.find_element(By.CSS_SELECTOR, ".translation-comparison")
            if driver.find_elements(By.CSS_SELECTOR, ".translation-comparison [data-comparison-translation]")
            else False
        )
        self.assertGreaterEqual(
            len(comparison.find_elements(By.CSS_SELECTOR, "[data-comparison-translation]")),
            2,
        )
        original = self.driver.execute_script("return window.BHFStudySelection.getState()")

        self.driver.find_element(By.CSS_SELECTOR, '[data-companion-state-control="closed"]').click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "closed"
        )
        restored = self.driver.execute_script("return window.BHFStudySelection.getState()")
        self.assertEqual(restored, original)
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, '#chapter-reader h3').text.strip(),
            "John 1",
        )
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, '#chapter-reader [data-verse="1"] [data-verse-select]')
            .get_attribute("aria-pressed"),
            "true",
        )
        self.assertTrue(
            self.driver.find_elements(By.CSS_SELECTOR, "[data-commentary-body] .commentary-entry")
        )

    def test_reader_translation_request_completes_during_study_pack_generation(self):
        self.open_home()
        self.driver.execute_script("""
            window.__studyPackState = {started: true, completed: false, status: null, packId: null};
            window.__studyPackPromise = fetch('/api/offline/packs/study', {
              headers: {Accept: 'application/json', 'X-BHF-Refresh': 'true'}
            }).then(async (response) => {
              const body = await response.json();
              window.__studyPackState = {
                started: true,
                completed: true,
                status: response.status,
                packId: body.pack_id || null,
              };
              return body;
            }, (error) => {
              window.__studyPackState = {
                started: true,
                completed: true,
                status: 0,
                error: String(error),
              };
            });
            window.__bibleDuringPackState = {completed: false, status: null, verseCount: 0};
            window.__bibleDuringPackPromise = fetch('/api/bible/John/1?translation=asv', {
              headers: {Accept: 'application/json'}
            }).then(async (response) => {
              const body = await response.json();
              window.__bibleDuringPackState = {
                completed: true,
                status: response.status,
                verseCount: Array.isArray(body.verses) ? body.verses.length : 0,
              };
              return body;
            }, (error) => {
              window.__bibleDuringPackState = {
                completed: true,
                status: 0,
                verseCount: 0,
                error: String(error),
              };
            });
        """)
        WebDriverWait(self.driver, 10).until(
            lambda driver: driver.execute_script(
                "return window.__bibleDuringPackState?.completed === true"
            )
        )
        state = self.driver.execute_script("""
            return {
              pack: window.__studyPackState,
              bible: window.__bibleDuringPackState,
            };
        """)
        self.assertTrue(state["pack"]["started"])
        self.assertFalse(state["pack"]["completed"])
        self.assertEqual(state["bible"]["status"], 200)
        self.assertEqual(state["bible"]["verseCount"], 51)

        Select(self.driver.find_element(By.CSS_SELECTOR, '[data-reader-translation]')).select_by_value("asv")
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script("""
              const state = window.BHFStudySelection?.getState?.() || {};
              const heading = document.querySelector('#chapter-reader h3')?.textContent?.trim() || '';
              const reader = document.querySelector('#chapter-reader')?.textContent || '';
              return state.translation === 'asv' && heading === 'John 1' && /ASV/i.test(reader);
            """)
        )

        WebDriverWait(self.driver, 90).until(
            lambda driver: driver.execute_script("return window.__studyPackState?.completed === true")
        )
        pack_state = self.driver.execute_script("return window.__studyPackState")
        self.assertEqual(pack_state["status"], 200)
        self.assertEqual(pack_state["packId"], "study")

    def test_mobile_workspace_drawer_opens_at_the_top(self):
        self.open_mobile_workspace("notes")
        panel = self.driver.find_element(By.ID, "study-panel")
        WebDriverWait(self.driver, 5).until(
            lambda driver: driver.find_element(By.ID, "study-panel").rect["y"] <= 4
        )
        rect = panel.rect

        self.assertLessEqual(rect["y"], 4)
        self.assertGreater(rect["width"], 300)
        self.assertTrue(panel.is_displayed())

    def test_map_browse_search_is_available_without_selection(self):
        # Maps is opened from the Explore resource list. The workspace tab
        # bar is hidden in that app section.
        self.open_mobile_workspace("explore", wait_for_companion=False)
        WebDriverWait(self.driver, 20).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, 'button[data-companion-resource="maps"]'))
        )
        _wait_for_clickable_target(self.driver, 'button[data-companion-resource="maps"]')
        self.driver.find_element(By.CSS_SELECTOR, 'button[data-companion-resource="maps"]').click()
        WebDriverWait(self.driver, 20).until(
            EC.visibility_of_element_located((By.ID, "map-panel"))
        )
        _wait_for_clickable_target(self.driver, "[data-map-navigator-open]")
        self.driver.find_element(By.CSS_SELECTOR, "[data-map-navigator-open]").click()
        WebDriverWait(self.driver, 20).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-map-search-query]"))
        )

        search_input = self.driver.find_element(By.CSS_SELECTOR, "[data-map-search-query]")
        search_input.clear()
        search_input.send_keys("Jerusalem", Keys.ENTER)

        WebDriverWait(self.driver, 20).until(
            lambda driver: len(
                driver.find_elements(By.CSS_SELECTOR, "#map-search-results-list .map-search-result")
            ) > 0
        )

        results = self.driver.find_elements(By.CSS_SELECTOR, "#map-search-results-list .map-search-result")
        self.assertGreater(len(results), 0)
        map_requests = self.driver.execute_script("""
            return performance.getEntriesByType('resource')
              .filter((entry) => entry.name.includes('/api/maps/catalog') || entry.name.includes('/api/maps/search'))
              .map((entry) => ({name: entry.name, completed: entry.responseEnd > 0}));
        """)
        self.assertTrue(any("/api/maps/catalog?include_records=false" in request["name"] for request in map_requests))
        self.assertTrue(any("/api/maps/search?" in request["name"] and request["completed"] for request in map_requests))
        self.assertTrue(all(request["completed"] for request in map_requests))

    def test_reader_search_selection_navigation_and_next_chapter_are_mobile_usable(self):
        self.open_home()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script("return document.body.dataset.appSection") == "bible"
        )
        search_toggle = self.driver.find_element(By.CSS_SELECTOR, "[data-reader-search-toggle]")
        search_toggle.click()
        WebDriverWait(self.driver, 20).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-reader-search-panel].is-open"))
        )
        query_input = self.driver.find_element(By.CSS_SELECTOR, "[data-bible-search] input[name='query']")
        query_input.clear()
        # The browser smoke environment may serve the generated offline text
        # search fallback, which searches verse text rather than parsing a
        # reference string. Search the target verse's wording so the same
        # reader-navigation assertion applies online and offline.
        query_input.send_keys("In the beginning was the Word")
        self.driver.find_element(By.CSS_SELECTOR, "[data-bible-search] button[type='submit']").click()

        WebDriverWait(self.driver, 20).until(
            lambda driver: len(driver.find_elements(By.CSS_SELECTOR, "#reader-search-results-body .search-result-card")) > 0
        )

        _wait_for_clickable_target(self.driver, "#reader-search-results-body [data-search-action='open-chapter']")
        self.driver.find_element(By.CSS_SELECTOR, "#reader-search-results-body [data-search-action='open-chapter']").click()
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const heading=document.querySelector('#chapter-reader .reader-pane.is-active h3, #chapter-reader h3'); "
                "return heading?.textContent?.trim() === 'John 1' "
                "&& window.BHFStudySelection?.getState?.().book === 'John' "
                "&& Number(window.BHFStudySelection.getState().chapter) === 1;"
            )
        )
        search_panel = self.driver.find_element(By.ID, "reader-search-results")
        self.assertFalse(search_panel.is_displayed())

        _reveal_reader_toolbar(self.driver)
        _wait_for_visible_reader_control(self.driver, "[data-next-chapter]")
        next_button = self.driver.find_element(By.CSS_SELECTOR, "[data-next-chapter]")
        self.assertTrue(next_button.is_displayed())
        self.assertFalse(next_button.get_attribute("disabled"))
        _wait_for_visible_reader_control(self.driver, "[data-testid='chapter-input']")
        chapter_select = self.driver.find_element(By.CSS_SELECTOR, "[data-testid='chapter-input']")
        Select(chapter_select).select_by_value("2")
        WebDriverWait(self.driver, 20).until(
            lambda driver: driver.execute_script(
                "const heading=document.querySelector('#chapter-reader .reader-pane.is-active h3, #chapter-reader h3'); "
                "return heading?.textContent?.trim() === 'John 2' "
                "&& window.BHFStudySelection?.getState?.().book === 'John' "
                "&& Number(window.BHFStudySelection.getState().chapter) === 2;"
            )
        )
        self.assertFalse(self.driver.find_element(By.ID, "reader-search-results").is_displayed())


@unittest.skipUnless(
    HAS_SELENIUM and HAS_WEB_DEPS and HAS_UVICORN and _browser_available(),
    _browser_skip_reason(),
)
class NarrativeExplorerWebUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._db_path = Path(cls._tmpdir.name) / "study.sqlite"
        initialize_database(cls._db_path)
        cls._db_patch = patch.object(web_app_module, "STUDY_DB_PATH", cls._db_path)
        cls._db_patch.start()
        cls._environment_patch = patch.dict(os.environ, {
            "BHF_NARRATIVE_EXPLORER_ENABLED": "1",
            "BHF_CKL_ROOT": str(Path(__file__).resolve().parents[1] / "framework" / "canonical_library"),
        })
        cls._environment_patch.start()
        cls._app = web_app_module.create_app()
        # Warm the expensive source projection directly. The browser journeys below
        # exercise the real HTTP route once Uvicorn is serving the app.
        cls._app.state.narrative_explorer_service.build("John", 1)
        cls._port = _free_port()
        cls._base_url = f"http://127.0.0.1:{cls._port}"
        cls._server_runner = Server(Config(
            cls._app,
            host="127.0.0.1",
            port=cls._port,
            log_level="warning",
            access_log=False,
        ))
        cls._thread = threading.Thread(target=cls._server_runner.run, daemon=True)
        cls._thread.start()
        _wait_for_url(f"{cls._base_url}/api/health")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "_server_runner", None) is not None:
            cls._server_runner.should_exit = True
        if getattr(cls, "_thread", None) is not None:
            cls._thread.join(timeout=10)
        if getattr(cls, "_environment_patch", None) is not None:
            cls._environment_patch.stop()
        if getattr(cls, "_db_patch", None) is not None:
            cls._db_patch.stop()
        if getattr(cls, "_tmpdir", None) is not None:
            cls._tmpdir.cleanup()

    def setUp(self):
        try:
            self.driver = _start_browser()
        except Exception as exc:  # pragma: no cover - depends on local browser setup
            raise unittest.SkipTest(f"{BROWSER_NAME.title()} WebDriver could not start: {exc}") from exc
        self.driver.set_page_load_timeout(90)
        self.driver.set_script_timeout(90)

    def tearDown(self):
        self.driver.quit()

    def wait_for_reader_ready(self, wait=None):
        waiter = wait or WebDriverWait(self.driver, 30)
        waiter.until(lambda driver: driver.execute_script(
            "const book=document.querySelector('[data-reader-book]'); "
            "const chapter=document.querySelector('[data-reader-chapter]'); "
            "return document.documentElement.dataset.readerReady === 'true' "
            "&& Boolean(book && chapter) && !book.disabled && !chapter.disabled;"
        ))

    def test_ne8a_compare_translations_remain_reachable(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        wait = WebDriverWait(self.driver, 60)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script(
            "const state=window.BHFStudySelection?.getState?.(); "
            "return state?.book === 'John' && state.chapter === 1 "
            "&& document.querySelector('#chapter-reader [data-verse=\"1\"] [data-verse-select]');"
        ))
        self.driver.find_element(
            By.CSS_SELECTOR,
            '#chapter-reader [data-verse="1"] [data-verse-select]',
        ).click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().reference === 'John 1:1';"
        ))

        self.driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
        wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "study")
        self.driver.find_element(By.CSS_SELECTOR, '[data-companion-resource="translation_comparison"]').click()
        comparison = wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".translation-comparison")
            if driver.find_elements(By.CSS_SELECTOR, ".translation-comparison [data-comparison-translation]")
            else False)
        self.assertGreaterEqual(len(comparison.find_elements(By.CSS_SELECTOR, "[data-comparison-translation]")), 2)
        self.assertEqual(
            self.driver.execute_script("return window.BHFStudySelection.getState().reference"),
            "John 1:1",
        )

    def test_ne8a_psalm_alias_navigation_preserves_reader_history_and_origin(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().book === 'John';"
        ))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Psalms")
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().book === 'Psalms';"
        ))
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("82")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Psalms' && s.chapter === 82;"
        ))
        self.driver.find_element(
            By.CSS_SELECTOR,
            '#chapter-reader [data-verse="1"] [data-verse-select]',
        ).click()
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "return s?.book === 'Psalms' && s.chapter === 82 && s.selectedVerses?.join(',') === '1';"
        ))

        self.driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
        wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "study")
        self.driver.find_element(By.CSS_SELECTOR, "[data-companion-resource='translation_comparison']").click()
        comparison = wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".translation-comparison")
            if driver.find_elements(By.CSS_SELECTOR, ".translation-comparison [data-comparison-translation]")
            else False)
        self.assertGreaterEqual(len(comparison.find_elements(By.CSS_SELECTOR, "[data-comparison-translation]")), 2)
        self.assertEqual(
            self.driver.execute_script("return window.BHFStudySelection.getState().book"),
            "Psalms",
        )
        self.assertEqual(
            self.driver.execute_script("return window.BHFStudySelection.getState().selectedVerses.join(',')"),
            "1",
        )
        self.driver.back()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '1';"
        ))
        wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") in {"closed", "peek", "study"})
        if self.driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") != "study":
            self.driver.find_element(By.CSS_SELECTOR, '[data-passage-action="explore"]').click()
            wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "study")

        self.driver.find_element(By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']").click()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-sections")))
        category = wait.until(EC.element_to_be_clickable((
            By.CSS_SELECTOR,
            ".narrative-explorer-category-card[data-section-id='themes_biblical_connections']",
        )))
        category.click()
        item_id = "ckl:ancient-divine-assembly-imagery#evidence:psalm-82-assembly-language"
        item_action = wait.until(lambda driver: next((element for element in driver.find_elements(
            By.CSS_SELECTOR,
            f'button[data-narrative-focus-id="item:{item_id}"]',
        ) if element.is_displayed()), False))
        item_action.click()
        detail = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[aria-label="Evidence detail"]')))
        detail.find_element(By.CSS_SELECTOR, ".narrative-explorer-detail-sources summary").click()
        anchor_group = detail.find_element(By.CSS_SELECTOR, ".narrative-explorer-scripture-anchors")
        self.assertTrue(any(
            text.startswith("Psalm 82:1-8") for text in [
                element.text for element in anchor_group.find_elements(By.TAG_NAME, "p")
            ]
        ), "the original CKL reference should retain its singular display spelling")
        self.assertNotIn("Passage navigation unavailable", detail.text)
        link = wait.until(EC.element_to_be_clickable((
            By.XPATH,
            "//section[contains(@class,'narrative-explorer-scripture-anchors')]//button[normalize-space()='Open Psalms 82:1-8']",
        )))
        history_length = self.driver.execute_script("return window.history.length")
        link.click()
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "return s?.book === 'Psalms' && s.chapter === 82 && s.selectedVerses?.join(',') === '1,2,3,4,5,6,7,8';"
        ))
        self.assertGreater(self.driver.execute_script("return window.history.length"), history_length)
        wait.until(lambda driver: driver.execute_script(
            "const t=window.history.state?.bhfStudyCompanion?.trail; "
            "const n=t?.nodes?.[t.activeIndex]; "
            "return t?.originSelection?.book === 'Psalms' "
            "&& n?.reference === 'Psalms 82:1-8' "
            "&& n?.relationship?.anchor === 'Psalm 82:1-8';"
        ))
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-category-controls")))
        self.assertIn(
            "Psalms 82",
            self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").get_attribute("aria-label"),
        )

        self.driver.back()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[aria-label="Evidence detail"]')))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const t=window.history.state?.bhfStudyCompanion?.trail; "
            "return s?.book === 'Psalms' && s.chapter === 82 "
            "&& t?.nodes?.[t.activeIndex]?.kind === 'evidence';"
        ))
        self.driver.forward()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-category-controls")))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const t=window.history.state?.bhfStudyCompanion?.trail; "
            "return s?.book === 'Psalms' && s.chapter === 82 "
            "&& s.selectedVerses?.join(',') === '1,2,3,4,5,6,7,8' "
            "&& t?.nodes?.[t.activeIndex]?.reference === 'Psalms 82:1-8';"
        ))

        self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-return-origin").click()
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "return s?.book === 'Psalms' && s.chapter === 82 && s.selectedVerses?.join(',') === '1';"
        ))
        origin_heading = wait.until(lambda driver: next((element for element in driver.find_elements(
            By.CSS_SELECTOR,
            ".narrative-explorer-header h3",
        ) if "Psalms 82" in (element.get_attribute("aria-label") or "")), False))
        self.assertIn("Psalms 82", origin_heading.get_attribute("aria-label"))

    def test_ne8a_passage_journeys_show_reader_labels_sources_uncertainty_and_return_path(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().book === 'John';"
        ))
        self.wait_for_reader_ready(wait)

        def select_passage(book, chapter, verses=()):
            Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value(book)
            wait.until(lambda driver: driver.execute_script(
                "return window.BHFStudySelection?.getState?.().book === arguments[0];", book,
            ))
            Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value(str(chapter))
            wait.until(lambda driver: driver.execute_script(
                "const state=window.BHFStudySelection?.getState?.(); return state?.book === arguments[0] && state?.chapter === arguments[1];",
                book,
                chapter,
            ))
            for verse in verses:
                verse_selector = f'#chapter-reader [data-verse="{verse}"] [data-verse-select]'
                _wait_for_clickable_target(self.driver, verse_selector)
                self.driver.find_element(By.CSS_SELECTOR, verse_selector).click()
            if verses:
                expected = ",".join(map(str, verses))
                wait.until(lambda driver: driver.execute_script(
                    "return window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === arguments[0];",
                    expected,
                ))

        def start_new_journey():
            self.driver.get(self._base_url + "/")
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
            wait.until(lambda driver: driver.execute_script(
                "const state=window.BHFStudySelection?.getState?.(); "
                "return Boolean(state?.book && state?.chapter && document.querySelector('#chapter-reader h3')?.textContent?.trim());"
            ))
            self.wait_for_reader_ready(wait)

        def open_explorer(reference):
            entry = self.driver.find_element(By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")
            self.driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
                entry,
            )
            wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")))
            entry.click()
            explorer = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer")))
            wait.until(lambda driver: len(driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")) == 6)
            self.assertIn(
                reference,
                explorer.find_element(
                    By.CSS_SELECTOR, ".narrative-explorer-header h3"
                ).get_attribute("aria-label") or "",
            )
            self.assertNotIn("Current passage:", explorer.text)
            self.assertEqual(explorer.find_elements(By.CSS_SELECTOR, "article.narrative-explorer-item"), [])

        def inspect_record(section_id, identity, expected_label, source_id, content_check, caution_check=None):
            category = wait.until(EC.element_to_be_clickable((
                By.CSS_SELECTOR,
                f'.narrative-explorer-category-card[data-section-id="{section_id}"]',
            )))
            category.click()
            item_action = wait.until(lambda driver: next((element for element in driver.find_elements(
                By.CSS_SELECTOR,
                f'button[data-narrative-focus-id="item:{identity}"]',
            ) if element.is_displayed()), False))
            item = item_action.find_element(By.XPATH, "ancestor::article")
            self.assertTrue(
                item.find_element(By.CSS_SELECTOR, ".narrative-explorer-item-kind").text.startswith(expected_label),
                f"expected reader-facing layer {expected_label!r}",
            )
            provenance = item.find_element(By.CSS_SELECTOR, ".narrative-explorer-provenance")
            provenance_summary = provenance.find_element(By.TAG_NAME, "summary")
            self.assertEqual(provenance_summary.text, "Supporting sources")
            provenance_summary.click()
            source_ids = self.driver.execute_async_script("""
              const done = arguments[arguments.length - 1];
              const identity = arguments[0];
              (async () => {
                const selection = window.BHFStudySelection.getState();
                const projection = await window.BHFNarrativeExplorer.load(selection);
                const target = (projection?.items || []).find((item) => item.id === identity);
                const ids = [...(target?.source_ids || []), ...((target?.sources || []).map((source) => source.id || source.source_id))];
                done(ids.filter(Boolean));
              })().catch(() => done([]));
            """, identity)
            self.assertIn(source_id, source_ids)
            item_action.click()
            detail = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[aria-label="Evidence detail"]')))
            self.assertIn(content_check, detail.text)
            if caution_check:
                cautions = " ".join(element.text for element in detail.find_elements(
                    By.CSS_SELECTOR,
                    ".narrative-explorer-caution",
                ))
                self.assertIn(caution_check, cautions)
            source_details = detail.find_element(By.CSS_SELECTOR, ".narrative-explorer-detail-sources")
            source_details.find_element(By.TAG_NAME, "summary").click()
            self.assertIn("Scripture passages in this research", detail.text)
            self.assertTrue(source_details.text.strip())
            detail.find_element(By.CSS_SELECTOR, ".narrative-explorer-return-origin").click()
            wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-sections")))

        # Competing readings available as reader previews.
        select_passage("Genesis", 6, (1, 2, 3, 4))
        open_explorer("Genesis 6:1-4")
        inspect_record(
            "divine_council_cosmic_geography",
            "ckl:genesis-flood-postflood-context#evidence:g6-sons-of-god-interpretive-positions",
            "Scholarly interpretation",
            "g2-doedens-sons-god",
            "remain disputed",
        )
        inspect_record(
            "biblical_narrative",
            "ckl:genesis-flood-postflood-context#evidence:g6-nephilim-and-mighty-men",
            "Scholarly interpretation",
            "g2-doedens-sons-god",
            "does not unambiguously state",
        )
        inspect_record(
            "archaeology_ancient_history",
            "ckl:genesis-flood-postflood-context#evidence:g6-second-temple-watchers-reception",
            "Later reception",
            "g2-1-enoch-6",
            "later interpretation rather than adding details",
            "it does not establish Genesis's original meaning",
        )

        start_new_journey()

        # Psalm 82 separates the wording of the poem from its Ugaritic comparison.
        select_passage("Psalms", 82)
        open_explorer("Psalms 82")
        inspect_record(
            "themes_biblical_connections",
            "ckl:ancient-divine-assembly-imagery#evidence:psalm-82-assembly-language",
            "Textual observation",
            "psalm-82-hebrew-text",
            "identity of the judged figures",
        )
        inspect_record(
            "archaeology_ancient_history",
            "ckl:ancient-divine-assembly-imagery#evidence:ugaritic-council-comparison",
            "Ancient writing compared with this passage",
            "smith-ugaritic-baal-cycle-1994",
            "relationship to Psalm 82 involve",
        )

        start_new_journey()

        # Deuteronomy 32 keeps the variant evidence distinct from its implications.
        select_passage("Deuteronomy", 32, (8, 9))
        open_explorer("Deuteronomy 32:8-9")
        inspect_record(
            "archaeology_ancient_history",
            "ckl:ancient-divine-assembly-imagery#evidence:deuteronomy-32-8-manuscript-variant",
            "Manuscript and text",
            "deuteronomy-32-text",
            "4QDeuteronomy-j",
        )

        start_new_journey()

        # Genesis 2 keeps sacred-space interpretation and physical place limits distinct.
        select_passage("Genesis", 2)
        open_explorer("Genesis 2")
        inspect_record(
            "biblical_geography",
            "ckl:genesis#evidence:g2-garden-planting-presence",
            "Geography and place identification",
            "g1-amit-eden-exposition",
            "sacred-space interpretation is a scholarly reading",
        )
        inspect_record(
            "biblical_geography",
            "ckl:genesis#evidence:g2-rivers-and-eden-geographic-limits",
            "Geography and place identification",
            "g1-amit-eden-exposition",
            "The passage gives no coordinates",
        )
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )

    def test_ne8b_connection_preview_desktop_mobile(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script(
            "const state=window.BHFStudySelection?.getState?.(); "
            "const book=document.querySelector('[data-reader-book]'); "
            "const chapter=document.querySelector('[data-reader-chapter]'); "
            "return state?.book === 'John' && state.chapter === 1 "
            "&& book?.value === 'John' && chapter?.value === '1' "
            "&& document.querySelector('#chapter-reader h3')?.textContent?.trim() === 'John 1';"
        ))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Genesis")
        wait.until(lambda driver: driver.execute_script(
            "const state=window.BHFStudySelection?.getState?.(); "
            "return state?.book === 'Genesis' "
            "&& document.querySelector('[data-reader-book]')?.value === 'Genesis';"
        ))
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("6")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Genesis' && s.chapter === 6;"
        ))
        entry = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")))
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", entry)
        entry.click()
        overview = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer")))
        overview.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection").click()
        discovery = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-connection-discovery")))
        wait.until(lambda driver: len(driver.find_elements(
            By.CSS_SELECTOR,
            ".narrative-explorer-connection-discovery [data-narrative-connection-preview='true']",
        )) == 2)
        preview = self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-connection-discovery")
        preview_text = preview.text
        self.assertNotIn("Explore related passages and evidence", preview_text)
        self.assertIn("Sons of God: documented interpretive positions", preview_text)
        self.assertIn("Second Temple Watchers reception of Genesis 6", preview_text)
        self.assertIn("Who the “sons of God” are and what the episode means remain disputed", preview_text)
        self.assertIn("The passage link also marks it as contemporary, a timing label that needs checking", preview_text)
        self.assertNotIn("Major scholarly disagreement", preview_text)
        self.assertNotIn("CKL relationship", preview_text)
        self.assertNotIn("metadata", preview_text.lower())
        self.assertNotIn("*bene ha'elohim*", preview_text)
        self.assertIn("Connection context:", preview_text)
        self.assertNotIn("CKL", preview_text)
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )
        explore = self.driver.find_element(
            By.CSS_SELECTOR,
            ".narrative-explorer-connection-discovery .narrative-explorer-item-inspect",
        )
        self.assertEqual(explore.text, "Open record")
        self.assertTrue(explore.is_enabled())
        resource_host = self.driver.find_element(By.CSS_SELECTOR, ".companion-resource-host")
        self.driver.execute_script("arguments[0].scrollTop=0;", resource_host)
        self.driver.save_screenshot("/tmp/ne8b2-genesis6-overview-desktop.png")
        discovery.screenshot("/tmp/ne8b2-genesis6-evidence-desktop.png")

        explore.send_keys(Keys.ENTER)
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[aria-label="Evidence detail"]')))
        self.assertTrue(self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-evidence-detail .narrative-explorer-item-action").is_displayed())
        self.assertEqual(
            self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-evidence-detail .narrative-explorer-item-action").text,
            "Open research record",
        )
        self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-return-origin").click()
        overview = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer")))
        overview.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection").click()
        discovery = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-connection-discovery")))

        self.driver.set_window_size(390, 1040)
        wait.until(lambda driver: driver.execute_script("return window.matchMedia('(max-width: 760px)').matches"))
        discovery = self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-connection-discovery")
        resource_host = self.driver.find_element(By.CSS_SELECTOR, ".companion-resource-host")
        self.driver.execute_script("arguments[0].scrollTop=0;", resource_host)
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )
        self.assertGreaterEqual(self.driver.find_element(
            By.CSS_SELECTOR,
            ".narrative-explorer-connection-discovery .narrative-explorer-provenance summary",
        ).rect["height"], 40)
        self.driver.save_screenshot("/tmp/ne8b2-genesis6-overview-mobile.png")
        discovery.screenshot("/tmp/ne8b2-genesis6-evidence-mobile.png")
        scroll_state = self.driver.execute_script("""
          const host = arguments[0];
          const dock = document.querySelector('.app-dock');
          host.scrollTop = host.scrollHeight;
          const actions = host.querySelectorAll('.narrative-explorer-item-inspect');
          const lastAction = actions[actions.length - 1];
          const actionRect = lastAction?.getBoundingClientRect();
          const dockRect = dock?.getBoundingClientRect();
          return {
            scrollTop: host.scrollTop,
            scrollHeight: host.scrollHeight,
            clientHeight: host.clientHeight,
            actionBottom: actionRect?.bottom ?? 0,
            dockTop: dockRect?.top ?? window.innerHeight,
          };
        """, resource_host)
        self.assertGreater(scroll_state["scrollTop"], 0, "the mobile evidence view should scroll through all cards")
        self.assertLessEqual(scroll_state["actionBottom"], scroll_state["dockTop"], "the final card action should remain above the fixed dock")
        provenance = discovery.find_element(By.CSS_SELECTOR, ".narrative-explorer-provenance")
        summary = provenance.find_element(By.TAG_NAME, "summary")
        summary.send_keys(Keys.ENTER)
        self.assertTrue(provenance.get_attribute("open"))

        self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-back-topics").click()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-topic-choices")))
        self.driver.find_element(
            By.CSS_SELECTOR,
            ".narrative-explorer-category-card[data-section-id='archaeology_ancient_history']",
        ).click()
        archaeology = wait.until(EC.visibility_of_element_located((
            By.CSS_SELECTOR,
            ".narrative-explorer-section[data-section-id='archaeology_ancient_history']",
        )))
        item_id = "ckl:genesis-flood-postflood-context#evidence:g6-second-temple-watchers-reception"
        item_action = wait.until(EC.visibility_of_element_located((
            By.CSS_SELECTOR,
            f'button[data-narrative-focus-id="item:{item_id}"]',
        )))
        item = item_action.find_element(By.XPATH, "ancestor::article")
        self.assertIn("Second Temple Watchers reception of Genesis 6", item.text)
        self.assertIn("Second Temple texts such as 1 Enoch", item.text)
        evidence_details = item.find_element(By.CSS_SELECTOR, ".narrative-explorer-provenance")
        summary = evidence_details.find_element(By.TAG_NAME, "summary")
        summary.click()
        self.assertIn("Supporting sources", evidence_details.text)

    def test_feature_flagged_explorer_uses_desktop_dock_and_mobile_sheet(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script(
            "const selection = window.BHFStudySelection?.getState?.(); "
            "return selection?.book === 'John' && Number(selection?.chapter) === 1;"
        ))
        entry = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")))
        self.assertEqual(entry.find_element(By.CSS_SELECTOR, "strong").text, "Biblical Narrative")
        self.assertIn("Explore passage connections", entry.text)
        self.driver.execute_script(
            """
            window.__ne4ExplorerMetrics = [];
            document.addEventListener('bhf:narrative-explorer-metrics', event => window.__ne4ExplorerMetrics.push(event.detail));
            """,
        )
        self.driver.save_screenshot("/tmp/ne4-narrative-explorer-desktop.png")
        entry.send_keys(Keys.ENTER)
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-sections")))
        cards = self.driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")
        self.assertEqual(len(cards), 6)
        self.assertIn(
            "John 1",
            self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").get_attribute("aria-label"),
        )
        self.assertNotIn("Current passage:", self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer").text)
        self.assertEqual(len(self.driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-item")), 0)
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )
        requests = self.driver.execute_script("return performance.getEntriesByType('resource').filter(e => e.name.includes('/api/narrative-explorer/v1/passages/')).length")
        self.assertEqual(requests, 1)
        response_metric = self.driver.execute_script("return window.__ne4ExplorerMetrics.find(item => item.phase === 'response')")
        render_metric = self.driver.execute_script("return window.__ne4ExplorerMetrics.find(item => item.phase === 'render')")
        self.assertGreater(response_metric["payload_bytes"], 0)
        self.assertEqual(response_metric["network_requests"], 1)
        self.assertGreaterEqual(render_metric["dom_node_growth"], 50)

        self.driver.back()
        wait.until(lambda driver: driver.switch_to.active_element.get_attribute("data-testid") == "companion-narrative-explorer")
        self.driver.forward()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-sections")))
        self.assertEqual(
            self.driver.execute_script("return performance.getEntriesByType('resource').filter(e => e.name.includes('/api/narrative-explorer/v1/passages/')).length"),
            2,
        )
        self.driver.back()
        wait.until(lambda driver: driver.switch_to.active_element.get_attribute("data-testid") == "companion-narrative-explorer")

        self.driver.set_window_size(390, 844)
        wait.until(lambda driver: driver.execute_script("return window.matchMedia('(max-width: 760px)').matches"))
        self.driver.find_element(By.CSS_SELECTOR, "#chapter-reader [data-verse-select]").click()
        wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "peek")
        peek = self.driver.find_element(By.CSS_SELECTOR, "[data-companion-state-control='study'].companion-peek")
        wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-companion-state-control='study'].companion-peek")))
        wait.until(lambda driver: driver.execute_script(
            "const p=document.querySelector('.companion-peek').getBoundingClientRect(); const d=document.querySelector('.app-dock').getBoundingClientRect(); return p.bottom <= d.top + 1;"
        ))
        peek.click()
        mobile_entry = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "[data-testid='companion-narrative-explorer']")))
        size = self.driver.execute_script(
            "const r=arguments[0].getBoundingClientRect(); return {width:r.width,height:r.height};",
            mobile_entry,
        )
        self.assertGreaterEqual(size["height"], 44)
        mobile_entry.click()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-sections")))
        panel = self.driver.find_element(By.ID, "study-panel")
        self.assertEqual(panel.get_attribute("data-companion-state"), "full")
        self.assertIn(
            "John 1:1",
            self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-header h3").get_attribute("aria-label"),
        )
        self.assertNotIn("Current passage:", self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer").text)
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )
        self.driver.save_screenshot("/tmp/ne4-narrative-explorer-mobile.png")
        self.driver.find_element(By.CSS_SELECTOR, "[data-companion-back]").click()
        wait.until(lambda driver: driver.switch_to.active_element.get_attribute("data-testid") == "companion-narrative-explorer")
        self.driver.find_element(By.CSS_SELECTOR, "[data-companion-state-control='closed']").click()
        wait.until(lambda driver: driver.find_element(By.ID, "study-panel").get_attribute("data-companion-state") == "closed")

    def test_companion_discovery_handoff_highlights_verified_route_and_returns_to_origin(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        wait.until(lambda driver: driver.execute_script("return window.BHFStudySelection?.getState?.().book === 'John';"))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Genesis")
        wait.until(lambda driver: driver.execute_script("return window.BHFStudySelection?.getState?.().book === 'Genesis';"))
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("1")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Genesis' && s.chapter === 1;",
        ))
        for verse in range(1, 6):
            self.driver.find_element(
                By.CSS_SELECTOR,
                f'#chapter-reader [data-verse="{verse}"] [data-verse-select]',
            ).click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '1,2,3,4,5';",
        ))

        self.driver.execute_script(
            "window.BHFStudyCompanion.openResource('places_locations', {label: 'Biblical Geography'});"
        )
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-places-locations")))

        setup = self.driver.execute_async_script("""
          const done = arguments[0];
          (async () => {
            const selection = window.BHFStudySelection.getState();
            const projection = await window.BHFNarrativeExplorer.load(selection);
            const context = {
              reference: selection.reference,
              presentation_packet: {cards: [{
                id: 'browser-genesis-john-discovery',
                type: 'walk_the_land',
                headline: 'John opens with the Word at the beginning',
                body: 'The prologue places the Logos with God in the beginning.',
                confidence: 'high',
                interpretation_level: 'interpretation',
                evidence_ids: ['browser-john-logos'],
                dig_deeper_actions: [{type: 'show_evidence', label: 'View evidence'}],
              }]},
              presentation_evidence: [{
                id: 'browser-john-logos',
                claim: 'John’s prologue presents the Logos with God in the beginning.',
                category: 'theological claim',
                confidence: 'high',
                ckl_record_identity: {object_id: 'john', record_kind: 'claim', record_id: 'john-logos'},
                sources: [{title: 'Canonical Knowledge Library'}],
              }],
            };
            window.BHFCompanionDiscoveries.render(
              document.querySelector('.companion-places-locations'),
              context,
              {visible: true, narrativeExplorerEnabled: true, verifiedProjection: projection},
            );
            done({
              reference: selection.reference,
              routeIds: (projection.related_passages?.evidence_backed_bridges || []).map(route => route.id),
              matchIds: window.BHFCompanionDiscoveries.findVerifiedConnections(
                context.presentation_packet.cards[0], context, projection, {narrativeExplorerEnabled: true},
              ).map(route => route.id),
              actionCount: document.querySelectorAll("[data-presentation-action='explore_connection']").length,
              cardText: document.querySelector('.companion-discovery-card')?.textContent || '',
              resourceState: window.BHFStudyCompanion.getState(),
              overviewHidden: document.querySelector('[data-companion-overview]')?.hidden ?? null,
              discoverySectionExists: document.querySelector('[data-companion-discoveries-section]') !== null,
              landSectionHidden: document.querySelector('[data-companion-land-section]')?.hidden ?? null,
              panelHidden: document.querySelector('[data-study-companion]')?.hidden ?? null,
            });
          })().catch(error => done({error: String(error)}));
        """)
        self.assertNotIn("error", setup)
        self.assertIn("genesis-1-john-1-creation-word", setup["routeIds"])
        self.assertEqual(setup["matchIds"], ["genesis-1-john-1-creation-word"])
        self.assertEqual(setup["actionCount"], 1)
        self.assertEqual(setup["reference"], "Genesis 1:1-5")
        self.assertIn("John opens with the Word at the beginning", setup["cardText"])
        self.assertTrue(setup["overviewHidden"], repr(setup))
        self.assertFalse(setup["discoverySectionExists"], repr(setup))
        self.assertFalse(setup["landSectionHidden"], repr(setup))
        self.assertFalse(setup["panelHidden"], repr(setup))

        discovery = self.driver.find_element(By.CSS_SELECTOR, ".companion-discovery-card")
        self.driver.execute_script("arguments[0].querySelector('details').open = true;", discovery)
        action = self.driver.find_element(By.CSS_SELECTOR, "[data-presentation-action='explore_connection']")
        self.assertEqual(self.driver.execute_script("return arguments[0].textContent;", action), "Explore this connection")
        self.assertEqual(action.tag_name.lower(), "button")
        self.assertEqual(action.get_attribute("aria-label"), "Explore this connection")
        focus_result = self.driver.execute_script("""
          const button = document.querySelector("[data-presentation-action='explore_connection']");
          if (!button) return {found: false};
          const details = button.closest('details');
          if (details) details.open = true;
          button.scrollIntoView({block: 'center'});
          button.focus();
          return document.activeElement === button;
        """)
        self.assertTrue(focus_result)
        active_action = self.driver.find_element(By.CSS_SELECTOR, "[data-presentation-action='explore_connection']")
        self.assertEqual(self.driver.execute_script("return document.activeElement.dataset.presentationAction;"), "explore_connection")
        active_action.send_keys(Keys.ENTER)
        WebDriverWait(self.driver, 20).until(lambda driver: driver.execute_script(
            "return window.BHFStudyCompanion.getState().resource === 'narrative_explorer';",
        ))

        route_article = wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR,
            "[data-route-id='genesis-1-john-1-creation-word'][aria-current='true']",
        )))
        active_route = self.driver.execute_script(
            "return document.activeElement?.dataset?.narrativeRouteFocusId || '';",
        )
        self.assertEqual(active_route, "genesis-1-john-1-creation-word")
        route_text = self.driver.execute_script("return arguments[0].textContent.toLowerCase();", route_article)
        self.assertIsNotNone(route_article.find_element(By.CSS_SELECTOR, "[role='status']"))
        self.assertIn("interpretive association", route_text)
        self.assertIn("not proof of direct borrowing", route_text)
        self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-back-topics").click()
        wait.until(lambda driver: len(driver.find_elements(By.CSS_SELECTOR, ".narrative-explorer-category-card")) == 6)
        self.assertEqual(self.driver.execute_script("return window.BHFStudySelection?.getState?.().reference;"), "Genesis 1:1-5")
        self.driver.find_element(By.CSS_SELECTOR, ".narrative-explorer-follow-connection").click()
        route_article = wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR,
            "[data-route-id='genesis-1-john-1-creation-word']",
        )))
        inspection = route_article.find_element(By.CSS_SELECTOR, ".narrative-explorer-related-passage-details")
        self.driver.execute_script("arguments[0].open = true;", inspection)
        inspection_text = self.driver.execute_script("return arguments[0].textContent;", inspection)
        self.assertIn("John 1 depicts the Logos", inspection_text)
        self.assertIn("Cited sources", inspection_text)
        self.assertNotIn("john#claim:john-logos", inspection_text)

        follow_button = route_article.find_element(
            By.CSS_SELECTOR,
            "button[data-narrative-focus-id^='related-passage:']",
        )
        self.driver.execute_script("arguments[0].click();", follow_button)
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const t=window.history.state?.bhfStudyCompanion?.trail; "
            "const active=t?.nodes?.[t.activeIndex]; "
            "return s?.book === 'John' && s?.selectedVerses?.join(',') === '1,2,3,4,5' "
            "&& active?.kind === 'passage' && active.reference === 'John 1:1-5' "
            "&& Number(t.activeIndex) > 0;",
        ))
        return_button = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".narrative-explorer-return-origin")))
        self.driver.execute_script("arguments[0].click();", return_button)
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "return s?.book === 'Genesis' && s?.selectedVerses?.join(',') === '1,2,3,4,5';",
        ))

    def test_ui06_places_locations_preserves_selection_history_and_mobile_focus(self):
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 90)
        self.driver.set_window_size(1440, 1200)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '[data-testid="reader-passage"]')))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'John' && s.chapter === 1;",
        ))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Genesis")
        wait.until(lambda driver: driver.execute_script("return window.BHFStudySelection?.getState?.().book === 'Genesis';"))
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("12")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Genesis' && s.chapter === 12;",
        ))
        for verse in range(5, 10):
            verse_button = self.driver.find_element(
                By.CSS_SELECTOR,
                f'#chapter-reader [data-verse="{verse}"] [data-verse-select]',
            )
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", verse_button)
            verse_button.click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '5,6,7,8,9';",
        ))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const r=window.BHFStudyCompanion?.getContextRecord?.(); "
            "return r?.status === 'ready' && r.key === window.BHFCompanionContext.requestKey(s);",
        ))

        overview = self.driver.find_element(By.CSS_SELECTOR, "[data-companion-overview]")
        self.assertEqual(len(overview.find_elements(By.CSS_SELECTOR, '[data-companion-resource="places_locations"]')), 0)
        self.assertEqual(len(overview.find_elements(By.CSS_SELECTOR, '[data-companion-resource="places"]')), 0)
        self.assertFalse(overview.find_elements(By.CSS_SELECTOR, "[data-companion-discoveries-section]"))
        self.assertFalse(overview.find_elements(By.CSS_SELECTOR, "[data-companion-locations-section]"))
        self.assertFalse(overview.find_elements(By.CSS_SELECTOR, "[data-companion-land-section]"))
        self.assertFalse(overview.find_elements(By.CSS_SELECTOR, "[data-companion-entities-section]"))
        self.driver.save_screenshot("/tmp/bhf-ui06-after-overview-desktop.png")

        self.driver.execute_script(
            "window.BHFStudyCompanion.openResource('places_locations', {label: 'Biblical Geography'});"
        )
        geography = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-places-locations")))
        wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".companion-places-locations-reference").text == "Genesis 12:5-9")
        self.assertEqual(
            self.driver.execute_script("return window.BHFStudySelection?.getState?.().selectedVerses?.join(',');"),
            "5,6,7,8,9",
        )
        self.assertEqual(
            self.driver.execute_script("return Array.from(document.querySelectorAll('[data-geography-section]')).map(node => node.dataset.geographySection);"),
            ["locations", "biblical-places", "walk-the-land"],
        )
        self.driver.save_screenshot("/tmp/bhf-ui06-after-geography-desktop.png")

        self.driver.back()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudyCompanion?.getState?.().resource === null;",
        ))
        wait.until(lambda driver: self.driver.execute_script(
            "return Boolean(document.activeElement?.matches?.('[data-companion-reference]'));",
        ))
        self.driver.forward()
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-places-locations")))
        wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".companion-places-locations-reference").text == "Genesis 12:5-9")

        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("13")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const r=window.BHFStudyCompanion?.getContextRecord?.(); "
            "return s?.book === 'Genesis' && s.chapter === 13 && r?.key === window.BHFCompanionContext.requestKey(s);",
        ))
        wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".companion-places-locations-reference").text.startswith("Genesis 13"))
        self.assertNotIn("Genesis 12", self.driver.find_element(By.CSS_SELECTOR, ".companion-places-locations").text)

        # Use a real compact browser viewport instead of an embedded iframe.
        # The application CSP keeps frame-ancestors 'none' and X-Frame-Options DENY.
        self.driver.set_window_size(390, 844)
        wait.until(lambda driver: driver.execute_script(
            "return window.matchMedia('(max-width: 900px)').matches && window.innerWidth <= 500;"
        ))
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, '[data-testid="reader-passage"]')))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return Boolean(s?.book && s.chapter);",
        ))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-book]")).select_by_value("Genesis")
        wait.until(lambda driver: driver.execute_script("return window.BHFStudySelection?.getState?.().book === 'Genesis';"))
        _reveal_reader_toolbar(self.driver)
        _wait_for_visible_reader_control(self.driver, "[data-reader-chapter]")
        Select(self.driver.find_element(By.CSS_SELECTOR, "[data-reader-chapter]")).select_by_value("12")
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); return s?.book === 'Genesis' && s.chapter === 12;",
        ))
        for verse in range(5, 10):
            verse_button = self.driver.find_element(
                By.CSS_SELECTOR,
                f'#chapter-reader [data-verse="{verse}"] [data-verse-select]',
            )
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", verse_button)
            verse_button.click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().selectedVerses?.join(',') === '5,6,7,8,9';",
        ))
        wait.until(lambda driver: driver.execute_script(
            "const s=window.BHFStudySelection?.getState?.(); "
            "const r=window.BHFStudyCompanion?.getContextRecord?.(); "
            "return r?.status === 'ready' && r.key === window.BHFCompanionContext.requestKey(s);",
        ))
        _wait_for_clickable_target(self.driver, '.companion-peek:not([hidden])')
        self.driver.find_element(By.CSS_SELECTOR, '.companion-peek:not([hidden])').click()
        wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, "[data-study-companion]").get_attribute("data-companion-state") == "study")
        self.driver.execute_script(
            "window.BHFStudyCompanion.openResource('places_locations', {label: 'Biblical Geography'});"
        )
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-places-locations")))
        wait.until(lambda driver: driver.find_element(By.CSS_SELECTOR, ".companion-places-locations-reference").text == "Genesis 12:5-9")
        wait.until(lambda driver: driver.execute_script(
            "return !document.querySelector('[data-study-companion]')?.getAnimations?.().some(a => a.playState === 'running');"
        ))
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )
        self.driver.save_screenshot("/tmp/bhf-ui06-after-geography-mobile-390.png")
        _wait_for_clickable_target(self.driver, "[data-companion-back]")
        self.driver.find_element(By.CSS_SELECTOR, "[data-companion-back]").click()
        wait.until(lambda driver: driver.execute_script("return window.BHFStudyCompanion?.getState?.().resource === null;"))
        wait.until(lambda driver: driver.execute_script(
            "return Boolean(document.activeElement?.matches?.('[data-companion-reference]'));"
        ))
        self.driver.execute_script(
            "window.BHFStudyCompanion.openResource('places_locations', {label: 'Biblical Geography'});"
        )
        wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".companion-places-locations")))
        wait.until(lambda driver: driver.execute_script(
            "return !document.querySelector('[data-study-companion]')?.getAnimations?.().some(a => a.playState === 'running');"
        ))
        self.driver.switch_to.active_element.send_keys(Keys.ESCAPE)
        wait.until(lambda driver: driver.execute_script("return window.BHFStudyCompanion?.getState?.().resource === null;"))
        wait.until(lambda driver: driver.execute_script(
            "return Boolean(document.activeElement?.matches?.('[data-companion-reference]'));"
        ))
        self.assertLessEqual(
            self.driver.execute_script("return document.documentElement.scrollWidth"),
            self.driver.execute_script("return window.innerWidth"),
        )


    def test_phase6f_explore_passage_research_updates_for_verse_and_opens_complete_detail(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 60)
        self.driver.set_window_size(1440, 1000)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("John")
        Select(self.driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("10")
        wait.until(lambda driver: driver.execute_script(
            "const state = window.BHFStudySelection?.getState?.(); "
            "return state?.book === 'John' && String(state.chapter) === '10' "
            "&& !(state.selectedVerses || []).length;"
        ))
        _wait_for_clickable_target(self.driver, '[data-testid="app-dock-explore"]')
        self.driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]').click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
        ))
        wait.until(lambda driver: driver.execute_script(
            """
            const ids = Array.from(document.querySelectorAll(
              '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
            )).map(entry => entry.dataset.companionDetailId).sort();
            return JSON.stringify(ids) === JSON.stringify(arguments[0]);
            """,
            ["nbp109-draft-01", "nbp147-draft-01", "nbp341-draft-01"],
        ))
        scope_note = self.driver.find_element(
            By.CSS_SELECTOR, '[data-companion-passage-discovery] [data-companion-discovery-scope-note]'
        ).text.strip()
        self.assertEqual(
            scope_note,
            "Showing chapter-wide research for John 10. Select a verse to narrow results.",
        )
        chapter_text = self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-passage-discovery]"
        ).text.lower()
        self.assertIn("public beta · ai-assisted · not formally reviewed", chapter_text)
        self.assertIn("limit: this scripture relationship is proposed and not confirmed.", chapter_text)
        self.assertNotIn("transcript reuse permission is not verified", chapter_text)
        self.assertNotIn("limit: public beta", chapter_text)
        self.assertNotIn("limit: community review", chapter_text)
        catalogue = self.driver.find_element(By.CSS_SELECTOR, "[data-companion-explore-catalogue]")
        self.assertTrue(catalogue.is_displayed())
        self.assertTrue(catalogue.is_displayed())
        self.assertFalse(self.driver.find_element(By.CSS_SELECTOR, ".companion-passage-actions").is_displayed())
        self.assertFalse(self.driver.find_element(By.CSS_SELECTOR, ".companion-study-notes").is_displayed())
        self.assertFalse(self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-dig-deeper] > .companion-section-heading"
        ).is_displayed())
        self.assertIn("Explore research collections", catalogue.text)
        self.assertIn("Research Library", catalogue.text)

        verse_selector = '#chapter-reader .reader-pane.is-active [data-verse="34"] [data-verse-select]'
        _wait_for_clickable_target(self.driver, verse_selector)
        self.driver.find_element(By.CSS_SELECTOR, verse_selector).click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudySelection?.getState?.().reference === 'John 10:34' "
            "&& window.BHFStudySelection.getState().selectedVerses.includes(34);"
        ))
        wait.until(lambda driver: driver.execute_script(
            """
            const ids = Array.from(document.querySelectorAll(
              '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
            )).map(entry => entry.dataset.companionDetailId).sort();
            return JSON.stringify(ids) === JSON.stringify(arguments[0]);
            """,
            ["nbp109-draft-01", "nbp349-draft-01"],
        ))
        scope_note = self.driver.find_element(
            By.CSS_SELECTOR, '[data-companion-passage-discovery] [data-companion-discovery-scope-note]'
        ).text.strip()
        self.assertEqual(scope_note, "Prioritizing research linked to John 10:34.")
        verse_text = self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-passage-discovery]"
        ).text.lower()
        self.assertNotIn("limit:", verse_text)
        self.assertNotIn("transcript reuse permission is not verified", verse_text)

        view_all_selector = "[data-companion-view-all-research]"
        _wait_for_clickable_target(self.driver, view_all_selector)
        self.driver.find_element(By.CSS_SELECTOR, view_all_selector).click()
        wait.until(EC.visibility_of_element_located((
            By.CSS_SELECTOR, "[data-companion-resource-host] .unified-research-library",
        )))
        wait.until(lambda driver: driver.execute_script(
            "return document.querySelector('.unified-research-library')?.getAttribute('aria-busy') === 'false';"
        ))
        wait.until(lambda driver: driver.execute_script(
            "return Array.from(document.querySelectorAll('.unified-research-record'))"
            ".some(record => record.textContent.includes('Naked Bible 109'));"
        ))
        record = next(
            item for item in self.driver.find_elements(By.CSS_SELECTOR, ".unified-research-record")
            if "Naked Bible 109" in item.text
        )
        record_text = record.text.lower()
        self.assertIn("ai-assisted public beta · not formally reviewed scholarship", record_text)
        self.assertNotIn("transcript reuse permission is not verified", record_text)
        self.assertFalse(record.find_elements(By.CSS_SELECTOR, ".unified-research-draft"))

        detail_selector = ".unified-research-record .unified-research-detail"
        _wait_for_clickable_target(self.driver, detail_selector)
        record.find_element(By.CSS_SELECTOR, ".unified-research-detail").click()
        wait.until(lambda driver: driver.execute_script(
            "return document.querySelector('[data-companion-resource-host]')?.getAttribute('aria-busy') === 'false';"
        ))
        wait.until(lambda driver: driver.find_element(
            By.CSS_SELECTOR, "[data-companion-resource-host] .companion-detail-body h3"
        ).text == "Naked Bible 109: John 10, gods or Men?")
        detail_text = self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-resource-host]"
        ).text
        self.assertIn("Public beta disclosure", detail_text)
        self.assertIn("Transcript reuse permission is not verified.", detail_text)
        self.assertIn("Verification status", detail_text)
        self.assertIn("Interpretive qualification", detail_text)
        self.assertIn("Official transcript", detail_text)


    def test_phase6f_mobile_explore_passage_research_is_readable_and_refreshes(self):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import Select, WebDriverWait

        wait = WebDriverWait(self.driver, 60)
        self.driver.set_window_size(390, 844)
        self.driver.get(self._base_url + "/")
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='reader-passage']")))
        self.wait_for_reader_ready(wait)
        Select(self.driver.find_element(By.CSS_SELECTOR, '[data-testid="book-select"]')).select_by_value("John")
        Select(self.driver.find_element(By.CSS_SELECTOR, '[data-testid="chapter-input"]')).select_by_value("10")
        wait.until(lambda driver: driver.execute_script(
            "const state = window.BHFStudySelection?.getState?.(); "
            "return state?.book === 'John' && String(state.chapter) === '10' "
            "&& !(state.selectedVerses || []).length;"
        ))
        _wait_for_clickable_target(self.driver, '[data-testid="app-dock-explore"]')
        self.driver.find_element(By.CSS_SELECTOR, '[data-testid="app-dock-explore"]').click()
        wait.until(lambda driver: driver.execute_script(
            "return window.BHFStudyCompanion?.getState?.().mode === 'explore';"
        ))
        wait.until(lambda driver: driver.execute_script(
            """
            const ids = Array.from(document.querySelectorAll(
              '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
            )).map(entry => entry.dataset.companionDetailId).sort();
            return JSON.stringify(ids) === JSON.stringify(arguments[0]);
            """,
            ["nbp109-draft-01", "nbp147-draft-01", "nbp341-draft-01"],
        ))
        assert self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-passage-discovery] h4"
        ).text == "Research for the current passage"
        assert not self.driver.find_element(By.CSS_SELECTOR, ".companion-passage-actions").is_displayed()
        assert not self.driver.find_element(By.CSS_SELECTOR, ".companion-study-notes").is_displayed()
        layout = self.driver.execute_script(
            """
            const section = document.querySelector('[data-companion-passage-discovery]');
            const entries = Array.from(section.querySelectorAll('.companion-discovery-entry'));
            return {
              viewportWidth: innerWidth,
              scrollWidth: document.documentElement.scrollWidth,
              section: section.getBoundingClientRect().toJSON(),
              entryHeights: entries.map(entry => entry.getBoundingClientRect().height),
              wrongOverflow: entries.some(entry => entry.scrollWidth > entry.clientWidth + 1),
            };
            """
        )
        self.assertLessEqual(layout["scrollWidth"], layout["viewportWidth"] + 1)
        self.assertGreaterEqual(layout["section"]["left"], -1)
        self.assertLessEqual(layout["section"]["right"], layout["viewportWidth"] + 1)
        self.assertTrue(all(height >= 44 for height in layout["entryHeights"]))
        self.assertFalse(layout["wrongOverflow"])

        _wait_for_clickable_target(
            self.driver,
            '.companion-header-actions [data-companion-state-control="peek"]',
        )
        self.driver.find_element(
            By.CSS_SELECTOR,
            '.companion-header-actions [data-companion-state-control="peek"]',
        ).click()
        wait.until(lambda driver: driver.find_element(
            By.CSS_SELECTOR, "[data-study-companion]"
        ).get_attribute("data-companion-state") == "peek")
        verse_selector = '#chapter-reader .reader-pane.is-active [data-verse="34"] [data-verse-select]'
        verse = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, verse_selector)))
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});",
            verse,
        )
        verse.click()
        wait.until(lambda driver: driver.execute_script(
            "const state = window.BHFStudySelection?.getState?.(); "
            "return state?.reference === 'John 10:34' && state?.selectedVerses?.includes(34) "
            "&& document.querySelector('[data-study-companion]')?.getAttribute('data-companion-state') === 'peek';"
        ))
        _wait_for_clickable_target(
            self.driver,
            '.companion-peek[data-companion-state-control="study"]',
        )
        self.driver.find_element(
            By.CSS_SELECTOR,
            '.companion-peek[data-companion-state-control="study"]',
        ).click()
        wait.until(lambda driver: driver.find_element(
            By.CSS_SELECTOR, "[data-study-companion]"
        ).get_attribute("data-companion-state") == "study")
        wait.until(lambda driver: driver.execute_script(
            """
            return !document.querySelector('[data-study-companion]')
              ?.getAnimations?.().some(animation => animation.playState === 'running');
            """
        ))
        wait.until(lambda driver: driver.execute_script(
            """
            const ids = Array.from(document.querySelectorAll(
              '[data-companion-passage-discovery] .companion-discovery-entry[data-companion-resource="naked_bible"]'
            )).map(entry => entry.dataset.companionDetailId).sort();
            return JSON.stringify(ids) === JSON.stringify(arguments[0]);
            """,
            ["nbp109-draft-01", "nbp349-draft-01"],
        ))
        wait.until(lambda driver: driver.find_element(
            By.CSS_SELECTOR, '[data-companion-passage-discovery] [data-companion-discovery-scope-note]'
        ).text.strip() == "Prioritizing research linked to John 10:34.")
        verse_text = self.driver.find_element(
            By.CSS_SELECTOR, "[data-companion-passage-discovery]"
        ).text.lower()
        self.assertNotIn("limit:", verse_text)
        self.assertNotIn("transcript reuse permission is not verified", verse_text)
        self.assertEqual(self.driver.execute_script(
            "return window.BHFStudySelection.getState().reference;"
        ), "John 10:34")
        self.assertEqual(self.driver.execute_script(
            "return window.BHFStudyCompanion.getState().mode;"
        ), "explore")


if __name__ == "__main__":
    unittest.main()
