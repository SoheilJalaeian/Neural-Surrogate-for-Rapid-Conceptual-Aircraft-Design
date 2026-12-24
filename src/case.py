"""JSON stdin/stdout bridge for a single, disposable reference check."""

import json, os, shutil, sys, uuid
from .analysis import solve
from .geometry import ROOT, EXAMPLE


def main():
    request = json.load(sys.stdin)
    folder = ROOT / "data" / ("case-" + uuid.uuid4().hex)
    folder.mkdir()
    try:
        os.chdir(folder)
        rows = solve(request.get("design", EXAMPLE), folder, **request.get("options", {}))
        print(json.dumps(rows, allow_nan=False))
    finally:
        os.chdir(ROOT)
        shutil.rmtree(folder)


if __name__ == "__main__":
    main()
