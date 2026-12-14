import unittest

from services import pengguna_service as ps
from services.galat import GagalValidasi, TidakBerwenang
from tests.test_tambahan import ADMIN, TL1, Lingkungan


class TestPengguna(Lingkungan):
    def setUp(self):
        super().setUp()
        self.panggilan = []
        asli = self.repo.rpc

        def rpc(nama, params=None):
            self.panggilan.append((nama, params))
            hasil = asli(nama, params)
            return "id-baru" if nama == "buat_pengguna" else hasil
        self.repo.rpc = rpc

    def _audit(self, aksi):
        return [a for a in self.k.tabel("audit_log") if a["aksi"] == aksi]

    def test_reset_password_tercatat_di_audit(self):
        ps.reset_password(self.repo, ADMIN, "tl1")
        self.assertEqual(self.panggilan, [("reset_password_awal", {"p_user": "tl1"})])
        log = self._audit("reset_password")
        self.assertEqual([(a["entitas_id"], a["aktor_id"]) for a in log], [("tl1", ADMIN["id"])])
        self.assertNotIn("123456", str(log))

    def test_tambah_pengguna_tercatat_di_audit(self):
        ps.tambah_pengguna(self.repo, ADMIN, " tl_baru ", "TL Baru", "tl", "Bali")
        self.assertEqual(self.panggilan, [("buat_pengguna", {"p_username": "tl_baru", "p_nama": "TL Baru", "p_peran": "tl", "p_wilayah": "Bali"})])
        log = self._audit("tambah_pengguna")
        self.assertEqual([a["entitas_id"] for a in log], ["id-baru"])
        self.assertEqual(log[0]["nilai_sesudah"]["username"], "tl_baru")

    def test_selain_admin_ditolak(self):
        for aksi in (lambda: ps.reset_password(self.repo, TL1, "tl2"),
                     lambda: ps.tambah_pengguna(self.repo, TL1, "x", "X", "admin"),
                     lambda: ps.daftar_pengguna(self.repo, TL1)):
            with self.assertRaises(TidakBerwenang):
                aksi()
        self.assertEqual(self.panggilan, [])

    def test_masukan_tidak_valid_ditolak(self):
        for aksi in (lambda: ps.tambah_pengguna(self.repo, ADMIN, " ", "X", "tl"),
                     lambda: ps.tambah_pengguna(self.repo, ADMIN, "x", "X", "bos"),
                     lambda: ps.reset_password(self.repo, ADMIN, "tidak-ada")):
            with self.assertRaises(GagalValidasi):
                aksi()
        self.assertEqual(self.panggilan, [])

    def test_galat_database_tidak_dicatat_sebagai_berhasil(self):
        self.k.gagal_rpc = {"buat_pengguna": "duplicate key", "reset_password_awal": "koneksi putus"}
        with self.assertRaises(GagalValidasi):
            ps.tambah_pengguna(self.repo, ADMIN, "david", "David", "tl")
        with self.assertRaises(GagalValidasi):
            ps.reset_password(self.repo, ADMIN, "tl1")
        self.assertEqual(self._audit("tambah_pengguna") + self._audit("reset_password"), [])


if __name__ == "__main__":
    unittest.main()
