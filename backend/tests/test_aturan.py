from datetime import date

from app.services.aturan import alasan_tes_urine, nilai

T = date(2026, 12, 29)


def test_batas_map_dan_tensi():
    assert nilai(110, 80, 60, T).status == "normal"  # MAP tepat 90
    assert nilai(115, 80, 60, T).status == "berisiko"
    assert "Tensi 140/90 atau lebih" in nilai(140, 70, 60, T).alasan
    assert not nilai(159, 109, 60, T).segera_rujuk
    assert nilai(160, 80, 60, T).segera_rujuk and nilai(130, 110, 60, T).segera_rujuk


def test_berat_badan():
    sebulan = date(2026, 11, 29)
    assert nilai(110, 70, 63, T, (60, sebulan)).status == "normal"
    assert nilai(110, 70, 63.5, T, (60, sebulan)).status == "berisiko"
    assert nilai(110, 70, 65, T, (60, date(2026, 10, 30))).status == "normal"  # 2,5 kg per bulan
    assert nilai(110, 70, 63.5, T, (60, date(2026, 12, 22))).status == "berisiko"


def test_jadwal_urine():
    assert alasan_tes_urine(10, T, 110, 70, False, [])
    assert not alasan_tes_urine(20, T, 110, 70, False, [(10, date(2026, 10, 1))])
    assert alasan_tes_urine(35, T, 110, 70, False, [(10, date(2026, 7, 1))])
    assert alasan_tes_urine(30, T, 110, 70, True, [(10, date(2026, 8, 1))])
    assert alasan_tes_urine(24, T, 140, 90, False, [(10, date(2026, 9, 1))])
    assert not alasan_tes_urine(24, T, 140, 90, False, [(22, date(2026, 12, 15))])
