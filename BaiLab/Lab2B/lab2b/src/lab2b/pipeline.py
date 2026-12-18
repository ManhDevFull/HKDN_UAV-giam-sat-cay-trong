"""Pipeline steps for Lab 2B (each step reads/writes files in ``outputs/`` so steps stay separate)."""
from __future__ import annotations

import json
import logging
import platform
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import yaml

from . import ingest
from .channel_map import BANDS, load_channel_map
from .metrics import max_minus_min, relative_range_pct, status, summary
from .ndvi import ndvi
from .normalize import relative_reflectance
from .raw_reader import Survey3Packed12Decoder, describe, preview_rgb
from .roi import ROI_TYPES, full_frame_box, load_rois, roi_band_stats

log = logging.getLogger(__name__)
OBJ_FOR_NORMALIZATION = ("fresh_plant", "stable_object", "gray_panel")


class Project:
    """Paths and configs of one Lab 2B project directory."""

    def __init__(self, root: Path, run_name: Optional[str] = None):
        self.root = Path(root).resolve()
        self.run_name = run_name
        base_data = self.root / "data"
        if run_name:
            self.data = base_data / run_name
        elif (base_data / "metadata").exists():
            self.data = base_data
        elif (base_data / "Lan1").exists():
            self.data = base_data / "Lan1"
            self.run_name = "Lan1"
        else:
            self.data = base_data
        self.cfg = self.root / "config"
        # Lưu kết quả Lan1/mặc định vào outputs/, các đợt mới (Lan2, ...) vào outputs/<run_name>/
        if self.run_name and self.run_name != "Lan1":
            self.out = self.root / "outputs" / self.run_name
        else:
            self.out = self.root / "outputs"
        self.tables = self.out / "tables"
        self.qc = self.out / "qc"
        self.charts = self.out / "charts"
        with open(self.cfg / "camera.yaml", encoding="utf-8") as f:
            self.camera = yaml.safe_load(f)
        self.decoder = Survey3Packed12Decoder(self.camera["raw"]["width"], self.camera["raw"]["height"])
        self.sat_min = self.camera["exposure_check"]["saturation_plateau_min_dn"]

    def raw_path(self, row: dict) -> Path:
        return ingest.resolve_in_data(self.data, row["raw_file"])


def _f(x: Optional[str]) -> Optional[float]:
    return None if x in (None, "", "None") else float(x)


# --------------------------------------------------------------------------- validate / inspect
def step_validate(p: Project) -> ingest.ValidationResult:
    manifest = ingest.build_manifest(p.data)
    scfg = ingest.load_sessions(p.data / "metadata" / "sessions.yaml")
    allow_shared = bool(scfg.get("shared_dark_capture_id"))
    res = ingest.validate(p.data, manifest, p.camera["raw"]["file_size_bytes"], allow_shared_dark=allow_shared)
    models = {r["exif_model"] for r in manifest}
    load_channel_map(p.cfg / "channels.yaml", expected_model=models.pop() if len(models) == 1 else None)
    p.qc.mkdir(parents=True, exist_ok=True)
    with open(p.qc / "validation.json", "w", encoding="utf-8") as f:
        json.dump({"ok": res.ok, "shared_dark_capture_id": scfg.get("shared_dark_capture_id"),
                   "session_has_dark": res.session_has_dark,
                   "session_scene_count": res.session_scene_count,
                   "issues": [i.__dict__ for i in res.issues]}, f, ensure_ascii=False, indent=2)
    return res


def step_inspect_raw(p: Project) -> List[dict]:
    rows = []
    for r in ingest.load_manifest(p.data):
        m = p.decoder.decode(p.raw_path(r))
        d = describe(m)
        rows.append({"capture_id": r["capture_id"], "raw_file": r["raw_file"], "decoder": p.decoder.name,
                     "decoder_version": p.decoder.version, "width": d["shape"][1], "height": d["shape"][0],
                     "dtype_in_memory": d["dtype"], "min": d["min"], "max": d["max"], "mean": round(d["mean"], 3)})
    ingest.write_csv(p.qc / "raw_inspection.csv", rows)
    return rows


# --------------------------------------------------------------------------- ROI extraction
def _roi_overlay(p: Project, cap: str, mosaic: np.ndarray, rois: Dict[str, list]) -> None:
    from PIL import Image, ImageDraw
    xs = [b[0] for b in rois.values()] + [b[2] for b in rois.values()]
    ys = [b[1] for b in rois.values()] + [b[3] for b in rois.values()]
    x0, y0 = max(min(xs) - 150, 0) // 2 * 2, max(min(ys) - 150, 0) // 2 * 2
    x1, y1 = min(max(xs) + 150, 4000), min(max(ys) + 150, 3000)
    wb = rois["white_panel"]
    gain = 0.9 * 4095 / max(float(mosaic[wb[1]:wb[3], wb[0]:wb[2]].mean()), 1.0)
    pv = preview_rgb(mosaic, gain)
    crop = np.repeat(np.repeat(pv, 2, 0), 2, 1)[y0:y1, x0:x1]
    img = Image.fromarray(crop)
    d = ImageDraw.Draw(img)
    for name, (a, b, c, e) in rois.items():
        d.rectangle([a - x0, b - y0, c - x0 - 1, e - y0 - 1], outline=(255, 0, 0), width=3)
        d.text((a - x0 + 4, b - y0 + 4), name, fill=(255, 0, 0))
    d.text((5, 5), f"{cap}  origin=({x0},{y0})  preview gain {gain:.2f}", fill=(255, 255, 0))
    img.save(p.qc / f"roi_{cap}.png")


def step_extract_roi(p: Project, cmap) -> List[dict]:
    roi_cfg_path = p.cfg / "rois.yaml"
    if p.run_name:
        cand = p.cfg / f"rois_{p.run_name.lower()}.yaml"
        if cand.exists():
            roi_cfg_path = cand
    rcfg = load_rois(roi_cfg_path)
    rows = []
    for r in ingest.load_manifest(p.data):
        if r["used_in_analysis"] != "yes":
            continue
        cap, ses = r["capture_id"], r["session_id"]
        m = p.decoder.decode(p.raw_path(r))
        if r["capture_type"] == "DARK":
            targets = {"dark": full_frame_box(m)}
        else:
            if cap not in rcfg["captures"]:
                raise ValueError(f"MISSING_ROI: no ROI for {cap}")
            targets = {t: tuple(rcfg["captures"][cap][t]) for t in ROI_TYPES}
            _roi_overlay(p, cap, m, rcfg["captures"][cap])
        for obj, box in targets.items():
            for band in BANDS:
                st = roi_band_stats(m, box, cmap.band_to_cfa[band], p.sat_min)
                rows.append({"capture_id": cap, "session_id": ses, "object": obj,
                             "roi_id": f"{cap}_{obj}", "box_x0y0x1y1": " ".join(map(str, box)),
                             "band": band, "cfa": cmap.band_to_cfa[band], **st,
                             "edge_excluded": "n/a" if obj == "dark" else "yes"})
    ingest.write_csv(p.tables / "roi_dn.csv", rows)
    return rows


# --------------------------------------------------------------------------- normalization
def _session_tables(p: Project):
    roi = ingest.read_csv(p.tables / "roi_dn.csv")
    dark: Dict = {}
    scene: Dict = {}
    for r in roi:
        key = (r["session_id"], r["band"])
        if r["object"] == "dark":
            dark[key] = float(r["mean"])
        else:
            scene.setdefault((r["session_id"], r["object"], r["band"]), []).append(r)
    return roi, dark, scene


def step_normalize(p: Project) -> List[dict]:
    _, dark, scene = _session_tables(p)
    rows = []
    for s in ingest.SESSIONS:
        for band in BANDS:
            own_dk = dark.get((s, band))
            dk = own_dk if own_dk is not None else dark.get(("S1", band))
            shared_dark = own_dk is None and dk is not None
            whites = scene.get((s, "white_panel", band), [])
            for obj in OBJ_FOR_NORMALIZATION:
                objs = scene.get((s, obj, band), [])
                # per-scene values (each image carries its own white panel)
                for o in objs:
                    w = next(x for x in whites if x["capture_id"] == o["capture_id"])
                    val, qc = relative_reflectance(float(o["mean"]), dk, float(w["mean"]))
                    flags = [qc] if qc else []
                    if shared_dark:
                        flags.append("SHARED_DARK_S1")
                    if int(w["n_saturated"]) > 0:
                        flags.append("WHITE_SATURATED")
                    if int(o["n_saturated"]) > 0:
                        flags.append("OBJECT_SATURATED")
                    rows.append({"level": "scene", "session_id": s, "capture_id": o["capture_id"],
                                 "object": obj, "band": band, "dn_obj_mean": float(o["mean"]),
                                 "dn_dark_mean": dk, "dn_white_mean": float(w["mean"]),
                                 "r_relative": val, "qc": ";".join(flags)})
                # session level: mean of the 3 scene ROI means, then the formula (same as Excel sheet)
                obj_mean = summary([float(o["mean"]) for o in objs])["mean"]
                white_mean = summary([float(w["mean"]) for w in whites])["mean"]
                val, qc = relative_reflectance(obj_mean, dk, white_mean)
                flags = [qc] if qc else []
                if shared_dark:
                    flags.append("SHARED_DARK_S1")
                if any(int(w["n_saturated"]) > 0 for w in whites):
                    flags.append("WHITE_SATURATED")
                if any(int(o["n_saturated"]) > 0 for o in objs):
                    flags.append("OBJECT_SATURATED")
                rows.append({"level": "session", "session_id": s, "capture_id": f"{s}_mean_of_{len(objs)}_scenes",
                             "object": obj, "band": band, "dn_obj_mean": obj_mean, "dn_dark_mean": dk,
                             "dn_white_mean": white_mean, "r_relative": val, "qc": ";".join(flags)})
    ingest.write_csv(p.tables / "normalized_reflectance.csv", rows)
    return rows


def step_ndvi(p: Project) -> List[dict]:
    norm = [r for r in ingest.read_csv(p.tables / "normalized_reflectance.csv") if r["level"] == "session"]
    rows = []
    for s in ingest.SESSIONS:
        for obj in ("fresh_plant", "stable_object"):
            g = {r["band"]: r for r in norm if r["session_id"] == s and r["object"] == obj}
            red_raw, nir_raw = _f(g["Red"]["dn_obj_mean"]), _f(g["NIR"]["dn_obj_mean"])
            red_rel, nir_rel = _f(g["Red"]["r_relative"]), _f(g["NIR"]["r_relative"])
            n_raw, q1 = ndvi(nir_raw, red_raw)
            n_rel, q2 = ndvi(nir_rel, red_rel)
            qc = [f"raw:{q1}"] if q1 else []
            if q2:
                qc.append(f"relative:{q2}")
            for b in ("Red", "NIR"):
                if g[b]["qc"]:
                    qc.append(f"{b}:{g[b]['qc']}")
            rows.append({"session_id": s, "object": obj, "red_raw_dn": red_raw, "nir_raw_dn": nir_raw,
                         "ndvi_raw_dn": n_raw, "red_relative": red_rel, "nir_relative": nir_rel,
                         "ndvi_relative": n_rel, "qc": ";".join(qc)})
    ingest.write_csv(p.tables / "ndvi.csv", rows)
    return rows


# --------------------------------------------------------------------------- evaluation
def step_evaluate(p: Project, validation: Optional[dict] = None) -> List[dict]:
    norm = [r for r in ingest.read_csv(p.tables / "normalized_reflectance.csv") if r["level"] == "session"]
    nd = ingest.read_csv(p.tables / "ndvi.csv")
    roi = ingest.read_csv(p.tables / "roi_dn.csv")

    def get(obj, band, field):
        out = []
        for s in ingest.SESSIONS:
            r = next((x for x in norm if x["session_id"] == s and x["object"] == obj and x["band"] == band), None)
            out.append(_f(r[field]) if r else None)
        return out

    def qcs(obj, band):
        return sorted({q for x in norm if x["object"] == obj and x["band"] == band
                       for q in x["qc"].split(";") if q})

    rows = []
    raw_dev = {}
    for band in BANDS:
        vals = get("stable_object", band, "dn_obj_mean")
        dev, why = relative_range_pct(vals)
        raw_dev[band] = dev
        rows.append(_metric("Raw deviation", f"stable_object/{band}", vals, dev, "%", None, "", why,
                            "relative range (max-min)/|mean|*100 of raw DN (no dark subtraction)"))
    for band in BANDS:
        vals = get("stable_object", band, "r_relative")
        dev, why = relative_range_pct(vals)
        better = None if dev is None or raw_dev[band] is None else dev < raw_dev[band]
        st = status(dev, 10.0, extra_condition=better)
        rows.append(_metric("Relative reflectance deviation", f"stable_object/{band}", vals, dev, "%", "<10% and < raw",
                            st, why, "relative range; QC flags: " + ",".join(qcs("stable_object", band))))
    vals = [_f(next(x for x in nd if x["session_id"] == s and x["object"] == "stable_object")["ndvi_relative"])
            for s in ingest.SESSIONS]
    diff, why = max_minus_min(vals)
    rows.append(_metric("Relative NDVI difference", "stable_object", vals, diff, "NDVI", "<0.05",
                        status(diff, 0.05), why, "max(NDVI_rel) - min(NDVI_rel)"))
    vals_raw = [_f(next(x for x in nd if x["session_id"] == s and x["object"] == "stable_object")["ndvi_raw_dn"])
                for s in ingest.SESSIONS]
    diff_raw, why_raw = max_minus_min(vals_raw)
    rows.append(_metric("Raw-DN NDVI difference", "stable_object", vals_raw, diff_raw, "NDVI", "",
                        "", why_raw, "max-min of NDVI from raw DN (comparison only, not reflectance NDVI)"))
    for band in BANDS:
        vals = get("gray_panel", band, "r_relative")  # = (gray-dark)/(white-dark)
        dev, why = relative_range_pct(vals)
        rows.append(_metric("Gray/white ratio deviation", f"gray/white/{band}", vals, dev, "%", "<5%",
                            status(dev, 5.0), why,
                            "ratio = (DN_gray-DN_dark)/(DN_white-DN_dark); QC: " + ",".join(qcs("gray_panel", band))))
    ingest.write_csv(p.tables / "session_metrics.csv", rows)

    # QC report
    white = [r for r in roi if r["object"] == "white_panel"]
    gray = {(r["capture_id"], r["band"]): float(r["mean"]) for r in roi if r["object"] == "gray_panel"}
    clipping = {}
    identity = []
    for r in white:
        clipping.setdefault(r["capture_id"], {})[r["band"]] = {
            "n_saturated": int(r["n_saturated"]), "pixel_count": int(r["pixel_count"]),
            "max": float(r["max"]), "mean": float(r["mean"])}
        if float(r["mean"]) <= gray[(r["capture_id"], r["band"])]:
            identity.append(f"{r['capture_id']}/{r['band']}: white <= gray")
    sat_objects = sorted({f"{r['capture_id']}/{r['object']}/{r['band']}" for r in roi
                          if r["object"] != "dark" and int(r["n_saturated"]) > 0})
    white_limit_80 = 3947.0 * 0.80
    any_white_over_80 = any(float(r["max"]) >= white_limit_80 for r in white)
    any_white_sat = any(int(r["n_saturated"]) > 0 for r in white)
    rule_80_status = (
        "FAIL (clipped)" if any_white_sat else
        ("WARN (>= 80% of 3947 DN)" if any_white_over_80 else "PASS (all white panel pixels < 80% of 3947 DN)")
    )
    qc = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "validation": validation,
        "rule_white_below_80pct_effective_max": rule_80_status,
        "effective_max_dn": 3947,
        "limit_80pct_dn": round(white_limit_80, 1),
        "saturation_plateau_min_dn": p.sat_min,
        "white_panel_saturation": clipping,
        "rois_with_saturated_pixels": sat_objects,
        "panel_identity_check": identity or "OK: white > gray in every capture and band",
        "deviation_definition": "relative range (max-min)/|mean|*100 over S1,S2,S3; NDVI: max-min",
    }
    with open(p.qc / "qc_report.json", "w", encoding="utf-8") as f:
        json.dump(qc, f, ensure_ascii=False, indent=2)
    return rows


def _metric(name, target, vals, dev, unit, thr, st, why, note) -> dict:
    s = summary(vals)
    complete = all(v is not None for v in vals)
    return {"metric": name, "target": target, "S1": vals[0], "S2": vals[1], "S3": vals[2],
            "mean": s["mean"] if complete else None, "min": s["min"] if complete else None,
            "max": s["max"] if complete else None, "deviation": dev, "unit": unit, "threshold": thr,
            "status": st, "reason": why or "", "note": note}


def run_info(p: Project) -> dict:
    import matplotlib, openpyxl, PIL
    return {"timestamp": datetime.now().isoformat(timespec="seconds"), "python": platform.python_version(),
            "numpy": np.__version__, "openpyxl": openpyxl.__version__, "matplotlib": matplotlib.__version__,
            "pillow": PIL.__version__, "pyyaml": yaml.__version__, "decoder": p.decoder.name,
            "decoder_version": p.decoder.version}
