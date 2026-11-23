"""Validasi dan pemetaan kolom file upload ke nama kolom internal."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .util import ke_angka, ke_bool, ke_jam, ke_tanggal, kosong, teks

_KONVERSI = {"teks": teks, "tanggal": ke_tanggal, "jam": ke_jam, "angka": ke_angka, "boolean": ke_bool}


@dataclass
class HasilValidasi:
    df: pd.DataFrame
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _norm_header(s) -> str:
    return re.sub(r"[\s_]+", " ", str(s)).strip().lower()


def _daftar_baris(nomor: list[int]) -> str:
    teks_baris = ", ".join(str(n) for n in nomor[:5])
    return teks_baris + (f", ... (+{len(nomor) - 5} lagi)" if len(nomor) > 5 else "")


def terapkan_mapping(df_mentah: pd.DataFrame, jenis: str, mapping: dict) -> HasilValidasi:
    """Petakan kolom file ke nama internal, ubah tipe data, kumpulkan pesan error yang jelas."""
    spec, errors, warnings = mapping[jenis], [], []
    df = df_mentah.copy()
    df.columns = [str(c) for c in df.columns]

    # Buang baris yang benar-benar kosong; simpan nomor baris Excel asli (header = baris 1).
    simpan = [i for i, row in enumerate(df.itertuples(index=False)) if not all(kosong(x) for x in row)]
    df = df.iloc[simpan]
    nomor = [i + 2 for i in simpan]
    peta = {_norm_header(c): c for c in df.columns}
    hasil: dict[str, list] = {}

    for kanon, s in spec.items():
        tipe = s.get("tipe", "teks")
        col = next((peta[_norm_header(h)] for h in s["header"] if _norm_header(h) in peta), None)
        if col is None:
            if s.get("wajib"):
                ada = ", ".join(df.columns[:12]) or "(kosong)"
                errors.append(f"[{jenis}] Kolom wajib tidak ditemukan. Nama yang diterima: "
                              f"{' / '.join(s['header'])}. Kolom di file: {ada}")
            hasil[kanon] = [None] * len(df)
            continue

        mentah = list(df[col])
        nilai = [_KONVERSI[tipe](x) for x in mentah]
        if tipe == "teks":
            if s.get("huruf") == "besar":
                nilai = [x.upper() for x in nilai]
            elif s.get("huruf") == "kecil":
                nilai = [x.lower() for x in nilai]
            if s.get("nilai_valid"):
                nilai = [re.sub(r"[-_\s]+", " ", x) for x in nilai]

        if tipe != "teks":   # nilai terisi tetapi formatnya salah
            salah_format = [nomor[i] for i, (m, n) in enumerate(zip(mentah, nilai)) if not kosong(m) and n is None]
            if salah_format:
                nama = {"tanggal": "tanggal", "jam": "jam", "angka": "angka", "boolean": "Y/N"}[tipe]
                errors.append(f"[{jenis}] Kolom '{col}': {len(salah_format)} nilai bukan {nama} yang valid "
                              f"(baris {_daftar_baris(salah_format)})")
        if s.get("isi"):
            kosong_baris = [nomor[i] for i, n in enumerate(nilai) if n is None or n == ""]
            if kosong_baris and tipe == "teks":
                errors.append(f"[{jenis}] Kolom '{col}' wajib terisi, tetapi kosong di baris {_daftar_baris(kosong_baris)}")
            elif kosong_baris:
                belum_dilaporkan = [b for b in kosong_baris if kosong(mentah[nomor.index(b)])]
                if belum_dilaporkan:
                    errors.append(f"[{jenis}] Kolom '{col}' wajib terisi, tetapi kosong di baris {_daftar_baris(belum_dilaporkan)}")
        if s.get("nilai_valid"):
            asing = sorted({x for x in nilai if x and x not in s["nilai_valid"]})
            if asing:
                errors.append(f"[{jenis}] Kolom '{col}': nilai tidak dikenal {asing}. Yang diterima: {s['nilai_valid']}")
        hasil[kanon] = nilai

    return HasilValidasi(pd.DataFrame(hasil), errors, warnings)
