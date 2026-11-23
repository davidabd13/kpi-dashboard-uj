"""Menu 3 (TL): Tim Saya + pengaturan batas jam masuk SPG."""
import datetime as dt

import pandas as pd
import streamlit as st

from core import auth, sesi
from services import data_service as ds
from services import tim_service
from services.galat import GagalValidasi, TidakBerwenang
from summary.util import ke_jam
from ui import tema
from ui import kesalahan as ui_kesalahan
from ui.komponen import fmt, pilih_periode
from ui.tema import K

u = auth.wajib_peran("tl")
tema.header("Tim Saya", f"Anggota tim {u['wilayah'] or ''} dan batas jam masuk SPG", "👥")

with st.expander("🔎 Filter periode", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "tim_periode")
if periode:
    df = sesi.tabel_skor(periode, u)
    if df.empty:
        st.info("Belum ada anggota tim di periode ini.")
    else:
        st.write("")
        tema.baris_kartu([
            tema.kartu("Anggota tim", str(len(df)), f"periode {periode}", ikon="👥"),
            tema.kartu("Rata-rata skor", fmt(df["skor_akhir"].mean()), "skor akhir", warna=tema.warna_skor(df["skor_akhir"].mean()), ikon="🎯"),
            tema.kartu("Perlu pembinaan", str(int((df["kategori"] == "Perlu pembinaan").sum())), "orang",
                       warna=tema.TEMA["merah"], ikon="⚠️"),
        ])
        st.write("")
        with tema.panel("Anggota Tim", "👥"):
            tema.tabel(df.sort_values("skor_akhir"), [K("nama", "Nama"), K("tipe", "Tipe"),
                       K("area", "Area"), K("skor_sistem", "Skor sistem", "angka", desimal=1),
                       K("skor_akhir", "Skor akhir", "skor"), K("kategori", "Kategori", "kategori")], tinggi=380)

if periode:
    ui_kesalahan.tampilkan(sesi.kesalahan(periode, u), periode, sesi.detail_scope(periode, u))
st.write("")
tema.header("Batas jam masuk SPG", "", "⏰")
st.caption("Atur per SPG. MD memakai batas umum 09:00. Perubahan berlaku pada perhitungan berikutnya "
           "(saat admin mengunggah/menghitung ulang data) dan tercatat di audit.")
spg = ds.spg_tim(sesi.repo(), u)
if spg.empty:
    st.info("Tidak ada SPG aktif di tim Anda.")
else:
    spg["jam"] = spg["jam_batas_masuk"].map(lambda x: (ke_jam(x) or dt.time(9, 0)).strftime("%H:%M"))
    edit = st.data_editor(spg[["id_manpower", "nama", "area", "jam"]], hide_index=True, use_container_width=True,
                          disabled=["id_manpower", "nama", "area"], key="editor_jam",
                          column_config={"jam": st.column_config.TextColumn("Batas masuk (HH:MM)")})
    if st.button("Simpan perubahan jam", type="primary"):
        ubah, galat = 0, []
        asli = spg.set_index("id_manpower")["jam"]
        for r in edit.itertuples(index=False):
            if r.jam != asli[r.id_manpower]:
                try:
                    tim_service.ubah_jam_batas(sesi.repo(), u, r.id_manpower, r.jam)
                    ubah += 1
                except (GagalValidasi, TidakBerwenang) as e:
                    galat.append(f"{r.nama}: {e}")
        for g in galat:
            st.error(g)
        if ubah:
            st.success(f"{ubah} batas jam disimpan.")
        elif not galat:
            st.info("Tidak ada perubahan.")
