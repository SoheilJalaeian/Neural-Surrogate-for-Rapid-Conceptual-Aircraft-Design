from streamlit.testing.v1 import AppTest
from src.geometry import ROOT


def test_edit_compare_and_refuse():
    at = AppTest.from_file(str(ROOT / "app/explorer.py"), default_timeout=50).run()
    assert not at.exception
    next(b for b in at.button if b.label == "Pin A").click().run()
    at.slider(key="input_ar").set_value(10.0).run()
    at.slider(key="input_station").set_value(0.90).run()
    assert not at.exception and "pinA" in at.session_state
    assert any("Infeasible" in m.value for m in at.markdown)
    at.slider(key="input_ar").set_value(11.5)
    at.slider(key="input_arm").set_value(0.73).run()
    assert not at.exception and at.warning
