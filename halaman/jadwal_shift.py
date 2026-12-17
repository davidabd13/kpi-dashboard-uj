"""Menu: Jadwal Shift (TL untuk toko timnya, admin semua toko): rentang jam masuk per toko stay."""
import streamlit as st

from core import auth, sesi
from services import jadwal_service as js
from services.galat import GagalValidasi, TidakBerwenang
from summary.absensi import batas_mobile
from ui import ingat, tema

u = auth.wajib_peran("tl", "admin")
tema.header("Jadwal Shift", "Atur rentang jam masuk setiap toko stay", "🗓️")
repo, cfg = sesi.repo(), sesi.cfg()

try:
    semua = js.daftar(repo, u)
except (GagalValidasi, TidakBerwenang) as e:
    st.error(str(e))
    st.stop()

pesan = st.session_state.pop("js_pesan", None)
if pesan:
    st.success(pesan)

st.caption("Toko muncul otomatis bila di laporan call ada SPG/MD yang hanya punya **1 toko dalam sehari** (stay). Yang dinilai adalah "
           "**check-in pertama** hari itu: di luar rentang pagi dan siang dihitung terlambat, dan sebelum jam minimal menjadi temuan yang "
           "perlu di-adjust. Kosongkan shift yang tidak dipakai toko itu. Toko yang sebenarnya bukan toko shift: centang **Bukan toko shift**. "
           f"Hari dengan 2 toko atau lebih tetap memakai batas {batas_mobile(cfg):%H:%M}.")
if semua.empty:
    st.info("Belum ada toko stay. Daftar terisi otomatis setelah admin menyimpan laporan call di menu Update Data.")
    st.stop()

for p in sesi.daftar_periode():
    if js.perubahan_setelah_upload(repo, p["id"]):
        st.warning(f"Jam toko diubah setelah upload terakhir periode {p['id']}. "
                   "Laporan call perlu diunggah ulang oleh admin agar keterlambatan dihitung ulang.")

with st.expander("🔎 Filter", expanded=True):
    df = semua
    if u["peran"] == "admin":
        tl = ingat.multiselect("Team Leader", sorted(semua["tl_nama"].unique()), "tl_jam", "js_tl")
        df = df[df["tl_nama"].isin(tl)] if tl else df
    area = ingat.multiselect("Area", sorted(a for a in df["area"].unique() if a), "area", "js_area")
    df = df[df["area"].isin(area)] if area else df
    if st.checkbox("Hanya yang belum diisi", key="js_kosong"):
        df = df[df["status"] == js.STATUS[1]]
df = df.reset_index(drop=True)

belum = int((semua["status"] == js.STATUS[1]).sum())
if belum:
    st.warning(f"{belum} dari {len(semua)} toko belum diisi jam masuknya. Keterlambatan di toko itu belum dinilai.")
if df.empty:
    st.info("Tidak ada toko pada filter ini.")
    st.stop()

# Jam ditampilkan sebagai teks: kolom yang seluruhnya kosong tidak dikenali sebagai jam oleh st.data_editor
tabel = df.assign(**{j: df[j].map(lambda v: f"{v:%H:%M}" if v else "") for j in js.JAM})
jam = {j: st.column_config.TextColumn(label, help="Format HH:MM, contoh 07:00") for j, label in
       zip(js.JAM, ("Pagi: jam minimal", "Pagi: jam maksimal", "Siang: jam minimal", "Siang: jam maksimal"))}
# Kunci widget memuat filter: pilihan lain = tabel baru, sehingga edit tidak menempel ke baris toko yang salah
kunci = f"js_{st.session_state.get('js_versi', 0)}_{hash(tuple(df['kode_toko']))}"
edit = st.data_editor(tabel, hide_index=True, use_container_width=True, key=kunci, disabled=["tl_nama", "area", "kode_toko", "status"],
                      column_order=["tl_nama", "area", "kode_toko", *js.JAM, "bukan_shift", "status"],
                      column_config={"tl_nama": "TL", "area": "Area", "kode_toko": "Nama Outlet", **jam, "status": "Status",
                                     "bukan_shift": st.column_config.CheckboxColumn(
                                         "Bukan toko shift", help="Centang bila toko ini terbaca 1 toko sehari tetapi bukan toko shift. "
                                         f"Hari kerja di toko ini dinilai dengan batas mobile {batas_mobile(cfg):%H:%M}.")})
if st.button("💾 Simpan jam toko", type="primary"):
    perubahan = js.beda(tabel, edit)
    if not perubahan:
        st.info("Tidak ada perubahan.")
    else:
        try:
            n = js.simpan(repo, u, perubahan)
        except (GagalValidasi, TidakBerwenang) as e:
            st.error(str(e))
        else:
            st.session_state["js_versi"] = st.session_state.get("js_versi", 0) + 1
            st.session_state["js_pesan"] = f"Jam {n} toko tersimpan. Berlaku setelah laporan call diunggah ulang."
            sesi.muat_ulang()
            st.rerun()
