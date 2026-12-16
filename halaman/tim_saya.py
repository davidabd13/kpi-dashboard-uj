"""Menu 3 (TL): Tim Saya."""
import streamlit as st

from core import auth, sesi
from services import analisis_service as an
from ui import ingat, tema
from ui import kesalahan as ui_kesalahan
from ui.komponen import fmt, pilih_periode
from ui.tema import K

u = auth.wajib_peran("tl")
tema.header("Tim Saya", f"Anggota tim {u['wilayah'] or ''}", "👥")

with st.expander("🔎 Filter periode & area", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "tim_periode")
    df = sesi.tabel_skor(periode, u) if periode else None
    ada = df is not None and not df.empty
    area = ingat.multiselect("Area", sorted(df["area"].dropna().unique()) if ada else [], "area", "tim_area")
    tim_f = ingat.multiselect("Tim", sorted(df["tim"].dropna().unique()) if ada else [], "tim", "tim_tim")

if periode and df is not None:
    if df.empty:
        st.info("Belum ada anggota tim di periode ini.")
    else:
        if area:
            df = df[df["area"].isin(area)]
        if tim_f:
            df = df[df["tim"].isin(tim_f)]
        kes = sesi.kesalahan(periode, u)
        df = an.dengan_sp(df, kes[kes["id_manpower"].isin(df["id_manpower"])])
        st.write("")
        tema.baris_kartu([
            tema.kartu("Anggota tim", str(len(df)), f"periode {periode}", ikon="👥"),
            tema.kartu("Rata-rata skor", fmt(df["skor_akhir"].mean()), "skor akhir", warna=tema.warna_skor(df["skor_akhir"].mean()), ikon="🎯"),
            tema.kartu("Perlu pembinaan", str(int((df["kategori"] == "Perlu pembinaan").sum())), "orang", warna=tema.TEMA["merah"], ikon="⚠️"),
            tema.kartu("Kena SP", str(int(df["sp"].sum())), "orang", warna=tema.TEMA["merah"], ikon="🚩"),
        ])
        st.write("")
        with tema.panel("Anggota Tim", "👥"):
            tema.tabel(df.sort_values("skor_akhir"), [K("nama", "Nama"), K("tipe", "Tipe"), K("area", "Area"),
                       K("skor_sistem", "Skor sistem", "angka", desimal=1), K("skor_akhir", "Skor akhir", "skor"),
                       K("kategori", "Kategori", "kategori"), K("sp_label", "SP", "status"),
                       K("sp_teks", "Pelanggaran SP", "panjang")], tinggi=380)
        ui_kesalahan.tampilkan(kes[kes["id_manpower"].isin(df["id_manpower"])], periode, sesi.detail_scope(periode, u))
st.write("")
st.info("Jam masuk untuk hari stay (1 toko) mengikuti rentang jam tiap toko. Atur di menu **Jadwal Shift**.")
