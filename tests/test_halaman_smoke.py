"""Uji asap (smoke) seluruh halaman Streamlit dengan Streamlit tiruan + data contoh.

Tujuan: menangkap NameError/KeyError/salah kolom pada halaman tanpa membuka browser.
Dilewati otomatis bila Streamlit asli terpasang (tiruan akan bentrok dengan paket asli).
"""
import runpy
import sys
import types
import unittest
from unittest.mock import MagicMock

try:
    import streamlit  # noqa: F401
    STREAMLIT_ASLI = True
except ImportError:
    STREAMLIT_ASLI = False

from tests.test_tambahan import ADMIN, TL1, TL2, TL3, Lingkungan
from services import adjustment_service as adj


class StopPage(Exception):
    pass


class _Kolom:
    """Kolom/tab/expander tiruan: bisa dipakai sebagai 'with' dan meneruskan pemanggilan widget ke st."""
    def __init__(self, st):
        self._st = st

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, nama):
        if nama.startswith("__"):
            raise AttributeError(nama)
        return getattr(self._st, nama)


class _State(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


def buat_stub():
    st = types.ModuleType("streamlit")
    st.out = {"markdown": [], "error": [], "warning": [], "success": []}
    st.session_state = _State()

    def deco(*a, **k):
        return a[0] if len(a) == 1 and callable(a[0]) and not k else (lambda f: f)
    st.cache_data, st.cache_resource = deco, deco

    def jumlah(spec):
        return spec if isinstance(spec, int) else len(spec)
    st.columns = lambda spec, **k: [_Kolom(st) for _ in range(jumlah(spec))]
    st.tabs = lambda labels: [_Kolom(st) for _ in labels]
    for nama in ("expander", "container", "form", "spinner"):
        setattr(st, nama, lambda *a, **k: _Kolom(st))

    def selectbox(label, options=(), index=0, format_func=None, key=None, **k):
        opts = list(options)
        if format_func and opts:
            format_func(opts[0])
        if key is not None and key in st.session_state and st.session_state[key] in opts:
            return st.session_state[key]
        return opts[index] if opts else None

    def multiselect(label, options=(), format_func=None, default=None, key=None, **k):
        if format_func:
            [format_func(o) for o in list(options)[:3]]
        if key is not None and key in st.session_state:
            return list(st.session_state[key])
        return list(default or [])
    st.selectbox, st.multiselect = selectbox, multiselect
    st.number_input = lambda label, min_value=None, max_value=None, value=None, step=None, **k: value if value is not None else (min_value or 0)
    st.text_input = lambda label, value="", **k: value
    st.text_area = lambda *a, **k: ""
    st.checkbox = lambda *a, **k: False
    st.button = lambda *a, **k: False
    st.form_submit_button = lambda *a, **k: False
    st.download_button = lambda *a, **k: False
    st.file_uploader = lambda *a, **k: None
    st.data_editor = lambda df, **k: df.copy()
    st.markdown = lambda body, **k: st.out["markdown"].append(str(body))
    for nama in ("error", "warning", "success"):
        setattr(st, nama, (lambda n: lambda msg, *a, **k: st.out[n].append(str(msg)))(nama))

    def stop():
        raise StopPage()
    st.stop = stop
    st.Page = lambda path, **k: types.SimpleNamespace(path=path, **k)
    st.navigation = lambda pages, **k: types.SimpleNamespace(run=lambda: None, pages=pages)
    st.__getattr__ = lambda name: MagicMock()
    return st


@unittest.skipIf(STREAMLIT_ASLI, "Streamlit asli terpasang; uji asap memakai Streamlit tiruan")
class TestHalamanSmoke(Lingkungan):
    def setUp(self):
        super().setUp()
        self.simpan_modul = {k: sys.modules.get(k) for k in ("streamlit",)}
        self.st = buat_stub()
        sys.modules["streamlit"] = self.st
        # Lupakan modul yang memegang Streamlit lama (juga atribut pada paketnya, karena 'from paket import modul'
        # membaca atribut paket lebih dulu daripada sys.modules)
        for m in [m for m in sys.modules if m.startswith(("core.sesi", "core.auth", "ui.tema", "ui.komponen", "ui.kesalahan", "ui.ingat"))]:
            paket, _, nama = m.rpartition(".")
            del sys.modules[m]
            if paket in sys.modules and hasattr(sys.modules[paket], nama):
                delattr(sys.modules[paket], nama)
        from core import sesi
        sesi.repo = lambda: self.repo
        sesi.cfg = lambda: self.cfg
        # data pendukung halaman: pengajuan (diajukan & disetujui), rincian temuan, riwayat upload
        s3 = adj.temuan_untuk_adjust(self.repo, TL1, "2026-10", "M001", "price_facing", "kelengkapan")
        self.id_rinci = adj.ajukan(self.repo, TL1, "2026-10", "M001", "price_facing", "kelengkapan", 1, "lainnya", "toko renovasi", rincian=s3[:1])
        id2 = adj.ajukan(self.repo, TL2, "2026-10", "M002", "absensi", "keterlambatan", 2, "lainnya", "sinyal")
        adj.setujui(self.repo, self.cfg, ADMIN, [id2])
        adj.ajukan(self.repo, TL2, "2026-10", "M002", "absensi", "izin", 1, "lainnya", "izin lisan")
        self.k.tabel("v_monitoring_adjustment").append({            # view di Postgres; di sini disalin manual
            "periode_id": "2026-10", "tl_id": "tl2", "jml_manpower": 1, "jml_pengajuan": 2, "jml_disetujui": 1,
            "jml_ditolak": 0, "jml_manpower_diajukan": 1, "persen_manpower_diajukan": 100.0})
        self.k.tabel("upload_log").append({"id": 1, "periode_id": "2026-10", "jenis_file": "laporan_call", "nama_file": "x.xlsx",
                                           "jumlah_baris": 10, "diupload_oleh": "adm", "waktu": "2026-11-19T10:00:00+07:00"})

    def tearDown(self):
        sys.modules["streamlit"] = self.simpan_modul["streamlit"] if self.simpan_modul["streamlit"] else sys.modules.pop("streamlit")
        if self.simpan_modul["streamlit"] is None:
            sys.modules.pop("streamlit", None)

    def jalankan(self, halaman, user):
        self.st.session_state.clear()
        if user:
            self.st.session_state["pengguna"] = {**user, "wilayah": None, "wajib_ganti": False}
        self.st.out["markdown"].clear(); self.st.out["error"].clear()
        try:
            runpy.run_path(halaman, run_name="__main__")
            return True
        except StopPage:
            return False

    def html(self):
        return "\n".join(self.st.out["markdown"])

    def test_halaman_tampil_tanpa_galat(self):
        kasus = [("halaman/ringkasan.py", ADMIN), ("halaman/ringkasan.py", TL1), ("halaman/ringkasan.py", TL3),
                 ("halaman/scorecard.py", ADMIN), ("halaman/scorecard.py", TL2),
                 ("halaman/tim_saya.py", TL1), ("halaman/tim_saya.py", TL3),
                 ("halaman/jadwal_shift.py", TL3), ("halaman/jadwal_shift.py", ADMIN),
                 ("halaman/laporan.py", ADMIN), ("halaman/laporan.py", TL1), ("halaman/laporan.py", TL2),
                 ("halaman/adjustment.py", TL1), ("halaman/adjustment.py", TL2),
                 ("halaman/persetujuan.py", ADMIN), ("halaman/update_data.py", ADMIN), ("halaman/pengaturan.py", ADMIN)]
        for halaman, user in kasus:
            with self.subTest(halaman=halaman, user=user["id"]):
                selesai = self.jalankan(halaman, user)
                self.assertTrue(selesai, f"{halaman} berhenti: {self.st.out['error']}")
                self.assertEqual(self.st.out["error"], [])
                self.assertNotIn("<script", self.html().lower())

    def test_isi_halaman_penting(self):
        self.jalankan("halaman/ringkasan.py", ADMIN)
        h = self.html()
        for teks in ("Total Kesalahan per Komponen", "Ranking Manpower", "Distribusi Kategori", "Terlambat (kali)"):
            self.assertIn(teks, h)
        self.jalankan("halaman/persetujuan.py", ADMIN)
        self.assertIn("Pengajuan per TL", self.html())

    def test_akses_halaman_dijaga(self):
        for halaman, user in (("halaman/persetujuan.py", TL1), ("halaman/update_data.py", TL2), ("halaman/pengaturan.py", TL3),
                              ("halaman/tim_saya.py", ADMIN), ("halaman/adjustment.py", ADMIN), ("halaman/ringkasan.py", None),
                              ("halaman/jadwal_shift.py", None), ("halaman/laporan.py", None)):
            with self.subTest(halaman=halaman):
                self.assertFalse(self.jalankan(halaman, user))
                self.assertTrue(self.st.out["error"])

    def test_tl_hanya_melihat_nama_timnya_di_tampilan(self):
        self.jalankan("halaman/ringkasan.py", TL1)
        h = self.html()
        self.assertIn("M001", h)
        self.assertNotIn("M002", h)
        self.assertNotIn("M003", h)

    def test_jadwal_shift_kosong_dan_toko_belum_diisi(self):
        self.jalankan("halaman/jadwal_shift.py", TL1)
        self.assertFalse(any("belum diisi" in w for w in self.st.out["warning"]))
        self.k.tabel("jam_toko").append({"kode_toko": "S9", "tl_id": "tl1", "area": "Jakarta"})
        self.assertTrue(self.jalankan("halaman/jadwal_shift.py", TL1))
        self.assertTrue(any("belum diisi" in w for w in self.st.out["warning"]))
        self.k.tabel("jam_toko").clear()                                          # belum ada upload
        self.assertFalse(self.jalankan("halaman/jadwal_shift.py", TL1))
        self.assertEqual(self.st.out["error"], [])

    def test_filter_diingat_saat_pindah_halaman(self):
        from ui import ingat
        st = self.st
        st.session_state.clear()
        self.assertEqual(ingat.multiselect("Area", ["A", "B"], "area", "ring_area"), [])
        st.session_state["ring_area"] = ["B"]                                   # pengguna memilih B di Dashboard
        self.assertEqual(ingat.multiselect("Area", ["A", "B"], "area", "ring_area"), ["B"])
        del st.session_state["ring_area"]                                       # pindah halaman: state widget dibuang Streamlit
        self.assertEqual(ingat.multiselect("Area", ["A", "B", "C"], "area", "sc_area"), ["B"])   # halaman lain memulihkan pilihan yang sama
        self.assertEqual(ingat.multiselect("Area", ["A", "C"], "area", "adj_area"), [])          # opsi berubah: yang tidak ada dibuang
        self.assertEqual(ingat.selectbox("Periode", ["2026-10", "2026-09"], "periode", "p1"), "2026-10")
        st.session_state["p1"] = "2026-09"
        ingat.selectbox("Periode", ["2026-10", "2026-09"], "periode", "p1")
        del st.session_state["p1"]
        self.assertEqual(ingat.selectbox("Periode", ["2026-10", "2026-09"], "periode", "p2"), "2026-09")
        ingat.lupakan()                                                         # logout / refresh: kembali ke bawaan
        self.assertEqual(ingat.selectbox("Periode", ["2026-10", "2026-09"], "periode", "p3"), "2026-10")

    def test_logo_dipakai_di_header_dan_ikon_tab(self):
        from ui import tema
        h = tema.brand_html()
        self.assertIn('<img class="logo-img"', h)
        self.assertIn("data:image/png;base64,", h)
        self.assertTrue(tema.ikon_halaman().endswith("logo.png"))

    def test_app_menu_menurut_peran(self):
        for user, harapan, tidak in ((ADMIN, "persetujuan.py", "tim_saya.py"), (TL1, "tim_saya.py", "persetujuan.py"),
                                     (ADMIN, "laporan.py", "tim_saya.py"), (TL1, "jadwal_shift.py", "update_data.py"),
                                     (TL1, "laporan.py", "pengaturan.py"), (ADMIN, "jadwal_shift.py", "adjustment.py")):
            with self.subTest(user=user["id"]):
                self.st.session_state.clear()
                self.st.session_state["pengguna"] = {**user, "wilayah": None, "wajib_ganti": False}
                nav = {}
                self.st.navigation = lambda pages, **k: nav.setdefault("p", pages) and types.SimpleNamespace(run=lambda: None)
                runpy.run_path("app.py", run_name="__main__")
                jalur = [p.path for p in nav["p"]]
                self.assertTrue(any(j.endswith(harapan) for j in jalur))
                self.assertFalse(any(j.endswith(tidak) for j in jalur))
        self.st.session_state.clear()                                              # belum login -> layar login
        with self.assertRaises(StopPage):
            runpy.run_path("app.py", run_name="__main__")


if __name__ == "__main__":
    unittest.main()
