"""Independent VSPAERO evaluation of the AVL reference trim."""

import os, json, time
from .geometry import ROOT, EXAMPLE
from .openvsp import inspect

if __name__ == "__main__":
    case = json.loads((ROOT / "data/artifacts/reference/result.json").read_text())[
        "cases"
    ][1]
    for thick in (False, True):
        path = ROOT / "reports" / ("body-check" if thick else "wing-check")
        path.mkdir(exist_ok=True)
        os.chdir(path)
        start = time.perf_counter()
        out = inspect(EXAMPLE, thick, case["alpha"], case["elevator"])
        out.update(seconds=time.perf_counter() - start, avl=case)
        (path / "smoke.json").write_text(json.dumps(out, indent=2))
