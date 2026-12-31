"""Tes endpoint pesan kustom dengan PostgreSQL asli dan WhatsApp tiruan."""

from tests.conftest import buat_ibu, daftar_bidan

P = "/api/v1"


def test_alur_kirim_pesan_kustom(client, auth, wa):
    ibu = buat_ibu(client, auth)
    url = f"{P}/ibu-hamil/{ibu['id_ibu']}/pesan-kustom"
    t = client.get(f"{P}/template-pesan", headers=auth).json()
    assert len(t) == 5 and all("tidak ingin" not in x["isi_template"] for x in t)
    r = client.post(f"{url}/preview", json={"teks": "Halo {nama}."}, headers=auth)
    assert r.status_code == 200 and r.json()["dapat_dikirim"]
    assert client.post(url, json={"teks": "Tensi 150/100"}, headers=auth).status_code == 422
    r = client.post(url, json={"teks": "Halo {nama}."}, headers=auth)
    assert r.status_code == 201, r.text
    assert client.post(url, json={"teks": "Lagi."}, headers=auth).status_code == 429
    riwayat = client.get(f"{P}/ibu-hamil/{ibu['id_ibu']}/notifikasi", headers=auth).json()
    assert [(n["sumber"], n["id_jadwal"]) for n in riwayat] == [("kustom", None)]


def test_tolak_tanpa_persetujuan_dan_bidan_lain(client, auth, wa):
    ibu = buat_ibu(client, auth, persetujuan_wa=False)
    url = f"{P}/ibu-hamil/{ibu['id_ibu']}/pesan-kustom"
    assert client.post(url, json={"teks": "Halo."}, headers=auth).status_code == 409
    lain = daftar_bidan(client, email="lain@uji.id")
    assert client.post(url, json={"teks": "Halo."}, headers=lain).status_code == 404
