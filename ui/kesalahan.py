"""Tabel total kesalahan (jumlah, bukan hanya persentase) untuk halaman Ringkasan dan Tim Saya."""
from __future__ import annotations

import streamlit as st

from services import analisis_service as an
from ui import tema
from ui.tema import K


def tampilkan(kes, periode: str, detail=None) -> None:
    """kes: hasil sesi.kesalahan (sudah dibatasi sesuai pengguna dan filter)."""
    st.write("")
    with tema.panel("Total Kesalahan per Komponen", "🧮"):
        st.caption("Jumlah, bukan hanya persentase. \"Dikoreksi\" = adjustment yang sudah disetujui.")
        pk = an.per_komponen(kes)
        tema.tabel(pk, [K("label", "Komponen"), K("seharusnya", "Seharusnya", "angka"), K("kurang_sistem", "Salah/kurang (sistem)", "angka"),
                        K("dikoreksi", "Dikoreksi", "angka"), K("kurang_akhir", "Salah/kurang (akhir)", "kurang"),
                        K("persen", "% akhir", "angka", desimal=1), K("terdampak", "Manpower terdampak", "angka")], tinggi=330)
    with st.expander("📋 Rincian kesalahan per manpower (setelah adjustment)"):
        pm = an.per_manpower(kes)
        kolom = [K("nama", "Nama"), K("tipe", "Tipe"), K("tl_nama", "TL")] + [K(c, c, "kurang") for c in an.URUTAN_LABEL if c in pm.columns]
        tema.tabel(pm, kolom + [K("Total", "Total", "kurang")], tinggi=460)
        if not pm.empty:
            st.download_button("📥 Unduh tabel (CSV)", pm.drop(columns=["id_manpower"]).to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"kesalahan_per_manpower_{periode}.csv", mime="text/csv", key=f"dl_kes_{periode}")
        if detail is not None and len(detail):
            st.download_button("📥 Unduh semua temuan rinci (CSV)", detail.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"temuan_rinci_{periode}.csv", mime="text/csv", key=f"dl_det_{periode}")
