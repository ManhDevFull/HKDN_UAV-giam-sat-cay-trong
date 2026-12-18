"""Interactive ROI picker for Lab 4 (Group A) supporting multiple frame clusters.

Features:
- Discovers captures in ``--raw-dir`` (1 RAW+JPG pair = 1 capture; reuses ``lab4_io``).
- Displays a RAW-derived preview by default (JPG is reference/toggle only via key ``j``).
- Saves full-resolution sensor ROI coordinates ``[x0, y0, x1, y1]`` grouped by frame cluster
  into ``roi_clusters.json`` so handheld framing shifts across days or pot swaps are supported.
- Can also export ``captures_manifest.csv`` (``--init-manifest``) for reviewing/editing
  ``date``, ``session``, ``cluster_id``, and ``dark_file`` per capture.

Never modifies or overwrites original RAW/JPG files.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lab4_io import (  # noqa: E402
    DEFAULT_BAND_TO_CFA,
    DEFAULT_CFA_PATTERN,
    CaptureRecord,
    apply_manifest_overrides,
    build_raw_preview,
    decode_raw_checked,
    discover_captures,
    discover_dark_frames,
    load_manifest_overrides,
    match_dark_frames,
    save_roi_overlay,
)

VALID_GROUPS = ("ngung_tuoi", "doi_chung")
DEFAULT_UNITS_SPEC = [
    "ngung_tuoi:group_ngung_tuoi",
    "doi_chung:group_doi_chung",
]


def parse_units_spec(specs: list[str]) -> list[dict[str, Any]]:
    """Parse CLI ``--units`` specs like ``ngung_tuoi:NT1,NT2 doi_chung:DC1,DC2``.

    Returns list of ``{"unit_id": ..., "group": ..., "boxes": []}``.
    """
    units: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in specs:
        if ":" not in item:
            raise ValueError(
                f"Định dạng --units không hợp lệ ({item!r}). Dùng dạng '<group>:<id1>,<id2>', "
                f"vd: ngung_tuoi:NT1,NT2 hoặc ngung_tuoi:group_ngung_tuoi"
            )
        group, ids_str = item.split(":", 1)
        group = group.strip()
        if group not in VALID_GROUPS:
            raise ValueError(f"group phải thuộc {VALID_GROUPS}, nhận: {group!r}")
        for raw_id in ids_str.split(","):
            uid = raw_id.strip()
            if not uid:
                continue
            if uid in seen_ids:
                raise ValueError(f"Trùng unit_id: {uid!r}")
            seen_ids.add(uid)
            units.append({"unit_id": uid, "group": group, "boxes": []})
    if not units:
        raise ValueError("Phải có ít nhất 1 unit_id cho ROI cây.")
    return units


def load_or_init_config(
    config_path: Path,
    *,
    cfa_pattern: str = DEFAULT_CFA_PATTERN,
    bit_depth: int | None = None,
    max_dn: float | None = None,
    raw_width: int = 4000,
    raw_height: int = 3000,
) -> dict[str, Any]:
    if config_path.exists():
        return json.loads(config_path.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "lab": "Lab 4 - Group A ROI Clusters",
        "coordinate_space": "full_sensor_pixels_[x0,y0,x1,y1]",
        "unit_id_convention": (
            "Neu chua tach tung chau, dung group_ngung_tuoi va group_doi_chung; "
            "neu tach tung chau, dat ma chau cu the nhu NT1..NT3, DC1..DC3."
        ),
        "camera": {
            "cfa_pattern": cfa_pattern,
            "band_to_cfa": dict(DEFAULT_BAND_TO_CFA),
            "raw_width": raw_width,
            "raw_height": raw_height,
            "bit_depth": bit_depth,
            "max_dn": max_dn,
            "saturation_threshold_fraction": 0.80,
            "note": (
                "Neu max_dn = null, extract_roi_measurements.py se doc tu metadata decoder RAW "
                "(vd 12-bit -> 4095) va ghi ro nguon trong bao cao QC."
            ),
        },
        "clusters": {},
    }


def write_captures_manifest(
    captures: list[CaptureRecord],
    dark_records: list[CaptureRecord],
    out_path: Path,
    *,
    dark_dir: Path | None = None,
    default_cluster: str = "cluster_01",
) -> None:
    """Export discovered captures to CSV so Group A can review/assign cluster_id, date, session, dark_file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "capture_id",
        "raw_file",
        "jpg_file",
        "pair_status",
        "date",
        "date_source",
        "session",
        "session_source",
        "cluster_id",
        "dark_file",
        "dark_match_status",
        "exif_iso",
        "exif_exposure_s",
        "exif_model",
        "exclude",
        "notes",
    ]
    rows: list[dict[str, Any]] = []
    for cap in captures:
        d_status, d_paths = match_dark_frames(cap, dark_records, dark_dir=dark_dir)
        dark_rel = ""
        if d_paths:
            if dark_dir is not None:
                try:
                    dark_rel = ";".join(str(p.relative_to(dark_dir)).replace("\\", "/") for p in d_paths)
                except ValueError:
                    dark_rel = ";".join(str(p) for p in d_paths)
            else:
                dark_rel = ";".join(p.name for p in d_paths)
        rows.append(
            {
                "capture_id": cap.capture_id,
                "raw_file": cap.raw_path.name if cap.raw_path else "",
                "jpg_file": cap.jpg_path.name if cap.jpg_path else "",
                "pair_status": cap.pair_status,
                "date": cap.date or "",
                "date_source": cap.date_source,
                "session": cap.session or "",
                "session_source": cap.session_source,
                "cluster_id": default_cluster,
                "dark_file": dark_rel,
                "dark_match_status": d_status,
                "exif_iso": "" if cap.exif_iso is None else cap.exif_iso,
                "exif_exposure_s": "" if cap.exif_exposure_s is None else cap.exif_exposure_s,
                "exif_model": cap.exif_model or "",
                "exclude": "",
                "notes": "; ".join(cap.warnings),
            }
        )
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _select_capture(
    captures: list[CaptureRecord],
    *,
    image_query: str | None,
    index: int,
) -> CaptureRecord:
    if not captures:
        raise RuntimeError("Không tìm thấy ảnh nào trong --raw-dir.")
    if image_query:
        q = image_query.strip().lower()
        for cap in captures:
            candidates = {cap.capture_id.lower()}
            if cap.raw_path:
                candidates.add(cap.raw_path.name.lower())
                candidates.add(cap.raw_path.stem.lower())
            if cap.jpg_path:
                candidates.add(cap.jpg_path.name.lower())
                candidates.add(cap.jpg_path.stem.lower())
            if q in candidates:
                return cap
        raise ValueError(f"Không tìm thấy ảnh khớp '{image_query}' trong danh sách {len(captures)} lần chụp.")
    if not (0 <= index < len(captures)):
        raise IndexError(f"--index={index} nằm ngoài phạm vi 0..{len(captures) - 1}.")
    return captures[index]


def _load_preview_images(
    capture: CaptureRecord,
    *,
    raw_width: int,
    raw_height: int,
    prefer_source: str,
) -> tuple[np.ndarray, np.ndarray | None, tuple[int, int], dict[str, Any]]:
    """Load RAW preview (preferred) and optional paired JPG preview for visual reference.

    Returns ``(primary_preview, alt_preview, full_shape_hw, raw_meta)``.
    """
    raw_preview: np.ndarray | None = None
    jpg_preview: np.ndarray | None = None
    full_shape: tuple[int, int] | None = None
    raw_meta: dict[str, Any] = {}

    if capture.raw_path is not None and capture.raw_path.exists():
        mosaic, raw_meta = decode_raw_checked(
            capture.raw_path, width=raw_width, height=raw_height
        )
        full_shape = (int(mosaic.shape[0]), int(mosaic.shape[1]))
        wl = float(raw_meta.get("white_level") or 4095.0)
        raw_preview = build_raw_preview(mosaic, white_level=wl)

    if capture.jpg_path is not None and capture.jpg_path.exists():
        with Image.open(capture.jpg_path) as im:
            rgb = im.convert("RGB")
            if raw_preview is not None:
                # Resize JPG reference to match half-res RAW preview canvas so boxes align 1:1
                rgb = rgb.resize((raw_preview.shape[1], raw_preview.shape[0]), Image.BILINEAR)
            else:
                full_shape = (rgb.height, rgb.width)
            jpg_preview = np.asarray(rgb, dtype=np.uint8)

    if full_shape is None:
        raise RuntimeError(f"Không đọc được cả RAW lẫn JPG cho capture '{capture.capture_id}'.")

    if prefer_source == "jpg" and jpg_preview is not None:
        return jpg_preview, raw_preview, full_shape, raw_meta
    if raw_preview is not None:
        return raw_preview, jpg_preview, full_shape, raw_meta
    assert jpg_preview is not None
    print(
        f"[CẢNH BÁO] Capture '{capture.capture_id}' không có RAW — đang hiển thị JPG chỉ để tham khảo.",
        file=sys.stderr,
    )
    return jpg_preview, None, full_shape, raw_meta


def run_interactive_picker(
    capture: CaptureRecord,
    cluster_id: str,
    units_template: list[dict[str, Any]],
    *,
    existing_cluster: dict[str, Any] | None,
    raw_width: int,
    raw_height: int,
    prefer_source: str,
) -> tuple[list[list[int]], list[dict[str, Any]], np.ndarray, tuple[int, int], dict[str, Any]]:
    """Launch matplotlib RectangleSelector to draw white_target and plant unit ROIs."""
    import matplotlib.patches as mpatches
    import matplotlib.pyplot as plt
    from matplotlib.widgets import RectangleSelector

    primary_img, alt_img, full_shape, raw_meta = _load_preview_images(
        capture,
        raw_width=raw_width,
        raw_height=raw_height,
        prefer_source=prefer_source,
    )
    full_h, full_w = full_shape
    pv_h, pv_w = primary_img.shape[:2]
    scale_x = full_w / float(pv_w)
    scale_y = full_h / float(pv_h)

    # Build target list: index 0 is white_target, indices 1..N are plant units
    targets: list[dict[str, Any]] = [
        {
            "key": "white_target",
            "label": "white_target (tấm trắng)",
            "group": "reference",
            "color": "#FFD600",
            "boxes": list(existing_cluster.get("white_target", [])) if existing_cluster else [],
        }
    ]
    existing_units = {
        u["unit_id"]: list(u.get("boxes", []))
        for u in (existing_cluster.get("units", []) if existing_cluster else [])
    }
    for u in units_template:
        uid = u["unit_id"]
        grp = u["group"]
        targets.append(
            {
                "key": uid,
                "label": f"{uid} [{grp}]",
                "group": grp,
                "color": "#FF5252" if grp == "ngung_tuoi" else "#40C4FF",
                "boxes": list(existing_units.get(uid, [])),
            }
        )

    state: dict[str, Any] = {
        "idx": 0,
        "pending_box": None,  # full-res [x0, y0, x1, y1]
        "showing_alt": False,
        "saved": False,
    }

    fig, ax = plt.subplots(figsize=(12, 8))
    im_artist = ax.imshow(primary_img)
    patches_drawn: list[Any] = []
    texts_drawn: list[Any] = []

    def _redraw() -> None:
        nonlocal patches_drawn, texts_drawn
        for p in patches_drawn:
            p.remove()
        for t in texts_drawn:
            t.remove()
        patches_drawn = []
        texts_drawn = []

        for t_idx, target in enumerate(targets):
            lw = 2.5 if t_idx == state["idx"] else 1.5
            for b_idx, box in enumerate(target["boxes"]):
                x0, y0, x1, y1 = box
                rx0, ry0 = x0 / scale_x, y0 / scale_y
                rw, rh = (x1 - x0) / scale_x, (y1 - y0) / scale_y
                rect = mpatches.Rectangle(
                    (rx0, ry0),
                    rw,
                    rh,
                    linewidth=lw,
                    edgecolor=target["color"],
                    facecolor="none",
                )
                ax.add_patch(rect)
                patches_drawn.append(rect)
                txt = ax.text(
                    rx0 + 3,
                    max(10, ry0 - 6),
                    f"{target['key']}#{b_idx + 1}",
                    color=target["color"],
                    fontsize=8,
                    weight="bold",
                    bbox=dict(facecolor="black", alpha=0.5, pad=1, edgecolor="none"),
                )
                texts_drawn.append(txt)

        cur = targets[state["idx"]]
        src_name = (
            ("JPG-ref" if prefer_source == "raw" else "RAW")
            if state["showing_alt"]
            else ("RAW" if prefer_source == "raw" else "JPG-ref")
        )
        pending_str = f" | Đang chọn: {state['pending_box']} (nhấn Enter/a để thêm)" if state["pending_box"] else ""
        ax.set_title(
            f"Cluster: {cluster_id} | Ảnh: {capture.capture_id} [{src_name}] | "
            f"Mục tiêu ({state['idx'] + 1}/{len(targets)}): {cur['label']} ({len(cur['boxes'])} hộp){pending_str}\n"
            "Kéo chuột chọn hộp | [Enter/a] Thêm hộp | [n/p] Đổi mục tiêu | [u] Hoàn tác | [c] Xóa mục tiêu | [j] Đổi RAW/JPG | [s] Lưu & thoát",
            fontsize=9,
        )
        fig.canvas.draw_idle()

    def _on_select(eclick: Any, erelease: Any) -> None:
        if eclick.xdata is None or erelease.xdata is None:
            return
        x0 = int(round(min(eclick.xdata, erelease.xdata) * scale_x))
        x1 = int(round(max(eclick.xdata, erelease.xdata) * scale_x))
        y0 = int(round(min(eclick.ydata, erelease.ydata) * scale_y))
        y1 = int(round(max(eclick.ydata, erelease.ydata) * scale_y))
        # Align to even sensor coordinates so Bayer 2x2 blocks stay clean
        x0 = max(0, (x0 // 2) * 2)
        y0 = max(0, (y0 // 2) * 2)
        x1 = min(full_w, max(x0 + 2, ((x1 + 1) // 2) * 2))
        y1 = min(full_h, max(y0 + 2, ((y1 + 1) // 2) * 2))
        state["pending_box"] = [x0, y0, x1, y1]
        _redraw()

    selector = RectangleSelector(  # noqa: F841 (must keep reference alive)
        ax,
        _on_select,
        useblit=True,
        button=[1],
        minspanx=4,
        minspany=4,
        spancoords="pixels",
        interactive=True,
    )

    def _on_key(event: Any) -> None:
        key = (event.key or "").lower()
        cur = targets[state["idx"]]
        if key in ("enter", "a"):
            if state["pending_box"] is not None:
                cur["boxes"].append(state["pending_box"])
                print(f"  + Đã thêm hộp {state['pending_box']} cho {cur['label']}")
                state["pending_box"] = None
                _redraw()
        elif key == "n":
            if state["pending_box"] is not None:
                cur["boxes"].append(state["pending_box"])
                print(f"  + Đã thêm hộp {state['pending_box']} cho {cur['label']}")
                state["pending_box"] = None
            state["idx"] = (state["idx"] + 1) % len(targets)
            _redraw()
        elif key == "p":
            state["idx"] = (state["idx"] - 1) % len(targets)
            _redraw()
        elif key == "u":
            if cur["boxes"]:
                removed = cur["boxes"].pop()
                print(f"  - Hoàn tác hộp {removed} khỏi {cur['label']}")
            state["pending_box"] = None
            _redraw()
        elif key == "c":
            cur["boxes"].clear()
            state["pending_box"] = None
            print(f"  - Đã xóa toàn bộ hộp của {cur['label']}")
            _redraw()
        elif key == "j":
            if alt_img is not None:
                state["showing_alt"] = not state["showing_alt"]
                im_artist.set_data(alt_img if state["showing_alt"] else primary_img)
                _redraw()
            else:
                print("  [Thông báo] Ảnh này không có ảnh cặp RAW/JPG để chuyển đổi.")
        elif key == "s":
            if state["pending_box"] is not None:
                cur["boxes"].append(state["pending_box"])
                state["pending_box"] = None
            state["saved"] = True
            plt.close(fig)

    fig.canvas.mpl_connect("key_press_event", _on_key)
    _redraw()
    print(f"\n[ROI Picker] Đang mở ảnh đại diện '{capture.capture_id}' cho cụm '{cluster_id}'.")
    print("  Hướng dẫn: Kéo chuột chọn vùng -> nhấn Enter/a để xác nhận -> nhấn n sang mục tiêu tiếp -> nhấn s để lưu.")
    plt.show()

    white_boxes = targets[0]["boxes"]
    units_out = [
        {"unit_id": t["key"], "group": t["group"], "boxes": t["boxes"]}
        for t in targets[1:]
    ]
    return white_boxes, units_out, primary_img, full_shape, raw_meta


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Nhóm A Lab 4 — Công cụ chọn & lưu tọa độ ROI theo cụm khung hình (ưu tiên RAW)."
    )
    parser.add_argument("--raw-dir", required=True, type=Path, help="Thư mục chứa ảnh RAW + JPG Lab 4 (vd: ../AgriScan-Data/lab-04/raw)")
    parser.add_argument("--dark-dir", type=Path, default=None, help="Thư mục chứa dark frame theo ngày/phiên (vd: ../AgriScan-Data/lab-04/dark)")
    parser.add_argument("--out-dir", required=True, type=Path, help="Thư mục lưu roi_clusters.json, manifest và ảnh xem trước ROI (vd: ../AgriScan-Data/lab-04/logs)")
    parser.add_argument("--config", type=Path, default=None, help="Đường dẫn file roi_clusters.json (mặc định: <out-dir>/roi_clusters.json)")
    parser.add_argument("--manifest", type=Path, default=None, help="File CSV manifest tùy chọn để ghi đè date/session")
    parser.add_argument("--cluster", default="cluster_01", help="Tên cụm khung hình (vd: cluster_01, day1_am, after_swap)")
    parser.add_argument("--image", default=None, help="Tên file hoặc capture_id ảnh đại diện cho cụm (mặc định lấy theo --index)")
    parser.add_argument("--index", type=int, default=0, help="Chỉ số ảnh đại diện trong danh sách ảnh tìm thấy (mặc định: 0)")
    parser.add_argument("--assign-dates", nargs="*", default=None, help="Gán tự động cụm này cho các ngày YYYY-MM-DD (vd: 2026-12-10 2026-12-11)")
    parser.add_argument("--assign-images", nargs="*", default=None, help="Gán tường minh danh sách capture_id cho cụm này")
    parser.add_argument(
        "--units",
        nargs="+",
        default=DEFAULT_UNITS_SPEC,
        help="Danh sách nhóm và unit_id, vd: ngung_tuoi:NT1,NT2,NT3 doi_chung:DC1,DC2,DC3 (mặc định gộp theo 2 nhóm)",
    )
    parser.add_argument("--preview-source", choices=("raw", "jpg"), default="raw", help="Ảnh hiển thị mặc định khi vẽ ROI (ưu tiên raw; jpg chỉ để đối chiếu)")
    parser.add_argument("--cfa-pattern", default=DEFAULT_CFA_PATTERN, help="Mẫu Bayer CFA (mặc định: RGGB)")
    parser.add_argument("--raw-width", type=int, default=4000, help="Chiều rộng cảm biến RAW (mặc định: 4000)")
    parser.add_argument("--raw-height", type=int, default=3000, help="Chiều cao cảm biến RAW (mặc định: 3000)")
    parser.add_argument("--max-delta-seconds", type=float, default=3.0, help="Độ lệch tối đa (giây) khi ghép cặp RAW+JPG kiểu Survey3")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số lần chụp đầu tiên (dùng để thử nhanh 3–5 ảnh mẫu)")
    parser.add_argument("--list-captures", action="store_true", help="Chỉ liệt kê danh sách các lần chụp (1 cặp RAW+JPG = 1 lần chụp) rồi thoát")
    parser.add_argument("--init-manifest", action="store_true", help="Xuất file captures_manifest.csv vào --out-dir để kiểm tra/chỉnh sửa date/session/cluster rồi thoát")
    parser.add_argument("--init-template", action="store_true", help="Tạo khung roi_clusters.json mẫu không cần mở cửa sổ GUI (dùng cho môi trường headless)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    config_path = args.config or (args.out_dir / "roi_clusters.json")

    captures = discover_captures(args.raw_dir, max_delta_seconds=args.max_delta_seconds)
    overrides = load_manifest_overrides(args.manifest)
    captures = apply_manifest_overrides(captures, overrides)
    if args.limit is not None:
        captures = captures[: args.limit]

    dark_records = discover_dark_frames(args.dark_dir, max_delta_seconds=args.max_delta_seconds)

    print(f"Tìm thấy {len(captures)} lần chụp trong {args.raw_dir} (1 cặp RAW+JPG = 1 lần chụp).")
    if args.dark_dir is not None:
        n_dark_raw = sum(1 for d in dark_records if d.raw_path is not None)
        print(f"Tìm thấy {n_dark_raw} dark frame RAW trong {args.dark_dir}.")

    if args.list_captures or args.init_manifest:
        for i, cap in enumerate(captures):
            d_status, _ = match_dark_frames(cap, dark_records, dark_dir=args.dark_dir)
            print(
                f"  [{i:02d}] {cap.capture_id:32s} | date={str(cap.date):10s} | "
                f"session={str(cap.session):6s} | pair={cap.pair_status:17s} | dark={d_status}"
            )
        if args.init_manifest:
            manifest_out = args.out_dir / "captures_manifest.csv"
            write_captures_manifest(
                captures,
                dark_records,
                manifest_out,
                dark_dir=args.dark_dir,
                default_cluster=args.cluster,
            )
            print(f"\nĐã xuất manifest kiểm tra tại: {manifest_out.resolve()}")
        return 0

    units_template = parse_units_spec(args.units)
    cfg = load_or_init_config(
        config_path,
        cfa_pattern=args.cfa_pattern,
        raw_width=args.raw_width,
        raw_height=args.raw_height,
    )
    rep = _select_capture(captures, image_query=args.image, index=args.index)

    if args.init_template:
        cfg["clusters"][args.cluster] = {
            "representative_image": rep.capture_id,
            "representative_raw": rep.raw_path.name if rep.raw_path else None,
            "assigned_images": args.assign_images or [c.capture_id for c in captures],
            "match_dates": args.assign_dates or [],
            "white_target": [],
            "units": units_template,
            "note": "Dien toa do [x0, y0, x1, y1] theo do phan giai goc cam bien (vd 4000x3000) hoac chay lai roi_picker.py khong co --init-template.",
        }
        config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Đã tạo template ROI cụm '{args.cluster}' tại: {config_path.resolve()}")
        return 0

    existing_cluster = cfg.get("clusters", {}).get(args.cluster)
    white_boxes, units_out, preview_img, full_shape, raw_meta = run_interactive_picker(
        rep,
        args.cluster,
        units_template,
        existing_cluster=existing_cluster,
        raw_width=args.raw_width,
        raw_height=args.raw_height,
        prefer_source=args.preview_source,
    )

    if raw_meta:
        cfg["camera"]["raw_width"] = int(raw_meta.get("width", full_shape[1]))
        cfg["camera"]["raw_height"] = int(raw_meta.get("height", full_shape[0]))
        if raw_meta.get("bit_depth") is not None and cfg["camera"].get("bit_depth") is None:
            cfg["camera"]["bit_depth"] = int(raw_meta["bit_depth"])

    assigned_images = args.assign_images
    if assigned_images is None:
        if existing_cluster and existing_cluster.get("assigned_images"):
            assigned_images = list(existing_cluster["assigned_images"])
        elif not args.assign_dates:
            assigned_images = [rep.capture_id]
        else:
            assigned_images = []

    match_dates = args.assign_dates
    if match_dates is None:
        match_dates = list(existing_cluster.get("match_dates", [])) if existing_cluster else []

    cfg["clusters"][args.cluster] = {
        "representative_image": rep.capture_id,
        "representative_raw": rep.raw_path.name if rep.raw_path else None,
        "representative_jpg": rep.jpg_path.name if rep.jpg_path else None,
        "assigned_images": assigned_images,
        "match_dates": match_dates,
        "white_target": white_boxes,
        "units": units_out,
    }

    config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nĐã lưu cấu hình ROI cụm '{args.cluster}' vào: {config_path.resolve()}")

    overlay_path = args.out_dir / "roi_previews" / f"cluster_{args.cluster}_{rep.capture_id}.png"
    save_roi_overlay(
        preview_img,
        full_shape,
        white_boxes,
        units_out,
        overlay_path,
        title=f"Cluster {args.cluster} | {rep.capture_id}",
    )
    print(f"Đã lưu ảnh kiểm tra ROI tại: {overlay_path.resolve()}")

    missing_targets = []
    if not white_boxes:
        missing_targets.append("white_target")
    for u in units_out:
        if not u["boxes"]:
            missing_targets.append(u["unit_id"])
    if missing_targets:
        print(f"[CẢNH BÁO] Các mục tiêu chưa có hộp ROI nào: {', '.join(missing_targets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
