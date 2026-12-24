import json, subprocess, shutil
import pytest
from src.models import Predictor, REPORT
from src.geometry import EXAMPLE, ROOT
from src.data import sample
from src.portable import build


@pytest.mark.skipif(shutil.which("node") is None, reason="Node only needed for JS parity")
def test_portable():
    ds = [EXAMPLE] + sample(98, 734) + [dict(EXAMPLE, ar=12, arm=0.7)]
    speeds = [18, 15, 21, 18] * 25
    expected = Predictor().batch(ds, speeds)
    payload = dict(bundle=json.loads(build()), ds=ds, speeds=speeds)
    js = """
    const f=require('./app/quick.js');
    const {bundle,ds,speeds}=JSON.parse(require('fs').readFileSync(0,'utf8'));
    console.log(JSON.stringify(ds.map((d,i)=>{try{return f(d,speeds[i],bundle)}catch{return null}})));
    """
    actual = json.loads(
        subprocess.check_output(["node", "-e", js], input=json.dumps(payload), text=True, cwd=ROOT)
    )
    for p, q in zip(expected, actual):
        if p["outside"]:
            assert q is None
        else:
            assert p["feasible"] == q["feasible"]
            for k in REPORT + ["mass", "weight", "cg"]:
                assert q[k] == pytest.approx(p[k], abs=1e-9)
