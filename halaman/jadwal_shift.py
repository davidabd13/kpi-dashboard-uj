"""Menu: Jadwal Shift harian per SPG-MD (diisi TL; admin dapat melihat dan mengisi semua)."""
import datetime as dt

import streamlit as st

from core import auth, sesi
from services import jadwal_service as js
from services import upload_service
from services.galat import GagalValidasi, TidakBerwenang
from services.umum import hari_ini
from summary.absensi import standar_shift
from summary.config import muat_mapping
from summary.loader import baca_dan_validasi
from summary.util import batas_periode
from ui import ingat, tema
from ui.komponen import fmt

u = auth.wajib_peran("tl", "admin")
tema.header("Jadwal Shift", "Atur shift harian SPG-MD. Standar jam masuk mengikuti shift yang dipilih", "🗓️")
repo, cfg = sesi.repo(), sesi.cfg()
std = standar_shift(cfg)


def _bulan(n: int) -> str:
    h = hari_ini()
    y, m = divmod(h.year * 12 + h.month - 1 + n, 12)
    return f"{y}-{m + 1:02d}"


with st.expander("🔎 Filter periode, area & tim", expanded=True):
    opsi = sorted({p["id"] for p in sesi.daftar_periode()} | {_bulan(-1), _bulan(0), _bulan(1)}, reverse=True)
    periode = ingat.selectbox("Periode", opsi, "periode", "js_periode")
    tl_id = None
    if u["peran"] == "admin":
        tl_list = {t["id"]: t["nama"] for t in repo.semua("pengguna", kolom="id,nama", eq={"peran": "tl"})}
        pilih_tl = ingat.selectbox("Team Leader", ["(semua)"] + list(tl_list), "tl_js", "js_tl",
                                   format_func=lambda x: x if x == "(semua)" else tl_list[x])
        tl_id = None if pilih_tl == "(semua)" else pilih_tl
    md = st.checkbox("Tampilkan MD juga (default: hanya SPG)", key="js_md")
    semua_mp = js.daftar_manpower(repo, u, termasuk_md=md, tl_id=tl_id)
    tim_f = ingat.multiselect("Tim", sorted(semua_mp["tim"].dropna().unique()), "tim", "js_tim")
    area = ingat.multiselect("Area", sorted(semua_mp["area"].dropna().unique()), "area", "js_area")
mp = semua_mp[semua_mp["area"].isin(area)] if area else semua_mp
if tim_f:
    mp = mp[mp["tim"].isin(tim_f)]

st.caption(f"Standar: **Pagi** normal sampai {std['pagi']['batas']:%H:%M} | **Siang** normal sampai {std['siang']['batas']:%H:%M} "
           f"(rentang {std['siang']['awal']:%H:%M}) | **Mobile** aturan MD, batas {std['mobile']['batas']:%H:%M} | **Libur** tidak dinilai. "
           "Datang lebih awal tidak dianggap terlambat. Tanpa jadwal: SPG 2 toko atau lebih = Mobile; SPG 1 toko dinilai dari rentang pagi/siang.")
terakhir = js.perubahan_setelah_upload(repo, periode)
if terakhir:
    st.warning(f"Jadwal shift diubah setelah upload terakhir periode {periode} ({terakhir[:16].replace('T', ' ')}). "
               "Minta admin mengunggah ulang laporan call agar keterlambatan dihitung ulang.")
if mp.empty:
    st.info("Tidak ada manpower pada filter ini.")
    st.stop()

tab_grid, tab_cepat, tab_impor = st.tabs(["🗓️ Jadwal harian", "⚡ Isi cepat", "📥 Impor Excel"])
awal, akhir = batas_periode(periode)

with tab_grid:
    jadwal = js.ambil(repo, u, periode)
    grid = js.buat_grid(periode, mp, jadwal)
    versi = st.session_state.get("js_versi", 0)
    kolom_hari = [lbl for lbl, _ in js.kolom_hari(periode)]
    pilihan = ["", "Pagi", "Siang", "Mobile", "Libur"]
    konfigurasi = {c: st.column_config.SelectboxColumn(c, options=pilihan, width="small") for c in kolom_hari}
    konfigurasi["id_manpower"] = None
    edit = st.data_editor(grid, column_config=konfigurasi, hide_index=True, use_container_width=True,
                          disabled=["id_manpower", "Nama"], key=f"js_grid_{periode}_{versi}")
    if st.button("💾 Simpan perubahan jadwal", type="primary"):
        perubahan = js.beda_grid(periode, grid, edit)
        if not perubahan:
            st.info("Tidak ada perubahan.")
        else:
            try:
                hasil = js.simpan(repo, u, perubahan)
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                st.session_state["js_versi"] = versi + 1
                sesi.muat_ulang()
                st.success(f"Tersimpan: {hasil['disimpan']} hari diisi, {hasil['dihapus']} hari dikosongkan.")
                st.rerun()

with tab_cepat:
    nama = dict(zip(mp["id_manpower"], mp["nama"]))
    with st.form("js_cepat"):
        orang = st.multiselect("Manpower", list(nama), format_func=nama.get)
        rentang = st.date_input("Rentang tanggal", value=(awal, akhir), min_value=awal, max_value=akhir)
        shift = st.selectbox("Shift", ["Pagi", "Siang", "Mobile", "Libur", "(kosongkan jadwal)"])
        hari = st.multiselect("Berlaku pada hari", js.HARI3, default=js.HARI3[:6])
        kirim = st.form_submit_button("Terapkan", type="primary")
    if kirim:
        a, b = (rentang[0], rentang[-1]) if isinstance(rentang, (tuple, list)) and rentang else (awal, akhir)
        tanggal = [a + dt.timedelta(days=i) for i in range((b - a).days + 1) if js.HARI3[(a + dt.timedelta(days=i)).weekday()] in hari]
        if not orang or not tanggal:
            st.error("Pilih minimal satu manpower dan satu hari.")
        else:
            kode = "" if shift.startswith("(") else shift.lower()
            try:
                hasil = js.simpan(repo, u, [{"id_manpower": o, "tanggal": t, "shift": kode} for o in orang for t in tanggal])
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                st.session_state["js_versi"] = st.session_state.get("js_versi", 0) + 1
                sesi.muat_ulang()
                st.success(f"Tersimpan: {hasil['disimpan']} hari diisi, {hasil['dihapus']} hari dikosongkan.")

with tab_impor:
    mapping = muat_mapping()
    st.caption("Kolom: Nama SPG-MD, Tanggal, Shift (Pagi / Siang / Mobile / Libur). Nama yang bukan anggota tim Anda dilewati.")
    st.download_button("📥 Template", upload_service.template_xlsx("jadwal_shift", mapping), file_name="template_jadwal_shift.xlsx")
    berkas = st.file_uploader("File jadwal shift (xlsx/csv)", type=["xlsx", "csv"], key="js_file")
    if st.button("Impor jadwal", disabled=berkas is None):
        h = baca_dan_validasi(berkas, "jadwal_shift", mapping, nama_file=berkas.name)
        if not h.ok:
            for e in h.errors:
                st.error(e)
        else:
            try:
                hasil, peringatan = js.impor(repo, u, h.df)
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                st.session_state["js_versi"] = st.session_state.get("js_versi", 0) + 1
                sesi.muat_ulang()
                st.success(f"Tersimpan: {hasil['disimpan']} hari diisi, {hasil['dihapus']} hari dikosongkan.")
                for w in peringatan:
                    st.warning(w)
