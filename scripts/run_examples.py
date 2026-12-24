"""Run the built-in example experiments and store the records with their PDF reports.

uv run python scripts/run_examples.py [folder] [names…]     (about five minutes with 2 workers)
"""

import sys
import time
from pathlib import Path

from spectra.experiments.examples import EXAMPLES
from spectra.experiments.plan import Plan, about
from spectra.experiments.store import CaseRecord, Conditions, Record
from spectra.jobs import FINISHED, JobManager
from spectra.reporting import report

FOLDER = Path(__file__).parents[1] / "research" / "experiments"


def main(folder: Path, names: list[str]) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    manager, failures = JobManager(2), 0
    try:
        for example in EXAMPLES:
            if names and example["id"] not in names:
                continue
            plan = Plan(kind=example["kind"], cases=example["cases"])
            start = time.perf_counter()
            job = manager.start(plan)
            while job.state not in FINISHED:
                time.sleep(0.1)
            print(f"{example['id']}: {job.state}, {time.perf_counter() - start:.0f} s", flush=True)
            if job.state != "done":
                print(f"  {job.error}")
                failures += 1
                continue
            cases = [
                CaseRecord(label=c.label, spec=c.spec, **about(plan.kind, c.spec), **result)
                for c, result in zip(plan.cases, job.result["cases"], strict=True)
            ]
            record = Record(
                name=example["name"],
                notes=example["text"],
                kind=plan.kind,
                cases=cases,
                conditions=Conditions(workers=job.workers),
            )
            (folder / f"{example['id']}.json").write_text(
                record.model_dump_json(), encoding="utf-8", newline="\n"
            )
            (folder / f"{example['id']}.pdf").write_bytes(report(record))
    finally:
        manager.close()
    return failures


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER
    sys.exit(main(target, sys.argv[2:]))
