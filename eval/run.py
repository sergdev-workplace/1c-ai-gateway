"""Report exact request matches against the synthetic evaluation corpus."""

import argparse
import asyncio
import json
from pathlib import Path

from onec_demo.emulator import CATALOG
from onec_demo.intake import preview
from onec_demo.models import Intake


async def run(strict: bool) -> int:
    cases = json.loads(Path(__file__).with_name("requests.json").read_text(encoding="utf-8"))
    matches = 0
    for case in cases:
        result = await preview(Intake(customer_code="DEMO-1", text=case["text"]), CATALOG)
        items = {line.sku: line.qty for line in result.recognized}
        correct = items == case["items"] and len(result.unresolved) == case["unresolved"]
        if correct:
            matches += 1
        else:
            print(f"MISS {case['text']!r}: {items=} {result.unresolved=}")
    print(f"Exact synthetic request matches: {matches}/{len(cases)}")
    return int(strict and matches != len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    raise SystemExit(asyncio.run(run(parser.parse_args().strict)))
