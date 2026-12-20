"""Đánh giá kết quả kiểm chứng thực địa Lab 6: TP/FP/FN/TN, Recall, FPR, phân tích nguyên nhân & tinh chỉnh ngưỡng."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional


POSITIVE_LABELS = {"CO_VAN_DE", "CO", "YES", "1", "ABNORMAL", "TRUE"}
NEGATIVE_LABELS = {"BINH_THUONG", "KHONG", "NO", "0", "NORMAL", "FALSE"}


def _norm_label(val: str) -> Optional[bool]:
    s = (val or "").strip().upper()
    if s in POSITIVE_LABELS:
        return True
    if s in NEGATIVE_LABELS:
        return False
    return None


def compute_confusion(rows: List[Dict[str, Any]], z_threshold: Optional[float] = None) -> Dict[str, Any]:
    """Tính ma trận nhầm lẫn TP/FP/FN/TN, Recall, FPR và Precision từ các dòng đã kiểm chứng thực địa."""
    tp = fp = fn = tn = 0
    causes_tp: Counter[str] = Counter()
    causes_fp: Counter[str] = Counter()
    causes_fn: Counter[str] = Counter()

    for r in rows:
        actual = _norm_label(r.get("actual_status", ""))
        if actual is None:
            continue
        if z_threshold is not None and r.get("z_score") not in (None, ""):
            predicted = float(r["z_score"]) <= z_threshold
        else:
            predicted = (r.get("system_alert", "").strip().upper() in POSITIVE_LABELS)

        cause = (r.get("cause") or "chua_ghi_nhan").strip()
        if predicted and actual:
            tp += 1
            causes_tp[cause] += 1
        elif predicted and not actual:
            fp += 1
            causes_fp[cause] += 1
        elif not predicted and actual:
            fn += 1
            causes_fn[cause] += 1
        else:
            tn += 1

    total_checked = tp + fp + fn + tn
    recall = (tp / (tp + fn)) if (tp + fn) > 0 else None
    fpr = (fp / (fp + tn)) if (fp + tn) > 0 else None
    precision = (tp / (tp + fp)) if (tp + fp) > 0 else None
    f1 = (2 * precision * recall / (precision + recall)) if (precision is not None and recall is not None and (precision + recall) > 0) else None
    accuracy = ((tp + tn) / total_checked) if total_checked > 0 else None
    youden_j = (recall - fpr) if (recall is not None and fpr is not None) else None
    return {
        "total_checked": total_checked,
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "recall": round(recall, 4) if recall is not None else None,
        "fpr": round(fpr, 4) if fpr is not None else None,
        "precision": round(precision, 4) if precision is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
        "accuracy": round(accuracy, 4) if accuracy is not None else None,
        "youden_j": round(youden_j, 4) if youden_j is not None else None,
        "causes_tp": dict(causes_tp),
        "causes_fp": dict(causes_fp),
        "causes_fn": dict(causes_fn),
    }


def evaluate_field_verification(
    field_csv: Path,
    out_json: Path,
    tune_thresholds: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Đọc data/field_verification.csv và xuất báo cáo đánh giá + bảng quét ngưỡng."""
    if not field_csv.exists():
        res = {
            "status": "WAITING_FIELD_DATA",
            "total_rows": 0,
            "verified_rows": 0,
            "pending_rows": 0,
            "confusion": compute_confusion([]),
            "threshold_sweep": [],
            "note": "Chưa có file field_verification.csv — hãy chạy `detect` trước rồi đi kiểm chứng thực địa.",
        }
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        return res

    with open(field_csv, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    verified = [r for r in rows if _norm_label(r.get("actual_status", "")) is not None]
    pending = len(rows) - len(verified)
    conf = compute_confusion(verified)

    # Tách tập tune và eval nếu người dùng đánh dấu cột split
    tune_rows = [r for r in verified if (r.get("split") or "").strip().lower() == "tune"]
    eval_rows = [r for r in verified if (r.get("split") or "").strip().lower() != "tune"]
    sweep_source = tune_rows if tune_rows else verified
    split_warning = (
        "Đang đánh giá quét ngưỡng trên tập split='tune' độc lập."
        if tune_rows
        else "Chưa tách riêng tập 'tune' và 'eval' — lưu ý không dùng cùng 1 tập vừa chọn ngưỡng vừa công bố kết quả cuối."
    )

    sweep: List[Dict[str, Any]] = []
    for thr in (tune_thresholds or [-0.8, -1.0, -1.2, -1.5, -1.8, -2.0]):
        c_thr = compute_confusion(sweep_source, z_threshold=thr)
        sweep.append({
            "z_threshold": thr,
            "TP": c_thr["TP"],
            "FP": c_thr["FP"],
            "FN": c_thr["FN"],
            "TN": c_thr["TN"],
            "recall": c_thr["recall"],
            "fpr": c_thr["fpr"],
            "precision": c_thr["precision"],
            "f1": c_thr["f1"],
            "accuracy": c_thr["accuracy"],
            "youden_j": c_thr["youden_j"],
        })

    status = "EVALUATED" if verified else "PENDING_FIELD_CHECK"
    res = {
        "status": status,
        "total_rows": len(rows),
        "verified_rows": len(verified),
        "pending_rows": pending,
        "confusion": conf,
        "eval_split_count": len(eval_rows),
        "tune_split_count": len(tune_rows),
        "split_note": split_warning,
        "threshold_sweep": sweep,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res
