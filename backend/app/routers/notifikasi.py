from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_bidan, ibu_milik
from ..models import Bidan, IbuHamil, JadwalPesan, JenisKeluhan, RiwayatNotifikasi, TemplatePesan
from ..schemas import (
    JadwalOut,
    JadwalPatch,
    JenisKeluhanOut,
    NotifikasiOut,
    PesanKustomIn,
    PesanKustomOut,
    PreviewKustomOut,
    TemplatePesanOut,
)
from ..services import jadwal as svc_jadwal
from ..services import notifikasi as svc_notif

router = APIRouter(tags=["notifikasi dan jadwal"])


@router.get("/ibu-hamil/{id_ibu}/notifikasi", response_model=list[NotifikasiOut])
def riwayat_notifikasi(id_ibu: int, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    """FR-10. Riwayat hanya dibaca; tidak ada endpoint ubah atau hapus.
    Memuat pesan otomatis (lewat jadwal) dan pesan kustom (langsung lewat id_ibu)."""
    ibu_milik(db, id_ibu, bidan)
    q = (
        select(RiwayatNotifikasi)
        .outerjoin(JadwalPesan, JadwalPesan.id_jadwal == RiwayatNotifikasi.id_jadwal)
        .where(or_(JadwalPesan.id_ibu == id_ibu, RiwayatNotifikasi.id_ibu == id_ibu))
        .order_by(RiwayatNotifikasi.waktu_kirim.desc(), RiwayatNotifikasi.id_notifikasi.desc())
    )
    return list(db.scalars(q))


@router.get("/ibu-hamil/{id_ibu}/jadwal-pesan", response_model=list[JadwalOut])
def daftar_jadwal(id_ibu: int, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    ibu_milik(db, id_ibu, bidan)
    return list(db.scalars(select(JadwalPesan).where(JadwalPesan.id_ibu == id_ibu).order_by(JadwalPesan.id_jadwal.desc())))


@router.patch("/jadwal-pesan/{id_jadwal}", response_model=JadwalOut)
def ubah_jadwal(id_jadwal: int, body: JadwalPatch, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    """FR-12: jeda atau aktifkan kembali. Jadwal yang sudah berhenti tidak bisa diaktifkan."""
    j = db.get(JadwalPesan, id_jadwal)
    ibu: IbuHamil | None = db.get(IbuHamil, j.id_ibu) if j else None
    if j is None or ibu is None or ibu.id_bidan != bidan.id_bidan:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Jadwal pesan tidak ditemukan.")
    if j.status == "berhenti":
        raise HTTPException(status.HTTP_409_CONFLICT, "Jadwal sudah berhenti dan tidak dapat diaktifkan kembali.")
    if body.status == "aktif":
        if ibu.status_persalinan == "sudah lahir":
            raise HTTPException(status.HTTP_409_CONFLICT, "Ibu sudah lahir, jadwal tidak dapat diaktifkan.")
        if not ibu.persetujuan_wa:
            raise HTTPException(status.HTTP_409_CONFLICT, "Persetujuan WhatsApp ibu belum aktif.")
        if j.status != "aktif":
            svc_jadwal.aktifkan_kembali(j)
    else:
        j.status = "dijeda"
    db.commit()
    return j


@router.get("/jenis-keluhan", response_model=list[JenisKeluhanOut])
def jenis_keluhan(db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    return list(db.scalars(select(JenisKeluhan).order_by(JenisKeluhan.id_jenis_keluhan)))


# ---- Pesan kustom (bidan menulis, kirim manual satu kali) ----


@router.get("/template-pesan", response_model=list[TemplatePesanOut])
def daftar_template(db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    """Isi awal untuk pesan kustom. Baris penutup dibuang karena ditambahkan otomatis saat kirim."""
    q = (
        select(TemplatePesan)
        .where(TemplatePesan.jenis_pesan != svc_notif.JENIS_KUSTOM)
        .order_by(TemplatePesan.id_template)
    )
    return [
        {
            "id_template": t.id_template,
            "jenis_pesan": t.jenis_pesan,
            "isi_template": t.isi_template.removesuffix(svc_notif.PENUTUP),
        }
        for t in db.scalars(q)
    ]


@router.post("/ibu-hamil/{id_ibu}/pesan-kustom/preview", response_model=PreviewKustomOut)
def preview_pesan_kustom(
    id_ibu: int, body: PesanKustomIn, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)
):
    """Menampilkan pesan final (placeholder terisi, penutup ditambahkan) tanpa mengirim."""
    ibu = ibu_milik(db, id_ibu, bidan)
    try:
        isi = svc_notif.susun_pesan_kustom(ibu, bidan, body.teks)
    except svc_notif.PesanKustomDitolak as e:
        raise HTTPException(e.http_status, e.alasan) from None
    alasan = svc_notif.alasan_tidak_bisa_kirim(ibu)
    return {"isi_pesan": isi, "dapat_dikirim": alasan is None, "alasan": alasan}


@router.post("/ibu-hamil/{id_ibu}/pesan-kustom", response_model=PesanKustomOut, status_code=status.HTTP_201_CREATED)
def kirim_pesan_kustom(
    id_ibu: int, body: PesanKustomIn, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)
):
    """Kirim satu pesan kustom ke ibu binaan bidan ini. Tanpa jadwal dan tanpa kirim ulang otomatis."""
    ibu = ibu_milik(db, id_ibu, bidan)
    try:
        r = svc_notif.kirim_kustom(db, ibu, bidan, body.teks)
    except svc_notif.PesanKustomDitolak as e:
        raise HTTPException(e.http_status, e.alasan) from None
    if r.status_kirim == "gagal":
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Pesan gagal dikirim ke WhatsApp. Upaya tercatat di riwayat.")
    return r
