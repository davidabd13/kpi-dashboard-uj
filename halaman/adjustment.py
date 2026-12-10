"""Menu 4 (TL): ajukan adjustment (koreksi jumlah), status, dan riwayat."""
import streamlit as st

from core import auth, sesi
from services import adjustment_service as adj
from services import data_service as ds
from services.galat import GagalValidasi, TidakBerwenang
from ui import ingat, tema
from ui.komponen import fmt, label_manpower, label_temuan, nama_komponen, pilih_periode, ringkas_rincian
from ui.tema import K

u = auth.wajib_peran("tl")
tema.header("Adjustment", "Ajukan koreksi jumlah untuk anggota tim; skor sistem tidak pernah diubah", "✏️")

daftar = sesi.daftar_periode()
tab_ajukan, tab_status = st.tabs(["📝 Ajukan adjustment", "📜 Status & riwayat"])

with tab_ajukan:
    periode = pilih_periode(daftar, "adj_periode", hanya_terbuka=True)
    if periode:
        p = next(x for x in daftar if x["id"] == periode)
        st.caption(f"Batas pengajuan: {(p.get('batas_adjustment') or '-')[:10]}")
        tim = sesi.manpower_tim(periode, u).sort_values("nama")
        if not tim.empty:
            area = ingat.multiselect("Area", sorted(tim["area"].dropna().unique()), "area", "adj_area")
            if area:
                tim = tim[tim["area"].isin(area)]
        if tim.empty:
            st.info("Tidak ada anggota tim pada periode/area ini.")
        else:
            pilihan = {i: label_manpower(i, n) for i, n in zip(tim["id_manpower"], tim["nama"])}
            idm = ingat.selectbox("Manpower", list(pilihan), "manpower", "adj_mp", format_func=pilihan.get)
            rows = sesi.ringkasan_manpower(periode, idm, u)
            aktif = ds.daftar_adjustment(sesi.repo(), u, periode)
            terpakai = {}
            if not aktif.empty:
                for a in aktif[(aktif["id_manpower"] == idm) & aktif["status"].isin(adj.AKTIF)].itertuples():
                    k = (a.komponen, a.sub_komponen)
                    terpakai[k] = terpakai.get(k, 0) + a.koreksi_jumlah
            opsi = {}
            for r in rows:
                _, sisa = adj.kapasitas(rows, r["komponen"], r["sub_komponen"], terpakai.get((r["komponen"], r["sub_komponen"]), 0))
                if r["komponen"] != "visit" and r["berlaku"] and sisa > 0:
                    opsi[(r["komponen"], r["sub_komponen"])] = (nama_komponen(r), sisa)
            if not opsi:
                st.info("Tidak ada temuan yang bisa dikoreksi untuk manpower ini.")
            else:
                kategori = {k["kode"]: k for k in sesi.repo().semua("kategori_alasan", eq={"aktif": True}, urut="urutan")}
                kunci = st.selectbox("Komponen", list(opsi), format_func=lambda k: f"{opsi[k][0]} (sisa dapat dikoreksi: {opsi[k][1]})")
                temuan = adj.temuan_untuk_adjust(sesi.repo(), u, periode, idm, kunci[0], kunci[1])
                with st.form("form_ajukan", clear_on_submit=True):
                    if temuan:
                        st.caption("Pilih toko/tanggal temuan yang dikoreksi (mis. toko renovasi, tutup, atau sedang SO).")
                        pilih = st.multiselect("Temuan yang dikoreksi", list(range(len(temuan))),
                                               format_func=lambda i: label_temuan(temuan[i]))
                        koreksi = len(pilih)
                    else:
                        koreksi = st.number_input("Jumlah yang dikoreksi", min_value=1, max_value=int(opsi[kunci][1]), value=1, step=1)
                    kode = st.selectbox("Alasan", list(kategori), format_func=lambda c: kategori[c]["nama"] + (" (wajib bukti)" if kategori[c]["wajib_bukti"] else ""))
                    ket = st.text_area("Keterangan (tulis alasan secara singkat)")
                    link = st.text_input("Link bukti (Drive/foto/dokumen)")
                    kirim = st.form_submit_button("Ajukan", type="primary")
                if kirim:
                    try:
                        if temuan and not pilih:
                            raise GagalValidasi("Pilih minimal satu temuan yang dikoreksi")
                        rincian = [temuan[i] for i in pilih] if temuan else None
                        id_baru = adj.ajukan(sesi.repo(), u, periode, idm, kunci[0], kunci[1], int(koreksi), kode, ket, link, rincian)
                    except (GagalValidasi, TidakBerwenang) as e:
                        st.error(str(e))
                    else:
                        sesi.muat_ulang()
                        st.success(f"Pengajuan #{id_baru} terkirim dan menunggu persetujuan admin.")

with tab_status:
    periode_s = pilih_periode(daftar, "adj_periode_status", label="Periode (riwayat)")
    if periode_s:
        df = ds.daftar_adjustment(sesi.repo(), u, periode_s)
        if df.empty:
            st.info("Belum ada pengajuan pada periode ini.")
        else:
            nama = dict(zip(sesi.manpower_tim(periode_s, u)["id_manpower"], sesi.manpower_tim(periode_s, u)["nama"]))
            df["Manpower"] = df["id_manpower"].map(nama)
            df["Rincian"] = df["rincian"].map(ringkas_rincian) if "rincian" in df.columns else ""
            ringkas = df.groupby("status").size().to_dict()
            tema.baris_kartu([tema.kartu(s.capitalize(), str(ringkas.get(s, 0)), "pengajuan", ikon=i, kecil=False)
                              for s, i in (("diajukan", "🕒"), ("disetujui", "✅"), ("ditolak", "⛔"), ("dibatalkan", "↩️"))])
            st.write("")
            with tema.panel("Riwayat Pengajuan", "📜"):
                tema.tabel(df.sort_values("id", ascending=False), [
                    K("id", "ID"), K("Manpower", "Manpower"), K("komponen", "Komponen", "pill"), K("sub_komponen", "Sub"),
                    K("koreksi_jumlah", "Koreksi", "angka"), K("Rincian", "Rincian temuan", "panjang"), K("kategori_alasan", "Alasan"), K("status", "Status", "status"),
                    K("alasan_penolakan", "Alasan tolak", "panjang"), K("link_bukti", "Bukti", "link"), K("diajukan_at", "Diajukan", "tgl")])
            menunggu = df[(df["status"] == "diajukan") & (df["diajukan_oleh"] == u["id"])]
            if not menunggu.empty:
                with st.expander("Batalkan pengajuan"):
                    pilih = st.selectbox("Pengajuan", menunggu["id"].tolist(),
                                         format_func=lambda i: f"#{i} - {menunggu[menunggu['id'] == i].iloc[0]['Manpower']}")
                    alasan = st.text_input("Alasan pembatalan")
                    if st.button("Batalkan"):
                        try:
                            adj.batalkan(sesi.repo(), sesi.cfg(), u, int(pilih), alasan)
                        except (GagalValidasi, TidakBerwenang) as e:
                            st.error(str(e))
                        else:
                            sesi.muat_ulang()
                            st.success("Pengajuan dibatalkan.")
                            st.rerun()
