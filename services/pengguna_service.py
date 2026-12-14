"""Kelola pengguna oleh admin: daftar, tambah, dan reset password. Setiap perubahan dicatat di audit log."""
from __future__ import annotations

from services.galat import GagalValidasi
from services.umum import catat_audit, wajib_admin

KOLOM = "id,username,nama,peran,wilayah,aktif,wajib_ganti_password,login_terakhir"
PERAN = ("tl", "admin")


def daftar_pengguna(repo, admin: dict) -> list[dict]:
    wajib_admin(admin)
    return repo.semua("pengguna", kolom=KOLOM, urut="username")


def reset_password(repo, admin: dict, id_pengguna: str) -> None:
    """Kembalikan ke password awal; pengguna wajib menggantinya saat login berikutnya."""
    wajib_admin(admin)
    baris = repo.semua("pengguna", kolom="id,username", eq={"id": id_pengguna})
    if not baris:
        raise GagalValidasi("Pengguna tidak ditemukan")
    try:
        repo.rpc("reset_password_awal", {"p_user": id_pengguna})
    except Exception as e:  # noqa: BLE001
        raise GagalValidasi(f"Gagal mereset password: {e}") from e
    catat_audit(repo, admin, "reset_password", "pengguna", id_pengguna, sesudah={"username": baris[0]["username"]})


def tambah_pengguna(repo, admin: dict, username: str, nama: str, peran: str, wilayah: str = "") -> None:
    wajib_admin(admin)
    username, nama, wilayah = username.strip(), nama.strip(), (wilayah or "").strip()
    if not username or not nama:
        raise GagalValidasi("Nama pengguna dan nama lengkap wajib diisi")
    if peran not in PERAN:
        raise GagalValidasi(f"Peran '{peran}' tidak dikenal")
    try:
        id_baru = repo.rpc("buat_pengguna", {"p_username": username, "p_nama": nama, "p_peran": peran, "p_wilayah": wilayah})
    except Exception as e:  # noqa: BLE001
        raise GagalValidasi(f"Gagal menambah pengguna: {e}") from e
    catat_audit(repo, admin, "tambah_pengguna", "pengguna", id_baru,
                sesudah={"username": username, "nama": nama, "peran": peran, "wilayah": wilayah or None})
