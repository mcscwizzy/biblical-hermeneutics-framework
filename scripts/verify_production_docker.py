#!/usr/bin/env python3
"""Run production-mode Docker runtime and security acceptance checks."""

from __future__ import annotations

import argparse
import http.client
import json
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


DEFAULT_MAX_REQUEST_BYTES = 5 * 1024 * 1024
SYNTHETIC_MARKER = "phase6d-docker-acceptance-marker"


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> object:
        return json.loads(self.text)


def request(
    base_url: str,
    method: str,
    path: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> HttpResponse:
    url = base_url.rstrip("/") + path
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers=dict(headers or {}),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return HttpResponse(
                response.status,
                {key.lower(): value for key, value in response.headers.items()},
                response.read(),
            )
    except urllib.error.HTTPError as exc:
        return HttpResponse(
            exc.code,
            {key.lower(): value for key, value in exc.headers.items()},
            exc.read(),
        )


def declared_oversized_request(base_url: str) -> HttpResponse:
    parsed = urllib.parse.urlsplit(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    connection_class = (
        http.client.HTTPSConnection
        if parsed.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_class(host, port, timeout=30)
    try:
        connection.putrequest("POST", "/api/study/actions")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", str(DEFAULT_MAX_REQUEST_BYTES + 1))
        connection.endheaders()
        response = connection.getresponse()
        body = response.read()
        return HttpResponse(
            response.status,
            {key.lower(): value for key, value in response.getheaders()},
            body,
        )
    finally:
        connection.close()


def docker(*args: str, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


@dataclass
class CheckContext:
    base_url: str
    container: str


CheckFunction = Callable[[CheckContext], None]
CHECKS: list[tuple[str, CheckFunction]] = []


def check(name: str) -> Callable[[CheckFunction], CheckFunction]:
    def register(function: CheckFunction) -> CheckFunction:
        CHECKS.append((name, function))
        return function

    return register


@check("health_endpoint_reports_ok")
def _health(context: CheckContext) -> None:
    response = request(context.base_url, "GET", "/api/health")
    expect(response.status == 200, f"expected 200, got {response.status}")
    payload = response.json()
    expect(isinstance(payload, dict) and payload.get("status") == "ok", payload)


@check("root_has_production_security_headers")
def _headers(context: CheckContext) -> None:
    response = request(context.base_url, "GET", "/")
    expect(response.status == 200, f"expected 200, got {response.status}")
    csp = response.headers.get("content-security-policy", "")
    for directive in (
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
        "script-src 'self'",
    ):
        expect(directive in csp, f"missing CSP directive {directive!r}: {csp}")
    script_directive = next(
        (part for part in csp.split("; ") if part.startswith("script-src")),
        "",
    )
    expect("unsafe-inline" not in script_directive, "CSP script-src allows inline scripts")
    expect("unsafe-eval" not in csp, "CSP allows eval")
    expect(response.headers.get("x-content-type-options") == "nosniff", "missing nosniff")
    expect(response.headers.get("x-frame-options") == "DENY", "missing X-Frame-Options")
    expect(
        response.headers.get("referrer-policy") == "strict-origin-when-cross-origin",
        "missing Referrer-Policy",
    )
    expect("camera=()" in response.headers.get("permissions-policy", ""), "missing Permissions-Policy")
    expect("strict-transport-security" not in response.headers, "HSTS should require HTTPS")


@check("forwarded_https_adds_hsts")
def _hsts(context: CheckContext) -> None:
    response = request(
        context.base_url,
        "GET",
        "/api/health",
        headers={"X-Forwarded-Proto": "https"},
    )
    expect("max-age=31536000" in response.headers.get("strict-transport-security", ""), "missing HSTS")


@check("api_docs_disabled_in_production")
def _docs(context: CheckContext) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        response = request(context.base_url, "GET", path)
        expect(response.status == 404, f"{path} returned {response.status}")


@check("maintainer_and_diagnostic_routes_hidden")
def _hidden_routes(context: CheckContext) -> None:
    for method, path in (
        ("GET", "/curation"),
        ("GET", "/canonical/editor"),
        ("GET", "/api/curation/export"),
        ("POST", "/api/curation/confidence_labels"),
        ("GET", "/api/lexicon/diagnostics"),
        ("GET", "/api/commentary/diagnostics"),
        ("GET", "/api/debug/runtime-storage"),
        ("POST", "/api/debug/ckl-search"),
    ):
        response = request(
            context.base_url,
            method,
            path,
            data=b"{}" if method == "POST" else None,
            headers={"Content-Type": "application/json"} if method == "POST" else None,
        )
        expect(response.status == 404, f"{method} {path} returned {response.status}")


@check("editorial_preview_hidden")
def _editorial_preview(context: CheckContext) -> None:
    for path in (
        "/research/naked-bible/editorial-preview",
        "/api/research/naked-bible/editorial-preview/passages?book=Jude&chapter=1",
    ):
        response = request(context.base_url, "GET", path)
        expect(response.status == 404, f"{path} returned {response.status}")
    expect(SYNTHETIC_MARKER not in response.text, "response leaked acceptance marker")


@check("frontend_mount_removed")
def _frontend_mount(context: CheckContext) -> None:
    for path in ("/frontend/", "/frontend/index.html"):
        response = request(context.base_url, "GET", path)
        expect(response.status == 404, f"{path} returned {response.status}")


@check("map_and_personal_records_are_device_only")
def _device_only(context: CheckContext) -> None:
    for method, path in (
        ("GET", "/api/map-studies"),
        ("GET", "/api/map-studies/private-study-id"),
        ("DELETE", "/api/map-studies/private-study-id"),
        ("POST", "/api/map-notes"),
        ("GET", "/api/notes"),
        ("GET", "/api/saved-studies"),
    ):
        data = (
            json.dumps({"user_notes": SYNTHETIC_MARKER, "note_body": SYNTHETIC_MARKER}).encode()
            if method == "POST"
            else None
        )
        response = request(
            context.base_url,
            method,
            path,
            data=data,
            headers={"Content-Type": "application/json", "Origin": context.base_url},
        )
        expect(response.status == 410, f"{method} {path} returned {response.status}")
        expect("device_only" in response.json(), f"{path} missing device_only flag")
        expect(SYNTHETIC_MARKER not in response.text, f"{path} echoed private input")
        if path.startswith(("/api/map-studies", "/api/map-notes")):
            cache_control = response.headers.get("cache-control", "").lower()
            expect("no-store" in cache_control and "private" in cache_control, f"{path} cache policy: {cache_control}")


@check("cross_origin_write_blocked")
def _cross_origin(context: CheckContext) -> None:
    response = request(
        context.base_url,
        "POST",
        "/api/study/actions",
        data=json.dumps({"action": "context", "query": SYNTHETIC_MARKER}).encode(),
        headers={"Content-Type": "application/json", "Origin": "https://attacker.example"},
    )
    expect(response.status == 403, f"expected 403, got {response.status}")
    payload = response.json()
    expect(isinstance(payload, dict) and payload.get("error") == "cross_origin_request_blocked", payload)
    expect(SYNTHETIC_MARKER not in response.text, "cross-origin response echoed input")


@check("invalid_json_returns_sanitized_error")
def _invalid_json(context: CheckContext) -> None:
    response = request(
        context.base_url,
        "POST",
        "/api/study/actions",
        data=("{not-json " + SYNTHETIC_MARKER).encode(),
        headers={"Content-Type": "application/json"},
    )
    expect(response.status == 400, f"expected 400, got {response.status}")
    payload = response.json()
    expect(isinstance(payload, dict) and payload.get("error") == "JSON body must be valid JSON", payload)
    expect(SYNTHETIC_MARKER not in response.text, "JSON error echoed input")
    expect("JSONDecodeError" not in response.text, "JSON error leaked exception detail")
    expect("traceback" not in response.text.lower(), "JSON error leaked traceback")


@check("oversized_request_rejected")
def _oversized(context: CheckContext) -> None:
    response = declared_oversized_request(context.base_url)
    expect(response.status == 413, f"expected 413, got {response.status}: {response.text[:400]}")
    payload = json.loads(response.text)
    expect(payload == {"error": "request_too_large"}, payload)


@check("sensitive_files_not_served")
def _sensitive_files(context: CheckContext) -> None:
    for path in (
        "/.env",
        "/.git/config",
        "/study.sqlite",
        "/web-config.json",
        "/data/study.sqlite",
    ):
        response = request(context.base_url, "GET", path)
        expect(response.status == 404, f"{path} returned {response.status}")
        expect("sqlite" not in response.headers.get("content-type", "").lower(), f"{path} served sqlite")


@check("service_worker_and_assets_are_hardened")
def _service_worker(context: CheckContext) -> None:
    response = request(context.base_url, "GET", "/sw.js")
    expect(response.status == 200, f"/sw.js returned {response.status}")
    expect("no-store" in response.headers.get("cache-control", "").lower(), "/sw.js must not be cached")
    expect("responseAllowsCache" in response.text, "/sw.js missing cache response guard")
    expect("CACHE_VERSION" in response.text, "/sw.js missing cache version")
    for path in ("/static/theme-init.js", "/static/runtime-config.js"):
        asset = request(context.base_url, "GET", path)
        expect(asset.status == 200, f"{path} returned {asset.status}")
        expect(asset.headers.get("x-content-type-options") == "nosniff", f"{path} missing nosniff")


@check("container_runs_non_root_with_no_new_privileges")
def _container_security(context: CheckContext) -> None:
    running = docker("inspect", "--format", "{{.State.Running}}", context.container)
    expect(running.returncode == 0 and running.stdout.strip() == "true", running.stderr or running.stdout)
    security_opts = docker(
        "inspect",
        "--format",
        "{{json .HostConfig.SecurityOpt}}",
        context.container,
    )
    expect(security_opts.returncode == 0, security_opts.stderr)
    expect("no-new-privileges" in security_opts.stdout, f"security opts: {security_opts.stdout}")
    uid = docker("exec", context.container, "id", "-u")
    expect(uid.returncode == 0, uid.stderr)
    expect(uid.stdout.strip() != "0", "container runs as root")
    user = docker("exec", context.container, "id", "-un")
    expect(user.returncode == 0 and user.stdout.strip() != "root", f"container user: {user.stdout}")
    production = docker("exec", context.container, "printenv", "BHF_ENVIRONMENT")
    expect(production.returncode == 0 and production.stdout.strip() == "production", production.stderr or production.stdout)


def write_junit(results: list[dict[str, object]], path: Path) -> None:
    failures = sum(1 for result in results if result["failure"])
    total_duration = sum(float(result["duration_seconds"]) for result in results)
    testsuites = ET.Element("testsuites")
    suite = ET.SubElement(
        testsuites,
        "testsuite",
        {
            "name": "production-docker-acceptance",
            "tests": str(len(results)),
            "failures": str(failures),
            "errors": "0",
            "skipped": "0",
            "time": f"{total_duration:.6f}",
        },
    )
    for result in results:
        testcase = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": "production-docker-acceptance",
                "name": str(result["name"]),
                "time": f"{float(result['duration_seconds']):.6f}",
            },
        )
        failure = str(result["failure"])
        if failure:
            node = ET.SubElement(
                testcase,
                "failure",
                {"message": failure.splitlines()[0][:500]},
            )
            node.text = failure
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(testsuites).write(path, encoding="utf-8", xml_declaration=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--container", required=True)
    parser.add_argument("--junitxml", type=Path, default=Path("artifacts/production-docker/junit.xml"))
    args = parser.parse_args(argv)

    context = CheckContext(base_url=args.base_url.rstrip("/"), container=args.container)
    results: list[dict[str, object]] = []
    log_lines: list[str] = []
    for name, function in CHECKS:
        started = time.perf_counter()
        failure = ""
        try:
            function(context)
        except Exception as exc:  # noqa: BLE001 - keep running every acceptance check
            failure = f"{type(exc).__name__}: {exc}"
        duration = time.perf_counter() - started
        results.append(
            {
                "name": name,
                "duration_seconds": round(duration, 3),
                "failure": failure,
            }
        )
        line = f"PRODUCTION_DOCKER {name} {'passed' if not failure else 'failed'} {duration:.2f}s"
        print(line, flush=True)
        log_lines.append(line)
        if failure:
            print(failure, flush=True)
            log_lines.append(failure)

    junit_path = args.junitxml
    write_junit(results, junit_path)
    log_path = junit_path.parent / "acceptance.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    failures = sum(1 for result in results if result["failure"])
    print(
        f"PRODUCTION_DOCKER_SUMMARY tests={len(results)} failures={failures} "
        f"junit={junit_path}",
        flush=True,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
