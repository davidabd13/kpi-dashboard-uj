"""Menu 5 (admin): persetujuan adjustment (filter + massal) dan monitoring per TL."""
import pandas as pd
import streamlit as st

from core import auth, sesi
from services import adjustment_service as adj
from services import data_service as ds
from services.galat import GagalValidasi, TidakBerwenang
from ui import tema
from ui.komponen import NAMA_KOMPONEN, fmt, pilih_periode, ringkas_rincian
from ui.tema import K

u = auth.wajib_peran("admin")
tema.header("Persetujuan Adjustment", "Setujui atau tolak pengajuan TL; alasan penolakan wajib diisi", "✅")

with st.expander("🔎 Filter periode", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "ps_periode")
if not periode:
    st.stop()
tab1, tab2 = st.tabs(["✅ Persetujuan", "📈 Monitoring per TL"])

with tab1:
    df = ds.daftar_adjustment(sesi.repo(), u, periode)
    if df.empty:
        st.info("Belum ada pengajuan pada periode ini.")
    else:
        tim = sesi.manpower_tim(periode, u)
        nama_tl = ds.nama_pengguna(sesi.repo())
        df = df.merge(tim[["id_manpower", "nama", "tl_id"]], on="id_manpower", how="left")
        df["TL"] = df["tl_id"].map(nama_tl).fillna("-")
        df["Komponen"] = [NAMA_KOMPONEN.get((a, b), a) for a, b in zip(df["komponen"], df["sub_komponen"])]
        df["Rincian"] = df["rincian"].map(ringkas_rincian) if "rincian" in df.columns else ""

        f1, f2, f3, f4 = st.columns(4)
        status = f1.selectbox("Status", ["diajukan", "disetujui", "ditolak", "dibatalkan", "semua"])
        tl = f2.multiselect("TL", sorted(df["TL"].unique()))
        komp = f3.multiselect("Komponen", sorted(df["Komponen"].unique()))
        kat = f4.multiselect("Kategori alasan", sorted(df["kategori_alasan"].unique()))
        if status != "semua":
            df = df[df["status"] == status]
        for kolom, pilih in (("TL", tl), ("Komponen", komp), ("kategori_alasan", kat)):
            if pilih:
                df = df[df[kolom].isin(pilih)]

        if df.empty:
            st.info("Tidak ada pengajuan yang cocok dengan filter.")
        else:
            tampil = df[["id", "nama", "TL", "Komponen", "koreksi_jumlah", "Rincian", "kategori_alasan", "keterangan", "link_bukti",
                         "status", "diajukan_at"]].copy()
            tampil.insert(0, "Pilih", False)
            edit = st.data_editor(tampil, hide_index=True, use_container_width=True, key="editor_persetujuan",
                                  disabled=[c for c in tampil.columns if c != "Pilih"],
                                  column_config={"Pilih": st.column_config.CheckboxColumn("Pilih"),
                                                 "id": "ID", "nama": "Manpower", "koreksi_jumlah": "Koreksi",
                                                 "kategori_alasan": "Kategori",
                                                 "link_bukti": st.column_config.LinkColumn("Bukti")})
            ids = [int(i) for i in edit.loc[edit["Pilih"], "id"]]
            st.caption(f"{len(ids)} pengajuan dipilih")
            kiri, kanan = st.columns(2)
            with kiri:
                if st.button("Setujui terpilih", type="primary", disabled=not ids):
                    try:
                        catatan = adj.setujui(sesi.repo(), sesi.cfg(), u, ids)
                    except (GagalValidasi, TidakBerwenang) as e:
                        st.error(str(e))
                    else:
                        sesi.muat_ulang()
                        st.success("Pengajuan disetujui dan skor dihitung ulang.")
                        for c in catatan:
                            st.warning(c)
            with kanan:
                alasan = st.text_input("Alasan penolakan (wajib untuk menolak)", key="alasan_tolak")
                if st.button("Tolak terpilih", disabled=not ids):
                    try:
                        n = adj.tolak(sesi.repo(), u, ids, alasan)
                    except (GagalValidasi, TidakBerwenang) as e:
                        st.error(str(e))
                    else:
                        sesi.muat_ulang()
                        st.success(f"{n} pengajuan ditolak.")

with tab2:
    mon = ds.monitoring_adjustment(sesi.repo(), periode, u)
    if mon.empty:
        st.info("Belum ada data monitoring.")
    else:
        st.caption("Pola pengajuan per TL: persentase manpower yang diajukan adjustment bisa menunjukkan adjustment berlebih.")
        with tema.panel("Pengajuan per TL", "📈"):
            tema.tabel(mon, [K("tl_nama", "TL", "pill"), K("jml_manpower", "Manpower", "angka"), K("jml_pengajuan", "Pengajuan", "angka"),
                             K("jml_disetujui", "Disetujui", "angka"), K("jml_ditolak", "Ditolak", "merah"),
                             K("jml_manpower_diajukan", "Manpower diajukan", "angka"),
                             K("persen_manpower_diajukan", "% manpower diajukan", "angka", desimal=1)], tinggi=300)
        with tema.panel("% Manpower yang Diajukan Adjustment", "📊"):
            st.bar_chart(mon.set_index("tl_nama")["persen_manpower_diajukan"], color=tema.TEMA["primer"])
