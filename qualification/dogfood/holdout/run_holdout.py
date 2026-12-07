"""Run the Appointly holdout through the unchanged Shelfwise runner and FTE runtime.

  python qualification/dogfood/holdout/run_holdout.py run|packets|collect|review|score
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_dogfood as rd  # noqa: E402

rd.HERE = HERE
rd.OUT = rd.ROOT / ".fte" / "holdout"
rd.ORIGIN = "http://127.0.0.1:4410"
rd.BUILD_PREFIX = "appointly-"
rd.SERVICES = [("app/server.js", "http://127.0.0.1:4410/__build")]
rd.PLAN_BUILDER = "plan/build_plan.py"
rd.BIND = {"h3001": [("desktop", 7001)], "h3002": [("desktop", 7002)], "h3003": [("desktop", 7003)],
           "hk01": [("desktop", 7003)]}
rd.CONTROL_POINTS = {}
rd.SCENARIOS = {
    "H01-correct": {"faults": [], "tests": ["h3001", "h3002", "h3003"]},
    "H02-double-booking": {"faults": ["double-booking"], "tests": ["h3002"]},
    "H03-cancel-noop": {"faults": ["cancel-noop"], "tests": ["h3003"]},
    "H04-notice-only-control": {"faults": ["cancel-noop"], "tests": ["hk01"]},
}
if (HERE / "manual-rows.json").exists() is False:
    (HERE / "manual-rows.json").write_text("{}\n", encoding="utf-8")

if __name__ == "__main__":
    action, names = sys.argv[1], sys.argv[2:]
    {"run": lambda: rd.run(names or list(rd.SCENARIOS)), "packets": lambda: rd.packets(names or list(rd.SCENARIOS)),
     "collect": rd.collect_reviews, "review": lambda: rd.review(names or list(rd.SCENARIOS)), "score": rd.score}[action]()
