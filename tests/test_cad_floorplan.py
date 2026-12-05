"""Unit tests for the DXF floor-plan generator (round-trips through verify)."""
from __future__ import annotations

from lovarch_cli.cad import generate_floorplan
from lovarch_cli.verify import verify_misure


def test_standard_plan_passes_verify(tmp_path):
    out = tmp_path / "p.dxf"
    r = generate_floorplan(None, out_path=out, progetto="P", cliente="C", architetto="A")
    assert out.is_file()
    assert r.layers == 9
    assert len(r.rooms) == 7
    assert r.total_area_m2 > 0
    rep = verify_misure(str(out))
    assert rep.verdict == "PASS"
    assert rep.stats["iso_layers_present"] == 9


def test_custom_rooms(tmp_path):
    out = tmp_path / "c.dxf"
    rooms = [{"name": "soggiorno", "width_m": 6, "height_m": 5},
             {"name": "cucina", "width_m": 3, "height_m": 3}]
    r = generate_floorplan(rooms, out_path=out)
    assert len(r.rooms) == 2
    assert r.rooms[0]["label"] == "SOGGIORNO"  # alias normalized
    assert abs(r.total_area_m2 - 39.0) < 0.1


def test_label_aliases(tmp_path):
    out = tmp_path / "a.dxf"
    r = generate_floorplan([{"name": "living", "width_m": 4, "height_m": 4}], out_path=out)
    assert r.rooms[0]["label"] == "SOGGIORNO"


# ── Imperial (LV-259 F6) ──────────────────────────────────────────────────────

def _texts(path):
    import ezdxf

    doc = ezdxf.readfile(str(path))
    return doc, [t.dxf.text for t in doc.modelspace().query("TEXT")]


def test_metric_plan_is_unchanged(tmp_path):
    """Metric: metres, «mq», 0–5 m bar, 1:100 — exactly as before."""
    out = tmp_path / "m.dxf"
    generate_floorplan([{"name": "soggiorno", "width_m": 6, "height_m": 5}], out_path=out)
    doc, texts = _texts(out)
    assert doc.header["$INSUNITS"] == 6
    assert "SOGGIORNO 30.0 mq" in texts
    assert "SUPERFICIE: 30.0 mq" in texts
    assert "0        5 m" in texts
    assert "SCALA: 1:100" in texts
    widths = sorted(round(d.get_measurement(), 3) for d in doc.modelspace().query("DIMENSION"))
    assert widths == [5.0, 6.0, 6.0]


def test_imperial_plan_in_inches_with_sqft(tmp_path):
    """D-154/155/156/157: inches, ft-in dimensions, sq ft labels, bar in feet."""
    out = tmp_path / "i.dxf"
    r = generate_floorplan(
        [{"name": "soggiorno", "width_ft": "12'6\"", "height_ft": 13},
         {"name": "cucina", "width_ft": 10, "height_ft": 10}],
        out_path=out, units="imperial",
    )
    doc, texts = _texts(out)
    assert doc.header["$INSUNITS"] == 1      # inches
    assert doc.header["$MEASUREMENT"] == 0   # imperial
    assert doc.header["$LUNITS"] == 4        # architectural
    assert doc.header["$DIMLFAC"] == 1.0     # not ezdxf's metres→cm 100
    style = doc.dimstyles.get("Standard")
    assert style.dxf.dimlunit == 4 and style.dxf.dimdec == 4
    assert "SOGGIORNO 163 sq ft" in texts      # 162.5 rounds half up
    assert "CUCINA 100 sq ft" in texts
    assert "SUPERFICIE: 263 sq ft" in texts
    assert "0        16 ft" in texts
    assert 'SCALA: 1/8" = 1\'-0"' in texts
    assert not any(" mq" in t for t in texts)
    dims = list(doc.modelspace().query("DIMENSION"))
    by_len = {round(d.get_measurement(), 2): d for d in dims}
    assert 150.0 in by_len and 120.0 in by_len and 156.0 in by_len  # inches
    blk = [b.text for b in by_len[150.0].get_geometry_block() if b.dxftype() == "MTEXT"]
    assert blk == ["12'-6\""]
    assert by_len[150.0].dxf.text == "<>"  # measured → stays associative in CAD
    # Scale bar: 16 ft long, a tick every 4 ft (in inches).
    symb = [e for e in doc.modelspace().query("LINE") if e.dxf.layer == "CAD-A-SYMB"]
    assert any(abs((e.dxf.end - e.dxf.start).magnitude - 192) < 1e-6 for e in symb)
    # The data stays metric.
    assert abs(r.rooms[0]["width_m"] - 3.81) < 1e-9
    assert abs(r.total_area_m2 - 262.5 / 10.7639) < 0.05


def test_imperial_default_flat_in_round_feet(tmp_path):
    out = tmp_path / "d.dxf"
    r = generate_floorplan(None, out_path=out, units="imperial")
    assert [x["label"] for x in r.rooms][:2] == ["INGRESSO", "SOGGIORNO"]
    assert abs(r.rooms[1]["width_m"] - 16 * 0.3048) < 1e-9
    assert verify_misure(str(out)).verdict == "PASS"
    _, texts = _texts(out)
    assert "SOGGIORNO 208 sq ft" in texts


def test_imperial_missing_size_defaults_to_ten_feet(tmp_path):
    r = generate_floorplan([{"name": "studio"}], out_path=tmp_path / "s.dxf", units="imperial")
    assert abs(r.rooms[0]["width_m"] - 3.048) < 1e-9
