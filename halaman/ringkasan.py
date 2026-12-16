"""Menu 1: Ringkasan ranking, distribusi skor, dan kategori."""
import streamlit as st

from core import auth, sesi
from services import analisis_service as an
from ui import ingat, tema
from ui import kesalahan as ui_kesalahan
from ui.komponen import URUTAN_KATEGORI, fmt, pilih_periode
from ui.tema import K

u = auth.wajib_peran("admin", "tl")
tema.header("Dashboard KPI Manpower", "Ranking, distribusi skor, dan kategori MD & SPG", "📊")

with st.expander("🔎 Filter periode, area & tipe", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "ring_periode")
    if not periode:
        st.stop()
    df = sesi.tabel_skor(periode, u)
    if df.empty:
        st.info("Belum ada data untuk periode ini.")
        st.stop()
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        area = ingat.multiselect("Area", sorted(df["area"].dropna().unique()), "area", "ring_area")
    with f2:
        tim_f = ingat.multiselect("Tim", sorted(df["tim"].dropna().unique()), "tim", "ring_tim")
    with f3:
        tipe = ingat.multiselect("Tipe", sorted(df["tipe"].unique()), "tipe", "ring_tipe")
    with f4:
        tl = ingat.multiselect("Team Leader", sorted(df["tl_nama"].unique()), "tl", "ring_tl") if u["peran"] == "admin" else []
if area:
    df = df[df["area"].isin(area)]
if tim_f:
    df = df[df["tim"].isin(tim_f)]
if tipe:
    df = df[df["tipe"].isin(tipe)]
if tl:
    df = df[df["tl_nama"].isin(tl)]
if df.empty:
    st.warning("Tidak ada manpower yang cocok dengan filter.")
    st.stop()

kes = sesi.kesalahan(periode, u)
kes = kes[kes["id_manpower"].isin(df["id_manpower"])]            # ikut filter area/tipe/TL
df = an.dengan_sp(df, kes)
n = len(df)
jml = df["kategori"].value_counts()
sb, pb = int(jml.get("Sangat baik", 0)), int(jml.get("Perlu pembinaan", 0))
st.write("")
tema.baris_kartu([
    tema.kartu("Total manpower", str(n), f"periode {periode}", ikon="👥"),
    tema.kartu("Rata-rata skor akhir", fmt(df["skor_akhir"].mean()), "setelah adjustment",
               warna=tema.warna_skor(df["skor_akhir"].mean()), ikon="🎯"),
    tema.kartu("Sangat baik", str(sb), f"{fmt(100 * sb / n)}% dari manpower", warna=tema.TEMA["hijau"], ikon="🏅"),
    tema.kartu("Perlu pembinaan", str(pb), f"{fmt(100 * pb / n)}% dari manpower", warna=tema.TEMA["merah"], ikon="⚠️"),
])
st.write("")
tema.baris_kartu([
    tema.kartu("Rata-rata skor sistem", fmt(df["skor_sistem"].mean()), kecil=True),
    tema.kartu("Rata-rata adjustment", fmt((df["skor_akhir"] - df["skor_sistem"]).mean(), 2), kecil=True),
    tema.kartu("Kategori Baik", str(int(jml.get("Baik", 0))), kecil=True, warna=tema.TEMA["primer"]),
    tema.kartu("Kena SP", str(int(df["sp"].sum())), kecil=True, warna=tema.TEMA["merah"]),
])
st.write("")

kiri, kanan = st.columns([1, 2])
with kiri:
    with tema.panel("Distribusi Kategori", "📊"):
        st.bar_chart(df["kategori"].value_counts().reindex(URUTAN_KATEGORI, fill_value=0), color=tema.TEMA["primer"])
with kanan:
    with tema.panel("Ranking Manpower", "🏆"):
        r = df.sort_values("skor_akhir", ascending=False).reset_index(drop=True)
        r.insert(0, "peringkat", r.index + 1)
        tema.tabel(r, [K("peringkat", "#", "angka"), K("nama", "Nama"), K("tipe", "Tipe"),
                       K("area", "Area"), K("tl_nama", "TL"), K("skor_akhir", "Skor akhir", "skor"),
                       K("kategori", "Kategori", "kategori"), K("sp_label", "SP", "status"),
                       K("sp_teks", "Pelanggaran SP", "panjang")], tinggi=380)
ui_kesalahan.tampilkan(kes, periode, sesi.detail_scope(periode, u))
st.write("")
st.download_button("📥 Unduh ranking (CSV)", r.drop(columns=["tl_id", "sp"]).to_csv(index=False).encode("utf-8-sig"),
                   file_name=f"ranking_kpi_{periode}.csv", mime="text/csv")
