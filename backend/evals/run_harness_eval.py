"""Run deterministic task acceptance scenarios without operational data or model calls."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="../docs/HARNESS_EVAL_REPORT.json")
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[1]
    suite = json.loads(Path(__file__).with_name("harness_suite.json").read_text())
    with tempfile.TemporaryDirectory(prefix="crossborder-eval-") as tmp:
        report_path = Path(tmp) / "report.xml"
        env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "LLM_API_KEY": "",
               "DB_PATH": f"{tmp}/business.db", "VEC_DB_PATH": f"{tmp}/vector.db"}
        outcome = subprocess.run([sys.executable, "-m", "pytest", "-q",
            *[group["path"] for group in suite["groups"]], f"--junitxml={report_path}"],
            cwd=backend, env=env, capture_output=True, text=True, timeout=180)
        if not report_path.exists():
            print(outcome.stdout + outcome.stderr, file=sys.stderr)
            return outcome.returncode or 1
        cases = [{"name": case.get("name"), "group": case.get("classname"),
                  "seconds": float(case.get("time", "0")),
                  "status": "failed" if case.find("failure") is not None or case.find("error") is not None
                            else "skipped" if case.find("skipped") is not None else "passed"}
                 for case in ET.parse(report_path).getroot().iter("testcase")]
        passed = sum(case["status"] == "passed" for case in cases)
        report = {"suite": suite["version"], "runtime": "runtime-v1", "type": suite["type"],
                  "observed_at": datetime.now(timezone.utc).isoformat(), "python": sys.version.split()[0],
                  "total": len(cases), "passed": passed, "failed": sum(c["status"] == "failed" for c in cases),
                  "accepted": outcome.returncode == 0 and passed >= suite["minimum_cases"],
                  "limitations": ["模拟模型与隔离数据库；不衡量真实模型任务成功率、成本或生产平台可用性"],
                  "groups": suite["groups"], "cases": cases}
        output = Path(args.output)
        if not output.is_absolute():
            output = backend / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(f"Harness acceptance: {passed}/{len(cases)} passed; report: {output.resolve()}")
        if outcome.returncode:
            print(outcome.stdout + outcome.stderr, file=sys.stderr)
        return 0 if report["accepted"] else outcome.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
