"""`lovarch cad genera` / `cad ifc` — terminal output and input in the user's unit (LV-259 F6)."""
from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from lovarch_cli import units
from lovarch_cli.commands import cad_cmd

runner = CliRunner()

def flat(result) -> str:
    """CLI output with Rich's line wrapping undone (it depends on the terminal width)."""
    return " ".join(result.output.split())



@pytest.fixture(autouse=True)
def _no_session(monkeypatch):
    from lovarch_cli.auth import session as sess

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: None))


def test_genera_metric_terminal_unchanged(tmp_path):
    out = tmp_path / "m.dxf"
    r = runner.invoke(cad_cmd.cad_app, ["genera", "-o", str(out), "--no-verifica"])
    assert r.exit_code == 0, r.output
    assert "L (m)" in flat(r) and "5.00" in flat(r)
    assert "mq · 9 layer ISO" in flat(r)
    assert "sq ft" not in flat(r)


def test_genera_imperial_terminal_and_rooms_in_feet(tmp_path):
    """D-158/D-159: ft-in columns, sq ft total, --rooms with width_ft/height_ft."""
    units.set_current_units("imperial")
    rooms = tmp_path / "rooms.json"
    rooms.write_text(json.dumps({"rooms": [
        {"name": "soggiorno", "width_ft": 16, "height_ft": "12'6\""},
        {"name": "bagno", "width": "6' 6\"", "height": 8},
    ]}), encoding="utf-8")
    out = tmp_path / "i.dxf"
    r = runner.invoke(cad_cmd.cad_app, ["genera", "--rooms", str(rooms), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "L (ft-in)" in flat(r)
    assert "16'-0\"" in flat(r) and "12'-6\"" in flat(r) and "6'-6\"" in flat(r)
    assert "252 sq ft" in flat(r)          # 200 + 52
    assert " mq" not in flat(r)
    assert "verifica misure" in flat(r)
    import ezdxf

    doc = ezdxf.readfile(str(out))
    assert doc.header["$INSUNITS"] == 1
    assert "SUPERFICIE: 252 sq ft" in [t.dxf.text for t in doc.modelspace().query("TEXT")]


def test_genera_uses_profile_unit(monkeypatch, tmp_path):
    """No flag: the unit comes from cli-user-context (measurement_unit)."""
    seen = {}

    def fake_resolve():
        seen["called"] = True
        return "imperial"

    monkeypatch.setattr("lovarch_cli.units.resolve_cli_units", fake_resolve)
    r = runner.invoke(cad_cmd.cad_app, ["genera", "-o", str(tmp_path / "p.dxf"), "--no-verifica"])
    assert r.exit_code == 0, r.output
    assert seen["called"] and "sq ft" in flat(r)


def test_genera_brief_imperial_asks_feet(monkeypatch, tmp_path):
    """--brief in imperial: the layout prompt asks round feet (width_ft/height_ft)."""
    units.set_current_units("imperial")
    from lovarch_cli import ai as ai_mod
    from lovarch_cli.ai import AiTextResult
    from lovarch_cli.auth import session as sess

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: object()))
    calls = {}

    class FakeGateway:
        def __init__(self, session):
            pass

        async def generate_text(self, prompt, **kw):
            calls.update(kw)
            return AiTextResult(
                text='{"rooms": [{"name": "soggiorno", "width_ft": 20, "height_ft": 15}]}',
                model="m", input_tokens=1, output_tokens=1, credits_charged=4,
                balance=10, is_admin=False)

    monkeypatch.setattr(ai_mod, "LovarchAiGateway", FakeGateway)
    r = runner.invoke(cad_cmd.cad_app, ["genera", "--brief", "1,200 sq ft loft",
                                        "-o", str(tmp_path / "b.dxf"), "--no-verifica"])
    assert r.exit_code == 0, r.output
    assert "PIEDI" in calls["system"] and "width_ft" in calls["system"]
    assert "20'-0\"" in flat(r) and "300 sq ft" in flat(r) and "crediti: 4" in flat(r)


# ── cad ifc (D-160/D-161) ─────────────────────────────────────────────────────

class _IfcSpy:
    def __init__(self):
        self.kw = None

    def __call__(self, output, **kw):
        from lovarch_cli.cad.ifc_export import IfcResult

        self.kw = kw
        rooms = [{"name": "SOGGIORNO", "width_m": 4.8768, "height_m": 3.9624, "x": 0.0}]
        return IfcResult(path=output, rooms=rooms, total_area_m2=19.3, spaces=1, walls=4)


def test_ifc_metric_unchanged(monkeypatch, tmp_path):
    spy = _IfcSpy()
    monkeypatch.setattr("lovarch_cli.cad.ifc_export.generate_ifc", spy)
    r = runner.invoke(cad_cmd.cad_app, ["ifc", "-o", str(tmp_path / "m.ifc"), "--height", "3"])
    assert r.exit_code == 0, r.output
    assert spy.kw["height_m"] == 3.0 and spy.kw["units"] == "metric"
    assert "Superficie: 19.3 mq" in flat(r)

    r = runner.invoke(cad_cmd.cad_app, ["ifc", "-o", str(tmp_path / "d.ifc")])
    assert spy.kw["height_m"] == 2.7


def test_ifc_imperial_height_in_feet_and_sqft(monkeypatch, tmp_path):
    units.set_current_units("imperial")
    spy = _IfcSpy()
    monkeypatch.setattr("lovarch_cli.cad.ifc_export.generate_ifc", spy)
    r = runner.invoke(cad_cmd.cad_app, ["ifc", "-o", str(tmp_path / "i.ifc"), "--height", "9"])
    assert r.exit_code == 0, r.output
    assert spy.kw["height_m"] == pytest.approx(2.7432)  # bare 9 = 9 ft for imperial
    assert spy.kw["units"] == "imperial"
    assert "Superficie: 208 sq ft" in flat(r) and "Altezza: 9'-0\"" in flat(r)
    assert " mq" not in flat(r)

    r = runner.invoke(cad_cmd.cad_app, ["ifc", "--height", "8'6\""])
    assert spy.kw["height_m"] == pytest.approx(102 * 0.0254)

    r = runner.invoke(cad_cmd.cad_app, ["ifc", "--height", "alto"])
    assert r.exit_code == 2 and "--height" in flat(r)


def test_ifc_export_accepts_feet(tmp_path):
    pytest.importorskip("ifcopenshell")
    from lovarch_cli.cad.ifc_export import generate_ifc

    r = generate_ifc(str(tmp_path / "f.ifc"),
                     rooms=[{"name": "soggiorno", "width_ft": 16, "height_ft": 13}],
                     height_m=2.7432, units="imperial")
    assert r.spaces == 1
    assert r.rooms[0]["width_m"] == pytest.approx(4.8768)
    assert r.total_area_m2 == pytest.approx(19.3, abs=0.05)
    metric = generate_ifc(str(tmp_path / "m.ifc"),
                          rooms=[{"name": "cucina", "width_m": 3, "height_m": 3}])
    assert metric.total_area_m2 == 9.0
