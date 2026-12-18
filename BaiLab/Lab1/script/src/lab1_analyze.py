import argparse, json, re, shutil, subprocess
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
from PIL import Image

RAW_EXTS={".raw",".dng",".nef",".cr2",".cr3",".arw",".orf",".rw2",".raf",".tif",".tiff"}
JPG_EXTS={".jpg",".jpeg"}
EFFECTIVE_MAX_DN=3947.0
THR_80_PCT=0.80*EFFECTIVE_MAX_DN  # 3157.6 DN (80% of 3947 DN effective ceiling)
THR_SAT_DN=3940.0                 # practical sensor clipping ceiling (~3947-3948 DN)

def parse_dms_to_deg(dms_str):
    if not dms_str or not isinstance(dms_str, str):
        return None
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*deg\s*(\d+(?:\.\d+)?)'\s*(\d+(?:\.\d+)?)\"\s*(\S?)\s*$", dms_str.strip())
    if not m:
        return None
    deg, mn, sec, ref = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
    val = deg + mn / 60.0 + sec / 3600.0
    if ref in ("S", "W"):
        val = -val
    return val

def check_gps_status(lat_str, lon_str):
    lat = parse_dms_to_deg(lat_str)
    lon = parse_dms_to_deg(lon_str)
    if lat is None or lon is None:
        return "THIEU_GPS"
    if abs(lon) < 1.0:
        return "LOI_GPS_KINH_DO_0"
    if abs(lat) < 1.0:
        return "LOI_GPS_VI_DO_0"
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        return "NGOAI_VUNG_VN"
    return "HOP_LE"

def stats(a, include_raw_qc=False):
    a=np.asarray(a)
    v=a[np.isfinite(a)] if np.issubdtype(a.dtype,np.number) else np.array([])
    d={"kich_thuoc_ma_tran":str(a.shape),"kieu_du_lieu":str(a.dtype)}
    if v.size:
        p99=float(np.percentile(v,99))
        d.update({"min":float(v.min()),"max":float(v.max()),"trung_binh":float(v.mean()),
                  "phan_vi_1":float(np.percentile(v,1)),"phan_vi_99":p99})
        if include_raw_qc:
            pct_80=float(np.mean(v>=THR_80_PCT)*100.0)
            pct_sat=float(np.mean(v>=THR_SAT_DN)*100.0)
            if p99>=THR_SAT_DN or pct_sat>=0.5:
                qc="CHAY_SANG"
            elif p99>=THR_80_PCT or pct_80>=1.0:
                qc="CANH_BAO_>80%"
            else:
                qc="OK"
            d.update({"ty_le_ge_80pct":round(pct_80,3),"ty_le_bao_hoa_pct":round(pct_sat,3),"trang_thai_phoi_sang":qc})
    return d

def channel_stats(a, is_raw_mosaic=False):
    a=np.asarray(a)
    ch_info={}
    ch_lines=[]
    if a.ndim==3:
        for c in range(a.shape[2]):
            sub=a[:,:,c]
            s=stats(sub)
            ch_info.update({f"kenh{c}_kich_thuoc":s["kich_thuoc_ma_tran"],
                            f"kenh{c}_min":s["min"],f"kenh{c}_max":s["max"],
                            f"kenh{c}_trung_binh":round(s["trung_binh"],2),
                            f"kenh{c}_phan_vi_1":s["phan_vi_1"],f"kenh{c}_phan_vi_99":s["phan_vi_99"]})
            ch_lines.append(f"Kênh {c} {sub.shape}: min={s['min']:.0f}, max={s['max']:.0f}, mean={s['trung_binh']:.2f}, P01={s['phan_vi_1']:.0f}, P99={s['phan_vi_99']:.0f}")
    elif a.ndim==2 and is_raw_mosaic:
        for by in range(2):
            for bx in range(2):
                sub=a[by::2,bx::2]
                s=stats(sub)
                tag=f"bayer{by}{bx}"
                ch_info.update({f"{tag}_kich_thuoc":s["kich_thuoc_ma_tran"],
                                f"{tag}_min":s["min"],f"{tag}_max":s["max"],
                                f"{tag}_trung_binh":round(s["trung_binh"],2),
                                f"{tag}_phan_vi_1":s["phan_vi_1"],f"{tag}_phan_vi_99":s["phan_vi_99"]})
                ch_lines.append(f"Mặt phẳng Bayer({by},{bx}) {sub.shape}: min={s['min']:.0f}, max={s['max']:.0f}, mean={s['trung_binh']:.2f}, P01={s['phan_vi_1']:.0f}, P99={s['phan_vi_99']:.0f}")
    return ch_info, ch_lines

def unpack_survey3_raw12(p, height=3000, width=4000):
    data=np.fromfile(p,dtype=np.uint8)
    expected_bytes=height*width*3//2
    if data.size!=expected_bytes:
        raise ValueError(f"Dung lượng RAW ({data.size} bytes) khác chuẩn Survey3 12-bit ({expected_bytes} bytes)")
    b0=data[0::3].astype(np.uint16)
    b1=data[1::3].astype(np.uint16)
    b2=data[2::3].astype(np.uint16)
    out=np.empty(height*width,dtype=np.uint16)
    out[0::2]=((b1&0x0F)<<8)|b0
    out[1::2]=(b2<<4)|(b1>>4)
    return out.reshape((height,width))

def read_raw(p):
    ext=p.suffix.lower()
    if ext in {".tif",".tiff"}:
        import tifffile
        return tifffile.imread(str(p)), "Đọc bằng tifffile; cần xác minh plane/kênh."
    if ext==".raw" and p.stat().st_size==18_000_000:
        return unpack_survey3_raw12(p), "Giải mã RAW 12-bit Survey3 (3000x4000); ma trận 2D mosaic, không tự động là Red/NIR."
    import rawpy
    with rawpy.imread(str(p)) as raw:
        return raw.raw_image_visible.copy(), "Đọc bằng rawpy; ma trận 2D không tự động là Red/NIR."

def exif_pil_fallback(p):
    try:
        from PIL.ExifTags import TAGS, GPSTAGS
        with Image.open(p) as im:
            ex=im._getexif() or {}
        d={TAGS.get(k,k):v for k,v in ex.items()}
        out={"SourceFile":str(p).replace("\\","/")}
        for k in ("DateTimeOriginal","CreateDate","DateTimeDigitized","ISOSpeedRatings","ExposureTime"):
            if k in d:
                val=d[k]
                if k=="ISOSpeedRatings": out["ISO"]=int(val)
                elif k=="DateTimeDigitized": out.setdefault("CreateDate",str(val))
                elif k=="ExposureTime":
                    from fractions import Fraction
                    f=Fraction(float(val)).limit_denominator(10000)
                    out["ExposureTime"]=f"{f.numerator}/{f.denominator}" if f.denominator!=1 else str(f.numerator)
                else: out[k]=str(val)
        gps=d.get("GPSInfo")
        if isinstance(gps,dict):
            g={GPSTAGS.get(k,k):v for k,v in gps.items()}
            def fmt_dms(dms,ref):
                deg,mn,sec=[float(x) for x in dms]
                clean_ref="".join(ch for ch in str(ref) if ord(ch)>=32).strip()
                return f"{int(deg)} deg {int(mn)}' {sec:.2f}\" {clean_ref}".strip()
            if "GPSLatitude" in g and "GPSLatitudeRef" in g:
                out["GPSLatitude"]=fmt_dms(g["GPSLatitude"],g["GPSLatitudeRef"])
            if "GPSLongitude" in g and "GPSLongitudeRef" in g:
                out["GPSLongitude"]=fmt_dms(g["GPSLongitude"],g["GPSLongitudeRef"])
        return out
    except Exception as e:
        return {"exif_error":str(e)}

def exif(p):
    exe=shutil.which("exiftool")
    if exe:
        args=[exe,"-json","-G","-a","-s","-Model","-ExposureMode","-FNumber",
              "-DateTimeOriginal","-CreateDate","-ISO","-ExposureTime",
              "-GPSLatitude","-GPSLongitude","-GPSAltitude",str(p)]
        try:
            r=subprocess.run(args,capture_output=True,text=True)
            if r.returncode==0 and r.stdout.strip():
                data=json.loads(r.stdout)[0]
                return {k.split(":")[-1]:v for k,v in data.items()}
        except OSError:
            pass
    return exif_pil_fallback(p)

def _pair_raw_jpg(raws, jpgs):
    """Ghép cặp file .RAW và .JPG: ưu tiên trùng tên gốc, sau đó ghép theo quy tắc Survey3 (+1 số thứ tự)."""
    import re
    rm = {p.stem.lower(): p for p in raws}
    jm = {p.stem.lower(): p for p in jpgs}
    pairs = []
    used_r, used_j = set(), set()

    # 1. Exact stem match
    for stem in sorted(set(rm) & set(jm)):
        pairs.append((stem, rm[stem], jm[stem]))
        used_r.add(stem)
        used_j.add(stem)

    # 2. Survey3 +1 sequence match (e.g. 2026_1216_083446_001.RAW <-> 2026_1216_083448_002.JPG)
    rem_r = [p for s, p in sorted(rm.items()) if s not in used_r]
    rem_j = [p for s, p in sorted(jm.items()) if s not in used_j]
    for rp in rem_r:
        m = re.match(r"(.+_)(\d{3})$", rp.stem)
        matched_jp = None
        if m:
            seq = int(m.group(2))
            date_prefix = rp.stem[:10]
            for jp in rem_j:
                if jp.stem.lower() in used_j:
                    continue
                m2 = re.match(r"(.+_)(\d{3})$", jp.stem)
                if m2 and jp.stem.startswith(date_prefix) and int(m2.group(2)) == seq + 1:
                    matched_jp = jp
                    break
        if matched_jp is not None:
            pairs.append((rp.stem.lower(), rp, matched_jp))
            used_r.add(rp.stem.lower())
            used_j.add(matched_jp.stem.lower())

    # 3. Remaining unpaired files
    for s, rp in sorted(rm.items()):
        if s not in used_r:
            pairs.append((s, rp, None))
    for s, jp in sorted(jm.items()):
        if s not in used_j:
            pairs.append((s, None, jp))
    return pairs


def analyze(label, rawdir, jpgdir, output, report_lines):
    raws=sorted(p for p in rawdir.rglob("*") if p.is_file() and p.suffix.lower() in RAW_EXTS) if rawdir.exists() else []
    jpgs=sorted(p for p in jpgdir.rglob("*") if p.is_file() and p.suffix.lower() in JPG_EXTS) if jpgdir.exists() else []
    rows=[]
    header_line=f"\n=== NHÓM ẢNH: {label} ({len(raws)} RAW, {len(jpgs)} JPG) ==="
    print(header_line)
    report_lines.append(header_line)
    if not raws and not jpgs:
        msg=f"   [Bỏ qua] Không có ảnh trong {rawdir} / {jpgdir}"
        print(msg)
        report_lines.append(msg)
        return pd.DataFrame()
    for stem, rp, jp in _pair_raw_jpg(raws, jpgs):
        row={"nhom_anh":label,"ma_anh":stem,
             "ten_raw":rp.name if rp else "","ten_jpg":jp.name if jp else "",
             "dung_luong_raw_byte":rp.stat().st_size if rp else "",
             "dung_luong_jpg_byte":jp.stat().st_size if jp else ""}
        if rp:
            try:
                a,note=read_raw(rp); row.update({"trang_thai_raw":"Đọc được","ghi_chu_raw":note})
                s=stats(a,include_raw_qc=True)
                row.update({"raw_"+k:v for k,v in s.items()})
                ch_info,ch_lines=channel_stats(a,is_raw_mosaic=True)
                row.update({"raw_"+k:v for k,v in ch_info.items()})
                msg=(f"[RAW] {rp.name} | Kích thước ma trận: {s['kich_thuoc_ma_tran']} | Kiểu: {s['kieu_du_lieu']} | "
                     f"Dải: [{s['min']:.0f}, {s['max']:.0f}] (mean={s['trung_binh']:.2f}, P99={s['phan_vi_99']:.0f}, "
                     f">=80%={s['ty_le_ge_80pct']:.2f}%, sat={s['ty_le_bao_hoa_pct']:.2f}%, QC={s['trang_thai_phoi_sang']})")
                print(msg)
                report_lines.append(msg)
                for cl in ch_lines:
                    print("   -",cl)
                    report_lines.append("   - "+cl)
            except Exception as e:
                row["trang_thai_raw"]="Không đọc được"
                row["ghi_chu_raw"]=f"{e}. Dùng MAPIR Camera Control/SDK đúng model nếu RAW Survey3 không tương thích rawpy."
        else: row["trang_thai_raw"]="Thiếu RAW"
        if jp:
            try:
                with Image.open(jp) as im:
                    im_arr=np.asarray(im)
                    row["trang_thai_jpg"]="Đọc được"; row["jpg_dinh_dang"]=im.format
                    row["jpg_che_do_mau"]=im.mode
                    js=stats(im_arr)
                    row.update({"jpg_"+k:v for k,v in js.items()})
                    jch_info,jch_lines=channel_stats(im_arr,is_raw_mosaic=False)
                    row.update({"jpg_"+k:v for k,v in jch_info.items()})
                    jmsg=f"[JPG] {jp.name} | Kích thước ma trận: {js['kich_thuoc_ma_tran']} | Kiểu: {js['kieu_du_lieu']} | Dải toàn ảnh: [{js['min']:.0f}, {js['max']:.0f}] (mean={js['trung_binh']:.2f})"
                    print(jmsg)
                    report_lines.append(jmsg)
                    for jcl in jch_lines:
                        print("   -",jcl)
                        report_lines.append("   - "+jcl)
            except Exception as e: row["trang_thai_jpg"]=f"Lỗi: {e}"
        else: row["trang_thai_jpg"]="Thiếu JPG"
        if rp and rp.suffix.lower() != ".raw":
            meta=exif(rp)
            if "exif_error" in meta and jp:
                meta=exif(jp)
        else:
            meta=exif(jp or rp)
        row.update({"exif_"+k:v for k,v in meta.items()})
        row["trang_thai_gps"]=check_gps_status(meta.get("GPSLatitude"),meta.get("GPSLongitude"))
        rows.append(row)
    df=pd.DataFrame(rows)
    df.to_csv(output,index=False,encoding="utf-8-sig")
    summary=f"=> Đã lưu CSV: {output}"
    print(summary)
    report_lines.append(summary)
    gps_bad=df[df["trang_thai_gps"]!="HOP_LE"]
    sat_bad=df[df["raw_trang_thai_phoi_sang"]=="CHAY_SANG"] if "raw_trang_thai_phoi_sang" in df.columns else pd.DataFrame()
    qc_line=(f"   [QC {label}] Tổng: {len(df)} ảnh | Cháy sáng (CHAY_SANG): {len(sat_bad)} | "
             f"Lỗi GPS: {len(gps_bad)}" + (f" ({', '.join(gps_bad['ma_anh'].tolist())})" if len(gps_bad) else ""))
    print(qc_line)
    report_lines.append(qc_line)
    if len(raws)!=len(jpgs): print("CẢNH BÁO: số RAW và JPG không bằng nhau; kiểm tra CSV.")
    return df

def main():
    ap=argparse.ArgumentParser(description="Phân tích ảnh Lab 1 (hỗ trợ cấu trúc data/Lan1 và data/Lan2)")
    ap.add_argument("--project",default=".")
    a=ap.parse_args(); p=Path(a.project).resolve()
    out=p/"results"; out.mkdir(parents=True,exist_ok=True)
    report_lines=[
        f"AgriScan Lab 1 | {datetime.now().isoformat(timespec='seconds')}",
        "Không tự suy luận/gán các kênh Red, Green, NIR từ ma trận RAW 2D mosaic."
    ]
    print("\n".join(report_lines))

    # Hỗ trợ cấu trúc gộp chung RAW+JPG trong single_shots/ và intervalometer/ (vẫn tương thích nếu có thư mục con raw/jpg)
    lan1_dir = p / "data" / "Lan1"
    if not lan1_dir.exists():
        lan1_dir = p / "data"

    analyze("10_anh_single_shots_Lan1", lan1_dir / "single_shots", lan1_dir / "single_shots", out / "ket_qua_single_shots.csv", report_lines)
    analyze("20_anh_intervalometer_Lan1", lan1_dir / "intervalometer", lan1_dir / "intervalometer", out / "ket_qua_20_anh.csv", report_lines)

    lan2_dir = p / "data" / "Lan2"
    if lan2_dir.exists():
        l2_frames = []
        # Lần 2 chỉ chụp ảnh đơn (single_shots) theo từng mức shutter: data/Lan2/<shutter>/single_shots/ (gộp chung RAW+JPG)
        shutter_dirs = sorted(
            d for d in lan2_dir.iterdir()
            if d.is_dir() and d.name not in ("single_shots", "intervalometer")
        )
        if shutter_dirs:
            for sh_dir in shutter_dirs:
                ss_dir = sh_dir / "single_shots"
                df_part = analyze(
                    f"Lan2_{sh_dir.name}_single_shots",
                    ss_dir,
                    ss_dir,
                    out / f"ket_qua_lan2_{sh_dir.name}_single_shots.csv",
                    report_lines,
                )
                if not df_part.empty:
                    l2_frames.append(df_part)
        else:
            ss_dir = lan2_dir / "single_shots"
            df_part = analyze(
                "Lan2_single_shots",
                ss_dir,
                ss_dir,
                out / "ket_qua_lan2_single_shots.csv",
                report_lines,
            )
            if not df_part.empty:
                l2_frames.append(df_part)
        if l2_frames:
            pd.concat(l2_frames, ignore_index=True).to_csv(out / "ket_qua_anh_chup_2.csv", index=False, encoding="utf-8-sig")
            print(f"=> Đã lưu tổng hợp Lần 2: {out/'ket_qua_anh_chup_2.csv'}")

    report_path=out/"raw_report.txt"
    report_path.write_text("\n".join(report_lines),encoding="utf-8")
    print(f"\nHoàn tất. Đã lưu báo cáo chi tiết tại: {report_path}")

if __name__=="__main__": main()
