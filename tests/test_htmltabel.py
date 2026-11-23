import unittest

import pandas as pd

from ui.htmltabel import K, fmt_ribuan, tabel_html


class TestHtmlTabel(unittest.TestCase):
    def test_format_ribuan_gaya_indonesia(self):
        self.assertEqual(fmt_ribuan(10530187), "10.530.187")
        self.assertEqual(fmt_ribuan(12.5, 1), "12,5")
        self.assertEqual(fmt_ribuan(1234.567, 2), "1.234,57")

    def test_xss_dan_dolar_di_escape(self):
        df = pd.DataFrame({"nama": ['<script>alert(1)</script>', "Rp $5"]})
        h = tabel_html(df, [K("nama", "Nama")])
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertNotIn("$", h)

    def test_link_hanya_http_https(self):
        df = pd.DataFrame({"u": ["https://drive.google.com/x", "javascript:alert(1)"]})
        h = tabel_html(df, [K("u", "Bukti", "link")])
        self.assertIn('href="https://drive.google.com/x"', h)
        self.assertNotIn('href="javascript', h)

    def test_nilai_kosong_badge_dan_skor(self):
        df = pd.DataFrame({"k": ["Sangat baik", None], "s": [85.0, float("nan")]})
        h = tabel_html(df, [K("k", "Kat", "kategori"), K("s", "Skor", "skor")])
        self.assertIn("t-hijau", h)
        self.assertIn("85,0", h)
        self.assertIn("<td class=\"\">-</td>", h)

    def test_tabel_kosong_dan_batas_baris(self):
        self.assertIn("Tidak ada data", tabel_html(pd.DataFrame(), [K("a", "A")]))
        h = tabel_html(pd.DataFrame({"a": range(10)}), [K("a", "A", "angka")], maks_baris=3)
        self.assertIn("Menampilkan 3 dari 10 baris", h)
        self.assertEqual(h.count("<tr>"), 4)   # 1 header + 3 baris


if __name__ == "__main__":
    unittest.main()
