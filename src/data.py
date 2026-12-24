"""Space filling sampling, immutable geometry splits and materialization."""

import json, sys, subprocess, time
import numpy as np
from scipy.stats import qmc
from .geometry import CFG, BOUNDS, KEYS, ROOT, geometry, challenge, EXAMPLE
from .worker import digest, revision, write

DATA = ROOT / "data"
PY = ROOT / ".vspenv/Scripts/python.exe"


def sample(n, seed, region=False):
    bounds = np.array(list(BOUNDS.values())).T
    if region:
        bounds[0, 1], bounds[1, 8] = 11, 0.78
    sampler = qmc.LatinHypercube(len(KEYS), seed=seed)
    designs = []
    while len(designs) < n:
        for row in qmc.scale(sampler.random(max(n - len(designs), 10)), *bounds):
            d = dict(zip(KEYS, row.tolist()))
            if challenge(d) != region:
                continue
            try:
                geometry(d)
            except ValueError:
                continue
            designs.append(d)
            if len(designs) == n:
                break
    return designs


def plan(pilot):
    seed = CFG["seed"]
    if pilot:
        rows = sample(100, seed - 1)
        tasks = [
            dict(
                id=f"pilot{i:03}",
                split="pilot",
                design=d,
                options={"native": True},
                retain=i < 12,
            )
            for i, d in enumerate(rows)
        ]
        selected = set()
        for k in ("ar", "area", "arm", "twist", "vh", "dihedral"):
            ordered = sorted(range(100), key=lambda i: rows[i][k])
            selected.update([ordered[0], ordered[-1]])
        for i in range(100):
            if len(selected) >= 12:
                break
            selected.add(i)
        for i in sorted(selected):
            for name, opts in [
                ("fine", {"mesh": "fine"}),
                ("coarse", {"mesh": "coarse"}),
                ("half", {"step": 0.25}),
                ("double", {"step": 1}),
            ]:
                tasks.append(
                    dict(
                        id=f"{name}{i:03}",
                        split=name,
                        design=rows[i],
                        options=dict(native=True, **opts),
                    )
                )
        tasks.append(
            dict(
                id="reference",
                split="reference",
                design=EXAMPLE,
                retain=True,
                options={"native": True},
            )
        )
        return tasks
    n = sum(v for k, v in CFG["splits"].items() if k != "challenge")
    rows = sample(n, seed) + sample(CFG["splits"]["challenge"], seed + 1, True)
    labels = [k for k, v in CFG["splits"].items() for i in range(v)]
    return [
        dict(id=f"d{i:05}", split=s, design=d, retain=i % 500 == 0)
        for i, (d, s) in enumerate(zip(rows, labels))
    ]


def group(d):
    return "-".join(
        str(round(1000 * (d[k] - BOUNDS[k][0]) / (BOUNDS[k][1] - BOUNDS[k][0])))
        for k in KEYS[:-2]
    )


def run(tasks, name, workers=8):
    path = DATA / (name + ".json")
    write(path, tasks)
    subprocess.run(
        [str(PY), "-m", "src.worker", str(path), str(workers)], check=True, cwd=ROOT
    )


def collect(tasks, name):
    import pandas as pd
    from .geometry import balance

    rev = revision()
    designs, cases, runs = [], [], []
    for task in tasks:
        i = task["id"]
        d = task["design"]
        folder = DATA / "artifacts" / i
        obj = json.loads((folder / "result.json").read_text())
        if obj["revision"] != rev or obj["task"] != task:
            raise ValueError(f"Stale task {i}")
        runs.extend(obj["attempts"])
        g = geometry(d)
        deck = (
            folder / "aircraft.avl"
            if not task.get("retain")
            else ROOT / obj["attempts"][-1]["logs"] / "aircraft.avl"
        )
        designs.append(
            dict(
                design_id=i,
                split=task["split"],
                group=group(d),
                **d,
                **balance(d, g),
                template=CFG["template"],
                path=str(deck.relative_to(ROOT)),
                **{
                    k + "_" + p: x
                    for k, v in g.items()
                    if isinstance(v, dict)
                    for p, x in v.items()
                },
            )
        )
        rows = obj["cases"] or [
            dict(speed=v, status=obj["attempts"][-1]["status"]) for v in CFG["speeds"]
        ]
        for r in rows:
            cases.append(
                dict(
                    case_id=f"{i}-{r['speed']}",
                    design_id=i,
                    split=task["split"],
                    schema="SI-1",
                    rho=CFG["rho"],
                    mu=CFG["mu"],
                    **r,
                )
            )
    folder = DATA / name if name == "pilot" else DATA
    folder.mkdir(exist_ok=True)
    for key, rows in [("designs", designs), ("cases", cases)]:
        df = pd.DataFrame(rows)
        if key == "designs" and name != "pilot":
            assert df.group.is_unique
        df.to_parquet(folder / (key + ".parquet"), index=False)
    (folder / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in runs))
    write(
        folder / "manifest.json",
        dict(
            revision=rev,
            config=CFG,
            files={
                p.name: digest(p)
                for p in [
                    folder / "runs.jsonl",
                    folder / "designs.parquet",
                    folder / "cases.parquet",
                    DATA / (name + ".json"),
                ]
            },
            sources=[
                "https://web.mit.edu/drela/Public/web/avl/",
                "https://openvsp.org",
                "https://suave.stanford.edu/",
            ],
            group="First nine normalized coordinates rounded to 0.001",
            challenge="AR >= 11 and arm <= 0.78",
        ),
    )
    print(pd.crosstab(df.split, df.status))


if __name__ == "__main__":
    name = sys.argv[1]
    tasks = plan(name == "pilot")
    if name != "pilot":
        pilots = {group(t["design"]) for t in plan(True)}
        assert len(set(group(t["design"]) for t in tasks) - pilots) == len(tasks)
    if "collect" not in sys.argv:
        run(tasks, name)
    collect(tasks, name)
