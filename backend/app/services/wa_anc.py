"""WhatsApp otomatis dari catatan ANC: hasil periksa (ibu normal, 24 jam sesudahnya) dan pengingat
kontrol 1-2 hari sebelumnya. Pesan tidak pernah memuat MAP, status, atau risiko."""

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from ..db import session_factory
from ..models import Bidan, CatatanAnc, IbuHamil, JadwalPesan, RiwayatNotifikasi, TemplatePesan
from ..whatsapp import SendRequest, WhatsAppError, WhatsAppProvider, get_provider
from . import aturan
from . import jadwal as svc_jadwal
from .notifikasi import PENUTUP, alasan_tidak_bisa_kirim, render

log = logging.getLogger("maternalguard.wa_anc")
WIB = timezone(timedelta(hours=7))


def _tgl(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def _kirim(db, provider, ibu, bidan, jenis: str, sumber: str, teks: str, now: datetime) -> None:
    tpl = db.scalar(select(TemplatePesan).where(TemplatePesan.jenis_pesan == jenis))
    if tpl is None:  # baris penanda; kategori "kustom" tidak ikut rotasi template
        tpl = TemplatePesan(jenis_pesan=jenis, isi_template="(otomatis)", kategori_risiko="kustom")
        db.add(tpl)
        db.flush()
    r = RiwayatNotifikasi(
        id_ibu=ibu.id_ibu, sumber=sumber, id_template=tpl.id_template, waktu_kirim=now,
        isi_pesan=render(teks + PENUTUP, ibu, bidan), status_kirim="gagal", no_wa_tujuan=ibu.no_wa,
    )
    db.add(r)
    db.commit()  # dicatat dulu (bersama penanda terkirim) supaya tidak pernah terkirim ganda
    try:
        hasil = provider.send(SendRequest(to=ibu.no_wa, jenis_pesan=jenis, nama_template=None, teks=r.isi_pesan))
    except WhatsAppError as e:
        log.warning("Pesan %s ke ibu %s gagal: %s", jenis, ibu.id_ibu, e)
        return
    r.id_pesan_gateway = hasil.message_id
    r.status_kirim = getattr(provider, "status_setelah_kirim", None) or "menunggu"
    db.commit()


def kirim_anc(sf=None, provider: WhatsAppProvider | None = None, now: datetime | None = None) -> int:
    sf = sf or session_factory()
    now = now or svc_jadwal.sekarang()
    jumlah = 0
    with sf() as db:
        # Jadwal lama 2 kali seminggu sudah tidak dipakai.
        for id_ibu in set(db.scalars(select(JadwalPesan.id_ibu).where(JadwalPesan.status == "aktif"))):
            svc_jadwal.hentikan_jadwal(db, id_ibu, "jadwal 2x seminggu dihapus")
        db.commit()
        if not 8 <= now.astimezone(WIB).hour < 20:
            return 0
        provider = provider or get_provider()
        hari_ini = now.astimezone(WIB).date()
        for ibu in list(db.scalars(select(IbuHamil))):
            if alasan_tidak_bisa_kirim(ibu):
                continue
            semua = list(db.scalars(select(CatatanAnc).where(CatatanAnc.id_ibu == ibu.id_ibu)
                                    .order_by(CatatanAnc.tanggal, CatatanAnc.id)))
            if not semua:
                continue
            c, d = semua[-1], semua[-1].data
            lalu = (semua[-2].data["berat_badan"], semua[-2].tanggal) if len(semua) > 1 else None
            normal = aturan.nilai(d["sistolik"], d["diastolik"], d["berat_badan"], c.tanggal, lalu).status == aturan.NORMAL
            bidan = db.get(Bidan, ibu.id_bidan)
            kontrol = date.fromisoformat(d["tanggal_kontrol"]) if d.get("tanggal_kontrol") else None

            # Batas 72 jam: catatan lama tidak dikirim menyusul.
            if normal and not d.get("wa_hasil") and timedelta(hours=24) <= now - c.dibuat <= timedelta(hours=72):
                teks = (f"Halo Bu {{nama}}, ini hasil pemeriksaan tanggal {_tgl(c.tanggal)}: tekanan darah "
                        f"{d['sistolik']}/{d['diastolik']}, berat badan {d['berat_badan']:g} kg.")
                if kontrol:
                    teks += f" Kontrol berikutnya tanggal {_tgl(kontrol)}."
                c.data = d = {**d, "wa_hasil": True}
                _kirim(db, provider, ibu, bidan, "hasil_periksa", "hasil", teks, now)
                jumlah += 1
            if kontrol and 1 <= (kontrol - hari_ini).days <= 2 and d.get("wa_ingat") != d["tanggal_kontrol"]:
                teks = f"Halo Bu {{nama}}, mengingatkan jadwal kontrol kehamilan tanggal {_tgl(kontrol)} bersama Bidan {{bidan}}."
                c.data = {**d, "wa_ingat": d["tanggal_kontrol"]}
                _kirim(db, provider, ibu, bidan, "pengingat_kontrol", "pengingat", teks, now)
                jumlah += 1
    return jumlah
