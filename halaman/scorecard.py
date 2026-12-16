"""Menu 2: Scorecard manpower: skor per komponen (jumlah + %), tren, temuan, adjustment."""
import streamlit as st

from core import auth, sesi
from services.skor_service import total_sistem
from summary.adjustment_calc import terapkan_adjustment
from summary.config import konfigurasi_untuk
from summary import sp
from summary.scoring import kategori
from ui import ingat, tema
from ui.komponen import fmt, label_manpower, nama_komponen, pilih_periode, ringkas_rincian, teks_ringkas
from ui.tema import K

u = auth.wajib_peran("admin", "tl")
tema.header("Scorecard Manpower", "Skor per komponen, tren, temuan, dan adjustment yang berlaku", "📋")

with st.expander("🔎 Filter periode & manpower", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "sc_periode")
    if not periode:
        st.stop()
    tim = sesi.manpower_tim(periode, u)
    if tim.empty:
        st.info("Belum ada manpower pada periode ini.")
        st.stop()
    area = ingat.multiselect("Area", sorted(tim["area"].dropna().unique()), "area", "sc_area")
    if area:
        tim = tim[tim["area"].isin(area)]
    if tim.empty:
        st.info("Tidak ada manpower pada area yang dipilih.")
        st.stop()
    tim = tim.sort_values("nama")
    pilihan = {i: label_manpower(i, n) for i, n in zip(tim["id_manpower"], tim["nama"])}
    idm = ingat.selectbox("Manpower", list(pilihan), "manpower", "sc_mp", format_func=pilihan.get)
info = tim[tim["id_manpower"] == idm].iloc[0]

rows = sesi.ringkasan_manpower(periode, idm, u)
adjs = sesi.adjustment_disetujui(periode, idm, u)
cfg_tipe = konfigurasi_untuk(sesi.cfg(), info["tipe"])
rows_akhir, skor_akhir, _ = terapkan_adjustment(rows, adjs, cfg_tipe)
skor_sistem = total_sistem(rows)
kat = kategori(skor_akhir, cfg_tipe)
langgar = sp.daftar(rows_akhir, cfg_tipe)

st.write("")
tema.baris_kartu([
    tema.kartu("Skor sistem", fmt(skor_sistem), f"{info['tipe']} | {info['area'] or '-'}", ikon="🧮"),
    tema.kartu("Adjustment", ("+" if skor_akhir >= skor_sistem else "") + fmt(skor_akhir - skor_sistem, 2),
               f"{len(adjs)} pengajuan disetujui", ikon="✏️"),
    tema.kartu("Skor akhir", fmt(skor_akhir), "sistem + adjustment", warna=tema.warna_skor(skor_akhir), ikon="🎯"),
    tema.kartu("Kategori", tema.badge(kat), info["nama"], html_nilai=True, ikon="🏅"),
])
st.write("")
if langgar:
    st.warning("🚩 SP bulan ini: " + sp.teks(langgar) + ". Dihitung setelah adjustment yang disetujui.")
    st.write("")

akhir = {(r["komponen"], r["sub_komponen"]): r for r in rows_akhir}
with tema.panel("Skor per Komponen", "📑"):
    tabel = []
    for r in rows:
        if r["komponen"] == "visit":
            continue
        a = akhir[(r["komponen"], r["sub_komponen"])]
        tabel.append({"komp": nama_komponen(r), "sistem_teks": teks_ringkas(r),
                      "akhir_teks": teks_ringkas(a) if a["berlaku"] else "-",
                      "bobot": r["bobot"], "skor_sistem": r["skor"], "skor_akhir": a["skor"]})
    import pandas as pd
    tema.tabel(pd.DataFrame(tabel), [K("komp", "Komponen"), K("sistem_teks", "Jumlah & persentase (sistem)", "panjang"),
                                     K("akhir_teks", "Setelah adjustment", "panjang"), K("bobot", "Bobot", "angka", desimal=1),
                                     K("skor_sistem", "Skor sistem", "angka", desimal=1),
                                     K("skor_akhir", "Skor akhir", "angka", desimal=1)], tinggi=420)
    visit = next((r for r in rows if r["komponen"] == "visit"), None)
    if visit:
        st.caption(f"Informasi visit: {teks_ringkas(visit)} (tidak masuk skor, menjadi dasar penyebut komponen lain).")

st.write("")
t1, t2, t3 = st.tabs(["📈 Tren", "🔍 Daftar temuan", "✏️ Adjustment berlaku"])
with t1:
    tr = sesi.tren(idm, u)
    if len(tr) < 2:
        st.info("Tren tampil setelah ada minimal 2 periode.")
    else:
        st.line_chart(tr.set_index("periode_id")["skor_akhir"], color=tema.TEMA["primer"])
with t2:
    det = sesi.detail_temuan(periode, idm, u)
    if det.empty:
        st.info("Tidak ada temuan (atau detail periode ini sudah melewati masa simpan).")
    else:
        pilih = st.multiselect("Filter komponen", sorted(det["komponen"].unique()))
        if pilih:
            det = det[det["komponen"].isin(pilih)]
        tema.tabel(det, [K("komponen", "Komponen", "pill"), K("jenis_temuan", "Jenis temuan"), K("tanggal", "Tanggal", "tgl"),
                         K("kode_toko", "Kode toko"), K("account", "Account", "pill"), K("keterangan", "Keterangan", "panjang")])
with t3:
    if not adjs:
        st.info("Belum ada adjustment yang disetujui.")
    else:
        adj_df = pd.DataFrame(adjs)
        adj_df["rincian_teks"] = adj_df["rincian"].map(ringkas_rincian) if "rincian" in adj_df.columns else ""
        tema.tabel(adj_df, [K("id", "ID"), K("komponen", "Komponen", "pill"), K("sub_komponen", "Sub"),
                                        K("koreksi_jumlah", "Koreksi", "angka"), K("rincian_teks", "Rincian temuan", "panjang"), K("kategori_alasan", "Alasan"),
                                        K("keterangan", "Keterangan", "panjang"), K("link_bukti", "Bukti", "link"),
                                        K("skor_sebelum", "Skor sebelum", "angka", desimal=2),
                                        K("skor_sesudah", "Skor sesudah", "angka", desimal=2)])
