"""Tes aturan pesan kustom (tanpa database). Jalankan dari folder backend:
    python -m pytest tests/test_pesan_kustom.py -q --noconftest
"""

import pytest

from app.models import Bidan, IbuHamil
from app.services import notifikasi as svc


def _ibu() -> IbuHamil:
    return IbuHamil(nama="Siti", no_wa="6281234500001", persetujuan_wa=True, status_persalinan="belum lahir")


def _bidan() -> Bidan:
    return Bidan(nama="Bidan Ratna", no_hp="081200000000")


def test_susun_mengisi_placeholder_dan_menambah_penutup():
    isi = svc.susun_pesan_kustom(_ibu(), _bidan(), "Halo Bu {nama}, praktik libur hari Jumat.")
    assert isi.startswith("Halo Bu Siti, praktik libur hari Jumat.")
    assert "beri tahu Bidan Ratna" in isi


def test_penutup_tidak_dobel_bila_berasal_dari_template():
    teks = "Halo Bu {nama}, mohon kontrol ya." + svc.PENUTUP
    isi = svc.susun_pesan_kustom(_ibu(), _bidan(), teks)
    assert isi.count("beri tahu Bidan") == 1


@pytest.mark.parametrize("teks", ["Tensi Ibu 150/100 ya", "Ibu terkena preeklamsia", "Hasilnya high risk", "Diagnosis: ..."])
def test_menolak_diagnosis_dan_hasil_pemeriksaan(teks):
    with pytest.raises(svc.PesanKustomDitolak) as e:
        svc.susun_pesan_kustom(_ibu(), _bidan(), teks)
    assert e.value.http_status == 422


def test_menolak_pesan_kosong():
    with pytest.raises(svc.PesanKustomDitolak):
        svc.susun_pesan_kustom(_ibu(), _bidan(), "   ")


def test_tanggal_tidak_dianggap_tekanan_darah():
    isi = svc.susun_pesan_kustom(_ibu(), _bidan(), "Praktik libur tanggal 12/05, kontrol dimajukan ke 14/05 ya.")
    assert "12/05" in isi
