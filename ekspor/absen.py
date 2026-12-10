"""Klasifikasi hari absen untuk laporan (PPT/Excel): SKD, S (sakit tanpa SKD), I (izin), A (tanpa keterangan).

Dasar: hari yang terdeteksi "tanpa info" oleh sistem (itinerary ada, visit tidak ada). Hari itu terklasifikasi bila TL
mengajukan adjustment yang DISETUJUI dengan alasan bertanda jenis absen (SKD / S / I) di Pengaturan > Alasan adjustment.
Hari yang tidak di-adjust, atau di-adjust dengan alasan lain, tidak terklasifikasi (A / lainnya).
"""
from __future__ import annotations

HARI_ABSEN = {"alpha", "izin_tanpa_keterangan", "tanpa_info_itinerary"}


def klasifikasi(hari: list[dict], adjustments: list[dict], alasan: dict) -> dict:
    """hari: temuan hari absen SATU orang (punya 'tanggal'). adjustments: adjustment disetujui orang itu.
    alasan: {kode: {"nama", "jenis_absen"}}. Hasil: jumlah hari per jenis, total, dan teks reason."""
    tanggal = sorted({str(h["tanggal"])[:10] for h in hari if h.get("tanggal")})
    label: dict[str, tuple] = {}
    for a in sorted(adjustments, key=lambda x: x.get("id", 0)):
        if a.get("komponen") != "absensi" or a.get("sub_komponen") != "izin" or a.get("status", "disetujui") != "disetujui":
            continue
        info = alasan.get(a.get("kategori_alasan"), {})
        jenis = info.get("jenis_absen") or "LAIN"
        rincian = a.get("rincian") or []
        if rincian:
            kena = [str(r.get("tanggal"))[:10] for r in rincian]
        else:                                                    # koreksi berupa jumlah: dikenakan ke hari terawal yang belum berlabel
            kena = [t for t in tanggal if t not in label][: int(a.get("koreksi_jumlah") or 0)]
        for t in kena:
            if t in tanggal and t not in label:
                label[t] = (jenis, (a.get("keterangan") or "").strip(), info.get("nama") or "")
    hitung = {j: sum(1 for v in label.values() if v[0] == j) for j in ("SKD", "S", "I", "LAIN")}
    a_hari = len(tanggal) - len(label)
    bagian = []
    for ket in dict.fromkeys(v[1] for v in label.values() if v[0] in ("SKD", "S", "I") and v[1]):
        bagian.append(ket)
    for nama in dict.fromkeys(v[2] for v in label.values() if v[0] == "LAIN"):
        n = sum(1 for v in label.values() if v[0] == "LAIN" and v[2] == nama)
        bagian.append(f"{nama or 'Lainnya'}: {n} hari")
    if a_hari:
        bagian.append(f"Tanpa keterangan: {a_hari} hari")
    return {"skd": hitung["SKD"], "s": hitung["S"], "i": hitung["I"], "lain": hitung["LAIN"], "a": a_hari,
            "total": len(tanggal), "reason": "; ".join(bagian)}


def keterangan_call(k: dict) -> str:
    """Keterangan singkat untuk tabel Target Call, mis. 'SKD, I x2, A'."""
    sebut = []
    for kunci, nama in (("skd", "SKD"), ("s", "S"), ("i", "I"), ("lain", "Lainnya"), ("a", "A")):
        n = k.get(kunci, 0)
        if n:
            sebut.append(nama if n == 1 else f"{nama} x{n}")
    return ", ".join(sebut)
