"""Tema tampilan: warna, layout, dan komponen mengikuti gaya stock_app ultrajaya
(menu di atas, header merek, kartu putih, tabel header gelap, badge status).

Semua warna ada di TEMA. Logo: taruh file di assets/logo.png (atau .jpg/.svg); bila tidak ada, dipakai lencana "KPI".
"""
from __future__ import annotations

import base64
import html
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import streamlit as st

from ui.htmltabel import K, esc, tabel_html  # noqa: F401  (K diekspor untuk halaman)

NAMA_PERUSAHAAN = "PT Ultrajaya"
NAMA_SISTEM = "KPI Dashboard & Analysis"

TEMA = {
    "latar": "#F1F5F9", "kartu": "#FFFFFF", "garis": "#E2E8F0", "teks": "#0F172A", "teks_redup": "#64748B",
    "primer": "#2563EB", "biru_teks": "#3B5BDB", "hijau": "#059669", "merah": "#E11D48", "kuning": "#D97706",
    "header_tabel": "#0B0F19", "zebra_a": "#F3F6FD", "zebra_b": "#F0FAF4", "nav_aktif": "#E2E8F0",
    "header_filter": "#E3EAF4", "radius": "14px",
}
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
CSS_TAMBAHAN = ""   # CSS khusus tambahan bila perlu


def tanggal_indonesia(d=None) -> str:
    from services.umum import hari_ini
    d = d or hari_ini()
    return f"{HARI[d.weekday()]}, {d.day} {BULAN[d.month - 1]} {d.year}"


def warna_skor(skor) -> str:
    if skor is None:
        return TEMA["teks_redup"]
    return TEMA["hijau"] if skor >= 80 else TEMA["kuning"] if skor >= 70 else TEMA["merah"]


def _css() -> str:
    t = TEMA
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, [data-testid="stMarkdownContainer"], button, input, textarea, select {{ font-family: 'Inter', 'Source Sans Pro', sans-serif !important; }}
.stApp {{ background: {t['latar']}; color: {t['teks']}; }}
[data-testid="stHeader"] {{ background: #FFFFFF; border-bottom: 1px solid {t['garis']}; }}
[data-testid="stSidebar"] {{ display: none; }}
.block-container {{ max-width: 1120px; padding: calc(3.75rem + 5px) 1rem 3rem; }}
h1, h2, h3 {{ color: {t['teks']}; letter-spacing: -0.01em; font-weight: 700; }}
.brand {{ display: flex; align-items: center; gap: 12px; }}
.logo {{ width: 44px; height: 44px; border-radius: 12px; background: linear-gradient(135deg, #1D4ED8, #E11D48); color: #fff;
        display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: .85rem; letter-spacing: .02em; }}
.logo-img {{ height: 54px; width: auto; background: #fff; border: 1px solid {t['garis']}; border-radius: 10px; padding: 3px 8px; }}
.brand-judul {{ font-weight: 700; font-size: 1.05rem; line-height: 1.2; }}
.brand-sub {{ color: {t['teks_redup']}; font-size: .74rem; }}
.chips {{ display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; }}
.chip {{ display: inline-flex; align-items: center; gap: 6px; background: #fff; border: 1px solid {t['garis']}; border-radius: 999px;
        padding: 5px 12px; font-size: .72rem; font-weight: 600; }}
.dot {{ width: 8px; height: 8px; border-radius: 50%; background: {t['hijau']}; display: inline-block; }}
.dot.off {{ background: {t['merah']}; }}
.judul-seksi {{ font-size: 1.05rem; font-weight: 700; margin: 8px 0 0; }}
.cap-biru {{ color: {t['primer']}; font-size: .76rem; margin-bottom: 10px; }}
.panel-judul {{ display: flex; justify-content: space-between; align-items: center; font-weight: 700; font-size: .98rem; margin-bottom: 8px; }}
.kartu {{ background: {t['kartu']}; border: 1px solid {t['garis']}; border-radius: {t['radius']}; padding: 15px 18px; height: 100%;
         display: flex; justify-content: space-between; align-items: center; gap: 10px; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
.kartu .lbl {{ color: #475569; font-size: .68rem; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; }}
.kartu .val {{ font-size: 1.7rem; font-weight: 800; line-height: 1.3; }}
.kartu .sub {{ color: {t['primer']}; font-size: .72rem; font-weight: 600; }}
.kartu .ikon {{ width: 42px; height: 42px; border-radius: 12px; background: #EEF2FF; display: flex; align-items: center;
               justify-content: center; font-size: 1.25rem; flex-shrink: 0; }}
.kartu.kecil {{ display: block; padding: 12px 18px; }}
.kartu.kecil .lbl {{ text-transform: none; letter-spacing: 0; font-weight: 500; font-size: .76rem; }}
.kartu.kecil .val {{ font-size: 1.4rem; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: #fff; border: 1px solid {t['garis']} !important; border-radius: {t['radius']} !important;
        box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
[data-testid="stExpander"] {{ background: #fff; border: 1px solid {t['garis']}; border-radius: 12px; overflow: hidden; }}
[data-testid="stExpander"] summary {{ background: {t['header_filter']}; font-weight: 600; font-size: .86rem; padding: .6rem 1rem; }}
button[data-baseweb="tab"] {{ font-weight: 600; font-size: .86rem; }}
button[data-baseweb="tab"][aria-selected="true"] {{ color: {t['primer']}; }}
[data-baseweb="tab-highlight"] {{ background-color: {t['primer']}; }}
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {{ border-radius: 10px; border: 1px solid {t['garis']};
        background: #fff; color: {t['teks']}; font-weight: 500; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ border-color: {t['primer']}; color: {t['primer']}; }}
.stButton > button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"] {{
        background: {t['primer']}; border-color: {t['primer']}; color: #fff; }}
[data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-baseweb="textarea"] {{ background: #fff; border-radius: 8px; border-color: {t['garis']}; }}
[data-testid="stFileUploaderDropzone"] {{ background: #fff; border: 1px solid {t['garis']}; border-radius: 10px; }}
.tbl-wrap {{ overflow: auto; border: 1px solid {t['garis']}; border-radius: 12px; background: #fff; }}
table.tbl {{ width: 100%; border-collapse: collapse; font-size: .8rem; }}
table.tbl th {{ position: sticky; top: 0; z-index: 1; background: {t['header_tabel']}; color: #fff; text-transform: uppercase; font-size: .68rem;
               letter-spacing: .05em; padding: 12px 10px; text-align: left; white-space: nowrap; }}
table.tbl td {{ padding: 9px 10px; border-bottom: 1px solid #EDF1F6; vertical-align: middle; }}
table.tbl tbody tr:nth-child(odd) td {{ background: {t['zebra_a']}; }}
table.tbl tbody tr:nth-child(even) td {{ background: {t['zebra_b']}; }}
table.tbl td.num, table.tbl th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
table.tbl td.panjang {{ max-width: 320px; white-space: normal; }}
table.tbl td.skor {{ white-space: nowrap; }}
.merah-tebal {{ color: {t['merah']}; font-weight: 700; }}
.nol {{ color: #94A3B8; }}
.tag {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .72rem; font-weight: 700; white-space: nowrap; }}
.t-hijau {{ background: #DCFCE7; color: #15803D; }} .t-kuning {{ background: #FEF3C7; color: #B45309; }}
.t-merah {{ background: #FEE2E2; color: #B91C1C; }} .t-biru {{ background: #DBEAFE; color: #1D4ED8; }}
.t-abu {{ background: #E2E8F0; color: #475569; }} .t-outline {{ background: #fff; border: 1px solid #CBD5E1; color: {t['teks']}; }}
.bar {{ display: inline-block; width: 84px; height: 7px; background: #E2E8F0; border-radius: 99px; overflow: hidden; vertical-align: middle; margin-right: 8px; }}
.bar > span {{ display: block; height: 100%; }}
.t-hijau-bg {{ background: #10B981; }} .t-kuning-bg {{ background: #F59E0B; }} .t-merah-bg {{ background: #F43F5E; }}
.skor-angka {{ font-variant-numeric: tabular-nums; }}
.tbl-cap {{ color: {t['teks_redup']}; font-size: .72rem; margin: 4px 2px 0; }}
.tbl-kosong {{ background: #fff; border: 1px dashed {t['garis']}; border-radius: 12px; padding: 22px; text-align: center; color: {t['teks_redup']}; font-size: .85rem; }}
{CSS_TAMBAHAN}
</style>"""


def terapkan() -> None:
    st.markdown(_css(), unsafe_allow_html=True)


@lru_cache(maxsize=1)
def _logo_html() -> str:
    folder = Path(__file__).resolve().parent.parent / "assets"
    for nama, mime in (("logo.png", "image/png"), ("logo.jpg", "image/jpeg"), ("logo.svg", "image/svg+xml")):
        f = folder / nama
        if f.exists():
            return f'<img class="logo-img" alt="logo" src="data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}">'
    return '<div class="logo">KPI</div>'


def ikon_halaman() -> str:
    """Ikon tab browser: logo bila ada di assets/, kalau tidak emoji."""
    for nama in ("logo.png", "logo.jpg"):
        f = Path(__file__).resolve().parent.parent / "assets" / nama
        if f.exists():
            return str(f)
    return "📊"


def brand_html(sub: str = "") -> str:
    sub = sub or f"{NAMA_PERUSAHAAN} KPI System • {tanggal_indonesia()}"
    return (f'<div class="brand">{_logo_html()}<div><div class="brand-judul">{esc(NAMA_SISTEM)}</div>'
            f'<div class="brand-sub">{esc(sub)}</div></div></div>')


def chips_html(terhubung: bool, user: dict | None = None) -> str:
    status = (f'<span class="chip"><span class="dot"></span>Supabase Connected</span>' if terhubung
              else '<span class="chip"><span class="dot off"></span>Supabase Terputus</span>')
    orang = ""
    if user:
        peran = "Admin" if user["peran"] == "admin" else f"TL {user.get('wilayah') or ''}".strip()
        orang = f'<span class="chip">👤 {esc(user["nama"])} · {esc(peran)}</span>'
    return f'<div class="chips">{orang}{status}</div>'


def header(judul: str, sub: str = "", ikon: str = "") -> None:
    """Judul seksi halaman (bukan header merek): judul tebal + keterangan biru kecil."""
    st.markdown(f'<div class="judul-seksi">{esc((ikon + " ") if ikon else "")}{esc(judul)}</div>'
                + (f'<div class="cap-biru">{esc(sub)}</div>' if sub else ""), unsafe_allow_html=True)


@contextmanager
def panel(judul: str = "", ikon: str = ""):
    """Kotak putih bersudut membulat dengan judul tebal dan ikon di kanan."""
    with st.container(border=True):
        if judul:
            st.markdown(f'<div class="panel-judul"><span>{esc(judul)}</span><span>{esc(ikon)}</span></div>', unsafe_allow_html=True)
        yield


def badge(kategori: str | None) -> str:
    from ui.htmltabel import KATEGORI_WARNA, tag
    return tag(KATEGORI_WARNA.get(kategori or "", "abu"), kategori or "-")


def kartu(label: str, nilai: str, sub: str = "", warna: str | None = None, html_nilai: bool = False,
          ikon: str | None = None, kecil: bool = False) -> str:
    """HTML satu kartu metrik. Semua teks di-escape (nama dari file upload tidak dipercaya)."""
    isi = nilai if html_nilai else esc(nilai)
    gaya = f' style="color:{warna}"' if warna else ""
    ikon_html = f'<div class="ikon">{esc(ikon)}</div>' if ikon else ""
    sub_html = f'<div class="sub">{esc(sub)}</div>' if sub else ""
    return (f'<div class="kartu{" kecil" if kecil else ""}"><div><div class="lbl">{esc(label)}</div>'
            f'<div class="val"{gaya}>{isi}</div>{sub_html}</div>{ikon_html}</div>')


def baris_kartu(daftar: list[str]) -> None:
    for kolom, isi in zip(st.columns(len(daftar)), daftar):
        kolom.markdown(isi, unsafe_allow_html=True)


def tabel(df, kolom: list[dict], tinggi: int = 420, maks_baris: int = 500) -> None:
    st.markdown(tabel_html(df, kolom, tinggi, maks_baris), unsafe_allow_html=True)
