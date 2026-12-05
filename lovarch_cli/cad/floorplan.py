"""Deterministic 2D CAD floor-plan generator (DXF via ezdxf).

Produces a real .dxf an architect can open in AutoCAD/BricsCAD, laid out on the
9 ISO layers the platform expects (CAD-A-WALL, -WALL-EXT, -DOOR, -WIND, -DIM,
-TEXT, -SYMB, -FURN, -CART) with room labels and a CNAPPC cartiglio. No AI, no
credits — the geometry is computed. It round-trips: a plan generated here passes
`lovarch verifica misure`.

Quality (2026-07-05): real linear DIMENSION entities (extension lines + arrows,
not just text), double-line walls with thickness, door swing arcs, double-line
windows with sill, an overall dimension chain, a scale bar and a bordered
cartiglio grid — captures the "editable professional DWG" value without the paid
Design Automation round-trip.

Input: a list of rooms {name, width_m, height_m} (or width_ft/height_ft, see
`lovarch_cli.units.room_size_m`). Rooms are packed left-to-right in a single band
(simple, predictable). Names are matched to the standard Italian room labels for
the cartiglio/verify.

Imperial (LV-259 F6): with units="imperial" the drawing is in INCHES
($INSUNITS=1, $MEASUREMENT=0, architectural units), dimensions read 12'-6",
areas in sq ft and the scale bar in feet. Metric output is unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from lovarch_cli.units import (
    IMPERIAL,
    IN_PER_M,
    M_PER_FT,
    METRIC,
    fmt_ft_in,
    fmt_sqft,
    room_size_m,
)

ISO_LAYERS = {
    "CAD-A-WALL": 7, "CAD-A-WALL-EXT": 7, "CAD-A-DOOR": 3, "CAD-A-WIND": 4,
    "CAD-A-DIM": 2, "CAD-A-TEXT": 7, "CAD-A-SYMB": 1, "CAD-A-FURN": 8,
    "CAD-A-CART": 7,
}

WALL_T = 0.10  # interior wall half-thickness (m) → double-line walls read as real
DIM_TXT = 0.18  # dimension text height (m)

STANDARD_ROOMS = [
    ("INGRESSO", 2.0, 3.0), ("SOGGIORNO", 5.0, 4.0), ("CUCINA", 3.0, 3.0),
    ("STUDIO", 3.0, 3.0), ("CAMERA", 4.0, 3.5), ("BAGNO", 2.0, 2.5),
    ("LAVANDERIA", 2.0, 2.0),
]
# The same flat in round feet, for imperial users (no 16'-4 7/8" rooms).
STANDARD_ROOMS_FT = [
    ("INGRESSO", 7, 10), ("SOGGIORNO", 16, 13), ("CUCINA", 10, 10),
    ("STUDIO", 10, 10), ("CAMERA", 13, 11.5), ("BAGNO", 6.5, 8),
    ("LAVANDERIA", 6.5, 6.5),
]
DEFAULT_SCALE = {METRIC: "1:100", IMPERIAL: '1/8" = 1\'-0"'}

_LABEL_ALIASES = {
    "ingresso": "INGRESSO", "entrata": "INGRESSO", "soggiorno": "SOGGIORNO",
    "living": "SOGGIORNO", "salotto": "SOGGIORNO", "cucina": "CUCINA",
    "studio": "STUDIO", "ufficio": "STUDIO", "camera": "CAMERA",
    "camera da letto": "CAMERA", "bagno": "BAGNO", "wc": "BAGNO",
    "lavanderia": "LAVANDERIA",
}


@dataclass
class FloorplanResult:
    path: str
    rooms: list = field(default_factory=list)
    total_area_m2: float = 0.0
    layers: int = 0


def _norm_label(name: str) -> str:
    n = (name or "").strip().lower()
    return _LABEL_ALIASES.get(n, name.strip().upper())


def generate_floorplan(
    rooms: list[dict] | None,
    *,
    out_path: str | Path,
    progetto: str = "Progetto",
    cliente: str = "Cliente",
    architetto: str = "Arch.",
    scala: str | None = None,
    data: str = "",
    units: str = METRIC,
) -> FloorplanResult:
    """Generate a DXF floor plan and write it to out_path.

    Geometry is computed in metres; ``units="imperial"`` writes it in inches
    (every coordinate/size × 39.37) with ft-in dimensions and sq ft areas.
    """
    import ezdxf

    imperial = units == IMPERIAL
    k = IN_PER_M if imperial else 1.0  # drawing units per metre (×1.0 is exact)
    if scala is None:
        scala = DEFAULT_SCALE[IMPERIAL if imperial else METRIC]
    if rooms:
        specs = rooms
    elif imperial:
        specs = [{"name": n, "width_ft": w, "height_ft": h} for n, w, h in STANDARD_ROOMS_FT]
    else:
        specs = [{"name": n, "width_m": w, "height_m": h} for n, w, h in STANDARD_ROOMS]

    def P(x, y):  # noqa: N802 — a point, metres → drawing units
        return (x * k, y * k)

    doc = ezdxf.new(setup=True, units=1 if imperial else 6)  # 1 = inches · 6 = metres
    msp = doc.modelspace()
    for name, color in ISO_LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)

    # A dimension style scaled for the plan (small text + arrows).
    dimstyle = doc.dimstyles.get("Standard")
    dimstyle.dxf.dimtxt = DIM_TXT * k
    dimstyle.dxf.dimasz = 0.12 * k
    dimstyle.dxf.dimexe = 0.06 * k
    dimstyle.dxf.dimexo = 0.05 * k
    if imperial:
        # Architectural (12'-6 1/2"), 1/16" precision, fractions not stacked —
        # in the style AND in the header (ezdxf's setup puts $DIMLFAC=100 there:
        # metres shown as cm, the Italian convention; in inches it must be 1).
        doc.header["$LUNITS"] = 4
        doc.header["$LUPREC"] = 4
        arch = {"dimlunit": 4, "dimdec": 4, "dimfrac": 2, "dimlfac": 1.0, "dimzin": 0}
        for name, value in arch.items():
            setattr(dimstyle.dxf, name, value)
            doc.header[f"${name.upper()}"] = value
    else:
        dimstyle.dxf.dimdec = 2

    def rect(x0, y0, x1, y1, layer):
        msp.add_lwpolyline([P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)], close=True,
                           dxfattribs={"layer": layer})

    def _dim(base, p1, p2, length_m, **kw):
        if not imperial:
            d = msp.add_linear_dim(base=base, p1=p1, p2=p2,
                                   dxfattribs={"layer": "CAD-A-DIM"}, **kw)
            d.render()
            return
        # ezdxf renders only decimal units: draw the block with the ft-in text a
        # CAD computes for DIMLUNIT=4 (same rounding), then put the DIMENSION back
        # on "measured" so it stays associative when the architect edits it.
        d = msp.add_linear_dim(base=base, p1=p1, p2=p2, text=fmt_ft_in(length_m),
                               dxfattribs={"layer": "CAD-A-DIM"}, **kw)
        d.render()
        d.dimension.dxf.text = "<>"

    def hdim(x0, x1, y, text_gap):
        """Horizontal linear dimension between x0..x1 placed below at y-text_gap."""
        _dim(P(x0, y - text_gap), P(x0, y), P(x1, y), x1 - x0)

    def vdim(x, y0, y1, text_gap):
        """Vertical linear dimension between y0..y1 placed left at x-text_gap."""
        _dim(P(x - text_gap, y0), P(x, y0), P(x, y1), y1 - y0, angle=90)

    x = 0.0
    gap = 2 * WALL_T  # shared double-line wall between rooms
    max_h = 0.0
    placed = []
    total_area = 0.0
    for spec in specs:
        label = _norm_label(str(spec.get("name", "")))
        w, h = room_size_m(spec, units, default_m=10 * M_PER_FT if imperial else 3.0)
        # Double-line interior walls: inner room boundary + thickness offset.
        rect(x, 0, x + w, h, "CAD-A-WALL")
        rect(x - WALL_T, -WALL_T, x + w + WALL_T, h + WALL_T, "CAD-A-WALL")
        # Door: opening in the bottom wall + swing arc (quarter circle) + leaf.
        dx = x + w / 2
        msp.add_line(P(dx - 0.4, 0), P(dx - 0.4, 0.02), dxfattribs={"layer": "CAD-A-DOOR"})
        msp.add_arc(center=P(dx - 0.4, 0), radius=0.8 * k, start_angle=0, end_angle=90,
                    dxfattribs={"layer": "CAD-A-DOOR"})
        msp.add_line(P(dx - 0.4, 0), P(dx - 0.4, 0.8), dxfattribs={"layer": "CAD-A-DOOR"})
        # Window: double line on the top wall with a sill tick.
        msp.add_line(P(dx - 0.6, h - 0.03), P(dx + 0.6, h - 0.03), dxfattribs={"layer": "CAD-A-WIND"})
        msp.add_line(P(dx - 0.6, h + 0.03), P(dx + 0.6, h + 0.03), dxfattribs={"layer": "CAD-A-WIND"})
        # Furniture placeholder (centered box).
        rect(x + w * 0.35, h * 0.35, x + w * 0.65, h * 0.65, "CAD-A-FURN")
        # Room label + area.
        area = w * h
        total_area += area
        area_txt = fmt_sqft(area) if imperial else f"{area:.1f} mq"
        msp.add_text(f"{label} {area_txt}",
                     dxfattribs={"layer": "CAD-A-TEXT", "height": 0.25 * k}
                     ).set_placement(P(x + 0.2, h / 2))
        # Real per-room dimensions: width below, height on the left of the first room.
        hdim(x, x + w, 0, 0.9)
        placed.append((label, w, h, x))
        x += w + gap
        max_h = max(max_h, h)

    total_w = x - gap
    # Height dimension on the tallest room (left side) + overall width chain.
    if placed:
        first_x = placed[0][3]
        vdim(first_x, 0, max_h, 0.9)
    hdim(0, total_w, 0, 1.8)  # overall width chain below the per-room dims
    # Exterior boundary (thick double line).
    rect(-WALL_T, -WALL_T, total_w + WALL_T, max_h + WALL_T, "CAD-A-WALL-EXT")
    rect(-2 * WALL_T, -2 * WALL_T, total_w + 2 * WALL_T, max_h + 2 * WALL_T, "CAD-A-WALL-EXT")

    # North arrow symbol.
    nax = total_w + 1.2
    msp.add_line(P(nax, 0), P(nax, 1.2), dxfattribs={"layer": "CAD-A-SYMB"})
    msp.add_line(P(nax, 1.2), P(nax - 0.15, 0.9), dxfattribs={"layer": "CAD-A-SYMB"})
    msp.add_line(P(nax, 1.2), P(nax + 0.15, 0.9), dxfattribs={"layer": "CAD-A-SYMB"})
    msp.add_text("N", dxfattribs={"layer": "CAD-A-SYMB", "height": 0.3 * k}).set_placement(P(nax - 0.15, 1.3))

    # Scale bar on the SYMB layer: 0..5 m with 1 m ticks, or 0..16 ft every 4 ft.
    if imperial:
        bar_len, tick, n_ticks, bar_txt = 16 * M_PER_FT, 4 * M_PER_FT, 5, "0        16 ft"
    else:
        bar_len, tick, n_ticks, bar_txt = 5, 1, 6, "0        5 m"
    sbx, sby = 0.0, max_h + 1.0
    msp.add_line(P(sbx, sby), P(sbx + bar_len, sby), dxfattribs={"layer": "CAD-A-SYMB"})
    for i in range(n_ticks):
        msp.add_line(P(sbx + i * tick, sby), P(sbx + i * tick, sby + 0.15),
                     dxfattribs={"layer": "CAD-A-SYMB"})
    msp.add_text(bar_txt, dxfattribs={"layer": "CAD-A-SYMB", "height": 0.2 * k}
                 ).set_placement(P(sbx, sby + 0.25))

    # Cartiglio CNAPPC (title block) — bordered grid, all required fields on CAD-A-CART.
    # Placed well below the dimension chains; two comfortably-spaced columns + divider.
    cw, ch = 11.0, 2.6
    col2 = 5.9
    cy = -(1.8 + 0.9 + ch)  # below the overall dimension chain (y ≈ -1.8) with margin
    rect(0, cy, cw, cy + ch, "CAD-A-CART")          # outer frame
    rect(0.08, cy + 0.08, cw - 0.08, cy + ch - 0.08, "CAD-A-CART")  # inner frame
    msp.add_line(P(0, cy + ch - 0.55), P(cw, cy + ch - 0.55), dxfattribs={"layer": "CAD-A-CART"})  # header rule
    msp.add_line(P(col2 - 0.3, cy), P(col2 - 0.3, cy + ch - 0.55), dxfattribs={"layer": "CAD-A-CART"})  # column divider
    msp.add_text("LOVARCH - TAVOLA DI PROGETTO",
                 dxfattribs={"layer": "CAD-A-CART", "height": 0.28 * k}
                 ).set_placement(P(0.25, cy + ch - 0.42))
    total_txt = fmt_sqft(total_area) if imperial else f"{total_area:.1f} mq"
    col1_lines = [f"PROGETTO: {progetto}", f"CLIENTE: {cliente}", f"ARCHITETTO: {architetto}"]
    col2_lines = [f"SCALA: {scala}", f"DATA: {data or 'in redazione'}", f"SUPERFICIE: {total_txt}"]
    for i, line in enumerate(col1_lines):
        msp.add_text(line, dxfattribs={"layer": "CAD-A-CART", "height": 0.2 * k}
                     ).set_placement(P(0.25, cy + ch - 1.05 - i * 0.45))
    for i, line in enumerate(col2_lines):
        msp.add_text(line, dxfattribs={"layer": "CAD-A-CART", "height": 0.2 * k}
                     ).set_placement(P(col2, cy + ch - 1.05 - i * 0.45))

    out = Path(out_path).expanduser()
    doc.saveas(str(out))
    return FloorplanResult(
        path=str(out),
        rooms=[{"label": l, "width_m": w, "height_m": h} for l, w, h, _ in placed],
        total_area_m2=round(total_area, 1),
        layers=len(ISO_LAYERS),
    )
