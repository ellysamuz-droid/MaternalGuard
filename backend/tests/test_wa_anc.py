from datetime import timedelta

from app.db import session_factory
from app.services.jadwal import sekarang
from app.services.wa_anc import WIB, kirim_anc
from tests.conftest import buat_ibu


def test_hasil_dan_pengingat(client, auth, wa):
    nanti = (sekarang() + timedelta(hours=25)).astimezone(WIB)
    if not 8 <= nanti.hour < 20:  # geser ke jam kirim berikutnya
        nanti = (nanti + timedelta(days=1 if nanti.hour >= 20 else 0)).replace(hour=9)
    kontrol = str(nanti.date() + timedelta(days=1))
    urls = []
    for i, sistolik in enumerate((110, 150)):
        url = f"/api/v1/ibu-hamil/{buat_ibu(client, auth, no_wa=f'62812000000{i}1')['id_ibu']}"
        r = client.post(f"{url}/catatan-anc", headers=auth, json=dict(
            tanggal=str(sekarang().date()), usia_minggu=20, sistolik=sistolik, diastolik=70,
            berat_badan=60, tanggal_kontrol=kontrol))
        assert r.status_code == 201, r.text
        urls.append(url)
    kirim_anc(session_factory(), now=nanti)
    assert kirim_anc(session_factory(), now=nanti) == 0  # tidak ganda
    normal, risiko = [client.get(f"{u}/notifikasi", headers=auth).json() for u in urls]
    assert "hasil" in {n["sumber"] for n in normal}
    assert "hasil" not in {n["sumber"] for n in risiko}
    assert "pengingat" in {n["sumber"] for n in normal} & {n["sumber"] for n in risiko}
    assert not any(k in n["isi_pesan"] for n in normal + risiko for k in ("MAP", "risiko", "preeklam"))
