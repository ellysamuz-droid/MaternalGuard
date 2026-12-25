#!/usr/bin/env python3
"""Menerapkan fitur PESAN KUSTOM ke backend MaternalGuard (pengganti edit manual 5 file).

Jalankan dari folder backend:
    python terapkan_pesan_kustom.py

Yang dilakukan (hanya mengubah file di folder app/):
  models.py, seed.py, schemas.py, services/notifikasi.py, routers/notifikasi.py
- Semua perubahan dihitung dulu di memori. Kalau satu patokan tidak ditemukan, TIDAK ADA file yang diubah.
- Tiap file dicadangkan ke folder backup_pesan_kustom/ (di folder backend) sebelum ditimpa.
- Aman dijalankan ulang (file yang sudah berisi fitur dilewati).
- Hanya memakai pustaka standar Python, tidak butuh database.
"""

import ast
import re
import shutil
import sys
from pathlib import Path

APP = Path("app")
CADANGAN = Path("backup_pesan_kustom")  # satu folder di backend, hapus setelah semuanya berhasil


class Gagal(Exception):
    pass


# ---------------------------------------------------------------- isi yang ditambahkan
SCHEMAS_BARU = r'''class PesanKustomIn(BaseModel):
    teks: str = Field(min_length=1, max_length=500)


class TemplatePesanOut(BaseModel):
    id_template: int
    jenis_pesan: str
    isi_template: str


class PreviewKustomOut(BaseModel):
    isi_pesan: str
    dapat_dikirim: bool
    alasan: str | None = None


class PesanKustomOut(ORM):
    id_notifikasi: int
    status_kirim: str
    isi_pesan: str
    waktu_kirim: datetime
    sumber: str
'''

SERVICE_BARU = r'''# ---- Pesan kustom: ditulis bidan, dikirim manual satu kali ----
SUMBER_KUSTOM = "kustom"
COOLDOWN_KUSTOM_MENIT = 60  # satu pesan kustom per ibu per jam (cegah klik ganda dan spam)
KATA_TERLARANG = ("preeklamsia", "preeklampsia", "pre-eklamsia", "eklamsia", "eklampsia", "high risk", "diagnosis")
RE_TEKANAN = re.compile(r"\b(?:[12]\d{2}|[89]\d)\s*/\s*\d{2,3}\b")  # tekanan darah seperti 140/90 atau 90/60; tanggal 12/05 lolos


class PesanKustomDitolak(Exception):
    """Pesan kustom tidak boleh dikirim. http_status dipakai oleh router."""

    def __init__(self, alasan: str, http_status: int = 409):
        super().__init__(alasan)
        self.alasan = alasan
        self.http_status = http_status


def susun_pesan_kustom(ibu: IbuHamil, bidan: Bidan, teks: str) -> str:
    """Membersihkan teks, menolak diagnosis dan hasil pemeriksaan, mengisi placeholder, lalu menambahkan
    baris penutup berhenti berlangganan (selalu ada, tidak bisa dihapus bidan)."""
    t = teks.strip().removesuffix(PENUTUP.strip()).rstrip()  # hindari penutup dobel bila berasal dari template
    if not t:
        raise PesanKustomDitolak("Isi pesan tidak boleh kosong.", 422)
    if RE_TEKANAN.search(t) or any(k in t.lower() for k in KATA_TERLARANG):
        raise PesanKustomDitolak("Pesan tidak boleh memuat diagnosis atau hasil pemeriksaan.", 422)
    return render(t + PENUTUP, ibu, bidan)


def kirim_kustom(
    db: Session, ibu: IbuHamil, bidan: Bidan, teks: str, provider: WhatsAppProvider | None = None
) -> RiwayatNotifikasi:
    """Mengirim satu pesan kustom (tanpa ulang otomatis) dan mencatatnya. Melakukan commit.
    Baris dibuat SETELAH pengiriman supaya tidak pernah berstatus 'menunggu' yang bisa diambil proses lain.
    Bila provider menolak, tetap dicatat berstatus 'gagal'."""
    alasan = alasan_tidak_bisa_kirim(ibu)
    if alasan:
        raise PesanKustomDitolak(alasan, 409)
    isi = susun_pesan_kustom(ibu, bidan, teks)

    tpl = db.scalar(select(TemplatePesan).where(TemplatePesan.jenis_pesan == JENIS_KUSTOM))
    if tpl is None:
        raise PesanKustomDitolak("Template penanda pesan kustom belum ada. Jalankan: python -m app.seed", 503)

    batas = sekarang() - timedelta(minutes=COOLDOWN_KUSTOM_MENIT)
    baru_saja = db.scalar(
        select(func.count())
        .select_from(RiwayatNotifikasi)
        .where(
            RiwayatNotifikasi.id_ibu == ibu.id_ibu,
            RiwayatNotifikasi.sumber == SUMBER_KUSTOM,
            RiwayatNotifikasi.status_kirim != "gagal",
            RiwayatNotifikasi.waktu_kirim >= batas,
        )
    )
    if baru_saja:
        raise PesanKustomDitolak(
            f"Pesan kustom ke ibu ini sudah dikirim dalam {COOLDOWN_KUSTOM_MENIT} menit terakhir. Coba lagi nanti.", 429
        )

    provider = provider or get_provider()
    r = RiwayatNotifikasi(
        id_jadwal=None,
        id_ibu=ibu.id_ibu,
        sumber=SUMBER_KUSTOM,
        id_template=tpl.id_template,
        isi_pesan=isi,
        waktu_kirim=sekarang(),
        status_kirim="gagal",
        no_wa_tujuan=ibu.no_wa,
    )
    try:
        hasil = provider.send(SendRequest(to=ibu.no_wa, jenis_pesan=JENIS_KUSTOM, nama_template=None, teks=isi))
    except WhatsAppError as e:
        log.warning("Pesan kustom ke ibu %s gagal dikirim: %s", ibu.id_ibu, e)
    else:
        r.id_pesan_gateway = hasil.message_id
        r.status_kirim = getattr(provider, "status_setelah_kirim", None) or "menunggu"
    db.add(r)
    db.commit()
    db.refresh(r)
    return r
'''

ROUTER_BARU = r'''from fastapi import APIRouter, Depends, HTTPException, status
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
'''

SEED_KONSTANTA = 'JENIS_KUSTOM = "pesan_kustom"  # penanda pesan kustom, BUKAN bagian rotasi otomatis'
SEED_BLOK = r'''        if JENIS_KUSTOM not in ada_t:
            # kategori "kustom" membuatnya tidak ikut terpilih oleh template_berikutnya (yang hanya memilih "high risk")
            db.add(TemplatePesan(jenis_pesan=JENIS_KUSTOM, isi_template="(pesan kustom dari bidan)", kategori_risiko="kustom"))
            baru_t += 1
'''


# ---------------------------------------------------------------- bantuan
def sisip_setelah_import_terakhir(teks: str, baris_baru: list[str]) -> str:
    pohon = ast.parse(teks)
    akhir = max(
        (n.end_lineno for n in pohon.body if isinstance(n, (ast.Import, ast.ImportFrom))),
        default=0,
    )
    if not akhir:
        raise Gagal("tidak menemukan baris import di bagian atas file")
    baris = teks.split("\n")
    baris[akhir:akhir] = baris_baru
    return "\n".join(baris)


def blok_class(teks: str, nama: str) -> tuple[int, int]:
    m = re.search(rf"^class {nama}\b.*?(?=^class |\Z)", teks, re.S | re.M)
    if not m:
        raise Gagal(f"class {nama} tidak ditemukan")
    return m.start(), m.end()


def ganti_sekali(teks: str, pola: str, pengganti: str, ket: str, flags=0) -> str:
    hasil, n = re.subn(pola, lambda _m: pengganti, teks, count=1, flags=flags)
    if n != 1:
        raise Gagal(f"patokan tidak ditemukan: {ket}")
    return hasil


# ---------------------------------------------------------------- per file
def patch_models(t: str) -> str | None:
    if "ck_riwayat_punya_tautan" in t:
        return None
    a, b = blok_class(t, "RiwayatNotifikasi")
    k = t[a:b]
    if "__table_args__" in k:
        raise Gagal("RiwayatNotifikasi sudah punya __table_args__; gabungkan CheckConstraint secara manual")
    k = ganti_sekali(
        k,
        r'id_jadwal: Mapped\[int\] = mapped_column\(\s*ForeignKey\("jadwal_pesan\.id_jadwal"\),\s*index=True\s*,?\s*\)',
        'id_jadwal: Mapped[int | None] = mapped_column(ForeignKey("jadwal_pesan.id_jadwal"), index=True, nullable=True)\n'
        '    id_ibu: Mapped[int | None] = mapped_column(ForeignKey("ibu_hamil.id_ibu", name="fk_riwayat_id_ibu"), index=True, nullable=True)\n'
        '    sumber: Mapped[str] = mapped_column(String(10), default="otomatis", server_default="otomatis")  # otomatis | kustom',
        "kolom id_jadwal di RiwayatNotifikasi",
    )
    k = ganti_sekali(
        k,
        r"jadwal: Mapped\[JadwalPesan\] = relationship\(\)",
        "jadwal: Mapped[JadwalPesan | None] = relationship()",
        "relationship jadwal di RiwayatNotifikasi",
    )
    k = ganti_sekali(
        k,
        r"(    template: Mapped\[TemplatePesan\] = relationship\(\)[ \t]*\n?)",
        "    template: Mapped[TemplatePesan] = relationship()\n\n"
        "    __table_args__ = (\n"
        '        CheckConstraint("id_jadwal IS NOT NULL OR id_ibu IS NOT NULL", name="ck_riwayat_punya_tautan"),\n'
        "    )\n",
        "relationship template di RiwayatNotifikasi",
    )
    t = t[:a] + k + t[b:]
    if not re.search(r"^from sqlalchemy import .*\bCheckConstraint\b", t, re.M):
        t = sisip_setelah_import_terakhir(t, ["from sqlalchemy import CheckConstraint"])
    return t


def patch_seed(t: str) -> str | None:
    if "if JENIS_KUSTOM not in ada_t" in t:
        return None
    if "JENIS_KUSTOM =" not in t:
        t = ganti_sekali(t, r"^(PENUTUP = .*)$", "\\1\n\n" + SEED_KONSTANTA, "baris PENUTUP =", re.M).replace("\\1", "")
    return ganti_sekali(
        t,
        r"^        db\.commit\(\)",
        SEED_BLOK + "        db.commit()",
        "baris db.commit() di jalankan()",
        re.M,
    )


def patch_schemas(t: str) -> str | None:
    if "class PesanKustomOut" in t:
        return None
    a, b = blok_class(t, "NotifikasiOut")
    k = t[a:b]
    k = ganti_sekali(k, r"^    id_jadwal: int\s*$", "    id_jadwal: int | None = None", "id_jadwal di NotifikasiOut", re.M)
    if "sumber" not in k:
        if re.search(r"^    id_pesan_gateway: .*$", k, re.M):
            k = ganti_sekali(
                k,
                r"^(    id_pesan_gateway: .*)$",
                '    id_pesan_gateway: str | None\n    sumber: str = "otomatis"',
                "id_pesan_gateway di NotifikasiOut",
                re.M,
            ).replace("    id_pesan_gateway: str | None\n    id_pesan_gateway: str | None", "    id_pesan_gateway: str | None")
        else:
            k = k.rstrip("\n") + '\n    sumber: str = "otomatis"\n\n\n'
    t = t[:a] + k + t[b:]
    if not re.search(r"^from pydantic import .*\bField\b", t, re.M):
        t = sisip_setelah_import_terakhir(t, ["from pydantic import Field"])
    return t.rstrip("\n") + "\n\n\n" + SCHEMAS_BARU


def patch_service(t: str) -> str | None:
    if "def kirim_kustom" in t:
        return None
    t = sisip_setelah_import_terakhir(
        t, ["from datetime import timedelta", "", "from ..seed import JENIS_KUSTOM, PENUTUP"]
    )
    return t.rstrip("\n") + "\n\n\n" + SERVICE_BARU


def patch_router(t: str) -> str | None:
    if "pesan-kustom" in t:
        return None
    for pola in ('"/ibu-hamil/{id_ibu}/notifikasi"', '"/jadwal-pesan/{id_jadwal}"', '"/jenis-keluhan"'):
        if pola not in t:
            raise Gagal(f"routers/notifikasi.py berbeda dari yang diharapkan (tidak ada {pola}); " "tempel isinya ke chat")
    return ROUTER_BARU


PATCH = [
    ("models.py", patch_models),
    ("seed.py", patch_seed),
    ("schemas.py", patch_schemas),
    ("services/notifikasi.py", patch_service),
    ("routers/notifikasi.py", patch_router),
]


def main() -> int:
    if not APP.is_dir():
        print("Jalankan dari folder backend (yang berisi folder app).")
        return 2
    hasil = {}
    for nama, fn in PATCH:
        p = APP / nama
        if not p.is_file():
            print(f"GAGAL  {nama}: file tidak ditemukan")
            return 1
        mentah = p.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in mentah else "\n"
        try:
            baru = fn(mentah.replace("\r\n", "\n"))
            if baru is not None:
                compile(baru, str(p), "exec")
        except (Gagal, SyntaxError) as e:
            print(f"GAGAL  {nama}: {e}")
            print("Tidak ada file yang diubah.")
            return 1
        hasil[nama] = None if baru is None else baru.replace("\n", nl)
    for nama, baru in hasil.items():
        p = APP / nama
        if baru is None:
            print(f"SUDAH  {nama}")
            continue
        tujuan = CADANGAN / nama
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        if not tujuan.exists():  # cadangan pertama tidak ditimpa bila skrip dijalankan ulang
            shutil.copy2(p, tujuan)
        p.write_bytes(baru.encode("utf-8"))
        print(f"OK     {nama}")
    print(f"\nSelesai. Cadangan file lama ada di folder {CADANGAN}/ (hapus folder itu sebelum git commit).")
    print("Berikutnya: docker compose up -d --build")
    return 0


if __name__ == "__main__":
    sys.exit(main())