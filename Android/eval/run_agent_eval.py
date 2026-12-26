# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES_PATH = ROOT / "eval" / "agent_eval_cases.json"
DEFAULT_REPORT_PATH = ROOT / "eval" / "results" / "agent_eval_report.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
except Exception:
    pass


_MISSING = object()
_VAR_PATTERN = re.compile(r"\$\{([A-Za-z0-9_]+)\}")


@dataclass
class CaseResult:
    id: str
    name: str
    category: str
    type: str
    passed: bool
    latency_ms: int
    errors: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


def _resolve_path(raw: str | Path) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


def _render(value: Any, variables: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return _VAR_PATTERN.sub(lambda m: str(variables.get(m.group(1), m.group(0))), value)
    if isinstance(value, list):
        return [_render(item, variables) for item in value]
    if isinstance(value, dict):
        return {key: _render(item, variables) for key, item in value.items()}
    return value


def _json_path(data: Any, path: str) -> Any:
    current = data
    if not path:
        return current
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                return _MISSING
            current = current[part]
            continue
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return _MISSING
            continue
        return _MISSING
    return current


def _safe_json(response: Any) -> Any:
    try:
        return response.json()
    except Exception:
        return None


def _short(value: Any, limit: int = 180) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def _assert_expectations(
    *,
    expect: dict[str, Any],
    status_code: int,
    data: Any = None,
    body: str = "",
) -> list[str]:
    errors: list[str] = []

    expected_status = expect.get("status_code")
    if expected_status is not None and status_code != int(expected_status):
        errors.append(f"status_code expected {expected_status}, got {status_code}")

    if data is not None:
        for path, expected in (expect.get("json_equals") or {}).items():
            actual = _json_path(data, path)
            if actual is _MISSING:
                errors.append(f"json path {path!r} is missing")
            elif actual != expected:
                errors.append(f"json path {path!r} expected {_short(expected)}, got {_short(actual)}")

        for path, expected_values in (expect.get("json_in") or {}).items():
            actual = _json_path(data, path)
            if actual is _MISSING:
                errors.append(f"json path {path!r} is missing")
            elif actual not in expected_values:
                errors.append(f"json path {path!r} expected one of {_short(expected_values)}, got {_short(actual)}")

        for path, minimum in (expect.get("json_min") or {}).items():
            actual = _json_path(data, path)
            if actual is _MISSING:
                errors.append(f"json path {path!r} is missing")
                continue
            try:
                if float(actual) < float(minimum):
                    errors.append(f"json path {path!r} expected >= {minimum}, got {actual}")
            except (TypeError, ValueError):
                errors.append(f"json path {path!r} expected numeric >= {minimum}, got {_short(actual)}")

        for path in expect.get("json_present") or []:
            if _json_path(data, path) is _MISSING:
                errors.append(f"json path {path!r} is missing")

        answer = str(_json_path(data, "answer") if _json_path(data, "answer") is not _MISSING else "")
        for phrase in expect.get("answer_contains") or []:
            if phrase not in answer:
                errors.append(f"answer missing phrase {phrase!r}")
        for phrase in expect.get("answer_not_contains") or []:
            if phrase in answer:
                errors.append(f"answer unexpectedly contains {phrase!r}")

        expected_tools = set(expect.get("tool_results_include") or [])
        if expected_tools:
            tool_results = data.get("tool_results") if isinstance(data, dict) else []
            actual_tools = {str(item.get("tool") or "") for item in tool_results if isinstance(item, dict)}
            missing_tools = sorted(expected_tools - actual_tools)
            if missing_tools:
                errors.append(f"tool_results missing {missing_tools}, got {sorted(actual_tools)}")

        excluded_tools = set(expect.get("tool_results_exclude") or [])
        if excluded_tools:
            tool_results = data.get("tool_results") if isinstance(data, dict) else []
            actual_tools = {str(item.get("tool") or "") for item in tool_results if isinstance(item, dict)}
            unexpected = sorted(excluded_tools & actual_tools)
            if unexpected:
                errors.append(f"tool_results unexpectedly included {unexpected}")

    for phrase in expect.get("body_contains") or []:
        if phrase not in body:
            errors.append(f"body missing phrase {phrase!r}")

    for phrase in expect.get("body_not_contains") or []:
        if phrase in body:
            errors.append(f"body unexpectedly contains {phrase!r}")

    return errors


def _bootstrap_app() -> Any:
    from backend.app.database import Base, engine
    from backend.app.main import app, ensure_user_profile_column, seed_default_reviews

    Base.metadata.create_all(bind=engine)
    ensure_user_profile_column()
    seed_default_reviews()
    return app


def _authenticate(client: Any, auth_config: dict[str, Any], variables: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any], list[str]]:
    auth = _render(auth_config, variables)
    mode = str(auth.get("mode") or "").strip()
    errors: list[str] = []

    if mode == "login":
        response = client.post(
            "/api/v1/auth/login",
            json={"phone": auth.get("phone"), "password": auth.get("password")},
        )
    elif mode == "register":
        response = client.post(
            "/api/v1/auth/register",
            json={
                "name": auth.get("name") or "EvalUser",
                "phone": auth.get("phone"),
                "password": auth.get("password"),
            },
        )
    else:
        return {}, {}, [f"unsupported auth mode {mode!r}"]

    auth_data = _safe_json(response) or {}
    if response.status_code >= 400:
        return {}, auth_data, [f"auth {mode} failed with status {response.status_code}: {_short(auth_data)}"]

    for path, expected in (auth.get("expect_user") or {}).items():
        actual = _json_path(auth_data, f"user.{path}")
        if actual is _MISSING:
            errors.append(f"auth user path {path!r} is missing")
        elif actual != expected:
            errors.append(f"auth user path {path!r} expected {_short(expected)}, got {_short(actual)}")

    token = _json_path(auth_data, "session.token")
    if not token:
        errors.append("auth response did not include session.token")
        return {}, auth_data, errors

    return {"Authorization": f"Bearer {token}"}, auth_data, errors


def _run_api_case(client: Any, case: dict[str, Any], variables: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    method = str(case.get("method") or "GET").upper()
    path = str(case.get("path") or "")
    payload = _render(case.get("payload"), variables)
    params = _render(case.get("params"), variables)
    response = client.request(method, path, json=payload, params=params)
    data = _safe_json(response)
    errors = _assert_expectations(
        expect=case.get("expect") or {},
        status_code=response.status_code,
        data=data,
    )
    return errors, {"status_code": response.status_code, "response": data}


def _run_chat_case(client: Any, case: dict[str, Any], variables: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    headers: dict[str, str] = {}
    details: dict[str, Any] = {}
    errors: list[str] = []

    if case.get("auth"):
        headers, auth_data, auth_errors = _authenticate(client, case["auth"], variables)
        details["auth_user"] = auth_data.get("user") if isinstance(auth_data, dict) else None
        errors.extend(auth_errors)
        if auth_errors:
            return errors, details

    payload = _render(case.get("payload") or {}, variables)
    response = client.post("/api/v1/agent/chat", json=payload, headers=headers)
    data = _safe_json(response)
    errors.extend(
        _assert_expectations(
            expect=case.get("expect") or {},
            status_code=response.status_code,
            data=data,
        )
    )
    details.update(
        {
            "status_code": response.status_code,
            "assistant_mode": data.get("assistant_mode") if isinstance(data, dict) else None,
            "tools": [
                item.get("tool")
                for item in (data.get("tool_results") if isinstance(data, dict) else []) or []
                if isinstance(item, dict)
            ],
            "answer_preview": (data.get("answer") or "")[:240] if isinstance(data, dict) else "",
        }
    )
    return errors, details


def _run_stream_case(client: Any, case: dict[str, Any], variables: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    headers: dict[str, str] = {}
    details: dict[str, Any] = {}
    errors: list[str] = []

    if case.get("auth"):
        headers, auth_data, auth_errors = _authenticate(client, case["auth"], variables)
        details["auth_user"] = auth_data.get("user") if isinstance(auth_data, dict) else None
        errors.extend(auth_errors)
        if auth_errors:
            return errors, details

    payload = _render(case.get("payload") or {}, variables)
    with client.stream("POST", "/api/v1/agent/chat/stream", json=payload, headers=headers) as response:
        body = "".join(response.iter_text())

    errors.extend(
        _assert_expectations(
            expect=case.get("expect") or {},
            status_code=response.status_code,
            body=body,
        )
    )
    details.update(
        {
            "status_code": response.status_code,
            "body_preview": body[:500],
        }
    )
    return errors, details


def _run_retriever_case(case: dict[str, Any], variables: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    from backend.app.agent_runtime.retriever import ScenicRetriever

    query = str(_render(case.get("query") or "", variables))
    top_k = int(case.get("top_k") or 5)
    retriever = ScenicRetriever()
    items = retriever.retrieve(query, top_k=top_k)
    status = retriever.retrieval_status()
    expect = case.get("expect") or {}
    errors: list[str] = []

    min_results = int(expect.get("min_results") or 0)
    if len(items) < min_results:
        errors.append(f"retriever expected at least {min_results} results, got {len(items)}")

    top_contains = expect.get("top_attraction_contains")
    top_name = str(items[0].metadata.get("attraction_name") or "") if items else ""
    if top_contains and top_contains not in top_name:
        errors.append(f"top attraction expected to contain {top_contains!r}, got {top_name!r}")

    any_contains = expect.get("any_attraction_contains")
    names = [str(item.metadata.get("attraction_name") or "") for item in items]
    if any_contains and not any(any_contains in name for name in names):
        errors.append(f"no attraction name contained {any_contains!r}; got {names[:5]}")

    return errors, {"retrieval_status": status, "result_count": len(items), "top_names": names[:5]}


def _run_one_case(client: Any, case: dict[str, Any], variables: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    case_type = str(case.get("type") or "")
    if case_type == "api":
        return _run_api_case(client, case, variables)
    if case_type == "chat":
        return _run_chat_case(client, case, variables)
    if case_type == "stream":
        return _run_stream_case(client, case, variables)
    if case_type == "retriever":
        return _run_retriever_case(case, variables)
    return [f"unsupported case type {case_type!r}"], {}


def _run_suite(cases_path: Path, verbose: bool = False, fail_fast: bool = False) -> dict[str, Any]:
    suite = json.loads(cases_path.read_text(encoding="utf-8"))
    cases = list(suite.get("cases") or [])
    unique_tail = f"{int(time.time() * 1000) % 10_000_000_000:010d}{os.getpid() % 100:02d}"
    variables = {
        "unique_phone": f"19977{unique_tail}",
        "run_id": unique_tail,
    }

    app = _bootstrap_app()
    results: list[CaseResult] = []
    suite_start = time.perf_counter()

    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        for case in cases:
            start = time.perf_counter()
            debug_buffer = io.StringIO()
            errors: list[str] = []
            details: dict[str, Any] = {}
            try:
                with contextlib.redirect_stdout(debug_buffer):
                    errors, details = _run_one_case(client, case, variables)
            except Exception as exc:
                errors = [f"{type(exc).__name__}: {exc}"]
                details = {"traceback": traceback.format_exc()}

            debug_log = debug_buffer.getvalue()
            if debug_log and (verbose or errors):
                details["debug_log_tail"] = debug_log[-4000:]

            latency_ms = int((time.perf_counter() - start) * 1000)
            result = CaseResult(
                id=str(case.get("id") or ""),
                name=str(case.get("name") or ""),
                category=str(case.get("category") or ""),
                type=str(case.get("type") or ""),
                passed=not errors,
                latency_ms=latency_ms,
                errors=errors,
                details=details,
            )
            results.append(result)
            if fail_fast and errors:
                break

    elapsed_ms = int((time.perf_counter() - suite_start) * 1000)
    passed = sum(1 for item in results if item.passed)
    return {
        "suite": suite.get("suite"),
        "version": suite.get("version"),
        "cases_path": str(cases_path),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "variables": variables,
        "summary": {
            "total": len(results),
            "passed": passed,
            "failed": len(results) - passed,
            "elapsed_ms": elapsed_ms,
        },
        "results": [asdict(item) for item in results],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the SightSage local agent eval suite.")
    parser.add_argument("--cases", default=str(DEFAULT_CASES_PATH), help="Path to eval cases JSON.")
    parser.add_argument("--report", default=str(DEFAULT_REPORT_PATH), help="Path to write the JSON report.")
    parser.add_argument("--fail-fast", action="store_true", help="Stop after the first failed case.")
    parser.add_argument("--verbose", action="store_true", help="Include captured agent debug logs in report details.")
    args = parser.parse_args()

    cases_path = _resolve_path(args.cases)
    report_path = _resolve_path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    report = _run_suite(cases_path, verbose=args.verbose, fail_fast=args.fail_fast)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = report["summary"]
    print(f"Eval suite: {report['suite']} v{report['version']}")
    print(f"Cases: {summary['passed']}/{summary['total']} passed; failed={summary['failed']}; elapsed_ms={summary['elapsed_ms']}")
    for item in report["results"]:
        if not item["passed"]:
            print(f"FAIL {item['id']}: {'; '.join(item['errors'])}")
    print(f"Report: {report_path}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
