"""Login memakai nama pengguna + password (bcrypt di database, dicek lewat fungsi SQL)."""
from __future__ import annotations

import streamlit as st

from core import sesi


def login(username: str, password: str) -> dict | None:
    hasil = sesi.repo().rpc("verifikasi_login", {"p_username": username, "p_password": password})
    if not hasil:
        return None
    r = hasil[0]
    return {"id": r["user_id"], "nama": r["nama_user"], "peran": r["peran_user"],
            "wilayah": r["wilayah_user"], "wajib_ganti": bool(r["wajib_ganti"])}


def keluar() -> None:
    st.session_state.pop("pengguna", None)
    st.session_state.pop("preview", None)
    st.session_state.pop("_filter_ingat", None)


def wajib_peran(*peran: str) -> dict:
    """Dipanggil di awal tiap halaman; query tetap dibatasi di lapisan service."""
    u = sesi.pengguna()
    if not u:
        st.error("Silakan login terlebih dahulu.")
        st.stop()
    if peran and u["peran"] not in peran:
        st.error("Anda tidak memiliki akses ke halaman ini.")
        st.stop()
    return u
