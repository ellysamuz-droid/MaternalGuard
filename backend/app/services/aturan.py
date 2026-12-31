"""Aturan status kehamilan dan jadwal tes urine (sudah dikonfirmasi bidan).
Status adalah penanda risiko, BUKAN diagnosis. Fungsi murni, tanpa database."""

from dataclasses import dataclass
from datetime import date

NORMAL, BERISIKO = "normal", "berisiko"


@dataclass(frozen=True)
class Hasil:
    status: str
    map: float
    alasan: list[str]
    segera_rujuk: bool


def naik_per_bulan(bb: float, tgl: date, bb_lalu: float, tgl_lalu: date) -> float:
    """Selang di atas 30 hari dirata-ratakan per 30 hari; selang pendek tidak diekstrapolasi."""
    return (bb - bb_lalu) * 30 / max((tgl - tgl_lalu).days, 30)


def nilai(sistol: int, diastol: int, bb: float, tgl: date, lalu: tuple[float, date] | None = None) -> Hasil:
    """Dinilai ulang tiap pemeriksaan, jadi status otomatis kembali normal bila hasilnya normal."""
    alasan = []
    mean = (sistol + 2 * diastol) / 3
    if sistol + 2 * diastol > 270:  # MAP > 90, tanpa galat pembulatan
        alasan.append("MAP di atas 90")
    if sistol >= 140 or diastol >= 90:
        alasan.append("Tensi 140/90 atau lebih")
    if lalu and naik_per_bulan(bb, tgl, *lalu) > 3:
        alasan.append("Berat badan naik lebih dari 3 kg per bulan")
    return Hasil(BERISIKO if alasan else NORMAL, round(mean, 1), alasan, sistol >= 160 or diastol >= 110)


def alasan_tes_urine(
    minggu: int, tgl: date, sistol: int, diastol: int, bengkak: bool, riwayat: list[tuple[int, date]]
) -> list[str]:
    """riwayat = (usia kehamilan saat tes, tanggal tes). Daftar kosong berarti form urine tidak muncul."""
    alasan = []
    if not riwayat:
        alasan.append("Tes urine pertama (trimester 1)")
    if minggu >= 35 and not any(m >= 35 for m, _ in riwayat):
        alasan.append("Tes urine usia 35 minggu (bersama cek Hb)")
    if bengkak:
        alasan.append("Ada keluhan bengkak")
    if (sistol >= 140 or diastol >= 90) and not any(0 <= (tgl - t).days < 30 for _, t in riwayat):
        alasan.append("Pantauan bulanan karena tensi 140/90 atau lebih")
    return alasan
