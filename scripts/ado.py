#!/usr/bin/env python3
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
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

SHARED_STEP_FIELDS = ["System.Title", "System.Rev", "Microsoft.VSTS.TCM.Steps"]
SHARED_PARAMETER_FIELDS = ["System.Title", "System.Rev", "Microsoft.VSTS.TCM.Parameters"]
# FTD producer statuses (v2.6). Anything else is reported, never treated as READY.
FTD_KNOWN_STATUS = ("READY", "NEEDS_REVIEW", "EXPLORATORY")
FTD_SUPPORTED_METADATA = ("FTD_METADATA_V1",)

STATUS_TO_AZURE = {
    "PASS": "Passed",
    "FAIL": "Failed",
    "BLOCKED": "Blocked",
    "ERROR": "Aborted",
    "MANUAL_REQUIRED": "Blocked",
    "NOT_RUN": "NotExecuted",
    "INCONCLUSIVE": "Inconclusive",
    "ABORTED": "Aborted",
    "SKIPPED": "NotExecuted",
}


class AzureDevOpsError(RuntimeError):
    pass


AZURE_DEVOPS_RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"
AUTH_TYPES = ("pat", "bearer", "azure-cli", "interactive")


class EnvironmentTokenCredential:
    """A PAT (Basic) or access token (Bearer) read from a named env variable."""

    def __init__(self, variable: str, scheme: str = "pat") -> None:
        self.variable = variable
        self.scheme = scheme

    def authorization_header(self) -> str:
        value = os.environ.get(self.variable, "")
        if not value:
            raise AzureDevOpsError(f"Environment variable {self.variable} is not set")
        if self.scheme == "pat":
            return "Basic " + base64.b64encode(f":{value}".encode("utf-8")).decode("ascii")
        return f"Bearer {value}"


def find_azure_cli() -> str:
    """Resolve `az` without a shell. On Windows this finds the az.cmd shim."""
    executable = shutil.which("az")
    if not executable:
        raise AzureDevOpsError(
            "Azure CLI ('az') was not found on PATH; install it or use another auth_type"
        )
    return executable


class AzureCliCredential:
    """Token from the user's `az login` session, kept in memory only."""

    CACHE_SECONDS = 300

    def __init__(self, runner: Any = subprocess.run) -> None:
        self._runner = runner
        self._token: str | None = None
        self._until = 0.0

    def authorization_header(self) -> str:
        now = time.monotonic()
        if self._token is None or now >= self._until:
            self._token = self._fetch_token()
            self._until = now + self.CACHE_SECONDS
        return f"Bearer {self._token}"

    def _fetch_token(self) -> str:
        argv = [
            find_azure_cli(),
            "account",
            "get-access-token",
            "--resource",
            AZURE_DEVOPS_RESOURCE,
            "--query",
            "accessToken",
            "-o",
            "tsv",
        ]
        try:
            result = self._runner(argv, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise AzureDevOpsError(f"Could not run the Azure CLI: {exc}") from exc
        token = (result.stdout or "").strip()
        if result.returncode != 0 or not token:
            raise AzureDevOpsError(
                "Azure CLI has no usable Azure DevOps session; run `az login` "
                "(or `az login --allow-no-subscriptions`)"
            )
        return token


class InteractiveCredential:
    """One lazily created InteractiveBrowserCredential reused for the process.

    azure-identity caches and refreshes the token, so the browser opens at
    most once per session instead of on every GET.
    """

    def __init__(self, factory: Any = None) -> None:
        self._factory = factory
        self._credential: Any = None

    def _browser_credential(self) -> Any:
        if self._credential is None:
            factory = self._factory
            if factory is None:
                try:
                    from azure.identity import InteractiveBrowserCredential
                except ImportError as exc:
                    raise AzureDevOpsError(
                        "Install azure-identity for interactive sign-in"
                    ) from exc
                factory = InteractiveBrowserCredential
            self._credential = factory()
        return self._credential

    def authorization_header(self) -> str:
        credential = self._browser_credential()
        try:
            token = credential.get_token(f"{AZURE_DEVOPS_RESOURCE}/.default")
        except Exception as exc:
            raise AzureDevOpsError(f"Interactive sign-in failed: {exc}") from exc
        return f"Bearer {token.token}"


def credential_from_config(azure: dict[str, Any], auth_type: str | None = None) -> Any:
    kind = str(auth_type or azure.get("auth_type") or "pat").lower()
    if kind == "access_token":
        kind = "bearer"
    if kind in {"pat", "bearer"}:
        return EnvironmentTokenCredential(
            str(azure.get("token_env", "AZURE_DEVOPS_PAT")), kind
        )
    if kind == "azure-cli":
        return AzureCliCredential()
    if kind == "interactive":
        return InteractiveCredential()
    raise AzureDevOpsError(f"Unsupported auth_type {kind!r}; use one of {AUTH_TYPES}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AzureDevOpsError("Unexpected redirect; refusing to forward Azure credentials")


class AzureReadClient:
    """GET-only access to Test Plans, used by fetch and inspect.

    There is no method parameter and no write operation on this class; the
    publishing operations live on AzureWriteClient.
    """

    def __init__(
        self,
        organization_url: str,
        project: str,
        credential: Any,
        timeout: int = 60,
        opener: Any = None,
    ) -> None:
        parsed = urllib.parse.urlsplit(organization_url)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.port not in (None, 443)
                or not (host == "dev.azure.com" or host.endswith(".visualstudio.com"))):
            raise AzureDevOpsError("Expected an HTTPS Azure DevOps Services organization URL")
        self.organization_url = organization_url.rstrip("/")
        self.project = project
        self.credential = credential
        self.timeout = timeout
        self._opener = opener or urllib.request.build_opener(_NoRedirect()).open

    @classmethod
    def from_config(cls, config: dict[str, Any], auth_type: str | None = None) -> Any:
        azure = config.get("azure", {})
        org_url = str(azure.get("organization_url", "")).strip()
        project = str(azure.get("project", "")).strip()
        if not org_url or not project:
            raise AzureDevOpsError("azure.organization_url and azure.project are required")
        return cls(
            organization_url=org_url,
            project=project,
            credential=credential_from_config(azure, auth_type),
            timeout=int(azure.get("timeout_seconds", 60)),
        )

    def _url(self, path: str, query: dict[str, Any] | None = None) -> str:
        project = urllib.parse.quote(self.project, safe="")
        url = f"{self.organization_url}/{project}/_apis/{path.lstrip('/')}"
        if query:
            values = {k: str(v) for k, v in query.items() if v is not None}
            url += "?" + urllib.parse.urlencode(values)
        return url

    def _http(
        self, method: str, path: str, query: dict[str, Any] | None, body: Any = None
    ) -> tuple[Any, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self._url(path, query),
            data=data,
            headers={
                "Authorization": self.credential.authorization_header(),
                "Accept": "application/json",
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "functional-test-executor/0.2",
            },
            method=method,
        )
        try:
            with self._opener(req, timeout=self.timeout) as response:
                raw = response.read()
                parsed = json.loads(raw.decode("utf-8")) if raw else None
                return parsed, response.headers
        except urllib.error.HTTPError as exc:
            raise AzureDevOpsError(
                f"Azure DevOps {method} failed with HTTP {exc.code}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AzureDevOpsError(f"Azure DevOps request failed: {exc.reason}") from exc

    def _get(self, path: str, query: dict[str, Any] | None = None) -> tuple[Any, Any]:
        return self._http("GET", path, query)

    def _get_all(self, path: str, query: dict[str, Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        continuation: str | None = None
        while True:
            payload, headers = self._get(
                path, {**query, "continuationToken": continuation}
            )
            items.extend((payload or {}).get("value", []))
            continuation = headers.get("x-ms-continuationtoken")
            if not continuation:
                return items

    def get_plan(self, plan_id: int) -> dict[str, Any]:
        payload, _ = self._get(
            f"testplan/plans/{plan_id}", {"api-version": API_VERSION}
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

    def get_work_items(self, ids: list[int], fields: list[str]) -> dict[str, dict[str, Any]]:
        """GET exact Work Items (Shared Steps / Shared Parameters) by id, 200 per request."""
        items: dict[str, dict[str, Any]] = {}
        unique = sorted(set(ids))
        for start in range(0, len(unique), 200):
            chunk = unique[start:start + 200]
            payload, _ = self._get("wit/workitems", {
                "ids": ",".join(str(i) for i in chunk), "fields": ",".join(fields),
                "errorPolicy": "omit", "api-version": API_VERSION})
            for item in (payload or {}).get("value") or []:
                if isinstance(item, dict) and item.get("id") is not None:
                    items[str(item["id"])] = {"id": item["id"], "rev": item.get("rev"),
                                              "fields": item.get("fields") or {}}
        return items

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
        raw = {
            "project": self.project,
            "organization_url": self.organization_url,
            "plan": plan,
            "suite_id": suite_id,
            "suites": suites,
            "suite_test_cases": {
                str(s["id"]): self.list_suite_test_cases(plan_id, int(s["id"]))
                for s in suites
            },
        }
        shared_steps, shared_parameters = referenced_work_items(raw)
        raw["shared_steps"] = self.get_work_items(shared_steps, SHARED_STEP_FIELDS) if shared_steps else {}
        raw["shared_parameters"] = (self.get_work_items(shared_parameters, SHARED_PARAMETER_FIELDS)
                                    if shared_parameters else {})
        return raw

    def fetch_cases(self, plan_id: int, suite_id: int | None = None) -> dict[str, Any]:
        return build_cases_document(self.read_plan(plan_id, suite_id))

    # Read-back used by publication reconciliation (GET only).
    def list_runs(self, plan_id: int) -> list[dict[str, Any]]:
        return self._get_all("test/runs", {"planId": plan_id, "includeRunDetails": "true", "api-version": API_VERSION})

    def get_run(self, run_id: int) -> dict[str, Any]:
        payload, _ = self._get(f"test/runs/{run_id}", {"api-version": API_VERSION})
        return payload or {}

    def list_run_results(self, run_id: int) -> list[dict[str, Any]]:
        return self._get_all(f"test/Runs/{run_id}/results", {"api-version": API_VERSION, "$top": 1000})

    def list_result_attachments(self, run_id: int, result_id: int) -> list[dict[str, Any]]:
        payload, _ = self._get(f"test/Runs/{run_id}/Results/{result_id}/attachments", {"api-version": API_VERSION})
        return list((payload or {}).get("value", [])) if isinstance(payload, dict) else list(payload or [])


class AzureWriteClient(AzureReadClient):
    """Adds the publishing writes. Never used by fetch or inspect."""

    WRITE_METHODS = ("POST", "PATCH")

    def _send(
        self, method: str, path: str, *, query: dict[str, Any], body: Any
    ) -> tuple[Any, Any]:
        if method not in self.WRITE_METHODS:
            raise AzureDevOpsError(f"{method} is not a publishing operation")
        return self._http(method, path, query, body)

    def create_run(self, plan_id: int, title: str) -> int:
        body = {
            "name": title,
            "automated": True,
            "plan": {"id": str(plan_id)},
        }
        payload, _ = self._send(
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
        payload, _ = self._send(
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
        payload, _ = self._send(
            "POST",
            f"test/Runs/{run_id}/Results/{result_id}/attachments",
            query={"api-version": API_VERSION},
            body=body,
        )
        return payload or {}

    def complete_run(self, run_id: int) -> dict[str, Any]:
        payload, _ = self._send(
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

    shared = {"steps": raw_plan.get("shared_steps"), "parameters": raw_plan.get("shared_parameters")}
    for suite in suites:
        suite_id = _as_int(suite.get("id"))
        entries = (raw_plan.get("suite_test_cases") or {}).get(str(suite_id), [])
        for entry in entries:
            case = normalize_case(entry, plan_id=plan_id, suite=suite, shared=shared)
            existing = cases.get(case["id"])
            if existing is None:
                cases[case["id"]] = case
                continue
            if existing["raw"] != case["raw"]:
                raise AzureDevOpsError(f"TC {case['id']}: conflicting revisions or fields across suites; fetch again")
            existing["suites"].extend(case["suites"])
            existing["point_assignments"].extend(case["point_assignments"])

    return {
        "schema_version": "0.2",
        "source": {
            "kind": "azure-devops-test-plans",
            "project": raw_plan.get("project"),
            "organization_url": raw_plan.get("organization_url"),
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


def referenced_work_items(raw_plan: dict[str, Any]) -> tuple[list[int], list[int]]:
    """Shared Step and Shared Parameter Work Item ids referenced by the fetched cases."""
    steps: set[int] = set()
    parameters: set[int] = set()
    for entries in (raw_plan.get("suite_test_cases") or {}).values():
        for entry in entries or []:
            fields = normalize_work_item_fields((entry.get("workItem") or {}).get("workItemFields"))
            for step in parse_steps(fields.get("Microsoft.VSTS.TCM.Steps")):
                if step.get("kind") == "shared_steps" and step.get("shared_steps_id"):
                    steps.add(step["shared_steps_id"])
            mapping = parse_shared_parameter_mapping(fields.get("Microsoft.VSTS.TCM.LocalDataSource"))
            parameters.update(mapping.get("dataset_ids") or [])
    return sorted(steps), sorted(parameters)


def resolve_shared_steps(steps: list[dict[str, Any]], shared: dict[str, Any] | None
                         ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Expand fetched Shared Steps in place, keeping their Work Item id and revision.

    An unfetched reference stays an explicit unresolved placeholder; no text is guessed.
    """
    resolved: list[dict[str, Any]] = []
    used: list[dict[str, Any]] = []
    for step in steps:
        item = (shared or {}).get(str(step.get("shared_steps_id"))) if step.get("kind") == "shared_steps" else None
        if not item:
            resolved.append(dict(step, index=len(resolved) + 1))
            continue
        fields = item.get("fields") or {}
        revision = _as_int(fields.get("System.Rev") or item.get("rev"))
        used.append({"id": step["shared_steps_id"], "revision": revision,
                     "title": clean_text(fields.get("System.Title")), "reference_step_id": step.get("step_id")})
        inner = parse_steps(fields.get("Microsoft.VSTS.TCM.Steps"))
        if not inner or any(s.get("kind") != "step" for s in inner):
            resolved.append(dict(step, index=len(resolved) + 1, unresolved_reason="EMPTY_OR_NESTED_SHARED_STEPS"))
            continue
        for position, child in enumerate(inner, 1):
            resolved.append({"index": len(resolved) + 1, "step_id": child.get("step_id"), "kind": "step",
                             "action": child["action"], "expected": child["expected"],
                             "shared_steps_id": step["shared_steps_id"], "shared_steps_revision": revision,
                             "shared_step_reference_id": step.get("step_id"), "shared_step_position": position})
    return resolved, used


def parse_shared_parameter_mapping(value: Any) -> dict[str, Any]:
    """LocalDataSource holds JSON instead of XML when a case uses Shared Parameters."""
    text = str(value or "").strip()
    if not text.startswith("{"):
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {"invalid": True}
    if not isinstance(data, dict):
        return {"invalid": True}
    rows = [{"local": m.get("localParamName"), "shared": m.get("sharedParameterName"),
             "dataset_id": _as_int(m.get("sharedParameterDataSetId"))}
            for m in data.get("parameterMap") or [] if isinstance(m, dict)]
    ids = [i for i in (_as_int(x) for x in data.get("sharedParameterDataSetIds") or []) if i is not None]
    return {"parameter_map": rows, "dataset_ids": sorted(set(ids) | {r["dataset_id"] for r in rows if r["dataset_id"]}),
            "row_mapping_type": data.get("rowMappingType")}


def parse_shared_parameter_set(value: Any) -> list[dict[str, str]]:
    """Rows of <parameterSet><paramData><dataRow><kvp key value/></dataRow></paramData>."""
    if not value:
        return []
    try:
        root = ET.fromstring(str(value).strip())
    except ET.ParseError:
        return []
    return [{kvp.get("key", ""): kvp.get("value", "") for kvp in row.iter("kvp")} for row in root.iter("dataRow")]


def case_iterations(fields: dict[str, Any], shared: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Explicit parameter iterations (1-based, Azure iteration order) and resolution issues."""
    source = fields.get("Microsoft.VSTS.TCM.LocalDataSource")
    mapping = parse_shared_parameter_mapping(source)
    if mapping.get("invalid"):
        return [], ["SHARED_PARAMETER_MAPPING_INVALID"]
    if not mapping:
        rows = parse_local_data_source(source)
        return [{"iteration": n, "values": row, "source": "local"} for n, row in enumerate(rows, 1)], []
    issues: list[str] = []
    datasets = []
    for dataset_id in mapping["dataset_ids"]:
        item = (shared or {}).get(str(dataset_id))
        if not item:
            issues.append(f"SHARED_PARAMETERS_NOT_RESOLVED:{dataset_id}")
            continue
        item_fields = item.get("fields") or {}
        datasets.append((dataset_id, _as_int(item_fields.get("System.Rev") or item.get("rev")),
                         parse_shared_parameter_set(item_fields.get("Microsoft.VSTS.TCM.Parameters"))))
    if issues:
        return [], issues
    if len(datasets) != 1:
        return [], ["SHARED_PARAMETERS_MULTIPLE_DATASETS_UNSUPPORTED"]
    dataset_id, revision, rows = datasets[0]
    names = {m["shared"]: m["local"] for m in mapping["parameter_map"] if m.get("shared") and m.get("local")}
    return [{"iteration": n, "values": {names.get(k, k): v for k, v in row.items()},
             "source": f"shared:{dataset_id}@{revision}"} for n, row in enumerate(rows, 1)], []


def normalize_case(
    raw: dict[str, Any], *, plan_id: int | None, suite: dict[str, Any],
    shared: dict[str, Any] | None = None,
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
    identity = parse_ftd_identity(tags)
    metadata, metadata_issues = parse_ftd_metadata(fields.get("System.Description"), tags, identity)
    steps, shared_steps = resolve_shared_steps(
        parse_steps(fields.get("Microsoft.VSTS.TCM.Steps")), (shared or {}).get("steps"))
    iterations, parameter_issues = case_iterations(fields, (shared or {}).get("parameters"))
    runner_steps = assign_runner_roles(steps, metadata, metadata_issues)

    return {
        "id": case_id,
        "revision": _as_int(fields.get("System.Rev") or work_item.get("rev")),
        "title": clean_text(title),
        "plan_id": plan_id,
        "priority": _as_int(fields.get("Microsoft.VSTS.Common.Priority")),
        "description": clean_text(fields.get("System.Description")),
        "automation_status": fields.get("Microsoft.VSTS.TCM.AutomationStatus"),
        "tags": tags,
        "ftd": identity,
        "ftd_metadata": metadata,
        "ftd_metadata_issues": metadata_issues,
        "preconditions": sections.get("preconditions"),
        "test_data": _test_data(sections.get("test_data")),
        "postconditions": sections.get("postconditions"),
        "cleanup": sections.get("cleanup"),
        "execution": {
            "state_contract": _single(sections.get("state_contract")),
            "request_contract": metadata.get("request_contract") if metadata and "request_contract" in metadata else _key_values(sections.get("request_contract")),
            "variants": _variants(sections.get("variants")),
            "required_resources": sections.get("required_resources"),
            "environment_requirements": sections.get("environment_requirements"),
        },
        "other_description_sections": sections.get("other") or {},
        "parameters": parse_parameters(fields.get("Microsoft.VSTS.TCM.Parameters")),
        "parameter_values": parse_local_data_source(
            fields.get("Microsoft.VSTS.TCM.LocalDataSource")
        ),
        "iterations": iterations,
        "parameter_issues": parameter_issues,
        "steps": steps,
        **({"runner_steps": runner_steps} if runner_steps else {}),
        "shared_steps": shared_steps,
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


RUNNER_KEYS = ("runner_step_offset", "runner_trailing_steps")


def assign_runner_roles(steps: list[dict[str, Any]], metadata: dict[str, Any] | None,
                        issues: list[str]) -> dict[str, int] | None:
    """Mark FTD's runner-only steps so oracle and check numbers stay canonical. Changes nothing for a case whose
    metadata declares no runner steps. An inconsistent declaration is an issue, never a guess."""
    if not metadata or not any(key in metadata for key in RUNNER_KEYS):
        return None
    offset, trailing = metadata.get("runner_step_offset", 0), metadata.get("runner_trailing_steps", 0)
    if any(f"FTD_METADATA_INVALID_FIELD:{key}" in issues for key in RUNNER_KEYS):
        return None
    if offset + trailing >= len(steps) or any(s.get("kind") != "step" for s in steps):
        issues.append("FTD_RUNNER_STEPS_INCONSISTENT")
        return None
    for position, step in enumerate(steps):
        if position < offset:
            step["runner_role"] = "SETUP"
        elif position >= len(steps) - trailing:
            step["runner_role"] = "CLEANUP"
        else:
            step["runner_role"] = "CANONICAL"
            step["canonical_index"] = position - offset + 1
    return {"offset": offset, "trailing": trailing}


def parse_ftd_metadata(description: Any, tags: list[str], identity: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Parse the producer's versioned wire format, never infer semantics."""
    html = str(description or "")
    found = re.findall(r"<pre\b[^>]*>\s*(FTD_METADATA_V\d+)\b\s*(.*?)</pre\s*>", html, re.I | re.S)
    blocks = [body for version, body in found if version.upper() == "FTD_METADATA_V1"]
    others = sorted({version.upper() for version, _ in found if version.upper() not in FTD_SUPPORTED_METADATA})
    if not blocks:
        if others:
            # A newer producer contract is not silently downgraded or treated as READY.
            return None, [f"FTD_METADATA_UNKNOWN_VERSION:{v}" for v in others]
        return None, ["FTD_METADATA_MISSING"] if identity.get("managed") else []
    if len(blocks) != 1:
        return None, ["FTD_METADATA_AMBIGUOUS"]
    try:
        data = json.loads(unescape(blocks[0]).strip())
    except (ValueError, TypeError):
        return None, ["FTD_METADATA_INVALID_JSON"]
    if not isinstance(data, dict) or data.get("schema") != "FTD_METADATA_V1":
        return None, ["FTD_METADATA_INVALID_SCHEMA"]
    issues = [f"FTD_METADATA_UNKNOWN_VERSION_IGNORED:{v}" for v in others]
    status = data.get("status")
    if not isinstance(status, str) or not (status in FTD_KNOWN_STATUS or status.startswith("BLOCKED")):
        issues.append("FTD_METADATA_UNKNOWN_STATUS")
    for key in ("question_refs", "requirement_refs", "related_test_cases", "blocking_question_refs"):
        if key in data and not isinstance(data[key], list):
            issues.append(f"FTD_METADATA_INVALID_FIELD:{key}")
    # FTD v2.7.0 adds `maintenance` (lineage) within V1; absent means no lineage claimed.
    if "maintenance" in data and not isinstance(data["maintenance"], dict):
        issues.append("FTD_METADATA_INVALID_FIELD:maintenance")
    # FTD PM-32 (`--setup-step`): runner step N is canonical step N - offset; the last `trailing` runner steps
    # are the declared cleanup. Both are additive within V1; absent means 0.
    for key in RUNNER_KEYS:
        if key in data and (not isinstance(data[key], int) or isinstance(data[key], bool) or data[key] < 0):
            issues.append(f"FTD_METADATA_INVALID_FIELD:{key}")
    if not identity.get("ftd_key") or data.get("export_key") != identity["ftd_key"]:
        issues.append("FTD_METADATA_IDENTITY_CONFLICT")
    if identity.get("source_kind") and data.get("source_kind") != identity["source_kind"]:
        issues.append("FTD_METADATA_SOURCE_KIND_CONFLICT")
    if not isinstance(data.get("automation"), dict):
        issues.append("FTD_METADATA_INVALID_AUTOMATION")
    automation = data.get("automation") if isinstance(data.get("automation"), dict) else {}
    for tag in tags:
        key, sep, value = tag.partition(":")
        fields = {"FTD_STATUS": data.get("status"), "FTD_READINESS": automation.get("readiness"),
                  "FTD_SUITABILITY": automation.get("suitability"), "FTD_LAYER": automation.get("layer"),
                  "FTD_TOOL": automation.get("tool_hint")}
        if sep and key.upper() in fields and fields[key.upper()] != value:
            issues.append("FTD_METADATA_TAG_CONFLICT:" + key.upper())
    return data, issues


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


# canonical:TC-NNN, adr:TC-NNN (a case created by an FTD ADR round; a canonical-suite case whose key never
# embeds the round) and chaos:<run>:CH-NNN.
_FTD_KEY = re.compile(
    r"^(?:(?P<canonical>canonical|adr):(?P<tc>[A-Za-z]+-\d+)"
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
    point_id = result.get("test_point_id")
    if point_id is not None:
        points = [point for point in points if point["id"] == int(point_id)]
    if configuration_id is not None:
        points = [point for point in points if point.get("configuration_id") == int(configuration_id)]
    if len(points) > 1:
        raise AzureDevOpsError(f"TC {case['id']}: explicit unique test_point_id required")
    return points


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
    if result.get("failed_step") is not None:
        expected = str(result.get("expected") or "").strip()
        error_parts.append(
            f"Step {result['failed_step']} expected: {expected}"
            if expected
            else f"Failed at step {result['failed_step']}"
        )
    for key in ("summary", "reason", "observed", "technical_error"):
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
