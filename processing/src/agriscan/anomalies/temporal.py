"""Method C: temporal NDVI drop screening between two surveys of the same plot (M5.3)."""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from agriscan.anomalies.absolute import (
    anomaly_config,
    config_mapping,
    eligible_units,
    finite_number,
    method_enabled,
    setting,
)
from agriscan.anomalies.clustering import merge_adjacent_candidates
from agriscan.anomalies.ranking import _wgs84_geometry, rank_alerts


def temporal_thresholds(config: Mapping[str, Any] | None = None) -> tuple[float, float, float]:
    """Return (drop_threshold, drop_ratio_threshold, strength_scale) from config."""
    options = anomaly_config(config)
    nested = config_mapping(options, "temporal")

    drop_raw = options.get("temporal_drop_threshold", nested.get("drop_threshold", 0.10))
    ratio_raw = options.get("temporal_drop_ratio_threshold", nested.get("drop_ratio_threshold", 0.15))
    scale_raw = options.get("temporal_strength_scale", nested.get("strength_scale", 0.25))

    drop_threshold = setting(
        {"temporal_drop_threshold": 0.10 if drop_raw is None else drop_raw},
        "temporal_drop_threshold",
        0.10,
        minimum=0.0,
        maximum=2.0,
    )
    drop_ratio = setting(
        {"temporal_drop_ratio_threshold": 0.15 if ratio_raw is None else ratio_raw},
        "temporal_drop_ratio_threshold",
        0.15,
        minimum=0.0,
        maximum=1.0,
    )
    strength_scale = setting(
        {"temporal_strength_scale": 0.25 if scale_raw is None else scale_raw},
        "temporal_strength_scale",
        0.25,
        minimum=1e-12,
    )
    return drop_threshold, drop_ratio, strength_scale


def temporal_analysis(
    current_records: Sequence[Mapping[str, Any]],
    reference_records: Sequence[Mapping[str, Any]],
    *,
    config: Mapping[str, Any] | None = None,
    current_survey_id: str | None = None,
    reference_survey_id: str | None = None,
    plot_id: str | None = None,
    calibration_compatible: bool = True,
) -> dict[str, Any]:
    """Compare eligible vegetation units of current_survey against reference_survey on the same plot.

    Flags units whose NDVI decreased significantly (Method C) for field inspection.
    """
    options = anomaly_config(config)
    drop_threshold, drop_ratio_threshold, strength_scale = temporal_thresholds(options)

    cur_units = eligible_units(current_records, options)
    ref_units = eligible_units(reference_records, options)

    # Validate same plot_id across surveys when present
    cur_plots = {str(u["plot_id"]) for u in cur_units if u.get("plot_id") is not None}
    ref_plots = {str(u["plot_id"]) for u in ref_units if u.get("plot_id") is not None}
    all_plots = cur_plots | ref_plots
    if plot_id is not None:
        all_plots.add(str(plot_id))
    if len(all_plots) > 1:
        raise ValueError(f"Temporal comparison requires the same plot_id; found {sorted(all_plots)}")

    warnings: list[str] = []
    if not calibration_compatible:
        warnings.append(
            "Radiometric calibration across surveys is not verified; temporal NDVI changes "
            "may be affected by illumination differences."
        )

    ref_by_unit = {u["unit_id"]: u for u in ref_units}
    matched_pairs = [(u, ref_by_unit[u["unit_id"]]) for u in cur_units if u["unit_id"] in ref_by_unit]

    result: dict[str, Any] = {
        "candidates": [],
        "current_survey_id": current_survey_id,
        "reference_survey_id": reference_survey_id,
        "plot_id": next(iter(all_plots), plot_id),
        "current_eligible_count": len(cur_units),
        "reference_eligible_count": len(ref_units),
        "matched_unit_count": len(matched_pairs),
        "drop_threshold": drop_threshold,
        "drop_ratio_threshold": drop_ratio_threshold,
        "calibration_compatible": calibration_compatible,
        "warnings": warnings,
        "status": "complete",
    }

    if not method_enabled(options, "temporal"):
        result["status"] = "disabled"
        return result

    if not matched_pairs:
        result["status"] = "no_matched_units"
        return result

    ref_label = reference_survey_id or "reference survey"
    for cur, ref in matched_pairs:
        cur_ndvi = float(cur["mean_ndvi"])
        ref_ndvi = float(ref["mean_ndvi"])
        delta = cur_ndvi - ref_ndvi  # negative means decrease
        drop_abs = -delta
        drop_ratio = drop_abs / max(ref_ndvi, 1e-6) if ref_ndvi > 0 else 0.0

        if drop_abs >= drop_threshold or (ref_ndvi > 0 and drop_ratio >= drop_ratio_threshold):
            strength = min(1.0, max(0.0, drop_abs / strength_scale))
            result["candidates"].append(
                {
                    **cur,
                    "anomaly_type": "temporal",
                    "method": "C",
                    "index_name": "NDVI",
                    "observed_value": cur_ndvi,
                    "reference_value": ref_ndvi,
                    "reference_survey_id": reference_survey_id,
                    "delta_ndvi": round(delta, 6),
                    "drop_ratio": round(drop_ratio, 6),
                    "threshold": drop_threshold,
                    "strength": strength,
                    "reason": (
                        f"Vegetation mean NDVI dropped from {ref_ndvi:.4f} ({ref_label}) to "
                        f"{cur_ndvi:.4f} (delta {delta:+.4f}, -{drop_ratio * 100:.1f}%); "
                        "field inspection required."
                    ),
                }
            )

    return result


def detect_temporal(
    current_records: Sequence[Mapping[str, Any]],
    reference_records: Sequence[Mapping[str, Any]],
    *,
    config: Mapping[str, Any] | None = None,
    current_survey_id: str | None = None,
    reference_survey_id: str | None = None,
    plot_id: str | None = None,
) -> list[dict[str, Any]]:
    """Return Method C temporal anomaly candidates."""
    return temporal_analysis(
        current_records,
        reference_records,
        config=config,
        current_survey_id=current_survey_id,
        reference_survey_id=reference_survey_id,
        plot_id=plot_id,
    )["candidates"]


def _load_statistics_json(survey_output_dir: Path) -> tuple[dict[str, Any], dict[str, Any] | None]:
    stats_path = survey_output_dir / "maps" / "statistics.json"
    if not stats_path.is_file():
        raise FileNotFoundError(f"Missing statistics.json in survey output: {stats_path}")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    summary_path = survey_output_dir / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
    return stats, summary


def compare_survey_outputs(
    current_output_dir: str | Path,
    reference_output_dir: str | Path,
    output_dir: str | Path,
    *,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare two processed survey output directories and export temporal alerts (GeoJSON + CSV)."""
    cur_dir = Path(current_output_dir)
    ref_dir = Path(reference_output_dir)
    dest = Path(output_dir)
    dest.mkdir(parents=True, exist_ok=True)

    cur_stats, cur_summary = _load_statistics_json(cur_dir)
    ref_stats, ref_summary = _load_statistics_json(ref_dir)

    cur_survey_id = str(cur_stats["survey_id"])
    ref_survey_id = str(ref_stats["survey_id"])
    plot_id = str(cur_stats["plot_id"])
    crs = (cur_stats.get("crs_metadata") or {}).get("crs")

    cur_elig = (cur_summary or {}).get("analysis_eligibility", {})
    ref_elig = (ref_summary or {}).get("analysis_eligibility", {})
    for summary, eligibility in ((cur_summary, cur_elig), (ref_summary, ref_elig)):
        if eligibility.get("cross_survey_comparison") is False:
            raise ValueError("Survey not eligible for cross-survey comparison")
        if (summary or {}).get("source", {}).get("filter", "RGN") != "RGN":
            raise ValueError("Method C only supports RGN")
    calibration_compatible = bool(
        cur_elig.get("absolute_reflectance", False) and ref_elig.get("absolute_reflectance", False)
    )

    options = anomaly_config(config)
    analysis = temporal_analysis(
        cur_stats.get("records", []),
        ref_stats.get("records", []),
        config=options,
        current_survey_id=cur_survey_id,
        reference_survey_id=ref_survey_id,
        plot_id=plot_id,
        calibration_compatible=calibration_compatible,
    )

    candidates = analysis["candidates"]
    for item in candidates:
        item["method_agreement"] = False
        item["geometry"] = _wgs84_geometry(item, crs)
        item.pop("geometry_wgs84", None)

    merge = options.get("merge_adjacent", True)
    merged = merge_adjacent_candidates(candidates, enabled=bool(merge))

    eligible_cur = eligible_units(cur_stats.get("records", []), options)
    areas = [finite_number(r.get("area_m2")) for r in eligible_cur]
    total_area = sum(areas) if areas and all(a is not None and a >= 0 for a in areas) else None

    alerts = rank_alerts(
        merged,
        config=options,
        survey_id=cur_survey_id,
        plot_id=plot_id,
        total_area_m2=total_area,
    )

    features = []
    for alert in alerts:
        properties = {
            k: v
            for k, v in alert.items()
            if k not in {"geometry", "row", "col", "center_point", "geometry_wgs84"}
        }
        properties.setdefault("unit_code", alert.get("unit_id"))
        features.append({"type": "Feature", "geometry": alert["geometry"], "properties": properties})

    geojson_path = dest / "alerts.geojson"
    csv_path = dest / "alerts.csv"
    report_path = dest / "temporal_report.json"

    collection = {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "survey_id": cur_survey_id,
            "reference_survey_id": ref_survey_id,
            "plot_id": plot_id,
            "coordinate_reference_system": "EPSG:4326",
            "evidence_type": "screening",
            "calibration_compatible": calibration_compatible,
        },
    }
    geojson_path.write_text(
        json.dumps(collection, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    columns = [
        "alert_code",
        "survey_id",
        "reference_survey_id",
        "plot_id",
        "unit_id",
        "unit_ids",
        "index_name",
        "method",
        "observed_value",
        "reference_value",
        "delta_ndvi",
        "drop_ratio",
        "anomaly_type",
        "severity",
        "priority_score",
        "priority_rank",
        "area_m2",
        "reason",
        "geometry",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for alert in alerts:
            row = dict(alert)
            row["unit_ids"] = json.dumps(row["unit_ids"], ensure_ascii=False)
            row["geometry"] = json.dumps(row["geometry"], separators=(",", ":"), allow_nan=False)
            writer.writerow(row)

    report = {
        **{k: v for k, v in analysis.items() if k != "candidates"},
        "candidate_count": len(candidates),
        "alert_count": len(alerts),
        "counts_by_severity": dict(Counter(item["severity"] for item in alerts)),
        "paths": {
            "alerts_geojson": str(geojson_path),
            "alerts_csv": str(csv_path),
            "temporal_report": str(report_path),
        },
    }
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report
