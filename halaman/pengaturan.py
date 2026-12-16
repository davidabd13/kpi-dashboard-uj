"""Menu 7 (admin): bobot & aturan skor, kategori, pengguna."""
import pandas as pd
import streamlit as st

from core import auth, sesi
from services import alasan_service, konfigurasi, pengguna_service
from services.galat import GagalValidasi, TidakBerwenang
from summary import sp as sp_mod
from summary.absensi import batas_mobile
from summary.laporan import DAFTAR_TIM
from summary.util import ke_jam
from ui import tema
from ui.tema import K

u = auth.wajib_peran("admin")
tema.header("Pengaturan", "Bobot, aturan skor, kategori, dan pengguna", "⚙️")
cfg = sesi.cfg()
tab_bobot, tab_aturan, tab_shift, tab_tim, tab_kat, tab_alasan, tab_user = st.tabs(["⚖️ Bobot", "📏 Aturan skor", "🕘 Jam masuk mobile", "🗺️ Tim & Area", "🏷️ Kategori skor", "📝 Alasan adjustment", "👤 Pengguna"])

LABEL_BOBOT = {"absensi_keterlambatan": "Absensi: Keterlambatan", "absensi_izin": "Absensi: Izin/ketidakhadiran",
               "price_facing_kelengkapan": "Price & Facing: Kelengkapan", "price_facing_akurasi": "Price & Facing: Akurasi",
               "dokumentasi": "Dokumentasi Sewa", "promo": "Promo Own", "expired": "Expired Date"}

with tab_bobot:
    st.caption("Bobot dinormalkan ke 100 otomatis. Isi 0 untuk mengeluarkan komponen pada tipe tertentu "
               "(bobotnya dibagi ulang proporsional).")
    cakupan = st.selectbox("Berlaku untuk", ["semua", "MD MIX", "MD MOD", "SPG"],
                           format_func=lambda x: "Semua tipe (default)" if x == "semua" else x)
    dasar = dict(cfg["bobot"]) if cakupan == "semua" else dict(cfg.get("per_tipe", {}).get(cakupan, {}).get("bobot", cfg["bobot"]))
    baru = {k: st.number_input(LABEL_BOBOT[k], min_value=0.0, max_value=100.0, value=float(dasar.get(k, 0)), step=1.0,
                               key=f"b_{cakupan}_{k}") for k in LABEL_BOBOT}
    st.write(f"Total bobot saat ini: **{sum(baru.values()):g}**")
    if st.button("Simpan bobot", type="primary"):
        try:
            konfigurasi.simpan_pengaturan(sesi.repo(), u, "bobot", cakupan, baru)
        except (GagalValidasi, TidakBerwenang) as e:
            st.error(str(e))
        else:
            sesi.muat_ulang()
            st.success("Bobot disimpan. Berlaku pada perhitungan/upload berikutnya; periode yang sudah ditutup tidak berubah.")

with tab_aturan:
    a = cfg["aturan"]
    n1 = st.number_input("Toleransi keterlambatan (kali)", 0, 31, int(a["toleransi_terlambat"]))
    n2 = st.number_input("Pengurangan per keterlambatan di atas toleransi (poin)", 0.0, 50.0, float(a["pengurangan_per_terlambat"]), 0.5)
    n3 = st.number_input("Pengurangan per hari izin tanpa keterangan (poin)", 0.0, 50.0, float(a["pengurangan_per_izin_tanpa_keterangan"]), 0.5)
    n4 = st.number_input("Batas salah price & facing (%)", 1.0, 100.0, float(a["batas_salah_price_facing"]) * 100, 1.0)
    n5 = st.number_input("Batas pencapaian penuh (%)", 1.0, 100.0, float(a["batas_pencapaian_penuh"]) * 100, 1.0)
    h = st.number_input("Batas pengajuan adjustment (hari setelah upload)", 0, 60, int(cfg["proses"]["batas_adjustment_hari"]))
    if st.button("Simpan aturan", type="primary"):
        konfigurasi.simpan_pengaturan(sesi.repo(), u, "aturan", "semua", {
            "toleransi_terlambat": int(n1), "pengurangan_per_terlambat": n2, "pengurangan_per_izin_tanpa_keterangan": n3,
            "batas_salah_price_facing": n4 / 100, "batas_pencapaian_penuh": n5 / 100})
        konfigurasi.simpan_pengaturan(sesi.repo(), u, "proses", "semua", {
            **cfg["proses"], "batas_adjustment_hari": int(h)})
        sesi.muat_ulang()
        st.success("Aturan disimpan.")

    st.divider()
    st.markdown("**Batas SP (Surat Peringatan) per bulan**")
    st.caption("SP bila pelanggaran setelah adjustment LEBIH DARI batas. Batas 0 = satu pelanggaran saja langsung SP. "
               "\"Nilai hangus\" = nilai komponen itu menjadi 0 bulan itu; tanpa centang, SP hanya tanda. Tanpa keterangan tidak memicu SP.")
    baru_sp = {}
    for kunci_sp, (kunci_cfg, nama_sp, satuan) in sp_mod.ATURAN.items():
        a_sp = sp_mod.aturan({**cfg, "sp": {k: {**v, "aktif": True} for k, v in (cfg.get("sp") or {}).items()}}, *kunci_sp)
        aktif_awal = (cfg.get("sp") or {}).get(kunci_cfg, {}).get("aktif", True)
        c1, c2, c3 = st.columns([2, 1, 1])
        aktif_sp = c1.checkbox(f"{nama_sp}" + (f" ({satuan})" if satuan else ""), value=bool(aktif_awal), key=f"sp_aktif_{kunci_cfg}")
        batas_sp = c2.number_input("Batas", 0, 10000, int(a_sp["batas"]), key=f"sp_batas_{kunci_cfg}", label_visibility="collapsed")
        hangus_sp = c3.checkbox("Nilai hangus", value=bool(a_sp["hangus"]), key=f"sp_hangus_{kunci_cfg}")
        baru_sp[kunci_cfg] = {"aktif": aktif_sp, "batas": int(batas_sp), "hangus": hangus_sp}
    if st.button("Simpan batas SP", type="primary"):
        konfigurasi.simpan_pengaturan(sesi.repo(), u, "sp", "semua", baru_sp)
        sesi.muat_ulang()
        st.success("Batas SP disimpan. Tanda SP langsung mengikuti; nilai hangus berlaku setelah laporan diunggah ulang atau adjustment diputuskan.")

with tab_shift:
    st.caption("Berlaku untuk hari dengan 2 toko atau lebih: terlambat bila check-in PERTAMA hari itu melewati batas ini. "
               "Hari stay (1 toko) memakai jam masing-masing toko di menu Jadwal Shift.")
    batas_t = st.text_input("Batas terlambat mobile (HH:MM)", f"{batas_mobile(cfg):%H:%M}", key="sh_batas_mobile")
    if st.button("Simpan batas mobile", type="primary"):
        if ke_jam(batas_t) is None:
            st.error("Format jam harus HH:MM, contoh 09:00")
        else:
            konfigurasi.simpan_pengaturan(sesi.repo(), u, "shift", "semua", {"mobile": {"batas": f"{ke_jam(batas_t):%H:%M}"}})
            sesi.muat_ulang()
            st.success("Batas mobile disimpan. Berlaku setelah laporan call diunggah ulang.")

with tab_tim:
    st.caption("Tim diambil dari kolom Regional laporan call (Jakarta 1, Jakarta 2, Outer Island East/West). Bila ada area yang timnya berbeda "
               "dari Regional, atau Outer Island perlu dipisah East/West, atur pemetaan Area ke Tim di sini. Pemetaan menimpa Regional dan "
               "berlaku pada upload laporan call berikutnya. Outer Island East dan West tetap dipegang satu TL.")
    mp_df = pd.DataFrame(sesi.repo().semua("manpower", kolom="id_manpower,area,tim", eq={"aktif": True}))
    if mp_df.empty:
        st.info("Belum ada data manpower. Unggah laporan call terlebih dahulu.")
    else:
        peta = dict(cfg.get("peta_area") or {})
        mp_df["area"] = mp_df["area"].fillna("(tanpa area)")
        mp_df["tim"] = mp_df["tim"].fillna("-")
        per_tim = mp_df.groupby("tim").size().reset_index(name="orang").rename(columns={"tim": "Tim", "orang": "Jumlah manpower"})
        with tema.panel("Jumlah manpower per tim (data terakhir)", "👥"):
            tema.tabel(per_tim, [K("Tim", "Tim", "pill"), K("Jumlah manpower", "Jumlah manpower", "angka")], tinggi=220)
        area_df = mp_df.groupby("area").agg(orang=("id_manpower", "size"), tim_saat_ini=("tim", lambda x: ", ".join(sorted(set(x))))).reset_index()
        area_df["pemetaan"] = area_df["area"].map(lambda a: peta.get(a, ""))
        opsi = ["", *DAFTAR_TIM]
        opsi += sorted({t for t in list(peta.values()) + list(mp_df["tim"]) if t and t != "-" and t not in opsi})
        edit_tim = st.data_editor(area_df, hide_index=True, use_container_width=True, disabled=["area", "orang", "tim_saat_ini"], key="editor_peta_area",
                                  column_config={"area": "Area", "orang": "Orang", "tim_saat_ini": "Tim saat ini",
                                                 "pemetaan": st.column_config.SelectboxColumn("Pemetaan Area ke Tim", options=opsi,
                                                                                            help="Kosong = ikuti kolom Regional")})
        if st.button("Simpan pemetaan", type="primary"):
            nilai = {r.area: r.pemetaan for r in edit_tim.itertuples() if r.pemetaan}
            konfigurasi.simpan_pengaturan(sesi.repo(), u, "peta_area", "semua", nilai)
            sesi.muat_ulang()
            st.success(f"{len(nilai)} area dipetakan. Berlaku setelah laporan call diunggah ulang.")

with tab_kat:
    df = pd.DataFrame(cfg["kategori_skor"])
    edit = st.data_editor(df, num_rows="dynamic", hide_index=True, use_container_width=True,
                          column_config={"min": st.column_config.NumberColumn("Skor minimum", min_value=0, max_value=100),
                                         "nama": "Nama kategori"})
    if st.button("Simpan kategori", type="primary"):
        data = edit.dropna().to_dict("records")
        if not data or min(x["min"] for x in data) != 0:
            st.error("Harus ada satu kategori dengan skor minimum 0")
        else:
            konfigurasi.simpan_pengaturan(sesi.repo(), u, "kategori_skor", "semua", data)
            sesi.muat_ulang()
            st.success("Kategori disimpan.")

with tab_alasan:
    st.caption("Daftar alasan yang muncul sebagai dropdown saat TL mengajukan adjustment. TL tetap wajib menulis keterangan "
               "(teks bebas). Alasan tidak dihapus agar riwayat tetap utuh; nonaktifkan saja bila tidak dipakai.")
    alasan = pd.DataFrame(alasan_service.daftar_alasan(sesi.repo()))
    if alasan.empty:
        alasan = pd.DataFrame(columns=["kode", "nama", "wajib_bukti", "aktif", "urutan"])
    if "jenis_absen" not in alasan.columns:
        alasan["jenis_absen"] = None
    alasan["jenis_absen"] = alasan["jenis_absen"].fillna("")
    edit_alasan = st.data_editor(alasan[["kode", "nama", "jenis_absen", "wajib_bukti", "aktif", "urutan"]], num_rows="dynamic", hide_index=True,
                                 use_container_width=True, disabled=["kode"], key="editor_alasan",
                                 column_config={"kode": "Kode (otomatis)", "nama": "Nama alasan",
                                                "jenis_absen": st.column_config.SelectboxColumn("Jenis absen (untuk PPT)", options=["", "SKD", "S", "I"],
                                                                                              help="SKD = sakit dengan surat dokter, S = sakit tanpa SKD, I = izin. Kosongkan bila bukan alasan absen."),
                                                "wajib_bukti": st.column_config.CheckboxColumn("Wajib link bukti"),
                                                "aktif": st.column_config.CheckboxColumn("Aktif"),
                                                "urutan": st.column_config.NumberColumn("Urutan", min_value=1, step=1)})
    if st.button("Simpan alasan", type="primary"):
        try:
            n = alasan_service.simpan_alasan(sesi.repo(), u, edit_alasan.to_dict("records"))
        except (GagalValidasi, TidakBerwenang) as e:
            st.error(str(e))
        else:
            sesi.muat_ulang()
            st.success(f"{n} alasan disimpan.")

with tab_user:
    pengguna = pd.DataFrame(pengguna_service.daftar_pengguna(sesi.repo(), u))
    tema.tabel(pengguna, [K("username", "Nama pengguna", "pill"), K("nama", "Nama"), K("peran", "Peran"), K("wilayah", "Wilayah"),
                          K("aktif", "Aktif", "bool"), K("wajib_ganti_password", "Wajib ganti password", "bool"),
                          K("login_terakhir", "Login terakhir", "tgl")], tinggi=300)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Reset password**")
        pilih = st.selectbox("Pengguna", pengguna["id"].tolist(),
                             format_func=lambda i: pengguna[pengguna["id"] == i].iloc[0]["username"])
        if st.button("Reset ke password awal"):
            try:
                pengguna_service.reset_password(sesi.repo(), u, pilih)
            except (GagalValidasi, TidakBerwenang) as e:
                st.error(str(e))
            else:
                st.success("Password direset ke 123456; pengguna wajib menggantinya saat login.")
    with c2:
        st.markdown("**Tambah pengguna**")
        with st.form("form_user", clear_on_submit=True):
            un = st.text_input("Nama pengguna (untuk login)")
            nm = st.text_input("Nama lengkap")
            pr = st.selectbox("Peran", pengguna_service.PERAN)
            wl = st.text_input("Wilayah (untuk TL)")
            if st.form_submit_button("Tambah"):
                try:
                    pengguna_service.tambah_pengguna(sesi.repo(), u, un, nm, pr, wl)
                except (GagalValidasi, TidakBerwenang) as e:
                    st.error(str(e))
                else:
                    st.success("Pengguna ditambahkan dengan password awal 123456 (wajib ganti saat login pertama).")
