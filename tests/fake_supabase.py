"""Klien Supabase tiruan (in-memory) untuk menguji service tanpa koneksi."""
import copy

AUTO_ID = {"adjustment", "audit_log", "upload_log", "ringkasan_skor", "detail_temuan"}


class _Hasil:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, db, tabel):
        self.db, self.tabel = db, tabel
        self.op, self.payload, self.saring, self.urut, self.rentang, self.kunci = "select", None, [], None, None, None

    def select(self, kolom="*"):
        return self

    def insert(self, rows):
        self.op, self.payload = "insert", rows
        return self

    def upsert(self, rows, on_conflict=None):
        self.op, self.payload, self.kunci = "upsert", rows, (on_conflict or "").split(",")
        return self

    def update(self, nilai):
        self.op, self.payload = "update", nilai
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, c, v):
        self.saring.append(lambda r: r.get(c) == v)
        return self

    def in_(self, c, vs):
        self.saring.append(lambda r: r.get(c) in vs)
        return self

    def gte(self, c, v):
        self.saring.append(lambda r: r.get(c) is not None and r.get(c) >= v)
        return self

    def lte(self, c, v):
        self.saring.append(lambda r: r.get(c) is not None and r.get(c) <= v)
        return self

    def order(self, c):
        self.urut = c
        return self

    def range(self, a, b):
        self.rentang = (a, b)
        return self

    def _cocok(self):
        return [r for r in self.db.tabel(self.tabel) if all(f(r) for f in self.saring)]

    def execute(self):
        data = self.db.tabel(self.tabel)
        if self.op == "select":
            hasil = self._cocok()
            if self.urut:
                hasil = sorted(hasil, key=lambda r: (r.get(self.urut) is None, r.get(self.urut)))
            if self.rentang:
                hasil = hasil[self.rentang[0]:self.rentang[1] + 1]
            return _Hasil(copy.deepcopy(hasil))
        if self.op == "insert":
            baru = []
            for r in copy.deepcopy(self.payload):
                if self.tabel in AUTO_ID and "id" not in r:
                    self.db.urut_id[self.tabel] = self.db.urut_id.get(self.tabel, 0) + 1
                    r["id"] = self.db.urut_id[self.tabel]
                if self.tabel == "adjustment":                   # default kolom di Postgres
                    r.setdefault("diajukan_at", "2026-11-19T09:00:00+00:00")
                data.append(r)
                baru.append(copy.deepcopy(r))
            return _Hasil(baru)
        if self.op == "upsert":
            for r in copy.deepcopy(self.payload):
                ada = next((x for x in data if all(x.get(k) == r.get(k) for k in self.kunci)), None)
                if ada:
                    ada.update(r)
                else:
                    data.append(r)
            return _Hasil([])
        if self.op == "update":
            for r in self._cocok():
                r.update(copy.deepcopy(self.payload))
            return _Hasil([])
        if self.op == "delete":
            cocok = self._cocok()
            data[:] = [r for r in data if not any(r is c for c in cocok)]
            return _Hasil([])


class _Rpc:
    def __init__(self, fungsi=None):
        self.fungsi = fungsi

    def execute(self):
        return _Hasil(self.fungsi() if self.fungsi else [])


class FakeKlien:
    def __init__(self):
        self.tabel_data, self.urut_id = {}, {}
        self.gagal_rpc = {}          # nama rpc -> pesan galat yang dilemparkan (untuk menguji kegagalan)

    def tabel(self, nama):
        return self.tabel_data.setdefault(nama, [])

    def table(self, nama):
        return _Query(self, nama)

    def rpc(self, nama, params=None):
        if nama in self.gagal_rpc:
            def gagal():
                raise RuntimeError(self.gagal_rpc[nama])
            return _Rpc(gagal)
        if nama == "simpan_periode":
            return _Rpc(lambda: self._simpan_periode(**params))
        return _Rpc()

    def _simpan_periode(self, p_periode, p_batas, p_manpower, p_mp_periode, p_ringkasan, p_detail):
        """Tiruan fungsi SQL simpan_periode: semua-atau-tidak-sama-sekali, batas lama tidak diperpanjang."""
        if any(p["id"] == p_periode and p["status"] == "closing" for p in self.tabel("periode")):
            raise RuntimeError(f"Periode {p_periode} sudah ditutup; upload ulang tidak diizinkan")
        # Salinan: bila ada galat di tengah, tabel asli tidak berubah
        cadangan = {n: copy.deepcopy(d) for n, d in self.tabel_data.items()}
        try:
            ada = next((p for p in self.tabel("periode") if p["id"] == p_periode), None)
            if ada:
                ada.update({"status": "terbuka", "upload_terakhir_at": "now"})
                ada["batas_adjustment"] = ada.get("batas_adjustment") or p_batas
            else:
                self.tabel("periode").append({"id": p_periode, "status": "terbuka", "upload_terakhir_at": "now",
                                              "batas_adjustment": p_batas})
            for r in p_manpower:
                lama = next((x for x in self.tabel("manpower") if x["id_manpower"] == r["id_manpower"]), None)
                if lama:
                    lama.update(copy.deepcopy(r))
                else:
                    self.tabel("manpower").append(copy.deepcopy(r))
            for tabel, baris in (("manpower_periode", p_mp_periode), ("ringkasan_skor", p_ringkasan),
                                 ("detail_temuan", p_detail)):
                data = self.tabel(tabel)
                data[:] = [x for x in data if x["periode_id"] != p_periode]
                for r in copy.deepcopy(baris):
                    if tabel == "manpower_periode" and r.get("tipe") not in ("MD MIX", "MD MOD", "SPG"):
                        raise RuntimeError("violates check constraint manpower_periode_tipe_check")
                    if tabel in AUTO_ID and "id" not in r:
                        self.urut_id[tabel] = self.urut_id.get(tabel, 0) + 1
                        r["id"] = self.urut_id[tabel]
                    data.append(r)
        except Exception:
            self.tabel_data.clear()
            self.tabel_data.update(cadangan)
            raise
        return []
