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

    def fetch_suite_cases(self, plan_id: int, suite_id: int) -> dict[str, Any]:
        all_cases: list[dict[str, Any]] = []
        continuation: str | None = None

        while True:
            query = {
                "api-version": API_VERSION,
                "witFields": ",".join(TEST_CASE_FIELDS),
                "expand": "true",
                "continuationToken": continuation,
            }
            payload, headers = self.request(
                "GET",
                f"testplan/Plans/{plan_id}/Suites/{suite_id}/TestCase",
                query=query,
            )
            for raw_case in (payload or {}).get("value", []):
                all_cases.append(
                    normalize_case(raw_case, plan_id=plan_id, suite_id=suite_id)
                )
            continuation = headers.get("x-ms-continuationtoken")
            if not continuation:
                break

        return {
            "schema_version": "0.1",
            "source": {
                "kind": "azure-devops-test-plans",
                "project": self.project,
                "plan_id": plan_id,
                "suite_id": suite_id,
            },
            "test_cases": all_cases,
        }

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


def normalize_case(
    raw: dict[str, Any], *, plan_id: int, suite_id: int
) -> dict[str, Any]:
    work_item = raw.get("workItem") or {}
    fields = normalize_work_item_fields(work_item.get("workItemFields"))
    title = (
        fields.get("System.Title")
        or work_item.get("name")
        or f"Test Case {work_item.get('id', '')}".strip()
    )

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
            }
        )

    tags = [
        item.strip()
        for item in str(fields.get("System.Tags") or "").split(";")
        if item.strip()
    ]

    return {
        "id": int(work_item.get("id")),
        "title": clean_text(title),
        "plan_id": plan_id,
        "suite_id": suite_id,
        "suite_name": (raw.get("testSuite") or {}).get("name"),
        "order": raw.get("order"),
        "description": clean_text(fields.get("System.Description")),
        "automation_status": fields.get("Microsoft.VSTS.TCM.AutomationStatus"),
        "tags": tags,
        "parameters": clean_text(fields.get("Microsoft.VSTS.TCM.Parameters")),
        "local_data_source": clean_text(
            fields.get("Microsoft.VSTS.TCM.LocalDataSource")
        ),
        "steps": parse_steps(fields.get("Microsoft.VSTS.TCM.Steps")),
        "point_assignments": point_assignments,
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
    return result


def parse_steps(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    try:
        root = ET.fromstring(str(value).strip())
    except ET.ParseError:
        return []

    result = []
    for index, step in enumerate(root.findall(".//step"), start=1):
        strings = step.findall("./parameterizedString")
        action = element_text(strings[0]) if len(strings) > 0 else ""
        expected = element_text(strings[1]) if len(strings) > 1 else ""
        result.append(
            {
                "index": _as_int(step.get("id")) or index,
                "action": clean_text(action),
                "expected": clean_text(expected),
            }
        )
    return result


def element_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext())


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = unescape(str(value))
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
