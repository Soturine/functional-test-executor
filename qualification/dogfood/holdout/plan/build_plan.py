"""Azure-shaped raw plan for the Appointly holdout (legacy manual cases, no FTD metadata)."""
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def steps(items):
    body = "".join(f'<step id="{n}" type="ValidateStep"><parameterizedString isformatted="true">{html.escape(a)}'
                   f'</parameterizedString><parameterizedString isformatted="true">{html.escape(e)}</parameterizedString>'
                   f'<description/></step>' for n, (a, e) in enumerate(items, 2))
    return f'<steps id="0" last="{len(items) + 1}">{body}</steps>'


CASES = {
    3001: ("Patient books a slot", [("Sign in as PAT_ELI.", "The schedule is shown for Eli (patient)."),
                                    ("Book the 09:00 slot.", "The confirmation reads 'Booked 09:00.'"),
                                    ("Reload the schedule.", "09:00 shows BOOKED (you).")]),
    3002: ("Double booking is rejected", [("Sign in as PAT_ELI.", "The schedule is shown for Eli (patient)."),
                                          ("Book the 11:00 slot.", "The confirmation reads 'Booked 11:00.'"),
                                          ("As PAT_FAY, request the 11:00 slot through the booking endpoint.",
                                           "The request is rejected with HTTP 409 and 'This slot is no longer available.'")]),
    3003: ("Receptionist cancels a booking", [("Sign in as REC_DANA.", "The schedule is shown for Dana (reception)."),
                                              ("Cancel the 10:00 booking.", "The confirmation reads 'Cancelled 10:00.'"),
                                              ("Reload the schedule.", "10:00 shows AVAILABLE.")]),
}
entries = [{"workItem": {"id": cid, "name": title, "workItemFields": [
    {"System.Title": title}, {"System.Rev": 1}, {"System.Tags": "holdout"},
    {"Microsoft.VSTS.TCM.Steps": steps(items)}]},
    "pointAssignments": [{"id": 4000 + cid, "configurationId": 1, "configurationName": "desktop"}], "order": 1}
    for cid, (title, items) in CASES.items()]
raw = {"project": "Synthetic", "organization_url": "https://dev.azure.com/synthetic-org",
       "plan": {"id": 99, "name": "Appointly holdout"}, "suite_id": None,
       "suites": [{"id": 98, "name": "Booking"}], "suite_test_cases": {"98": entries},
       "shared_steps": {}, "shared_parameters": {}, "fetched_at": "2026-12-06T00:00:00+00:00"}
(HERE / "azure-raw.json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
