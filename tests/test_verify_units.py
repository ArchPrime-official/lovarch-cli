"""Verifiers in the user's unit (LV-259 F6 D-166, D-167, D-169)."""
from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from lovarch_cli.ai import AiTextResult
from lovarch_cli.verify.dati_modello import _is_area_voce, _is_sqft_voce, verify_dati_modello

def flat(result) -> str:
    """CLI output with Rich's line wrapping undone (it depends on the terminal width)."""
    return " ".join(result.output.split())



class _DataGw:
    def __init__(self, surface=80):
        self.surface = surface

    async def data(self, resource, **params):
        return {"data": {"superficie_totale_mq": self.surface, "contagem_ambienti": 3}}


def _computo(tmp_path, rows):
    p = tmp_path / "computo.json"
    p.write_text(json.dumps(rows), encoding="utf-8")
    return str(p)


async def test_metric_messages_unchanged(tmp_path):
    path = _computo(tmp_path, [
        {"descrizione": "Pavimento gres", "quantita": 120, "unita": "mq"},
        {"descrizione": "Intonaco", "quantita": 90, "unita": "mq"},
        {"descrizione": "Tinteggiatura", "quantita": 60, "unita": "mq"},
    ])
    r = await verify_dati_modello(_DataGw(), path, "cad")
    assert r.verdict == "REJECT"
    assert r.findings == [
        "'Pavimento gres': 120.0 mq dichiarati > superficie del modello (80 mq) — "
        "quantità impossibile, verifica.",
        "Superficie a base d'area totale dichiarata (270.0 mq) molto oltre la superficie "
        "del modello (80 mq): controlla ripetizioni o unità sbagliate.",
    ]


async def test_sqft_voce_is_converted_before_comparing(tmp_path):
    """D-167: 900 sf = 83.6 m² is fine on an 80 m² model (≤ +20%); before it
    counted as 900 m² and was «impossible»."""
    path = _computo(tmp_path, [{"descrizione": "Hardwood flooring", "quantita": 900, "unita": "sf"}])
    r = await verify_dati_modello(_DataGw(), path, "cad")
    assert r.verdict == "PASS", r.findings


async def test_imperial_report_in_sqft(tmp_path):
    """D-166: findings read in sq ft for imperial users."""
    path = _computo(tmp_path, [
        {"descrizione": "Flooring 1,500 sq ft", "quantita": 1500, "unita": ""},
        {"descrizione": "Paint", "quantita": 1400, "unita": "ft²"},
        {"descrizione": "Ceiling", "quantita": 1100, "unita": "sq ft"},
    ])
    r = await verify_dati_modello(_DataGw(), path, "cad", units="imperial")
    assert r.verdict == "REJECT"
    assert r.findings[0].startswith("'Flooring 1,500 sq ft': 1,500 sq ft dichiarati > "
                                    "superficie del modello (861 sq ft)")
    assert "4,000 sq ft" in r.findings[-1] and " mq" not in " ".join(r.findings)


def test_sqft_detection_rules():
    assert _is_sqft_voce({"unita": "SF"})
    assert _is_sqft_voce({"um": "sq. ft."})
    assert not _is_sqft_voce({"unita": "mq", "descrizione": "pavimento 120 sq ft"})
    assert _is_sqft_voce({"descrizione": "Tile 300 sq.ft"})
    assert not _is_sqft_voce({"descrizione": "Trasformazione locale"})
    assert _is_area_voce({"descrizione": "Drywall", "unita": "sqft"})
    assert not _is_area_voce({"descrizione": "Trasformazione locale", "unita": "cad"})


# ── commands ──────────────────────────────────────────────────────────────────

@pytest.fixture
def _logged_in(monkeypatch):
    from lovarch_cli import ai as ai_mod
    from lovarch_cli.auth import session as sess

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: object()))
    monkeypatch.setattr(ai_mod, "LovarchAiGateway", lambda session: _DataGw())


def test_cmd_dati_modello_metric(tmp_path, _logged_in, monkeypatch):
    from lovarch_cli.commands import verifica_cmd

    monkeypatch.setattr("lovarch_cli.units.resolve_cli_units", lambda session=None: "metric")
    path = _computo(tmp_path, [{"descrizione": "Pavimento", "quantita": 70, "unita": "mq"}])
    r = CliRunner().invoke(verifica_cmd.verifica_app, ["dati-modello", path, "--cad", "c"])
    assert "Superficie modello (mq)" in flat(r) and "80" in flat(r)
    assert r.exit_code == 0, r.output


def test_cmd_dati_modello_imperial(tmp_path, _logged_in, monkeypatch):
    from lovarch_cli.commands import verifica_cmd

    monkeypatch.setattr("lovarch_cli.units.resolve_cli_units", lambda session=None: "imperial")
    path = _computo(tmp_path, [{"descrizione": "Flooring", "quantita": 2000, "unita": "sf"}])
    r = CliRunner().invoke(verifica_cmd.verifica_app, ["dati-modello", path, "--cad", "c"])
    assert "Superficie modello (sq ft)" in flat(r) and "861" in flat(r)
    assert "2,000 sq ft dichiarati" in flat(r)
    assert r.exit_code == 1  # REJECT


# ── accessibilità (D-169) ─────────────────────────────────────────────────────

class _LlmGw:
    def __init__(self):
        self.prompts = []

    async def generate_text(self, prompt, **kw):
        self.prompts.append(prompt)
        payload = ({"livello": "visitabilità", "parametri": {"porte_cm": "75"}}
                   if len(self.prompts) == 1 else
                   {"findings": [{"area": "porte", "severity": "concern",
                                  "reason": "0,75 m (2'-5 1/2\") < 0,80 m"}]})
        return AiTextResult(text=json.dumps(payload), model="m", input_tokens=1,
                            output_tokens=1, credits_charged=1, balance=1, is_admin=False)


def _doc(tmp_path):
    p = tmp_path / "doc.txt"
    p.write_text("Porta d'ingresso 2'6\".", encoding="utf-8")
    return str(p)


async def test_accessibilita_metric_prompt_unchanged(tmp_path):
    from lovarch_cli.verify import verify_accessibilita

    gw = _LlmGw()
    await verify_accessibilita(gw, _doc(tmp_path))
    assert "UNITÀ" not in gw.prompts[1]
    assert gw.prompts[1].endswith("adattabilità secondo destinazione")


async def test_accessibilita_imperial_keeps_law_metric_with_conversion(tmp_path):
    from lovarch_cli.verify import verify_accessibilita

    gw = _LlmGw()
    r = await verify_accessibilita(gw, _doc(tmp_path), units="imperial")
    assert r.verdict == "CONCERNS"
    refute = gw.prompts[1]
    assert "0,80 m = 2'-7 1/2\"" in refute and "Ø 1,50 m = 4'-11 1/16\"" in refute
    assert "resta quello metrico" in refute


def test_cmd_accessibilita_passes_units(tmp_path, monkeypatch):
    from lovarch_cli.auth import session as sess
    from lovarch_cli.commands import verifica_cmd

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: object()))
    monkeypatch.setattr("lovarch_cli.units.resolve_cli_units", lambda session=None: "imperial")
    seen = {}

    async def fake_verify(gw, path, *, language="it", units="metric"):
        from lovarch_cli.verify.accessibilita import AccessibilitaReport

        seen["units"] = units
        return AccessibilitaReport(verdict="PASS")

    monkeypatch.setattr("lovarch_cli.verify.verify_accessibilita", fake_verify)
    r = CliRunner().invoke(verifica_cmd.verifica_app, ["accessibilita", _doc(tmp_path)])
    assert r.exit_code == 0, r.output
    assert seen["units"] == "imperial"
