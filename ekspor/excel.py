"""Pembuat Excel ringkasan KPI (openpyxl)."""
from __future__ import annotations

import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from services.analisis_service import URUTAN_LABEL
from ekspor.ppt import tanggal_id

HEADER = PatternFill("solid", fgColor="0B0F19")


def _bersih(v):
    if v is None or (isinstance(v, float) and v != v):
        return None
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        v = v.item()
    if isinstance(v, (list, dict)):
        return "; ".join(f"{x.get('kode_toko') or x.get('keterangan') or ''} {str(x.get('tanggal') or '')[:10]}".strip() for x in v) if isinstance(v, list) else str(v)
    return v


def _sheet(wb, nama: str, df: pd.DataFrame, kolom: list[tuple], lebar_default: int = 16) -> None:
    """kolom: [(key, judul, lebar, format_angka|None)]. Kolom yang tidak ada di df dilewati."""
    ws = wb.create_sheet(nama[:31])
    kolom = [k for k in kolom if len(df) == 0 or k[0] in df.columns]
    for j, (_, judul, lebar, _) in enumerate(kolom, start=1):
        c = ws.cell(row=1, column=j, value=judul)
        c.fill, c.font, c.alignment = HEADER, Font(bold=True, color="FFFFFF"), Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = lebar or lebar_default
    for i, rec in enumerate(df.to_dict("records") if len(df) else [], start=2):
        for j, (key, _, _, fmt) in enumerate(kolom, start=1):
            c = ws.cell(row=i, column=j, value=_bersih(rec.get(key)))
            if fmt and isinstance(c.value, (int, float)):
                c.number_format = fmt
    ws.freeze_panes = "A2"
    if len(df):
        ws.auto_filter.ref = f"A1:{get_column_letter(len(kolom))}{len(df) + 1}"
    ws.row_dimensions[1].height = 30


def buat_excel(d: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Info"
    info = [("Laporan KPI Manpower", ""), ("Periode", f"{d['periode']} ({tanggal_id(d['awal'])} – {tanggal_id(d['akhir'])})"),
            ("Tim", d["wilayah"]), ("Dibuat oleh", d["dibuat_oleh"]), ("Tanggal cetak", tanggal_id(d["tanggal_cetak"])),
            ("Catatan", "Skor akhir = skor sistem + adjustment yang disetujui. Angka kesalahan adalah jumlah setelah adjustment. SP = pelanggaran melewati batas di Pengaturan.")]
    for i, (a, b) in enumerate(info, start=1):
        ws.cell(row=i, column=1, value=a).font = Font(bold=True, size=14 if i == 1 else 11)
        ws.cell(row=i, column=2, value=b)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 18, 90

    skor = d["skor"].sort_values("skor_akhir", ascending=False).reset_index(drop=True)
    skor.insert(0, "peringkat", skor.index + 1)
    skor = skor.merge(d["tim"][["id_manpower", "tl_nama"]].drop_duplicates("id_manpower"), on="id_manpower", how="left", suffixes=("_x", "")) if "tl_nama" not in skor.columns else skor
    _sheet(wb, "Ringkasan", skor, [("peringkat", "Peringkat", 10, None), ("nama", "Nama", 30, None), ("tipe", "Tipe", 10, None),
                                   ("area", "Area", 16, None), ("tl_nama", "TL", 20, None), ("skor_sistem", "Skor sistem", 12, "0.0"),
                                   ("skor_akhir", "Skor akhir", 12, "0.0"), ("kategori", "Kategori", 18, None),
                                   ("sp_label", "SP", 6, None), ("sp_teks", "Pelanggaran SP", 60, None)])
    _sheet(wb, "Per Komponen", d["per_komponen"], [("label", "Komponen", 28, None), ("seharusnya", "Seharusnya", 12, "#,##0"),
                                                   ("kurang_sistem", "Salah/kurang (sistem)", 16, "#,##0"), ("dikoreksi", "Dikoreksi", 12, "#,##0"),
                                                   ("kurang_akhir", "Salah/kurang (akhir)", 16, "#,##0"), ("persen", "% akhir", 10, "0.0"),
                                                   ("terdampak", "Manpower terdampak", 18, "#,##0")])
    _sheet(wb, "Kesalahan per Manpower", d["per_manpower"], [("nama", "Nama", 30, None), ("tipe", "Tipe", 10, None), ("tl_nama", "TL", 20, None)]
           + [(c, c, 16, "#,##0") for c in URUTAN_LABEL] + [("Total", "Total", 10, "#,##0")])
    _sheet(wb, "Target Call", d["target_call"], [("nama", "Nama", 30, None), ("tipe", "Jabatan", 10, None), ("tl_nama", "TL", 20, None),
                                                 ("target", "Target call", 12, "#,##0"), ("actual", "Actual call", 12, "#,##0"),
                                                 ("persen", "%", 8, "0.0"), ("keterangan", "Keterangan", 28, None)])
    _sheet(wb, "Absensi", d["absensi"], [("nama", "Nama", 30, None), ("tipe", "Jabatan", 10, None), ("tl_nama", "TL", 20, None),
                                         ("skd", "SKD", 7, "0"), ("s", "S (tanpa SKD)", 13, "0"), ("i", "I", 7, "0"), ("lain", "Lainnya", 9, "0"),
                                         ("a", "A (tanpa keterangan)", 20, "0"), ("total", "Total hari", 10, "0"), ("reason", "Reason", 60, None)])
    _sheet(wb, "Temuan Rinci", d["temuan"], [("nama", "Nama", 30, None), ("komponen", "Komponen", 14, None), ("jenis_temuan", "Jenis temuan", 24, None),
                                             ("tanggal", "Tanggal", 12, None), ("kode_toko", "Toko", 36, None), ("account", "Account", 14, None),
                                             ("keterangan", "Keterangan", 60, None)])
    _sheet(wb, "Adjustment", d["adjustment"], [("id", "ID", 7, None), ("nama", "Nama", 30, None), ("komponen", "Komponen", 14, None),
                                               ("sub_komponen", "Sub", 14, None), ("koreksi_jumlah", "Koreksi", 9, "0"), ("kategori_alasan", "Alasan", 22, None),
                                               ("keterangan", "Keterangan", 40, None), ("rincian", "Rincian temuan", 50, None), ("status", "Status", 12, None),
                                               ("skor_sebelum", "Skor sebelum", 12, "0.00"), ("skor_sesudah", "Skor sesudah", 12, "0.00")])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
