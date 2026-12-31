from tests.conftest import buat_ibu

ISI = dict(tanggal="2026-11-01", usia_minggu=20, sistolik=110, diastolik=70, berat_badan=60)


def test_status_naik_turun_dan_urine(client, auth):
    url = f"/api/v1/ibu-hamil/{buat_ibu(client, auth)['id_ibu']}"

    def kirim(path, **kw):
        r = client.post(f"{url}/{path}", json=kw, headers=auth)
        assert r.status_code == 201, r.text
        return r.json()

    r = kirim("catatan-anc", **ISI)
    assert r["status"] == "normal" and r["perlu_tes_urine"]
    u = kirim("tes-urine", tanggal="2026-11-01", usia_minggu=20, protein="negatif")
    assert not u["perlu_tes_urine"]
    r = kirim("catatan-anc", **{**ISI, "tanggal": "2026-12-01", "sistolik": 160, "diastolik": 100})
    assert r["status"] == "berisiko" and r["catatan"][0]["segera_rujuk"] and r["perlu_tes_urine"]
    assert client.get(url, headers=auth).json()["status_risiko"] == "high risk"
    r = kirim("catatan-anc", **{**ISI, "tanggal": "2026-12-15"})
    assert client.get(url, headers=auth).json()["status_risiko"] == "low risk"
    assert r["status"] == "normal" and len(r["catatan"]) == 3
