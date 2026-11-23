"""Pembantu khusus Streamlit: koneksi (cache), konfigurasi (cache), sesi login."""
from __future__ import annotations

import streamlit as st

from core.db import Repo
from services import konfigurasi


@st.cache_resource(show_spinner=False)
def repo() -> Repo:
    from supabase import create_client
    s = st.secrets["supabase"]
    return Repo(create_client(s["url"], s["service_key"]))   # service key hanya di secrets, tidak di kode


@st.cache_data(ttl=60, show_spinner=False)
def cfg() -> dict:
    return konfigurasi.muat_cfg(repo())


@st.cache_data(ttl=60, show_spinner=False)
def status_koneksi() -> bool:
    return repo().cek()


def muat_ulang() -> None:
    """Panggil setelah ada perubahan data agar tampilan tidak memakai cache lama."""
    st.cache_data.clear()


def pengguna() -> dict | None:
    return st.session_state.get("pengguna")


# ---- Pembungkus cache untuk query baca (kunci cache memuat data pengguna, jadi tidak tertukar antar TL) ----
from services import data_service as _ds   # noqa: E402


@st.cache_data(ttl=60, show_spinner=False)
def daftar_periode() -> list[dict]:
    return _ds.daftar_periode(repo())


@st.cache_data(ttl=60, show_spinner=False)
def tabel_skor(periode: str, user: dict):
    return _ds.tabel_skor(repo(), periode, user)


@st.cache_data(ttl=60, show_spinner=False)
def manpower_tim(periode: str, user: dict):
    return _ds.manpower_tim(repo(), periode, user)


@st.cache_data(ttl=60, show_spinner=False)
def ringkasan_manpower(periode: str, id_manpower: str, user: dict):
    return _ds.ringkasan_manpower(repo(), periode, id_manpower, user)


@st.cache_data(ttl=60, show_spinner=False)
def detail_temuan(periode: str, id_manpower: str, user: dict):
    return _ds.detail_temuan(repo(), periode, id_manpower, user)


@st.cache_data(ttl=60, show_spinner=False)
def adjustment_disetujui(periode: str, id_manpower: str, user: dict):
    return _ds.adjustment_disetujui(repo(), periode, id_manpower, user)


@st.cache_data(ttl=60, show_spinner=False)
def tren(id_manpower: str, user: dict):
    return _ds.tren(repo(), id_manpower, user)


from services import analisis_service as _an  # noqa: E402


@st.cache_data(ttl=60, show_spinner=False)
def kesalahan(periode: str, user: dict):
    return _an.kesalahan_long(repo(), cfg(), periode, user)


@st.cache_data(ttl=60, show_spinner=False)
def detail_scope(periode: str, user: dict):
    return _ds.detail_scope(repo(), periode, user)
