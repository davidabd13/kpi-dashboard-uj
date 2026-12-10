"""Ingat pilihan filter saat pindah halaman. Hilang bila browser di-refresh atau logout.

Streamlit membuang state widget ketika halamannya ditinggalkan. Pilihan disalin ke penyimpanan sesi terpisah
(`_filter_ingat`) lalu dikembalikan ke widget saat halaman dibuka lagi. Kunci yang sama dipakai bersama antar halaman
(mis. "periode", "area"), sehingga memilih sekali berlaku di semua halaman.
"""
from __future__ import annotations

import streamlit as st

KUNCI_SESI = "_filter_ingat"


def _simpanan() -> dict:
    return st.session_state.setdefault(KUNCI_SESI, {})


def lupakan() -> None:
    st.session_state.pop(KUNCI_SESI, None)


def selectbox(label: str, options, kunci_ingat: str, key: str, **kw):
    opsi = list(options)
    tersimpan = _simpanan().get(kunci_ingat)
    if key not in st.session_state:
        if tersimpan in opsi:
            st.session_state[key] = tersimpan
    elif st.session_state[key] not in opsi:          # pilihan yang tersedia berubah
        del st.session_state[key]
    nilai = st.selectbox(label, opsi, key=key, **kw)
    _simpanan()[kunci_ingat] = nilai
    return nilai


def multiselect(label: str, options, kunci_ingat: str, key: str, **kw):
    opsi = list(options)
    sumber = st.session_state[key] if key in st.session_state else _simpanan().get(kunci_ingat, [])
    st.session_state[key] = [x for x in sumber if x in opsi]
    nilai = st.multiselect(label, opsi, key=key, **kw)
    _simpanan()[kunci_ingat] = list(nilai)
    return nilai
