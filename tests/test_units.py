"""Unit tests for lovarch_cli.units — preference resolution + ft-in/sq ft I/O (LV-259 F6)."""
from __future__ import annotations

import pytest
from typer.testing import CliRunner
import re

# o CI do GitHub força cor no rich: «--units» chega como «-\x1b[…m-units». Os asserts comparam o texto sem cor.
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _plain(text: str) -> str:
    return _ANSI.sub("", text)

from lovarch_cli import units
from lovarch_cli.units import (
    IMPERIAL,
    METRIC,
    fmt_ft_in,
    fmt_inches,
    fmt_sqft,
    parse_area_m2,
    parse_length_m,
    room_size_m,
)

# ── resolution ────────────────────────────────────────────────────────────────

def test_default_is_metric():
    assert units.current_units() == METRIC
    assert not units.is_imperial()


def test_flag_override_and_validation():
    units.set_current_units("imperiale")
    assert units.current_units() == IMPERIAL
    assert units.is_imperial()
    units.set_current_units(None)
    assert units.current_units() == METRIC
    with pytest.raises(ValueError):
        units.set_current_units("cubits")


def test_env_override(monkeypatch):
    monkeypatch.setenv("LOVARCH_UNITS", "imperial")
    assert units.current_units() == IMPERIAL
    monkeypatch.setenv("LOVARCH_UNITS", "boh")
    assert units.current_units() == METRIC


def test_bundle_is_remembered_but_flag_wins():
    bundle = {"preferences": {"measurement_unit": "imperial"}}
    assert units.units_from_bundle(bundle) == IMPERIAL
    assert units.units_from_bundle({"preferences": "x"}) is None
    assert units.units_from_bundle(None) is None
    assert units.remember_bundle(bundle) == IMPERIAL
    assert units.current_units() == IMPERIAL
    units.set_current_units("metric")
    assert units.remember_bundle(bundle) == METRIC


class _Gw:
    def __init__(self, bundle=None, exc=None):
        self.bundle, self.exc, self.calls = bundle, exc, []

    async def get_user_context(self, lead_id=None, *, timeout=60.0):
        self.calls.append(timeout)
        if self.exc:
            raise self.exc
        return self.bundle


async def test_resolve_units_asks_context_once():
    gw = _Gw({"preferences": {"measurement_unit": "imperial"}})
    assert await units.resolve_units(gw) == IMPERIAL
    assert await units.resolve_units(gw) == IMPERIAL  # memo, no 2nd call
    assert gw.calls == [10.0]


async def test_resolve_units_network_error_is_metric():
    assert await units.resolve_units(_Gw(exc=RuntimeError("offline"))) == METRIC


async def test_resolve_units_flag_skips_network():
    units.set_current_units("imperial")
    gw = _Gw(exc=AssertionError("must not be called"))
    assert await units.resolve_units(gw) == IMPERIAL
    assert gw.calls == []


def test_resolve_cli_units_without_session_is_metric(monkeypatch):
    from lovarch_cli.auth import session as sess

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(lambda cls: None))
    assert units.resolve_cli_units() == METRIC


def test_resolve_cli_units_session_load_error_is_metric(monkeypatch):
    from lovarch_cli.auth import session as sess

    def boom(cls):
        raise OSError("keyring locked")

    monkeypatch.setattr(sess.LovarchSession, "load", classmethod(boom))
    assert units.resolve_cli_units() == METRIC


def test_resolve_cli_units_uses_profile(monkeypatch):
    import lovarch_cli.ai as ai_mod

    class FakeGateway:
        def __init__(self, session):
            self.session = session

        async def get_user_context(self, lead_id=None, *, timeout=60.0):
            return {"preferences": {"measurement_unit": "imperial"}}

    monkeypatch.setattr(ai_mod, "LovarchAiGateway", FakeGateway)
    assert units.resolve_cli_units(session=object()) == IMPERIAL
    # Known now → no session needed any more.
    assert units.resolve_cli_units() == IMPERIAL


def test_global_units_flag(monkeypatch):
    """`lovarch --units imperial …` sets the unit before the subcommand runs."""
    for var in ("LOVARCH_NO_SKILLS_SYNC", "LOVARCH_NO_AGENTS_SYNC", "LOVARCH_NO_UPDATE_CHECK"):
        monkeypatch.setenv(var, "1")
    from lovarch_cli.cli import app

    r = CliRunner().invoke(app, ["--units", "imperial", "info"])
    assert r.exit_code == 0, r.output
    assert units.current_units() == IMPERIAL

    r = CliRunner().invoke(app, ["info"])  # no flag → back to the profile/metric
    assert units.current_units() == METRIC

    r = CliRunner().invoke(app, ["--units", "furlong", "info"])
    assert r.exit_code != 0
    assert "--units" in _plain(r.output)


# ── output ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("inches,expected", [
    (150.5, "12'-6 1/2\""),
    (144, "12'-0\""),
    (6, "0'-6\""),
    (0, "0'-0\""),
    (196.8503937, "16'-4 7/8\""),
    (-18, "-1'-6\""),
])
def test_fmt_inches(inches, expected):
    assert fmt_inches(inches) == expected


def test_fmt_ft_in_and_sqft():
    assert fmt_ft_in(3.81) == "12'-6\""
    assert fmt_sqft(100) == "1,076 sq ft"
    assert units.sqft(1) == pytest.approx(10.7639, abs=1e-4)


# ── input ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,m2", [
    ("80", 80.0),
    ("80 mq", 80.0),
    ("80 m²", 80.0),
    ("80,5 m2", 80.5),
    ("860 sq ft", 860 / 10.7639104),
    ("860 ft²", 860 / 10.7639104),
    ("860 sf", 860 / 10.7639104),
    ("1,200 sqft", 1200 / 10.7639104),
    ("860 SQ. FT.", 860 / 10.7639104),
])
def test_parse_area(text, m2):
    assert parse_area_m2(text) == pytest.approx(m2, rel=1e-6)


def test_parse_area_default_ft2_and_errors():
    assert parse_area_m2("860", default="ft2") == pytest.approx(79.897, abs=1e-3)
    for bad in ("", "80 m", "ottanta", "1.2.3 mq"):
        with pytest.raises(ValueError):
            parse_area_m2(bad)


@pytest.mark.parametrize("text,meters", [
    ("2.7", 2.7),
    ("2,7 m", 2.7),
    ("270 cm", 2.7),
    ("2700 mm", 2.7),
    ("9 ft", 9 * 0.3048),
    ("9ft", 9 * 0.3048),
    ("9'", 9 * 0.3048),
    ("12'6\"", 150 * 0.0254),
    ("12' 6\"", 150 * 0.0254),
    ("12’6”", 150 * 0.0254),
    ("12'-6 1/2\"", 150.5 * 0.0254),
    ("12'6", 150 * 0.0254),
    ("12ft 6in", 150 * 0.0254),
    ("12.5 ft", 12.5 * 0.3048),
    ("150 in", 150 * 0.0254),
    ("6\"", 6 * 0.0254),
    ("1/2\"", 0.5 * 0.0254),
])
def test_parse_length(text, meters):
    assert parse_length_m(text) == pytest.approx(meters, rel=1e-9)


def test_parse_length_default_feet_and_errors():
    assert parse_length_m("9", default="ft") == pytest.approx(2.7432)
    assert parse_length_m(9, default="ft") == pytest.approx(2.7432)
    assert parse_length_m(2.7) == 2.7
    for bad in ("", "abc", "6 1/2", "1,2,3"):
        with pytest.raises(ValueError):
            parse_length_m(bad)


def test_room_size_keys():
    # metres: exactly as before (default 3.0 m when missing)
    assert room_size_m({"width_m": 5, "height_m": "4"}) == (5.0, 4.0)
    assert room_size_m({"name": "x"}) == (3.0, 3.0)
    # feet keys, also with ft-in strings
    w, h = room_size_m({"width_ft": 16, "height_ft": "12'6\""})
    assert w == pytest.approx(16 * 0.3048) and h == pytest.approx(150 * 0.0254)
    # bare width/height follow the user's unit
    w, h = room_size_m({"width": 10, "height": "3 m"}, IMPERIAL)
    assert w == pytest.approx(3.048) and h == pytest.approx(3.0)
    w, _ = room_size_m({"width": 4}, METRIC)
    assert w == 4.0
    assert room_size_m({}, IMPERIAL, default_m=3.048) == (3.048, 3.048)


def test_help_documents_imperial_input(monkeypatch):
    """D-170: the --help a US user reads shows how to type feet / sq ft."""
    for var in ("LOVARCH_NO_SKILLS_SYNC", "LOVARCH_NO_AGENTS_SYNC", "LOVARCH_NO_UPDATE_CHECK"):
        monkeypatch.setenv(var, "1")
    monkeypatch.setenv("COLUMNS", "200")
    from lovarch_cli.cli import app

    def help_of(*args):
        r = CliRunner().invoke(app, [*args, "--help"], env={"COLUMNS": "200"})
        assert r.exit_code == 0, r.output
        return _plain(r.output)

    assert "--units" in help_of() and "imperial" in help_of()
    assert "--sqft" in help_of("crea", "progetto")
    assert "width_ft" in help_of("cad", "genera")
    assert "9 ft" in help_of("cad", "ifc")


def test_fmt_sqft_rounds_half_up_without_float_noise():
    from lovarch_cli.units import M_PER_FT

    assert fmt_sqft(16.5 * M_PER_FT * 13 * M_PER_FT) == "215 sq ft"   # 214.5
    assert fmt_sqft(13 * M_PER_FT * 11.5 * M_PER_FT) == "150 sq ft"   # 149.5
    assert fmt_sqft(0) == "0 sq ft"
