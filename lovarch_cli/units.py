"""Unità di misura dell'utente — metrico o imperiale (LV-259 F6).

Il dato della Lovarch è SEMPRE metrico (m, m²). Chi sceglie «Imperiale» nella
piattaforma (`user_settings.measurement_unit = 'imperial'`, che `cli-user-context`
restituisce in `preferences.measurement_unit`) legge e digita in piedi/pollici e
ft²: il CLI converte solo all'INGRESSO (quello che la persona digita, prima di
mandarlo all'API) e all'USCITA (quello che legge o il file che genera).

Precedenza: `--units` (flag globale) > `$LOVARCH_UNITS` > `cli-user-context`
> metrico. Con il metrico niente cambia.
"""
from __future__ import annotations

import os
import re
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

METRIC = "metric"
IMPERIAL = "imperial"
VALID_UNITS = (METRIC, IMPERIAL)

M_PER_FT = 0.3048
M_PER_IN = 0.0254
IN_PER_M = 1 / M_PER_IN
SQFT_PER_M2 = 1 / (M_PER_FT * M_PER_FT)  # 10.7639…

_ALIASES = {
    "metric": METRIC, "metrico": METRIC, "metrica": METRIC,
    "imperial": IMPERIAL, "imperiale": IMPERIAL,
}

_override: str | None = None  # --units
_context: str | None = None   # ultimo cli-user-context visto in questo processo


def normalize_units(value: Any) -> str | None:
    """'imperial'/'imperiale' → 'imperial', 'metric'/'metrico' → 'metric', altro → None."""
    if value is None:
        return None
    return _ALIASES.get(str(value).strip().lower())


def set_current_units(value: str | None) -> None:
    """Override del flag globale `--units` (None lo toglie)."""
    global _override
    if value is None:
        _override = None
        return
    units = normalize_units(value)
    if units is None:
        raise ValueError(f"Unità non valida: '{value}'. Valide: metric, imperial.")
    _override = units


def reset() -> None:
    """Dimentica override e contesto (test, processi lunghi)."""
    global _override, _context
    _override = None
    _context = None


def _explicit() -> str | None:
    return _override or normalize_units(os.environ.get("LOVARCH_UNITS"))


def units_from_bundle(bundle: Any) -> str | None:
    """`preferences.measurement_unit` di un bundle di cli-user-context."""
    prefs = bundle.get("preferences") if isinstance(bundle, dict) else None
    return normalize_units(prefs.get("measurement_unit")) if isinstance(prefs, dict) else None


def remember_bundle(bundle: Any) -> str:
    """Registra l'unità del bundle e restituisce quella effettiva (flag/env vincono)."""
    global _context
    units = units_from_bundle(bundle)
    if units:
        _context = units
    return current_units()


def current_units() -> str:
    """Unità effettiva SENZA rete: flag > env > ultimo contesto visto > metrico."""
    return _explicit() or _context or METRIC


def is_imperial(units: str | None = None) -> bool:
    return (units or current_units()) == IMPERIAL


async def resolve_units(gateway: Any, *, timeout: float = 10.0) -> str:
    """Come `current_units`, ma se non c'è niente chiede a cli-user-context.

    Best-effort: un errore di rete non blocca il comando (torna al metrico).
    """
    known = _explicit() or _context
    if known:
        return known
    try:
        bundle = await gateway.get_user_context(timeout=timeout)
    except Exception:  # noqa: BLE001 — la preferenza non deve mai rompere il comando
        return METRIC
    return remember_bundle(bundle)


def resolve_cli_units(session: Any = None) -> str:
    """Per i comandi: flag/env/contesto già noto senza rete; altrimenti, se c'è
    una sessione, una chiamata a cli-user-context. Senza login → metrico."""
    known = _explicit() or _context
    if known:
        return known
    if session is None:
        from lovarch_cli.auth.session import LovarchSession

        try:
            session = LovarchSession.load()
        except Exception:  # noqa: BLE001
            session = None
    if session is None:
        return METRIC
    import asyncio

    from lovarch_cli.ai import LovarchAiGateway

    return asyncio.run(resolve_units(LovarchAiGateway(session)))


# ── Uscita ─────────────────────────────────────────────────────────────────────

def fmt_inches(inches: float, *, denom: int = 16) -> str:
    """Pollici → piedi-pollici architettonico: 150.5 → 12'-6 1/2" (arrotondato a 1/denom")."""
    total = Fraction(round(abs(inches) * denom), denom)
    sign = "-" if inches < 0 and total else ""
    feet, rest = divmod(total, 12)
    whole = int(rest)
    frac = rest - whole
    inch_txt = f"{whole} {frac.numerator}/{frac.denominator}" if frac else str(whole)
    return f"{sign}{int(feet)}'-{inch_txt}\""


def fmt_ft_in(meters: float, *, denom: int = 16) -> str:
    """Metri → piedi-pollici: 3.81 → 12'-6"."""
    return fmt_inches(meters * IN_PER_M, denom=denom)


def sqft(m2: float) -> float:
    return m2 * SQFT_PER_M2


def fmt_sqft(m2: float) -> str:
    """m² → «1,076 sq ft» (intero, separatore delle migliaia all'americana).

    Mezzo piede quadrato arrotonda in su (16'-6" × 13'-0" = 214.5 → 215), dopo
    aver tolto il rumore della conversione (214.4999999 non deve dare 214)."""
    value = Decimal(str(round(sqft(m2), 6))).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return f"{value:,} sq ft"


# ── Ingresso ───────────────────────────────────────────────────────────────────

_SMART_QUOTES = str.maketrans({"’": "'", "‘": "'", "′": "'", "”": '"', "“": '"', "″": '"'})

_AREA_M2 = r"(?:mq|m²|m2|m\^2|sqm|sq\.?\s*m|metri\s+quadr[ia])"
_AREA_FT2 = (r"(?:sq\.?\s*ft\.?|sqft|sf|ft²|ft2|ft\^2|square\s+feet|square\s+foot"
             r"|piedi\s+quadr[ia])")
_AREA_RE = re.compile(rf"^(?P<num>[\d.,]+)\s*(?:(?P<m2>{_AREA_M2})|(?P<ft2>{_AREA_FT2}))?$")

_METRIC_LEN_RE = re.compile(r"^(?P<num>[\d.,]+)\s*(?P<unit>mm|cm|m|metri|metro)$")
_FTIN_RE = re.compile(
    r"""^(?:(?P<ft>\d+(?:\.\d+)?)\s*')?\s*-?\s*
        (?:(?P<inch>\d+(?:\.\d+)?)?\s*(?:(?P<num>\d+)\s*/\s*(?P<den>[1-9]\d*))?\s*(?P<mark>")?)?$""",
    re.X,
)
_METRIC_FACTOR = {"mm": 0.001, "cm": 0.01, "m": 1.0, "metri": 1.0, "metro": 1.0}


def _to_float(text: str, *, thousands: bool = False) -> float:
    """'3,5' → 3.5; con thousands=True anche '1,200' → 1200 (stile USA)."""
    t = text.strip()
    if thousands and re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    t = t.replace(",", ".")
    if not re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", t):
        raise ValueError(f"numero non valido: {text!r}")
    return float(t)


def parse_area(value: Any, *, default: str = "m2") -> tuple[float, str]:
    """Superficie digitata → (m², unità digitata 'm2'|'ft2'). Accetta «80»,
    «80 mq», «80 m²», «860 sq ft», «860 ft²», «860 sf», «1,200 sqft».
    Un numero nudo usa `default` ('m2'|'ft2')."""
    t = str(value).strip().lower()
    m = _AREA_RE.match(t)
    if not m:
        raise ValueError(f"superficie non valida: {value!r} (es. 80 mq · 860 sq ft)")
    unit = "ft2" if m.group("ft2") else ("m2" if m.group("m2") else default)
    n = _to_float(m.group("num"), thousands=unit == "ft2")
    return (n / SQFT_PER_M2 if unit == "ft2" else n), unit


def parse_area_m2(value: Any, *, default: str = "m2") -> float:
    """Come `parse_area`, solo i m²."""
    return parse_area(value, default=default)[0]


def parse_length_m(value: Any, *, default: str = "m") -> float:
    """Misura digitata → metri. Accetta «2.7», «2,7 m», «270 cm», «9 ft», «9'»,
    «12'6\"», «12' 6\"», «12'-6 1/2\"», «12ft 6in», «150 in», «6\"».
    Un numero nudo usa `default` ('m'|'ft')."""
    if isinstance(value, (int, float)):
        return float(value) * (M_PER_FT if default == "ft" else 1.0)
    t = str(value).strip().lower().translate(_SMART_QUOTES)
    if re.fullmatch(r"[\d.,]+", t):
        n = _to_float(t)
        return n * M_PER_FT if default == "ft" else n
    m = _METRIC_LEN_RE.match(t)
    if m:
        return _to_float(m.group("num")) * _METRIC_FACTOR[m.group("unit")]
    t = re.sub(r"(?<![a-z])(?:feet|foot|ft)(?![a-z])\.?", "'", t)
    t = re.sub(r"(?<![a-z])(?:inches|inch|in)(?![a-z])\.?", '"', t)
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    m = _FTIN_RE.match(t)
    ok = m is not None and (m.group("ft") or m.group("inch") or m.group("num"))
    if ok and m.group("ft") is None and not m.group("mark"):
        ok = False  # «6 1/2» senza ' né " è ambiguo
    if not ok:
        raise ValueError(f"misura non valida: {value!r} (es. 2.70 m · 9 ft · 12'6\")")
    inches = float(m.group("ft") or 0) * 12 + float(m.group("inch") or 0)
    if m.group("num"):
        inches += int(m.group("num")) / int(m.group("den"))
    return inches * M_PER_IN


def room_size_m(spec: dict, units: str = METRIC, *, default_m: float = 3.0) -> tuple[float, float]:
    """(larghezza, profondità) in metri di un ambiente `{name, …}`.

    Chiavi accettate, in ordine: `width_m`/`height_m` (metri, come sempre),
    `width_ft`/`height_ft` (piedi, anche «12'6\"»), `width`/`height` (con unità
    nel testo; numero nudo nell'unità dell'utente)."""
    return (_room_dim(spec, "width", units, default_m),
            _room_dim(spec, "height", units, default_m))


def _room_dim(spec: dict, key: str, units: str, default_m: float) -> float:
    if f"{key}_m" in spec:
        return float(spec[f"{key}_m"])
    if spec.get(f"{key}_ft") is not None:
        return parse_length_m(spec[f"{key}_ft"], default="ft")
    if spec.get(key) is not None:
        return parse_length_m(spec[key], default="ft" if units == IMPERIAL else "m")
    return default_m
