\set kat 'low risk'

BEGIN;

-- Pemeriksaan 1: 14/09/2026, usia 8 minggu
WITH p AS (
  INSERT INTO pemeriksaan (id_ibu, id_bidan, tanggal_pemeriksaan, keluhan_lain, tanggal_kontrol_berikutnya)
  VALUES (1, 1, '2026-09-14 09:00:00+07', 'Pusing ringan', '2026-10-12')
  RETURNING id_pemeriksaan, tanggal_pemeriksaan
), v AS (
  INSERT INTO vital (id_pemeriksaan, sistolik, diastolik, nadi, suhu, gula_darah, berat_badan)
  SELECT id_pemeriksaan, 108, 68, 76, 36.6, 86, 58.5 FROM p
)
INSERT INTO skor_risiko (id_pemeriksaan, kategori, tanggal_prediksi)
SELECT id_pemeriksaan, :'kat', tanggal_pemeriksaan FROM p;

-- Pemeriksaan 2: 12/10/2026, usia 12 minggu
WITH p AS (
  INSERT INTO pemeriksaan (id_ibu, id_bidan, tanggal_pemeriksaan, keluhan_lain, tanggal_kontrol_berikutnya)
  VALUES (1, 1, '2026-10-12 09:00:00+07', '', '2026-11-12')
  RETURNING id_pemeriksaan, tanggal_pemeriksaan
), v AS (
  INSERT INTO vital (id_pemeriksaan, sistolik, diastolik, nadi, suhu, gula_darah, berat_badan)
  SELECT id_pemeriksaan, 110, 70, 78, 36.5, 88, 59.0 FROM p
)
INSERT INTO skor_risiko (id_pemeriksaan, kategori, tanggal_prediksi)
SELECT id_pemeriksaan, :'kat', tanggal_pemeriksaan FROM p;

-- Pemeriksaan 3: 12/11/2026, usia 16 minggu 3 hari
WITH p AS (
  INSERT INTO pemeriksaan (id_ibu, id_bidan, tanggal_pemeriksaan, keluhan_lain, tanggal_kontrol_berikutnya)
  VALUES (1, 1, '2026-11-12 09:00:00+07', '', '2026-12-07')
  RETURNING id_pemeriksaan, tanggal_pemeriksaan
), v AS (
  INSERT INTO vital (id_pemeriksaan, sistolik, diastolik, nadi, suhu, gula_darah, berat_badan)
  SELECT id_pemeriksaan, 112, 72, 80, 36.6, 90, 60.0 FROM p
)
INSERT INTO skor_risiko (id_pemeriksaan, kategori, tanggal_prediksi)
SELECT id_pemeriksaan, :'kat', tanggal_pemeriksaan FROM p;

-- Status risiko Chelsea
UPDATE ibu_hamil SET status_risiko = :'kat' WHERE id_ibu = 1;

COMMIT;