"""Create a self-contained evidence archive, excluding third-party executables."""

from pathlib import Path
import json, hashlib, zipfile
from .geometry import ROOT
from .worker import digest

VERSION = "v1.1.0"


def included():
    for name in [
        "LICENSE",
        ".gitattributes",
        "release/manifest.json",
        "README.md",
        "ROADMAP.md",
        "setup.ps1",
        "Explore.cmd",
        "Instant preview.html",
        "pyproject.toml",
        "requirements.txt",
        "requirements.lock",
        ".gitignore",
        ".streamlit/config.toml",
    ]:
        yield ROOT / name
    for folder in ("src", "app", "configs", "tests", "models", "study", "experiments/viscous"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                yield path
    for path in (ROOT / "reports").rglob("*"):
        if not path.is_file() or "thin" in path.parts:
            continue
        if path.name in {
            "study.log",
            "clean-install.log",
            "vsp.log",
            "xprobe.log",
            "probe.log",
            "probe.dat",
            "testabc.dat",
            "polar.dat",
            "pilot000-15-trial.dat",
        }:
            continue
        if path.suffix == ".adb":
            continue
        yield path
    data = ROOT / "data"
    for path in data.glob("*"):
        if path.is_file():
            yield path
    yield from (data / "pilot").glob("*.*")
    for task in (data / "artifacts").iterdir():
        result = task / "result.json"
        if not result.is_file():
            continue
        yield result
        raw = json.loads(result.read_text())
        deck = task / "aircraft.avl"
        if deck.exists():
            yield deck
        for attempt in raw["attempts"]:
            if "logs" in attempt:
                for path in (ROOT / attempt["logs"]).iterdir():
                    if path.is_file():
                        yield path


def main():
    folder = ROOT / "release" / VERSION
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"Flight-Lab-{VERSION}.zip"
    hashes = {}
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for file in sorted(included()):
            name = file.relative_to(ROOT).as_posix()
            assert name not in hashes
            contents = file.read_bytes()
            hashes[name] = hashlib.sha256(contents).hexdigest()
            z.writestr(name, contents)
        manifest = dict(
            version=VERSION,
            dataset=digest(ROOT / "data/manifest.json"),
            model=digest(ROOT / "models/selected.joblib"),
            files=hashes,
        )
        doc = json.dumps(manifest, indent=2, sort_keys=True)
        (folder / "manifest.json").write_text(doc, encoding="utf-8", newline="\n")
        z.writestr(f"release/{VERSION}/manifest.json", doc)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        assert all(hashlib.sha256(z.read(k)).hexdigest() == v for k, v in hashes.items())
    preview = folder / "Instant-preview.html"
    preview.write_bytes((ROOT / "Instant preview.html").read_bytes())
    (folder / "SHA256.txt").write_text(
        "".join(f"{digest(p)}  {p.name}\n" for p in (output, preview, folder / "manifest.json")),
        encoding="utf-8",
        newline="\n",
    )
    print(len(hashes), "files verified", output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
