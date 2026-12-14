"""Pembuat PPT Monthly Review dari template Blesscom (python-pptx).

Template dipertahankan apa adanya (desain, dekorasi, font). Yang diisi: tanggal cover, judul, tabel Kuota Manpower,
Absensi, dan Target Call. Slide Activity Own & Comp dan Key Issue dibiarkan sebagai slide pembatas kosong.
Tabel di template punya jumlah baris tetap. Bila data melebihi kapasitas template, tinggi baris dan ukuran huruf
mengecil otomatis (tetap SATU slide per bagian); tabel yang di bawah kapasitas template tidak diubah. Slide lanjutan
hanya cadangan untuk jumlah yang ekstrem (huruf akan di bawah 9 pt).
"""
from __future__ import annotations

import copy
import datetime as dt
import io
import math
from pathlib import Path

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT  # noqa: F401  (dipakai untuk menyalin relasi)
from pptx.enum.text import MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
INCI = 914400
BAWAH = int(10.9 * INCI)          # batas bawah area tabel pada slide 11,25 inci
HURUF_MIN = 9.0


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


# ---------------------------------------------------------------- geometri & penyesuaian ukuran
def _param_tabel(shape) -> tuple[float, int]:
    """(ukuran huruf template, tinggi baris efektif template dalam EMU)."""
    r1 = shape.table.rows[1]
    ukuran = next((r.font.size.pt for c in r1.cells for r in c.text_frame.paragraphs[0].runs if r.font.size), None)
    font0 = ukuran or 16.0
    return font0, max(int(r1.height), int(font0 * 1.2 / 72 * INCI))


def _geom(slide, label_teks: str | None, tabel=None) -> dict:
    lb = _cari_teks(slide, label_teks) if label_teks else None
    tb = tabel if tabel is not None else _tabel_di_bawah(slide, lb)
    font0, h0 = _param_tabel(tb)
    return {"label_top": lb.top if lb is not None else None, "tbl_top": tb.top, "tbl_h": tb.height,
            "cap": len(tb.table.rows) - 1, "font0": font0, "h0": h0}


def _blok(slide, label_teks: str):
    lb = _cari_teks(slide, label_teks)
    return lb, (_tabel_di_bawah(slide, lb) if lb is not None else None)


def _atur_baris(shape, h: int, g: dict, baris_per_huruf: float = 1.5) -> None:
    """Semua baris setinggi h (EMU); huruf mengecil sebanding agar baris tidak membengkak."""
    font = min(g["font0"], h / INCI * 72 / baris_per_huruf)
    skala = font / g["font0"]
    tbl = shape.table
    for baris in tbl.rows:
        baris.height = Emu(int(h))
        for sel in baris.cells:
            if skala < 1:
                sel.margin_top = sel.margin_bottom = Emu(0)
                sel.vertical_anchor = MSO_ANCHOR.MIDDLE
            for p in sel.text_frame.paragraphs:
                for r in p.runs:
                    if skala < 1:
                        r.font.size = Pt(round((r.font.size.pt if r.font.size else g["font0"]) * skala, 1))
    shape.height = Emu(int(h) * len(tbl.rows))


def _tata_kuota(s, jumlah: list[int], G: list[dict]) -> None:
    n_spg, n_mod, n_mix = jumlah
    if n_spg <= G[0]["cap"] and n_mod <= G[1]["cap"] and n_mix <= G[2]["cap"]:
        return                                              # muat di template: tampilan persis template
    kiri = [(b, n, g) for b, n, g in ((_blok(s, "Manpower SPG"), n_spg, G[0]), (_blok(s, "Manpower MD MOD"), n_mod, G[1])) if b[1] is not None]
    if kiri:
        label_h = G[1]["tbl_top"] - G[1]["label_top"]
        jeda = max(G[1]["label_top"] - (G[0]["tbl_top"] + G[0]["tbl_h"]), int(0.04 * INCI))
        sisa = BAWAH - G[0]["tbl_top"] - (len(kiri) - 1) * (label_h + jeda)
        h = min(min(g["h0"] for _, _, g in kiri), sisa // sum(n + 1 for _, n, _ in kiri))
        y = G[0]["tbl_top"]
        for i, ((lb, tb), n, g) in enumerate(kiri):
            if i == 0:
                lb.top, tb.top = G[0]["label_top"], G[0]["tbl_top"]
            else:
                lb.top = y + jeda
                tb.top = lb.top + label_h
            _atur_baris(tb, h, g)
            y = tb.top + tb.height
    lb, tb = _blok(s, "Manpower MD MIX")
    if tb is not None and n_mix > G[2]["cap"]:
        foot = next((sh for sh in s.shapes if sh.has_text_frame and "Vaccant" in sh.text_frame.text), None)
        batas = (foot.top - int(0.25 * INCI)) if foot is not None else BAWAH
        _atur_baris(tb, min(G[2]["h0"], (batas - tb.top) // (n_mix + 1)), G[2])


def _tata_call(s, jumlah: list[int], G: list[dict]) -> None:
    n_spg, n_mod, n_mix = jumlah
    if n_spg <= G[0]["cap"] and n_mod <= G[1]["cap"] and n_mix <= G[2]["cap"]:
        return
    atas = [(b, n, g) for b, n, g in ((_blok(s, "Target Call SPG"), n_spg, G[0]), (_blok(s, "Target Call MD MOD"), n_mod, G[1])) if b[1] is not None]
    lb_mix, tb_mix = _blok(s, "Target Call MD MIX")
    label_h = G[2]["tbl_top"] - G[2]["label_top"]
    jeda = max(G[2]["label_top"] - max(G[0]["tbl_top"] + G[0]["tbl_h"], G[1]["tbl_top"] + G[1]["tbl_h"]), int(0.04 * INCI))
    baris_atas = (max(n for _, n, _ in atas) + 1) if atas else 0
    baris_mix = (n_mix + 1) if tb_mix is not None else 0
    y_atas = G[0]["tbl_top"]
    sisa = BAWAH - y_atas - ((jeda + label_h) if atas and baris_mix else 0)
    h = min(G[0]["h0"], sisa // max(baris_atas + baris_mix, 1))
    for (lb, tb), n, g in atas:
        tb.top = y_atas
        _atur_baris(tb, h, g)
    if tb_mix is not None:
        if atas:
            lb_mix.top = y_atas + baris_atas * h + jeda
            tb_mix.top = lb_mix.top + label_h
        _atur_baris(tb_mix, h, G[2])


def _tata_absen(s, jumlah: list[int], G: list[dict]) -> None:
    n = jumlah[0]
    if n <= G[0]["cap"]:
        return
    tb = next((sh for sh in s.shapes if sh.has_table and sh.table.cell(0, 0).text.strip().upper().startswith("NAMA")), None)
    if tb is not None:
        _atur_baris(tb, min(G[0]["h0"], (BAWAH - tb.top) // (n + 1)), G[0], baris_per_huruf=2.4)   # kolom Reason bisa 2 baris


# ---------------------------------------------------------------- paginasi
def _halaman(prs, asli, blok: list[dict], hanya_awal: list, judul=None, nomor: bool = True, tata=None) -> list:
    """blok: [{'label': teks label atau None, 'tabel': fungsi pencari tabel (bila tanpa label), 'baris': [[...]], 'kap': kapasitas keras}].
    Satu halaman bila baris <= kapasitas keras (tabel menyesuaikan lewat `tata`); lebih dari itu dipecah ke slide lanjutan.
    Tabel tanpa baris dihapus bersama labelnya."""
    G = [_geom(asli, b["label"]) if b.get("label") else _geom(asli, None, b["tabel"](asli)) for b in blok]
    kap = [b["kap"] for b in blok]
    n_hal = max([math.ceil(len(b["baris"]) / k) for b, k in zip(blok, kap)] + [1])
    slides = [asli] + [None] * (n_hal - 1)
    for i in range(1, n_hal):                                 # salin dari template murni sebelum diisi
        slides[i] = _klon(prs, slides[i - 1])
    for i, s in enumerate(slides):
        jumlah = []
        for b, k in zip(blok, kap):
            label = _cari_teks(s, b["label"]) if b.get("label") else None
            tabel = _tabel_di_bawah(s, label) if label is not None else b["tabel"](s)
            potong = b["baris"][i * k:(i + 1) * k]
            jumlah.append(len(potong))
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
        if tata:
            tata(s, jumlah, G)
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
        {"label": "Target Call SPG", "baris": data["target_call"]["SPG"], "kap": 24},
        {"label": "Target Call MD MOD", "baris": data["target_call"]["MD MOD"], "kap": 24},
        {"label": "Target Call MD MIX", "baris": data["target_call"]["MD MIX"], "kap": 14},
    ], hanya_awal=[], tata=_tata_call, judul=(cari_call, lambda t, i, n: _ganti_run(t, 0, f"Target Call (lanjutan {i}/{n})")))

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
    _halaman(prs, s_abs, [{"tabel": utama, "baris": baris_abs, "kap": 28}], hanya_awal=[ringkas], nomor=False, tata=_tata_absen,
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
        {"label": "Manpower SPG", "baris": data["kuota"]["SPG"], "nomor": True, "kap": 26},
        {"label": "Manpower MD MOD", "baris": data["kuota"]["MD MOD"], "nomor": True, "kap": 26},
        {"label": "Manpower MD MIX", "baris": data["kuota"]["MD MIX"], "nomor": True, "kap": 22},
    ], tata=_tata_kuota, hanya_awal=[lambda s: next((sh for sh in s.shapes if sh.has_text_frame and "Vaccant" in sh.text_frame.text), None)],
        judul=(lambda s: _cari_teks(s, "KUOTA MANPOWER"), lambda t, i, n: _ganti_run(t, 0, f"KUOTA MANPOWER {wilayah.upper()} ({i}/{n})")))

    bio = io.BytesIO()
    prs.save(bio)
    return bio.getvalue()
