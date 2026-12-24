"""Run from .vspenv. Each job owns a directory and one three-speed geometry."""

import hashlib, json, os, sys, time, traceback, uuid, shutil
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import subprocess
from pathlib import Path
from .geometry import ROOT, CFG, EXAMPLE, SPEEDS
from .analysis import solve, AVL


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def revision():
    paths = [
        ROOT / "configs/aircraft.json",
        AVL,
        ROOT / "tools/OpenVSP-3.57.1-win64/python/openvsp/openvsp/_vsp.pyd",
    ]
    paths.extend(
        ROOT / "src" / p
        for p in ("geometry.py", "analysis.py", "openvsp.py", "worker.py")
    )
    return hashlib.sha256("".join(map(digest, paths)).encode()).hexdigest()


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, allow_nan=False))
    tmp.replace(path)


def job(item):
    task, rev = item
    design = task["design"]
    options = task.get("options", {})
    dest = ROOT / "data/artifacts" / task["id"]
    dest.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256((rev + json.dumps(task, sort_keys=True)).encode()).hexdigest()
    result = dest / "result.json"
    if result.exists():
        old = json.loads(result.read_text())
        if old["key"] == key and old["cases"]:
            return "cached"
    attempts = []
    for retry in range(2):
        ident = uuid.uuid4().hex
        path = dest / ident[:10]
        path.mkdir()
        start = time.perf_counter()
        attempt = dict(
            attempt=ident,
            input_hash=key,
            design_id=task["id"],
            solver=CFG["solver"],
            vsp="3.57.1",
            settings=options,
            mesh=options.get("mesh", "medium"),
            seed=CFG["seed"],
            retry=retry,
            utc=datetime.now(timezone.utc).isoformat(),
        )
        cases = []
        try:
            os.chdir(path)
            cases = solve(design, path, **options)
            attempt.update(
                status="complete",
                residuals=[[c["lift_res"], c["cm_res"]] for c in cases],
                iterations=sum(c["iterations"] for c in cases),
                perturbations=4 * len(cases),
            )
        except Exception as exc:
            attempt.update(
                status="parser_error"
                if isinstance(exc, (KeyError, ValueError, IndexError))
                else "numerical_failure",
                error=traceback.format_exc(),
            )
        finally:
            os.chdir(ROOT)
        attempt["seconds"] = time.perf_counter() - start
        attempt["bytes"] = sum(p.stat().st_size for p in path.iterdir())
        if not cases or task.get("retain"):
            attempt["logs"] = str(path.relative_to(ROOT))
        else:
            (path / "aircraft.avl").replace(dest / "aircraft.avl")
            shutil.rmtree(path)
        attempts.append(attempt)
        if cases:
            break
    write(
        result, dict(key=key, revision=rev, task=task, attempts=attempts, cases=cases)
    )
    return attempts[-1]["status"]


def batch(plan, workers):
    tasks = json.loads(Path(plan).read_text())
    if len({task["id"] for task in tasks}) != len(tasks):
        raise ValueError("Duplicate jobs")

    def launch(index):
        time.sleep(index * 0.35)
        for retry in range(2):
            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "faulthandler",
                    "-m",
                    "src.worker",
                    plan,
                    str(workers),
                    str(index),
                ]
            )
            if result.returncode == 0:
                return
            print("Worker exit", index, result.returncode, flush=True)
        result.check_returncode()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(launch, range(workers)))


if __name__ == "__main__":
    if len(sys.argv) == 4:
        tasks = json.loads(Path(sys.argv[1]).read_text())[
            int(sys.argv[3]) :: int(sys.argv[2])
        ]
        rev = revision()
        for i, task in enumerate(tasks, 1):
            status = job((task, rev))
            if i % 50 == 0 or i == len(tasks) or status not in ("complete", "cached"):
                print(task["id"], i, len(tasks), status, flush=True)
    elif len(sys.argv) == 3:
        batch(sys.argv[1], int(sys.argv[2]))
    else:
        request = json.loads(sys.stdin.read()) if not sys.stdin.isatty() else {}
        import tempfile

        with tempfile.TemporaryDirectory(dir=ROOT / "data") as folder:
            os.chdir(folder)
            try:
                rows = solve(
                    request.get("design", EXAMPLE),
                    Path(folder),
                    **request.get("options", {}),
                )
            finally:
                os.chdir(ROOT)
        print(json.dumps(rows))
