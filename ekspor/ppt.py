"""Pembuat PPT Monthly Review dari template Blesscom (python-pptx).

Template dipertahankan apa adanya (desain, dekorasi, font). Yang diisi: tanggal cover, judul, tabel Kuota Manpower,
Absensi, dan Target Call. Slide Activity Own & Comp dan Key Issue dibiarkan sebagai slide pembatas kosong.
Tabel di template punya jumlah baris tetap; bila data lebih banyak, slide disalin otomatis (halaman lanjutan).
"""
from __future__ import annotations

import copy
import datetime as dt
import io
import math
from pathlib import Path

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT  # noqa: F401  (dipakai untuk menyalin relasi)
from pptx.oxml.ns import qn

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
INCI = 914400


def tanggal_id(d: dt.date) -> str:
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def teks_periode(awal: dt.date, akhir: dt.date) -> str:
    return f"{awal.day} – {akhir.day} {BULAN[akhir.month - 1]} {akhir.year}"


# ---------------------------------------------------------------- utilitas slide
def _pos(prs, slide) -> int:
    return [s.slide_id for s in prs.slides].index(slide.slide_id)


def _pindah(prs, slide, ke: int) -> None:
    lst = prs.slides._sldIdLst
    el = lst[_pos(prs, slide)]
    lst.remove(el)
    lst.insert(ke, el)


def _klon(prs, sumber):
    """Salinan slide (bentuk, grup, tabel, gambar) ditaruh persis setelah slide sumber."""
    baru = prs.slides.add_slide(sumber.slide_layout)
    for sh in list(baru.shapes):
        sh._element.getparent().remove(sh._element)
    for sh in sumber.shapes:
        el = copy.deepcopy(sh._element)
        for node in el.iter():
            for atr, rid in list(node.attrib.items()):
                if atr.startswith("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"):
                    rel = sumber.part.rels[rid]
                    node.set(atr, baru.part.relate_to(rel.target_part, rel.reltype) if not rel.is_external
                             else baru.part.relate_to(rel.target_ref, rel.reltype, is_external=True))
        baru.shapes._spTree.append(el)
    _pindah(prs, baru, _pos(prs, sumber) + 1)
    return baru


def _hapus(shape) -> None:
    shape._element.getparent().remove(shape._element)


def _teks(shape) -> str:
    return shape.text_frame.text.strip() if shape.has_text_frame else ""


def _cari_teks(slide, awalan: str):
    return next((s for s in slide.shapes if s.has_text_frame and _teks(s).startswith(awalan)), None)


def _tabel_di_bawah(slide, label):
    """Tabel yang berada tepat di bawah kotak label (toleransi posisi)."""
    kandidat = [s for s in slide.shapes if s.has_table and 0 <= s.top - label.top <= 0.95 * INCI and abs(s.left - label.left) <= 0.35 * INCI]
    return min(kandidat, key=lambda s: s.top - label.top) if kandidat else None


# ---------------------------------------------------------------- isi tabel
def _rpr_cadangan(proto_tr):
    """rPr (format huruf) per kolom dari baris prototipe; kolom tanpa run meminjam kolom lain."""
    daftar = []
    for tc in proto_tr.findall(qn("a:tc")):
        r = tc.find(".//" + qn("a:r"))
        daftar.append(copy.deepcopy(r.find(qn("a:rPr"))) if r is not None and r.find(qn("a:rPr")) is not None else None)
    pertama = next((x for x in daftar if x is not None), None)
    return [x if x is not None else pertama for x in daftar]


def _set_teks(cell, teks: str, rpr) -> None:
    teks = teks if teks != "" else "\xa0"        # sel kosong tetap berisi spasi tak-putus seperti template (menjaga tinggi baris)
    tf = cell.text_frame
    for ekstra in tf.paragraphs[1:]:
        ekstra._p.getparent().remove(ekstra._p)
    p = tf.paragraphs[0]
    runs = p.runs
    if runs:
        runs[0].text = teks
        for r in runs[1:]:
            r._r.getparent().remove(r._r)
    else:
        r = p.add_run()
        r.text = teks
        if rpr is not None:
            lama = r._r.find(qn("a:rPr"))
            if lama is not None:
                r._r.remove(lama)
            r._r.insert(0, copy.deepcopy(rpr))


def _isi_tabel(shape, baris: list[list[str]]) -> None:
    """Kosongkan baris data tabel lalu isi dengan `baris` (header dipertahankan, baris data pertama jadi contoh format)."""
    tbl = shape.table
    trs = list(tbl._tbl.tr_lst)
    proto = copy.deepcopy(trs[1])
    cadangan = _rpr_cadangan(trs[1])
    for tr in trs[1:]:
        tbl._tbl.remove(tr)
    for _ in baris:
        tbl._tbl.append(copy.deepcopy(proto))
    for i, nilai in enumerate(baris, start=1):
        for j, v in enumerate(nilai):
            _set_teks(tbl.cell(i, j), str(v).replace("\n", " "), cadangan[j] if j < len(cadangan) else None)
    shape.height = sum(r.height for r in tbl.rows)


def _isi_sel(tbl, baris: int, kolom: int, teks: str) -> None:
    c = tbl.cell(baris, kolom)
    rpr = None
    r = c._tc.find(".//" + qn("a:r"))
    if r is not None and r.find(qn("a:rPr")) is not None:
        rpr = r.find(qn("a:rPr"))
    _set_teks(c, teks, rpr)


def _lebarkan(shape, kiri_inci: float, lebar_inci: float) -> None:
    """Judul dengan nama bulan panjang ("November") bisa lebih lebar dari kotak template: lebarkan agar tidak terpotong."""
    shape.left, shape.width = int(kiri_inci * INCI), int(lebar_inci * INCI)
    shape.text_frame.word_wrap = True


def _ganti_run(shape, indeks: int, teks: str) -> None:
    runs = [r for p in shape.text_frame.paragraphs for r in p.runs]
    runs[indeks].text = teks


# ---------------------------------------------------------------- paginasi
def _halaman(prs, asli, blok: list[dict], hanya_awal: list, judul=None, nomor: bool = True) -> list:
    """blok: [{'label': teks label atau None, 'tabel': shape tabel (untuk slide tanpa label), 'baris': [[...]]}].
    Mengembalikan daftar slide (asli + lanjutan). Tabel tanpa baris dihapus bersama labelnya."""
    kap = []
    for b in blok:
        label = _cari_teks(asli, b["label"]) if b.get("label") else None
        tabel = _tabel_di_bawah(asli, label) if label is not None else b["tabel"](asli)
        kap.append(len(tabel.table.rows) - 1)
    n_hal = max([math.ceil(len(b["baris"]) / k) for b, k in zip(blok, kap)] + [1])
    slides = [asli] + [None] * (n_hal - 1)
    for i in range(1, n_hal):                                 # salin dari template murni sebelum diisi
        slides[i] = _klon(prs, slides[i - 1])
    for i, s in enumerate(slides):
        for b, k in zip(blok, kap):
            label = _cari_teks(s, b["label"]) if b.get("label") else None
            tabel = _tabel_di_bawah(s, label) if label is not None else b["tabel"](s)
            potong = b["baris"][i * k:(i + 1) * k]
            if not potong:
                if label is not None:
                    _hapus(label)
                _hapus(tabel)
                continue
            if nomor and b.get("nomor"):
                potong = [[str(i * k + n + 1)] + list(r[1:]) for n, r in enumerate(potong)]
            _isi_tabel(tabel, potong)
        if i > 0:
            for cari in hanya_awal:
                sh = cari(s)
                if sh is not None:
                    _hapus(sh)
        if judul and i > 0:                                   # halaman lanjutan: judul diganti (lebih pendek dari template)
            cari, atur = judul
            t = cari(s)
            if t is not None:
                atur(t, i + 1, n_hal)
    return slides


# ---------------------------------------------------------------- pembuat utama
def buat_ppt(data: dict, template: str | Path) -> bytes:
    """data: lihat services/laporan_service.data_ppt()."""
    prs = Presentation(str(template))
    s_cover, s_kuota, s_abs, s_call = prs.slides[0], prs.slides[3], prs.slides[5], prs.slides[7]
    wilayah, per = data["wilayah"], teks_periode(data["awal"], data["akhir"])

    # --- cover
    cover = _cari_teks(s_cover, "Jakarta,")
    if cover is not None:
        _ganti_run(cover, 0, f"Jakarta, {tanggal_id(data['tanggal_cetak'])}  ")

    # --- Target Call (diproses dari belakang agar indeks slide aman)
    judul_asli = next((sh for sh in s_call.shapes if sh.has_text_frame and "–" in _teks(sh) and _teks(sh).startswith("Target Call")), None)
    if judul_asli is not None:
        _ganti_run(judul_asli, 0, f"Target Call {per}")
        _lebarkan(judul_asli, 0.17, 9)
    cari_call = lambda s: next((sh for sh in s.shapes if sh.has_text_frame and "–" in _teks(sh) and _teks(sh).startswith("Target Call")), None)  # noqa: E731
    _halaman(prs, s_call, [
        {"label": "Target Call SPG", "baris": data["target_call"]["SPG"]},
        {"label": "Target Call MD MOD", "baris": data["target_call"]["MD MOD"]},
        {"label": "Target Call MD MIX", "baris": data["target_call"]["MD MIX"]},
    ], hanya_awal=[], judul=(cari_call, lambda t, i, n: _ganti_run(t, 0, f"Target Call (lanjutan {i}/{n})")))

    # --- Absensi
    judul_abs = next((sh for sh in s_abs.shapes if sh.has_text_frame and _teks(sh).startswith("Issue")), None)
    if judul_abs is not None:
        _ganti_run(judul_abs, 2, f" {per}")
        _lebarkan(judul_abs, 1.08, 9.5)
    ringkas = lambda s: next((sh for sh in s.shapes if sh.has_table and sh.table.cell(0, 0).text.strip().startswith("Total Team")), None)  # noqa: E731
    utama = lambda s: next((sh for sh in s.shapes if sh.has_table and sh.table.cell(0, 0).text.strip().upper().startswith("NAMA")), None)  # noqa: E731
    a = data["absensi"]
    ring = ringkas(s_abs)
    if ring is not None:
        for baris, nilai in enumerate((a["total_team"], a["issue_orang"], a["total_hari"])):
            _isi_sel(ring.table, baris, 1, str(nilai))
    baris_abs = a["rows"] or [["Tidak ada issue absensi", "", "", "", "", ""]]
    _halaman(prs, s_abs, [{"tabel": utama, "baris": baris_abs}], hanya_awal=[ringkas], nomor=False,
             judul=(lambda s: next((sh for sh in s.shapes if sh.has_text_frame and _teks(sh).startswith("Issue")), None),
                    lambda t, i, n: _ganti_run(t, 2, f" (lanjutan {i}/{n})")))

    # --- Kuota Manpower
    judul_k = _cari_teks(s_kuota, "KUOTA MANPOWER")
    if judul_k is not None:
        _ganti_run(judul_k, 0, f"KUOTA MANPOWER {wilayah.upper()}")
    n = data["total_team"]
    foot = next((sh for sh in s_kuota.shapes if sh.has_text_frame and "Vaccant" in sh.text_frame.text), None)
    if foot is not None:
        _ganti_run(foot, 0, f"{wilayah} ")
        _ganti_run(foot, 2, f" manpower : {n}")
        _ganti_run(foot, 4, " : 0")
        _ganti_run(foot, 5, f"Total Team : {n}")
    _halaman(prs, s_kuota, [
        {"label": "Manpower SPG", "baris": data["kuota"]["SPG"], "nomor": True},
        {"label": "Manpower MD MOD", "baris": data["kuota"]["MD MOD"], "nomor": True},
        {"label": "Manpower MD MIX", "baris": data["kuota"]["MD MIX"], "nomor": True},
    ], hanya_awal=[lambda s: next((sh for sh in s.shapes if sh.has_text_frame and "Vaccant" in sh.text_frame.text), None)],
        judul=(lambda s: _cari_teks(s, "KUOTA MANPOWER"), lambda t, i, n: _ganti_run(t, 0, f"KUOTA MANPOWER {wilayah.upper()} ({i}/{n})")))

    bio = io.BytesIO()
    prs.save(bio)
    return bio.getvalue()
