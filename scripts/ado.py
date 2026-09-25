#!/usr/bin/env python3
from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path
from typing import Any

API_VERSION = "7.1"
TEST_CASE_FIELDS = [
    "System.Title",
    "System.Description",
    "System.Tags",
    "Microsoft.VSTS.TCM.Steps",
    "Microsoft.VSTS.TCM.Parameters",
    "Microsoft.VSTS.TCM.LocalDataSource",
    "Microsoft.VSTS.TCM.AutomationStatus",
    "Microsoft.VSTS.Common.Priority",
    "System.Rev",
]

STATUS_TO_AZURE = {
    "PASS": "Passed",
    "FAIL": "Failed",
    "BLOCKED": "Blocked",
    "ERROR": "Aborted",
    "MANUAL_REQUIRED": "NotApplicable",
}


class AzureDevOpsError(RuntimeError):
    pass


class AzureDevOpsClient:
    def __init__(
        self,
        organization_url: str,
        project: str,
        token: str,
        auth_type: str = "pat",
        timeout: int = 60,
    ) -> None:
        self.organization_url = organization_url.rstrip("/")
        self.project = project
        self.token = token
        self.auth_type = auth_type
        self.timeout = timeout

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "AzureDevOpsClient":
        azure = config.get("azure", {})
        org_url = str(azure.get("organization_url", "")).strip()
        project = str(azure.get("project", "")).strip()
        if not org_url or not project:
            raise AzureDevOpsError("azure.organization_url and azure.project are required")

        env_name = str(azure.get("token_env", "AZURE_DEVOPS_PAT"))
        token = os.environ.get(env_name, "")
        if not token:
            raise AzureDevOpsError(f"Environment variable {env_name} is not set")

        return cls(
            organization_url=org_url,
            project=project,
            token=token,
            auth_type=str(azure.get("auth_type", "pat")),
            timeout=int(azure.get("timeout_seconds", 60)),
        )

    def _headers(self) -> dict[str, str]:
        if self.auth_type == "pat":
            encoded = base64.b64encode(f":{self.token}".encode("utf-8")).decode("ascii")
            auth = f"Basic {encoded}"
        elif self.auth_type in {"bearer", "access_token"}:
            auth = f"Bearer {self.token}"
        else:
            raise AzureDevOpsError(f"Unsupported auth_type: {self.auth_type}")
        return {
            "Authorization": auth,
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "functional-test-executor/0.1",
        }

    def _url(self, path: str, query: dict[str, Any] | None = None) -> str:
        project = urllib.parse.quote(self.project, safe="")
        url = f"{self.organization_url}/{project}/_apis/{path.lstrip('/')}"
        if query:
            values = {k: str(v) for k, v in query.items() if v is not None}
            url += "?" + urllib.parse.urlencode(values)
        return url

    def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: Any | None = None,
    ) -> tuple[Any, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self._url(path, query),
            data=data,
            headers=self._headers(),
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                raw = response.read()
                parsed = json.loads(raw.decode("utf-8")) if raw else None
                return parsed, response.headers
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise AzureDevOpsError(
                f"Azure DevOps {method} failed with HTTP {exc.code}: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AzureDevOpsError(f"Azure DevOps request failed: {exc.reason}") from exc

    def _get_all(self, path: str, query: dict[str, Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        continuation: str | None = None
        while True:
            payload, headers = self.request(
                "GET", path, query={**query, "continuationToken": continuation}
            )
            items.extend((payload or {}).get("value", []))
            continuation = headers.get("x-ms-continuationtoken")
            if not continuation:
                return items

    def get_plan(self, plan_id: int) -> dict[str, Any]:
        payload, _ = self.request(
            "GET", f"testplan/plans/{plan_id}", query={"api-version": API_VERSION}
        )
        return payload or {}

    def list_suites(self, plan_id: int) -> list[dict[str, Any]]:
        return self._get_all(
            f"testplan/Plans/{plan_id}/suites", {"api-version": API_VERSION}
        )

    def list_suite_test_cases(
        self, plan_id: int, suite_id: int
    ) -> list[dict[str, Any]]:
        return self._get_all(
            f"testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase",
            {
                "api-version": API_VERSION,
                "witFields": ",".join(TEST_CASE_FIELDS),
                "expand": "true",
            },
        )

    def read_plan(self, plan_id: int, suite_id: int | None = None) -> dict[str, Any]:
        """Raw GET responses for a whole plan, or for one explicit suite."""
        plan = self.get_plan(plan_id)
        suites = self.list_suites(plan_id)
        if suite_id is not None:
            suites = [s for s in suites if _as_int(s.get("id")) == suite_id]
            if not suites:
                raise AzureDevOpsError(
                    f"Suite {suite_id} was not found in Test Plan {plan_id}"
                )
        return {
            "project": self.project,
            "plan": plan,
            "suite_id": suite_id,
            "suites": suites,
            "suite_test_cases": {
                str(s["id"]): self.list_suite_test_cases(plan_id, int(s["id"]))
                for s in suites
            },
        }

    def fetch_cases(self, plan_id: int, suite_id: int | None = None) -> dict[str, Any]:
        return build_cases_document(self.read_plan(plan_id, suite_id))

    def create_run(self, plan_id: int, title: str) -> int:
        body = {
            "name": title,
            "automated": True,
            "plan": {"id": str(plan_id)},
        }
        payload, _ = self.request(
            "POST",
            "test/runs",
            query={"api-version": API_VERSION},
            body=body,
        )
        run_id = (payload or {}).get("id")
        if not run_id:
            raise AzureDevOpsError("Azure DevOps did not return a test run id")
        return int(run_id)

    def add_results(
        self, run_id: int, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not rows:
            return []
        payload, _ = self.request(
            "POST",
            f"test/Runs/{run_id}/results",
            query={"api-version": API_VERSION},
            body=rows,
        )
        if isinstance(payload, list):
            return payload
        return list((payload or {}).get("value", []))

    def attach_result_file(
        self,
        run_id: int,
        result_id: int,
        path: Path,
        *,
        comment: str | None = None,
    ) -> dict[str, Any]:
        body = {
            "stream": base64.b64encode(path.read_bytes()).decode("ascii"),
            "fileName": path.name,
            "comment": comment or "Functional Test Executor evidence",
            "attachmentType": "GeneralAttachment",
        }
        payload, _ = self.request(
            "POST",
            f"test/Runs/{run_id}/Results/{result_id}/attachments",
            query={"api-version": API_VERSION},
            body=body,
        )
        return payload or {}

    def complete_run(self, run_id: int) -> dict[str, Any]:
        payload, _ = self.request(
            "PATCH",
            f"test/runs/{run_id}",
            query={"api-version": API_VERSION},
            body={"state": "Completed"},
        )
        return payload or {}


def build_cases_document(raw_plan: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw plan responses: one case per Work Item, every suite kept."""
    plan = raw_plan.get("plan") or {}
    plan_id = _as_int(plan.get("id"))
    suites = raw_plan.get("suites") or []
    cases: dict[int, dict[str, Any]] = {}

    for suite in suites:
        suite_id = _as_int(suite.get("id"))
        entries = (raw_plan.get("suite_test_cases") or {}).get(str(suite_id), [])
        for entry in entries:
            case = normalize_case(entry, plan_id=plan_id, suite=suite)
            existing = cases.get(case["id"])
            if existing is None:
                cases[case["id"]] = case
                continue
            existing["suites"].extend(case["suites"])
            existing["point_assignments"].extend(case["point_assignments"])

    return {
        "schema_version": "0.2",
        "source": {
            "kind": "azure-devops-test-plans",
            "project": raw_plan.get("project"),
            "plan_id": plan_id,
            "plan_name": plan.get("name"),
            "suite_id": raw_plan.get("suite_id"),
            "suites": [
                {
                    "id": _as_int(s.get("id")),
                    "name": s.get("name"),
                    "parent_id": _as_int((s.get("parentSuite") or {}).get("id")),
                }
                for s in suites
            ],
        },
        "test_cases": list(cases.values()),
    }


def normalize_case(
    raw: dict[str, Any], *, plan_id: int | None, suite: dict[str, Any]
) -> dict[str, Any]:
    """One suite entry -> {normalized fields..., "raw": Azure field values}.

    Raw values are kept verbatim as evidence; the normalized fields are what
    execution consumes. Both describe the same Work Item revision.
    """
    work_item = raw.get("workItem") or {}
    fields = normalize_work_item_fields(work_item.get("workItemFields"))
    case_id = int(work_item.get("id"))
    title = (
        fields.get("System.Title")
        or work_item.get("name")
        or f"Test Case {case_id}"
    )

    suite_id = _as_int(suite.get("id"))
    point_assignments = []
    for point in raw.get("pointAssignments") or []:
        try:
            point_id = int(point.get("id"))
        except (TypeError, ValueError):
            continue
        point_assignments.append(
            {
                "id": point_id,
                "configuration_id": _as_int(point.get("configurationId")),
                "configuration_name": point.get("configurationName"),
                "suite_id": suite_id,
            }
        )

    tags = [
        item.strip()
        for item in str(fields.get("System.Tags") or "").split(";")
        if item.strip()
    ]
    sections = parse_description_sections(fields.get("System.Description"))

    return {
        "id": case_id,
        "revision": _as_int(fields.get("System.Rev") or work_item.get("rev")),
        "title": clean_text(title),
        "plan_id": plan_id,
        "priority": _as_int(fields.get("Microsoft.VSTS.Common.Priority")),
        "description": clean_text(fields.get("System.Description")),
        "automation_status": fields.get("Microsoft.VSTS.TCM.AutomationStatus"),
        "tags": tags,
        "ftd": parse_ftd_identity(tags),
        "preconditions": sections.get("preconditions"),
        "test_data": _test_data(sections.get("test_data")),
        "postconditions": sections.get("postconditions"),
        "cleanup": sections.get("cleanup"),
        "execution": {
            "state_contract": _single(sections.get("state_contract")),
            "request_contract": _key_values(sections.get("request_contract")),
            "variants": _variants(sections.get("variants")),
            "required_resources": sections.get("required_resources"),
            "environment_requirements": sections.get("environment_requirements"),
        },
        "other_description_sections": sections.get("other") or {},
        "parameters": parse_parameters(fields.get("Microsoft.VSTS.TCM.Parameters")),
        "parameter_values": parse_local_data_source(
            fields.get("Microsoft.VSTS.TCM.LocalDataSource")
        ),
        "steps": parse_steps(fields.get("Microsoft.VSTS.TCM.Steps")),
        "suites": [
            {
                "suite_id": suite_id,
                "suite_name": suite.get("name"),
                "order": raw.get("order"),
                "point_ids": [p["id"] for p in point_assignments],
            }
        ],
        "point_assignments": point_assignments,
        "raw": {
            "work_item_id": case_id,
            "revision": fields.get("System.Rev", work_item.get("rev")),
            "fields": {name: fields.get(name) for name in TEST_CASE_FIELDS},
        },
    }


def normalize_work_item_fields(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    result: dict[str, Any] = {}
    if not isinstance(value, list):
        return result

    for item in value:
        if not isinstance(item, dict):
            continue
        name = (
            item.get("referenceName")
            or item.get("fieldName")
            or item.get("name")
            or item.get("key")
        )
        ref = item.get("workItemFieldReference")
        if isinstance(ref, dict):
            name = ref.get("referenceName") or ref.get("name") or name
        if name:
            result[str(name)] = item.get("value")
        elif len(item) == 1:
            # The testplan API returns witFields as [{"System.Title": "..."}, ...].
            result.update(item)
    return result


def parse_steps(value: Any) -> list[dict[str, Any]]:
    """Ordered steps; `index` is the 1-based position, `step_id` the Azure id."""
    if not value:
        return []
    try:
        root = ET.fromstring(str(value).strip())
    except ET.ParseError:
        return []

    result = []
    for element in root.iter():
        if element.tag == "compref":
            # Shared Steps are a separate Work Item; their text is not in this TC.
            result.append(
                {
                    "index": len(result) + 1,
                    "step_id": _as_int(element.get("id")),
                    "kind": "shared_steps",
                    "shared_steps_id": _as_int(element.get("ref")),
                    "action": "",
                    "expected": "",
                }
            )
        elif element.tag == "step":
            strings = element.findall("./parameterizedString")
            action = element_text(strings[0]) if len(strings) > 0 else ""
            expected = element_text(strings[1]) if len(strings) > 1 else ""
            result.append(
                {
                    "index": len(result) + 1,
                    "step_id": _as_int(element.get("id")),
                    "kind": "step",
                    "action": clean_text(action),
                    "expected": clean_text(expected),
                }
            )
    return result


def parse_parameters(value: Any) -> list[str]:
    """Parameter names from <parameters><param name="x"/></parameters>."""
    if not value:
        return []
    try:
        root = ET.fromstring(str(value).strip())
    except ET.ParseError:
        return []
    return [p.get("name", "") for p in root.iter("param") if p.get("name")]


def parse_local_data_source(value: Any) -> list[dict[str, str]]:
    """Parameter value rows from the <NewDataSet><Table1>...</Table1> XML."""
    if not value:
        return []
    try:
        root = ET.fromstring(str(value).strip())
    except ET.ParseError:
        return []
    rows = []
    for table in root:
        if table.tag.startswith("{") or len(table) == 0:
            continue
        rows.append({cell.tag: cell.text or "" for cell in table})
    return rows


# Headings FTD v2.4 writes into System.Description, matched case-insensitively.
DESCRIPTION_SECTIONS = {
    "preconditions": "preconditions",
    "test data": "test_data",
    "postconditions": "postconditions",
    "cleanup": "cleanup",
    "state contract": "state_contract",
    "request contract": "request_contract",
    "execution variants": "variants",
    "required resources": "required_resources",
    "environment": "environment_requirements",
}
_HEADING = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1\s*>", re.I | re.S)
_ITEM = re.compile(r"<li[^>]*>(.*?)</li\s*>", re.I | re.S)


def parse_description_sections(value: Any) -> dict[str, Any]:
    """Split an HTML Description into {section: [items]} by its headings.

    A section that is absent stays absent (None when read with .get); a
    heading with no items maps to []. Unknown headings land in "other".
    """
    html = str(value or "")
    headings = list(_HEADING.finditer(html))
    result: dict[str, Any] = {}
    for position, match in enumerate(headings):
        end = headings[position + 1].start() if position + 1 < len(headings) else len(html)
        body = html[match.end():end]
        items = [clean_text(item) for item in _ITEM.findall(body)]
        if not items:
            items = [line for line in clean_text(body).splitlines() if line.strip()]
        name = clean_text(match.group(2))
        key = DESCRIPTION_SECTIONS.get(name.casefold())
        if key:
            result[key] = items
        else:
            result.setdefault("other", {})[name] = items
    return result


def _split_pair(item: str) -> tuple[str, str]:
    name, sep, rest = item.partition(": ")
    return (name.strip(), rest.strip()) if sep else ("", item.strip())


def _test_data(items: list[str] | None) -> list[dict[str, str]] | None:
    if items is None:
        return None
    return [dict(zip(("name", "description"), _split_pair(i))) for i in items]


def _variants(items: list[str] | None) -> list[dict[str, str]] | None:
    if items is None:
        return None
    return [dict(zip(("kind", "description"), _split_pair(i))) for i in items]


def _key_values(items: list[str] | None) -> dict[str, str] | None:
    if items is None:
        return None
    return {k or f"item_{n}": v for n, (k, v) in enumerate(map(_split_pair, items), 1)}


def _single(items: list[str] | None) -> str | None:
    if items is None:
        return None
    return "\n".join(items)


_FTD_KEY = re.compile(
    r"^(?:(?P<canonical>canonical):(?P<tc>[A-Za-z]+-\d+)"
    r"|(?P<chaos>chaos):(?P<run>[^:\s]+):(?P<ch>[A-Za-z]+-\d+))$"
)


def parse_ftd_identity(tags: list[str]) -> dict[str, Any]:
    """FTD identity from the `ftd-key:<export-key>` tag; never from the title."""
    values = [t.split(":", 1)[1].strip() for t in tags if t.casefold().startswith("ftd-key:")]
    identity: dict[str, Any] = {
        "managed": any(t.casefold() == "ftd-managed" for t in tags),
        "ftd_key": None,
        "ftd_id": None,
        "source_kind": None,
        "chaos_run_id": None,
        "diagnostics": [],
    }
    if not values:
        identity["diagnostics"].append("FTD_KEY_MISSING")
        return identity
    if len(set(values)) > 1:
        identity["diagnostics"].append("FTD_KEY_AMBIGUOUS")
        return identity
    key = values[0]
    identity["ftd_key"] = key or None
    match = _FTD_KEY.match(key)
    if not match:
        identity["diagnostics"].append("FTD_KEY_MALFORMED")
        return identity
    if match.group("canonical"):
        identity.update(ftd_id=match.group("tc"), source_kind="CANONICAL")
    else:
        identity.update(
            ftd_id=match.group("ch"),
            source_kind="CHAOS",
            chaos_run_id=match.group("run"),
        )
    return identity


def element_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext())


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    # Strip markup first, then unescape once: an escaped "&lt;x&gt;" is text.
    text = str(value)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(?:div|p|li|tr|h[1-6])\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def resolve_point_assignments(
    case: dict[str, Any], result: dict[str, Any]
) -> list[dict[str, Any]]:
    points = list(case.get("point_assignments") or [])
    configuration_id = result.get("configuration_id")
    if configuration_id is None:
        return points
    return [
        point
        for point in points
        if point.get("configuration_id") == int(configuration_id)
    ]


def azure_result_rows(
    case: dict[str, Any], result: dict[str, Any]
) -> list[tuple[int, dict[str, Any]]]:
    status = str(result.get("status", "")).upper()
    if status not in STATUS_TO_AZURE:
        raise AzureDevOpsError(f"Unsupported result status: {status}")

    points = resolve_point_assignments(case, result)
    if not points:
        raise AzureDevOpsError(
            f"Test Case {case['id']} has no matching Azure DevOps test point"
        )

    error_parts = []
    for key in ("summary", "observed", "technical_error"):
        value = str(result.get(key) or "").strip()
        if value and value not in error_parts:
            error_parts.append(value)

    rows = []
    for point in points:
        body: dict[str, Any] = {
            "testPoint": {"id": str(point["id"])},
            "outcome": STATUS_TO_AZURE[status],
            "state": "Completed",
            "durationInMs": int(result.get("duration_ms") or 0),
        }
        if error_parts:
            body["errorMessage"] = "\n\n".join(error_parts)
        stack = str(result.get("stack_trace") or "").strip()
        if stack:
            body["stackTrace"] = stack
        rows.append((int(point["id"]), body))
    return rows
