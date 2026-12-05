"""Agents in the user's unit (LV-259 F6 D-164, D-165, D-168)."""
from __future__ import annotations

from pathlib import Path

from lovarch_cli import units
from lovarch_cli.agents import run_agent
from lovarch_cli.agents.runner import IMPERIAL_RULE, fetch_model_digest, personalize_system
from lovarch_cli.ai import AiGatewayError, AiTextResult

MODEL = {"superficie_totale_mq": 80, "contagem_ambienti": 2,
         "ambienti": [{"nome": "Soggiorno", "area": 30}, {"nome": "Bagno", "area": "n/d"}]}


class _Gw:
    def __init__(self, unit=None, ctx_error=False):
        prefs = {"preferred_language": "en"}
        if unit:
            prefs["measurement_unit"] = unit
        self.bundle = {"ok": True, "prompt_block": "## Brand", "preferences": prefs}
        self.ctx_error = ctx_error
        self.calls = []

    async def get_user_context(self, *, lead_id=None):
        if self.ctx_error:
            raise AiGatewayError("down")
        return self.bundle

    async def data(self, resource, **params):
        return {"data": MODEL}

    async def generate_text(self, prompt, **kw):
        self.calls.append({"prompt": prompt, **kw})
        return AiTextResult(text="ok", model="m", input_tokens=1, output_tokens=1,
                            credits_charged=1, balance=1, is_admin=False)


async def test_metric_prompt_unchanged():
    system, lang = await personalize_system(_Gw("metric"), "SYS")
    assert system == "## Brand\n\nSYS" and lang == "en"
    system, _ = await personalize_system(_Gw(), "SYS")   # no preference → metric
    assert "IMPERIALE" not in system


async def test_imperial_profile_adds_unit_rule():
    system, _ = await personalize_system(_Gw("imperial"), "SYS")
    assert system.endswith(IMPERIAL_RULE)
    assert "piedi e pollici" in system and "sq ft" in system and "resta metrico" in system


async def test_units_flag_wins_even_without_context():
    units.set_current_units("imperial")
    system, _ = await personalize_system(_Gw(ctx_error=True), "SYS")
    assert system == "SYS" + IMPERIAL_RULE


async def test_model_digest_in_sqft():
    metric = await fetch_model_digest(_Gw(), "cad-1")
    assert "Superficie totale: 80 mq" in metric and "- Soggiorno: 30 mq" in metric
    imperial = await fetch_model_digest(_Gw(), "cad-1", units="imperial")
    assert "Superficie totale: 861 sq ft (80 m²)" in imperial
    assert "- Soggiorno: 323 sq ft (30 m²)" in imperial
    assert "- Bagno: n/d mq" in imperial  # not a number: shown as it came


async def test_run_agent_imperial_end_to_end():
    gw = _Gw("imperial")
    await run_agent(gw, "computo-engineer", "ristrutturazione", cad_id="cad-1")
    call = gw.calls[-1]
    assert call["system"].endswith(IMPERIAL_RULE)
    assert "861 sq ft (80 m²)" in call["prompt"]


def test_skills_tell_the_agent_the_unit():
    """D-168: the skills that write measured documents read measurement_unit."""
    root = Path(__file__).resolve().parents[1] / "lovarch_cli" / "skills"
    for name in ("lovarch-interior-designer", "lovarch-capitolato", "lovarch-progetto",
                 "lovarch-direzione-lavori"):
        text = (root / name / "SKILL.md").read_text(encoding="utf-8")
        assert "preferences.measurement_unit" in text, name
        assert "sq ft" in text and "--sqft" in text, name
