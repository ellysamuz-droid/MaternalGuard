BEGIN;

DO $$
DECLARE
  r   record;
  pid integer;
  ts  timestamptz;
BEGIN
  FOR r IN
    SELECT * FROM (VALUES
      (DATE '2026-08-21', 112, 72, 78, 36.6::float8, 90::float8, 58.0::float8, DATE '2026-09-18', 'low risk',  ''::text, '{}'::int[]),
      (DATE '2026-09-18', 114, 74, 80, 36.6,         92,         60.0,         DATE '2026-10-16', 'low risk',  '',       '{}'),
      (DATE '2026-10-16', 120, 80, 82, 36.7,         94,         62.5,         DATE '2026-10-30', 'low risk',  '',       '{}'),
      (DATE '2026-10-30', 150, 98, 88, 36.8,         100,        65.5,         DATE '2026-11-12', 'high risk', '',       '{1,2,4}'),
      (DATE '2026-11-12', 128, 84, 84, 36.7,         96,         65.0,         DATE '2026-11-26', 'mid risk',  '',       '{9}')
    ) AS t(tgl, sis, dia, nadi, suhu, gula, bb, kontrol, kat, lain, keluhan)
    ORDER BY tgl
  LOOP
    ts := (r.tgl + TIME '09:00') AT TIME ZONE 'Asia/Jakarta';

    INSERT INTO pemeriksaan (id_ibu, id_bidan, tanggal_pemeriksaan, keluhan_lain, tanggal_kontrol_berikutnya)
    VALUES (2, 1, ts, r.lain, r.kontrol)
    RETURNING id_pemeriksaan INTO pid;

    INSERT INTO vital (id_pemeriksaan, sistolik, diastolik, nadi, suhu, gula_darah, berat_badan)
    VALUES (pid, r.sis, r.dia, r.nadi, r.suhu, r.gula, r.bb);

    INSERT INTO skor_risiko (id_pemeriksaan, kategori, tanggal_prediksi)
    VALUES (pid, r.kat, ts);

    INSERT INTO detail_keluhan (id_pemeriksaan, id_jenis_keluhan)
    SELECT pid, unnest(r.keluhan);
  END LOOP;
END $$;

INSERT INTO hasil_lab (id_ibu, id_bidan, tanggal_lab, protein_dipstik, protein_24jam, rasio_protein_kreatinin, catatan, dibuat_pada)
VALUES (2, 1, '2026-10-30', '+2', NULL, NULL,
        'Protein urine positif, bersamaan dengan tekanan darah tinggi.',
        '2026-10-30 10:30:00+07');

INSERT INTO jadwal_pesan (id_ibu, id_skor, status, frekuensi, hari_kirim, jam_kirim, tanggal_mulai, tanggal_berhenti, kirim_berikutnya)
SELECT 2, s.id_skor, 'berhenti', '2 kali per minggu', 'selasa,jumat', '10:00', DATE '2026-10-30', DATE '2026-11-12', NULL
FROM skor_risiko s
JOIN pemeriksaan p USING (id_pemeriksaan)
WHERE p.id_ibu = 2 AND s.kategori = 'high risk';

INSERT INTO riwayat_notifikasi (id_jadwal, id_template, isi_pesan, waktu_kirim, status_kirim, no_wa_tujuan)
SELECT j.id_jadwal,
       t.id_template,
       replace(replace(replace(t.isi_template, '{nama}', i.nama),
               '{bidan}', regexp_replace(b.nama, '^bidan\s+', '', 'i')),
               '{no_hp_bidan}', b.no_hp),
       x.waktu,
       'diterima',
       i.no_wa
FROM (VALUES
  (1, TIMESTAMPTZ '2026-10-30 11:00:00+07'),
  (3, TIMESTAMPTZ '2026-11-03 10:00:00+07'),
  (4, TIMESTAMPTZ '2026-11-06 10:00:00+07'),
  (2, TIMESTAMPTZ '2026-11-10 10:00:00+07')
) AS x(id_tpl, waktu)
JOIN template_pesan t ON t.id_template = x.id_tpl
JOIN jadwal_pesan j ON j.id_ibu = 2
JOIN ibu_hamil i ON i.id_ibu = 2
JOIN bidan b ON b.id_bidan = 1;

UPDATE ibu_hamil SET status_risiko = 'mid risk' WHERE id_ibu = 2;

COMMIT;