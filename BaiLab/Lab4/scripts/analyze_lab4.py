from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


GROUP_A = "ngung_tuoi"
GROUP_B = "doi_chung"

SATURATION_COLUMNS = [
    "white_over80_red",
    "white_over80_green",
    "white_over80_nir",
]

REQUIRED_COLUMNS = [
    "image",
    "date",
    "session",
    "unit_id",
    "group",
    "plant_red_mean",
    "plant_nir_mean",
    "white_red_mean",
    "white_nir_mean",
    "dark_red_mean",
    "dark_nir_mean",
    *SATURATION_COLUMNS,
]

NUMERIC_COLUMNS = [
    "plant_red_mean",
    "plant_nir_mean",
    "white_red_mean",
    "white_nir_mean",
    "dark_red_mean",
    "dark_nir_mean",
    *SATURATION_COLUMNS,
]


def analyze(input_csv: Path, output_dir: Path) -> None:
    data = pd.read_csv(input_csv)

    missing = [column for column in REQUIRED_COLUMNS if column not in data.columns]
    if missing:
        raise ValueError(f"CSV thiếu các cột: {', '.join(missing)}")

    if data.empty:
        raise ValueError("CSV không có dòng dữ liệu.")

    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    if data["date"].isna().any():
        bad_rows = (data.index[data["date"].isna()] + 2).tolist()
        raise ValueError(f"Ngày không hợp lệ ở dòng CSV: {bad_rows}")

    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
        if data[column].isna().any():
            bad_rows = (data.index[data[column].isna()] + 2).tolist()
            raise ValueError(f"Cột {column} có giá trị trống/không phải số ở dòng: {bad_rows}")

    for column in SATURATION_COLUMNS:
        invalid = ~data[column].between(0, 1)
        if invalid.any():
            raise ValueError(
                f"{column} phải là tỷ lệ từ 0 đến 1, "
                f"ví dụ 0.025 tương đương 2.5%."
            )

    data["group"] = data["group"].astype(str).str.strip()
    expected_groups = {GROUP_A, GROUP_B}
    found_groups = set(data["group"])
    if not expected_groups.issubset(found_groups):
        raise ValueError(
            f"Cần có group={GROUP_A!r} và group={GROUP_B!r}; "
            f"hiện có: {sorted(found_groups)}"
        )

    # Tỷ lệ pixel trong ROI tấm trắng đạt ngưỡng 80% mức tối đa.
    # Mỗi giá trị đầu vào là tỷ lệ 0..1; đổi sang phần trăm để xuất báo cáo.
    saturation = (
        data.groupby(["image", "date", "session"], as_index=False)[SATURATION_COLUMNS]
        .max()
    )
    for column in SATURATION_COLUMNS:
        saturation[column] = saturation[column] * 100

    saturation["white_over80_max_percent"] = saturation[
        SATURATION_COLUMNS
    ].max(axis=1)

    output_dir.mkdir(parents=True, exist_ok=True)
    saturation.to_csv(
        output_dir / "white_saturation_by_image.csv",
        index=False,
        date_format="%Y-%m-%d",
    )

    by_session = saturation.groupby(["date", "session"], as_index=False).agg(
        images=("image", "nunique"), max_over80_pct=("white_over80_max_percent", "max")
    )
    by_session.to_csv(output_dir / "white_qc_by_session.csv", index=False)
    if data[["image", "session"]].isna().any().any() or saturation["white_over80_max_percent"].gt(0).any():
        raise ValueError("Thiếu phiên/ảnh hoặc tấm trắng có DN ≥80%. Xem white_saturation_by_image.csv.")

    # Chuẩn hóa tín hiệu cây theo tấm trắng sau khi trừ mức tối.
    red_reference = data["white_red_mean"] - data["dark_red_mean"]
    nir_reference = data["white_nir_mean"] - data["dark_nir_mean"]

    invalid_reference = (red_reference <= 0) | (nir_reference <= 0)
    if invalid_reference.any():
        images = sorted(data.loc[invalid_reference, "image"].unique())
        raise ValueError(
            "Tấm trắng sau khi trừ mức tối phải lớn hơn 0 ở cả Red và NIR. "
            f"Kiểm tra các ảnh: {', '.join(images)}"
        )

    data["red_relative"] = (
        data["plant_red_mean"] - data["dark_red_mean"]
    ) / red_reference

    data["nir_relative"] = (
        data["plant_nir_mean"] - data["dark_nir_mean"]
    ) / nir_reference

    denominator = data["nir_relative"] + data["red_relative"]
    valid_signal = (
        (data["red_relative"] >= 0)
        & (data["nir_relative"] >= 0)
        & (denominator > 0)
    )

    data["ndvi_relative"] = float("nan")
    data.loc[valid_signal, "ndvi_relative"] = (
        data.loc[valid_signal, "nir_relative"]
        - data.loc[valid_signal, "red_relative"]
    ) / denominator[valid_signal]

    data["ndvi_status"] = "invalid_signal"
    data.loc[valid_signal, "ndvi_status"] = "valid"

    per_roi = data[
        [
            "image",
            "date",
            "session",
            "unit_id",
            "group",
            "red_relative",
            "nir_relative",
            "ndvi_relative",
            "ndvi_status",
        ]
    ]
    per_roi.to_csv(
        output_dir / "ndvi_by_roi.csv",
        index=False,
        date_format="%Y-%m-%d",
    )

    usable = data.loc[data["ndvi_status"] == "valid"]
    daily = (
        usable.groupby(["date", "group"])["ndvi_relative"]
        .agg(ndvi_mean="mean", ndvi_sd="std", n_rois="count")
        .reset_index()
    )

    daily.to_csv(
        output_dir / "ndvi_by_day_and_group.csv",
        index=False,
        date_format="%Y-%m-%d",
    )

    wide = daily.pivot(index="date", columns="group", values="ndvi_mean")
    missing_groups = expected_groups - set(wide.columns)
    if missing_groups:
        raise ValueError(
            f"Không có NDVI hợp lệ cho nhóm: {', '.join(sorted(missing_groups))}"
        )

    if wide[[GROUP_A, GROUP_B]].isna().any().any() or len(wide) != data["date"].nunique():
        raise ValueError("Thiếu nhóm có NDVI hợp lệ theo ngày. Không nội suy.")
    difference = (wide[GROUP_A] - wide[GROUP_B]).rename(
        "ndvi_difference_A_minus_B"
    )
    difference.to_frame().to_csv(
        output_dir / "ndvi_difference_by_day.csv",
        date_format="%Y-%m-%d",
    )

    fig, (ax_ndvi, ax_difference) = plt.subplots(
        2, 1, figsize=(10, 8), sharex=True
    )

    for group in (GROUP_A, GROUP_B):
        rows = daily.loc[daily["group"] == group].sort_values("date")
        ax_ndvi.errorbar(
            rows["date"],
            rows["ndvi_mean"],
            yerr=rows["ndvi_sd"].fillna(0),
            marker="o",
            capsize=3,
            label=group,
        )

    ax_ndvi.set_title("NDVI tương đối theo ngày")
    ax_ndvi.set_ylabel("NDVI tương đối")
    ax_ndvi.grid(True, alpha=0.3)
    ax_ndvi.legend()

    difference = difference.sort_index()
    ax_difference.axhline(0, color="gray", linewidth=1)
    ax_difference.plot(
        difference.index,
        difference.values,
        marker="o",
        color="purple",
    )
    ax_difference.set_title(f"Hiệu số {GROUP_A} - {GROUP_B}")
    ax_difference.set_ylabel("Chênh lệch NDVI")
    ax_difference.set_xlabel("Ngày")
    ax_difference.grid(True, alpha=0.3)

    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(output_dir / "lab4_ndvi.png", dpi=160)
    plt.close(fig)

    print(f"Đã ghi kết quả vào: {output_dir.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tổng hợp QC tấm trắng và NDVI tương đối Lab 4."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("BaiLab/Lab4/roi_measurements.csv"),
        help="CSV số đo do bước RAW/ROI tạo ra.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("BaiLab/Lab4/output"),
        help="Thư mục lưu CSV và biểu đồ.",
    )
    args = parser.parse_args()
    analyze(args.input, args.output)


if __name__ == "__main__":
    main()