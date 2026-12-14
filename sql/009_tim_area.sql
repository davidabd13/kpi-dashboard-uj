-- =====================================================================
-- 009_tim_area.sql : kolom "tim" (Jakarta 1 / Jakarta 2 / Outer Island East / Outer Island West)
-- Jalankan SETELAH 001-007 (008 boleh sebelum atau sesudah). Aman dijalankan berulang.
-- Satu TL dapat memegang lebih dari satu tim (mis. tl_outer = East + West); tim dipakai untuk filter
-- dan untuk PPT per tim. Nama tim diturunkan dari kolom Regional, atau dari pemetaan Area -> Tim
-- di menu Pengaturan > Tim & Area.
-- =====================================================================
alter table manpower         add column if not exists tim text;
alter table manpower_periode add column if not exists tim text;

-- simpan_periode: ikut menyimpan kolom tim (selain itu sama dengan 007)
create or replace function simpan_periode(
  p_periode     text,
  p_batas       date,
  p_manpower    jsonb,     -- master manpower terkini  -> tabel manpower (upsert)
  p_mp_periode  jsonb,     -- foto manpower periode    -> manpower_periode
  p_ringkasan   jsonb,     -- skor sistem per komponen -> ringkasan_skor
  p_detail      jsonb      -- detail temuan            -> detail_temuan
) returns void
language plpgsql security definer
set search_path = public as $$
begin
  if exists (select 1 from periode where id = p_periode and status = 'closing') then
    raise exception 'Periode % sudah ditutup; upload ulang tidak diizinkan', p_periode;
  end if;

  insert into periode (id, status, upload_terakhir_at, batas_adjustment)
  values (p_periode, 'terbuka', now(), p_batas)
  on conflict (id) do update
    set status             = 'terbuka',
        upload_terakhir_at = now(),
        batas_adjustment   = coalesce(periode.batas_adjustment, excluded.batas_adjustment);

  insert into manpower (id_manpower, nama, tipe, tl_id, area, tim, jam_batas_masuk, aktif)
  select x.id_manpower, x.nama, x.tipe, x.tl_id, x.area, x.tim,
         coalesce(x.jam_batas_masuk, time '09:00'), coalesce(x.aktif, true)
    from jsonb_to_recordset(coalesce(p_manpower, '[]'::jsonb))
         as x(id_manpower text, nama text, tipe text, tl_id uuid, area text, tim text,
              jam_batas_masuk time, aktif boolean)
  on conflict (id_manpower) do update
    set nama = excluded.nama, tipe = excluded.tipe, tl_id = excluded.tl_id,
        area = excluded.area, tim = excluded.tim, jam_batas_masuk = excluded.jam_batas_masuk,
        aktif = excluded.aktif, diubah_at = now();

  delete from manpower_periode where periode_id = p_periode;
  insert into manpower_periode (periode_id, id_manpower, nama, tipe, tl_id, area, tim, jam_batas_masuk)
  select x.periode_id, x.id_manpower, x.nama, x.tipe, x.tl_id, x.area, x.tim, x.jam_batas_masuk
    from jsonb_to_recordset(coalesce(p_mp_periode, '[]'::jsonb))
         as x(periode_id text, id_manpower text, nama text, tipe text, tl_id uuid,
              area text, tim text, jam_batas_masuk time);

  delete from ringkasan_skor where periode_id = p_periode;
  insert into ringkasan_skor (periode_id, id_manpower, komponen, sub_komponen, jumlah_seharusnya,
                              jumlah_terinput, jumlah_salah, persen, skor, bobot, berlaku)
  select x.periode_id, x.id_manpower, x.komponen, x.sub_komponen, x.jumlah_seharusnya,
         x.jumlah_terinput, x.jumlah_salah, x.persen,
         coalesce(x.skor, 0), coalesce(x.bobot, 0), coalesce(x.berlaku, true)
    from jsonb_to_recordset(coalesce(p_ringkasan, '[]'::jsonb))
         as x(periode_id text, id_manpower text, komponen text, sub_komponen text,
              jumlah_seharusnya numeric, jumlah_terinput numeric, jumlah_salah numeric,
              persen numeric, skor numeric, bobot numeric, berlaku boolean);

  delete from detail_temuan where periode_id = p_periode;
  insert into detail_temuan (periode_id, id_manpower, komponen, kode_toko, account,
                             tanggal, jenis_temuan, keterangan)
  select x.periode_id, x.id_manpower, x.komponen, x.kode_toko, x.account,
         x.tanggal, x.jenis_temuan, x.keterangan
    from jsonb_to_recordset(coalesce(p_detail, '[]'::jsonb))
         as x(periode_id text, id_manpower text, komponen text, kode_toko text, account text,
              tanggal date, jenis_temuan text, keterangan text);
end $$;

revoke execute on function simpan_periode(text, date, jsonb, jsonb, jsonb, jsonb)
  from public, anon, authenticated;
grant  execute on function simpan_periode(text, date, jsonb, jsonb, jsonb, jsonb)
  to service_role;

-- Cek: select tim, count(*) from manpower group by tim;   (kosong sampai laporan call diunggah ulang)
