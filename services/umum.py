"""Fungsi bantu service: waktu (WIB), audit log, cek peran."""
from __future__ import annotations

import datetime as dt

from services.galat import TidakBerwenang

WIB = dt.timezone(dt.timedelta(hours=7))


def sekarang() -> dt.datetime:
    return dt.datetime.now(WIB)


def hari_ini() -> dt.date:
    return sekarang().date()


def periode_sekarang() -> str:
    return hari_ini().strftime("%Y-%m")


def wajib_admin(user: dict) -> None:
    if user.get("peran") != "admin":
        raise TidakBerwenang("Hanya admin yang boleh melakukan aksi ini")


def catat_audit(repo, user: dict, aksi: str, entitas: str, entitas_id=None,
                sebelum=None, sesudah=None, alasan: str | None = None) -> None:
    repo.sisip("audit_log", [{
        "aktor_id": user["id"], "aktor_nama": user["nama"], "aksi": aksi, "entitas": entitas,
        "entitas_id": None if entitas_id is None else str(entitas_id),
        "nilai_sebelum": sebelum, "nilai_sesudah": sesudah, "alasan": alasan,
    }])
