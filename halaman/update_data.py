"""Menu 6 (admin): upload data per periode -> pratinjau -> simpan; closing; riwayat upload."""
import re

import pandas as pd
import streamlit as st

from core import auth, sesi
from services import data_service as ds
from services import jadwal_service, periode_service, upload_service
from services.galat import GagalValidasi, TidakBerwenang
from services.umum import periode_sekarang
from summary.config import muat_mapping
from summary.skema import JUDUL
from ui import tema
from ui.komponen import URUTAN_KATEGORI, fmt
from ui.tema import K

u = auth.wajib_peran("admin")
tema.header("Upload & Management Data KPI", "Khusus Admin: upload file bulanan, periksa pratinjau, simpan, lalu closing periode", "📦")
mapping = muat_mapping()

GRUP = {
    "Data utama": ["laporan_call"],
    "Hasil pemeriksaan & input": ["price_facing", "dokumentasi_sewa", "promo_own", "expired_date"],
    "Referensi": ["list_skp", "ref_pf_mandatory", "ref_promo_wajib"],
}
tab_up, tab_close, tab_log = st.tabs(["📤 Upload & pratinjau", "🔒 Closing periode", "📜 Riwayat upload"])

with tab_up:
    periode = st.text_input("Periode (YYYY-MM)", value=periode_sekarang(), help="Bulan kalender, contoh 2026-10")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periode):
        st.error("Format periode harus YYYY-MM, contoh 2026-10")
        st.stop()
    ada = [p for p in sesi.daftar_periode() if p["id"] == periode]
    ubah = jadwal_service.perubahan_setelah_upload(sesi.repo(), periode) if ada else None
    if ubah:
        st.warning(f"Jam toko di Jadwal Shift diubah setelah upload terakhir ({ubah[:16].replace('T', ' ')}). "
                   "Unggah ulang laporan call agar keterlambatan dihitung ulang dengan jam terbaru.")
    if ada and ada[0]["status"] == "closing":
        st.warning("Periode ini sudah ditutup; upload ulang tidak diizinkan.")
    elif ada:
        st.info("Periode sudah ada. Upload ulang akan menimpa skor sistem periode ini; adjustment yang sudah ada tetap dipertahankan.")

    berkas = {}
    for judul_grup, daftar in GRUP.items():
        with st.expander(judul_grup, expanded=(judul_grup == "Data utama")):
            for jenis in daftar:
                kiri, kanan = st.columns([3, 1])
                berkas[jenis] = kiri.file_uploader(JUDUL[jenis], type=["xlsx", "csv"], key=f"up_{jenis}")
                kanan.write("")
                kanan.write("")
                kanan.download_button("📥 Template", upload_service.template_xlsx(jenis, mapping), file_name=f"template_{jenis}.xlsx",
                                      key=f"tpl_{jenis}", use_container_width=True)

    if st.button("Validasi & hitung pratinjau", type="primary"):
        st.session_state.pop("preview", None)
        terpilih = {j: f for j, f in berkas.items() if f is not None}
        if not terpilih:
            st.error("Belum ada file yang diunggah.")
        else:
            with st.spinner("Membaca dan memvalidasi file..."):
                validasi = upload_service.validasi_semua(terpilih, mapping)
            status = pd.DataFrame([{"File": JUDUL[j], "Nama file": terpilih[j].name, "Baris": len(h.df),
                                    "Status": "OK" if h.ok else "Ada error"} for j, h in validasi.items()])
            tema.tabel(status, [K("File", "File"), K("Nama file", "Nama file"), K("Baris", "Baris", "angka"), K("Status", "Status", "status")], tinggi=300)
            for h in validasi.values():
                for e in h.errors:
                    st.error(e)
            try:
                with st.spinner("Menghitung skor..."):
                    hasil, tl_map = upload_service.hitung_pratinjau(sesi.repo(), sesi.cfg(), validasi, periode)
            except (GagalValidasi, ValueError) as e:
                if not any(not h.ok for h in validasi.values()):
                    st.error(str(e))
            else:
                st.session_state["preview"] = {
                    "periode": periode, "hasil": hasil, "tl_map": tl_map,
                    "info_file": [{"jenis": j, "nama": terpilih[j].name, "baris": len(h.df)} for j, h in validasi.items()]}

    pv = st.session_state.get("preview")
    if pv and pv["periode"] == periode:
        hasil = pv["hasil"]
        st.subheader("Pratinjau (belum disimpan)")
        for w in hasil.peringatan:
            st.warning(w)
        sk = hasil.skor_periode
        tema.baris_kartu([
            tema.kartu("Manpower dihitung", str(len(sk)), f"periode {periode}", ikon="👥"),
            tema.kartu("Rata-rata skor", fmt(sk["skor_sistem"].mean()), "skor sistem", warna=tema.warna_skor(sk["skor_sistem"].mean()), ikon="🎯"),
            tema.kartu("Perlu pembinaan", str(int((sk["kategori"] == "Perlu pembinaan").sum())), "orang", warna=tema.TEMA["merah"], ikon="⚠️"),
            tema.kartu("Temuan tercatat", str(len(hasil.detail)), "baris detail", ikon="🔍"),
        ])
        st.write("")
        a, b = st.columns([1, 2])
        with a:
            with tema.panel("Distribusi Kategori", "📊"):
                st.bar_chart(sk["kategori"].value_counts().reindex(URUTAN_KATEGORI, fill_value=0), color=tema.TEMA["primer"])
        with b:
            with tema.panel("Pratinjau Skor", "🏆"):
                tema.tabel(sk.sort_values("skor_sistem", ascending=False), [
                    K("nama", "Nama"), K("tipe", "Tipe"), K("tl", "TL"),
                    K("skor_sistem", "Skor sistem", "skor"), K("kategori", "Kategori", "kategori")], tinggi=300)
        tidak_berlaku = hasil.ringkasan[(~hasil.ringkasan["berlaku"]) & (hasil.ringkasan["komponen"] != "visit")]
        if not tidak_berlaku.empty:
            st.caption("Komponen tidak berlaku (bobot dibagi ulang): " + ", ".join(
                f"{k} {n} orang" for k, n in tidak_berlaku.groupby("komponen").size().items()))
        yakin = st.checkbox("Saya sudah memeriksa pratinjau dan siap menyimpan")
        if st.button("Simpan ke database", type="primary", disabled=not yakin):
            try:
                with st.spinner("Menyimpan..."):
                    catatan = upload_service.simpan(sesi.repo(), sesi.cfg(), u, periode, hasil, pv["tl_map"], pv["info_file"])
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                st.session_state.pop("preview", None)
                sesi.muat_ulang()
                st.success(f"Data periode {periode} tersimpan.")
                for c in catatan:
                    st.warning(c)

with tab_close:
    terbuka = [p["id"] for p in sesi.daftar_periode() if p["status"] == "terbuka"]
    if not terbuka:
        st.info("Tidak ada periode yang terbuka.")
    else:
        p_tutup = st.selectbox("Periode yang akan ditutup", terbuka)
        menunggu = ds.daftar_adjustment(sesi.repo(), u, p_tutup, "diajukan")
        st.write(f"Pengajuan yang belum diputuskan: **{len(menunggu)}**")
        tolak_sisa = st.checkbox("Tolak otomatis pengajuan yang belum diputuskan saat closing", disabled=menunggu.empty)
        st.warning("Setelah closing, skor periode menjadi final dan adjustment tidak dapat diubah.")
        yakin = st.checkbox("Saya mengerti dan ingin menutup periode ini")
        if st.button("Tutup periode", type="primary", disabled=not yakin):
            try:
                n = periode_service.tutup_periode(sesi.repo(), sesi.cfg(), u, p_tutup, tolak_sisa=tolak_sisa)
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                sesi.muat_ulang()
                st.success(f"Periode {p_tutup} ditutup." + (f" {n} pengajuan ditolak otomatis." if n else ""))

with tab_log:
    log = upload_service.riwayat_upload(sesi.repo())
    if log.empty:
        st.info("Belum ada riwayat upload.")
    else:
        tema.tabel(log, [K("waktu", "Waktu", "tgl"), K("periode_id", "Periode", "pill"), K("jenis_file", "Jenis file"),
                         K("nama_file", "Nama file"), K("jumlah_baris", "Baris", "angka"), K("diupload_oleh", "Oleh")])
