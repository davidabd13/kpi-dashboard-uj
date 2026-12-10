"""Titik masuk aplikasi: login, ganti password pertama, lalu menu (di atas) sesuai peran."""
import streamlit as st

from core import auth, sesi
from ui import tema

st.set_page_config(page_title="KPI Dashboard MD & SPG", page_icon=tema.ikon_halaman(), layout="wide")
tema.terapkan()


def layar_login() -> None:
    _, tengah, _ = st.columns([1, 1.6, 1])
    with tengah:
        st.markdown(tema.brand_html(), unsafe_allow_html=True)
        st.write("")
        with tema.panel("Login", "🔐"):
            with st.form("form_login", border=False):
                username = st.text_input("Nama pengguna")
                password = st.text_input("Password", type="password")
                kirim = st.form_submit_button("Masuk", use_container_width=True, type="primary")
        if kirim:
            try:
                user = auth.login(username, password)
            except Exception as e:  # noqa: BLE001
                st.error(f"Tidak dapat terhubung ke database: {e}. Jika project Supabase sedang pause, aktifkan kembali.")
                return
            if user:
                st.session_state["pengguna"] = user
                st.rerun()
            st.error("Nama pengguna atau password salah (akun terkunci 15 menit setelah 5x salah).")


def layar_ganti_password(user: dict) -> None:
    _, tengah, _ = st.columns([1, 1.6, 1])
    with tengah:
        st.markdown(tema.brand_html(), unsafe_allow_html=True)
        st.write("")
        with tema.panel("Ganti password", "🔑"):
            st.caption(f"Halo {user['nama']}, demi keamanan ganti password awal Anda.")
            with st.form("form_ganti", border=False):
                baru = st.text_input("Password baru (min. 5 karakter)", type="password")
                ulang = st.text_input("Ulangi password baru", type="password")
                kirim = st.form_submit_button("Simpan", use_container_width=True, type="primary")
        if kirim:
            if baru != ulang:
                st.error("Kedua password tidak sama")
            else:
                try:
                    sesi.repo().rpc("ubah_password", {"p_user": user["id"], "p_password_baru": baru})
                except Exception as e:  # noqa: BLE001
                    st.error(str(e))
                else:
                    user["wajib_ganti"] = False
                    st.session_state["pengguna"] = user
                    st.rerun()


user = sesi.pengguna()
if not user:
    layar_login()
    st.stop()
if user["wajib_ganti"]:
    layar_ganti_password(user)
    st.stop()

menu = [
    st.Page("halaman/ringkasan.py", title="Dashboard Utama", icon="🏠", default=True),
    st.Page("halaman/scorecard.py", title="Scorecard Manpower", icon="📋"),
]
if user["peran"] == "tl":
    menu += [st.Page("halaman/tim_saya.py", title="Tim Saya", icon="👥"),
             st.Page("halaman/jadwal_shift.py", title="Jadwal Shift", icon="🗓️"),
             st.Page("halaman/adjustment.py", title="Adjustment", icon="✏️"),
             st.Page("halaman/laporan.py", title="Laporan", icon="📤")]
if user["peran"] == "admin":
    menu += [st.Page("halaman/jadwal_shift.py", title="Jadwal Shift", icon="🗓️"),
             st.Page("halaman/laporan.py", title="Laporan", icon="📤"),
             st.Page("halaman/persetujuan.py", title="Persetujuan", icon="✅"),
             st.Page("halaman/update_data.py", title="Update Data (Admin)", icon="📦"),
             st.Page("halaman/pengaturan.py", title="Pengaturan", icon="⚙️")]
halaman = st.navigation(menu, position="top")

# Header merek: logo + judul di kiri; status, pengguna, muat ulang, keluar di kanan
kiri, kanan, b_muat, b_keluar = st.columns([4.2, 3.4, 0.55, 1.15], vertical_alignment="center")
kiri.markdown(tema.brand_html(), unsafe_allow_html=True)
kanan.markdown(tema.chips_html(sesi.status_koneksi(), user), unsafe_allow_html=True)
if b_muat.button("🔄", help="Muat ulang data", use_container_width=True):
    sesi.muat_ulang()
    st.rerun()
if b_keluar.button("🚪 Keluar", use_container_width=True):
    auth.keluar()
    st.rerun()
st.write("")
halaman.run()
