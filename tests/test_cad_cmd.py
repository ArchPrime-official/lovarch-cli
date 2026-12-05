"""`lovarch cad genera` / `cad ifc` — terminal output and input in the user's unit (LV-259 F6)."""
from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from lovarch_cli import units
from lovarch_cli.commands import cad_cmd

runner = CliRunner()


@pytest.fixture(autouse=True)
def _no_session(monkeypatch):
    from lovarch_cli.auth import session as sess

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: None))


def test_genera_metric_terminal_unchanged(tmp_path):
    out = tmp_path / "m.dxf"
    r = runner.invoke(cad_cmd.cad_app, ["genera", "-o", str(out), "--no-verifica"])
    assert r.exit_code == 0, r.output
    assert "L (m)" in r.output and "5.00" in r.output
    assert "mq · 9 layer ISO" in r.output
    assert "sq ft" not in r.output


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
    assert "L (ft-in)" in r.output
    assert "16'-0\"" in r.output and "12'-6\"" in r.output and "6'-6\"" in r.output
    assert "252 sq ft" in r.output          # 200 + 52
    assert " mq" not in r.output
    assert "verifica misure" in r.output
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
    assert seen["called"] and "sq ft" in r.output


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
    assert "20'-0\"" in r.output and "300 sq ft" in r.output and "crediti: 4" in r.output
