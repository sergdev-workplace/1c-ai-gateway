"""Export the HTTP contract from the executable emulator."""

import argparse
import json
from pathlib import Path

from onec_demo.emulator import app

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).with_name("openapi.json")
    schema = json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if path.read_text(encoding="utf-8") != schema:
            raise SystemExit("OpenAPI changed. Run python -m docs.export_openapi to regenerate.")
    else:
        path.write_text(schema, encoding="utf-8")
