"""Menu: Laporan & Export (Excel ringkasan dan PPT Monthly Review)."""
from pathlib import Path

import streamlit as st

from core import auth, sesi
from ekspor.excel import buat_excel
from ekspor.ppt import buat_ppt
from services import laporan_service
from services.galat import GagalValidasi, TidakBerwenang
from ui import ingat, tema
from ui.komponen import pilih_periode

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template_monthly_review.pptx"

u = auth.wajib_peran("tl", "admin")
tema.header("Laporan & Export", "Unduh ringkasan Excel dan PPT Monthly Review sesuai template", "📤")
repo, cfg = sesi.repo(), sesi.cfg()

with st.expander("🔎 Filter periode & tim", expanded=True):
    periode = pilih_periode(sesi.daftar_periode(), "lap_periode")
    tl_id = None
    if u["peran"] == "admin":
        tl_list = {t["id"]: f"{t['nama']} ({t.get('wilayah') or '-'})" for t in repo.semua("pengguna", kolom="id,nama,wilayah", eq={"peran": "tl"})}
        pilih = ingat.selectbox("Team Leader", ["(semua TL)"] + list(tl_list), "tl_lap", "lap_tl",
                                format_func=lambda x: x if x == "(semua TL)" else tl_list[x])
        tl_id = None if pilih == "(semua TL)" else pilih
if not periode:
    st.stop()
skup = sesi.tabel_skor(periode, u)
if tl_id and not skup.empty:
    skup = skup[skup["tl_id"] == tl_id]
daftar_tim = sorted(skup["tim"].dropna().unique()) if not skup.empty else []
tim = None
if len(daftar_tim) > 1:
    with st.expander("Tim", expanded=True):
        pilih_tim = ingat.selectbox("Tim", ["(semua tim)"] + daftar_tim, "tim_lap", "lap_tim")
        tim = None if pilih_tim == "(semua tim)" else pilih_tim
param = (periode, tl_id, tim, u["id"])


def _siapkan(jenis: str, fungsi, nama_file: str, mime: str) -> None:
    try:
        with st.spinner("Menyusun laporan..."):
            d = laporan_service.kumpulkan(repo, cfg, periode, u, tl_id, tim)
            isi = fungsi(d)
    except (GagalValidasi, TidakBerwenang) as e:
        st.error(str(e))
        return
    st.session_state[f"lap_{jenis}"] = {"param": param, "nama": nama_file(d) if callable(nama_file) else nama_file, "isi": isi, "mime": mime}


def _unduh(jenis: str, label: str) -> None:
    hasil = st.session_state.get(f"lap_{jenis}")
    if hasil and hasil["param"] == param:
        st.download_button(label, hasil["isi"], file_name=hasil["nama"], mime=hasil["mime"], key=f"dl_lap_{jenis}")
        st.caption(f"Siap diunduh: {hasil['nama']}")


kiri, kanan = st.columns(2)
with kiri:
    with tema.panel("Ringkasan Excel", "📊"):
        st.caption("Ringkasan skor, total kesalahan per komponen dan per manpower, target call, absensi, temuan rinci, dan adjustment. "
                   + ("Berisi tim Anda." if u["peran"] == "tl" else "Berisi TL yang dipilih, atau semua TL."))
        if st.button("Siapkan Excel", key="b_excel"):
            _siapkan("excel", buat_excel, lambda d: f"KPI_{d['periode']}_{d['wilayah'].replace(' ', '_')}.xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        _unduh("excel", "📥 Unduh Excel")
with kanan:
    with tema.panel("PPT Monthly Review", "📽️"):
        st.caption("Memakai template Blesscom Anda: Kuota Manpower, Absensi, dan Target Call terisi otomatis. "
                   "Activity Own & Comp dan Key Issue tetap slide kosong untuk diisi TL.")
        if u["peran"] == "admin" and tl_id is None and tim is None:
            st.info("Pilih satu Team Leader (atau satu tim) untuk membuat PPT.")
        elif len(daftar_tim) > 1 and tim is None:
            st.info("PPT dibuat per tim. Pilih salah satu tim di atas (mis. Outer Island East atau West).")
        elif st.button("Siapkan PPT", key="b_ppt"):
            _siapkan("ppt", lambda d: buat_ppt(laporan_service.data_ppt(d), TEMPLATE),
                     lambda d: f"Monthly_Review_{d['periode']}_{d['wilayah'].replace(' ', '_')}.pptx",
                     "application/vnd.openxmlformats-officedocument.presentationml.presentation")
        _unduh("ppt", "📥 Unduh PPT")
