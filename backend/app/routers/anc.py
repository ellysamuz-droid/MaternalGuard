"""Catatan pemeriksaan seperti buku KIA, status normal/berisiko, dan tes urine."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_bidan, ibu_milik
from ..models import Bidan, CatatanAnc, TesUrine
from ..services import aturan

router = APIRouter(prefix="/ibu-hamil/{id_ibu}", tags=["catatan ANC"])


class CatatanIn(BaseModel):
    tanggal: date
    usia_minggu: int = Field(ge=1, le=45)
    sistolik: int = Field(ge=60, le=260)
    diastolik: int = Field(ge=30, le=180)
    berat_badan: float = Field(ge=25, le=250)
    keluhan: str = Field("", max_length=500)
    bengkak: bool = False
    lila: float | None = Field(None, ge=10, le=60)
    tinggi_fundus: float | None = Field(None, ge=0, le=60)
    letak_janin: str = Field("", max_length=50)
    djj: int | None = Field(None, ge=60, le=240)
    tindakan: str = Field("", max_length=500)
    nasihat: str = Field("", max_length=500)
    tanggal_kontrol: date | None = None

    @model_validator(mode="after")
    def tensi_wajar(self):
        if self.sistolik <= self.diastolik:
            raise ValueError("Sistolik harus lebih besar dari diastolik.")
        return self


class UrineIn(BaseModel):
    tanggal: date
    usia_minggu: int = Field(ge=1, le=45)
    protein: Literal["negatif", "+1", "+2", "+3", "+4"]
    hb: float | None = Field(None, ge=3, le=25)
    catatan: str = Field("", max_length=500)


def _semua(db: Session, model, id_ibu: int):
    return list(db.scalars(select(model).where(model.id_ibu == id_ibu).order_by(model.tanggal, model.id)))


def _ringkasan(db: Session, id_ibu: int) -> dict:
    """Status dihitung dari catatan tersimpan, jadi selalu mengikuti aturan terbaru."""
    urine = _semua(db, TesUrine, id_ibu)
    hasil, lalu, terakhir = [], None, None
    for c in _semua(db, CatatanAnc, id_ibu):
        d = c.data
        n = aturan.nilai(d["sistolik"], d["diastolik"], d["berat_badan"], c.tanggal, lalu)
        hasil.append({**d, "id": c.id, "tanggal": c.tanggal, "usia_minggu": c.usia_minggu, **vars(n)})
        lalu, terakhir = (d["berat_badan"], c.tanggal), c
    perlu = []
    if terakhir:
        d = terakhir.data
        perlu = aturan.alasan_tes_urine(
            terakhir.usia_minggu, terakhir.tanggal, d["sistolik"], d["diastolik"], d["bengkak"],
            [(u.usia_minggu, u.tanggal) for u in urine],
        )
        # keluhan bengkak sudah terjawab bila ada tes pada atau sesudah pemeriksaan itu
        if any(u.tanggal >= terakhir.tanggal for u in urine):
            perlu = []
    return {
        "status": hasil[-1]["status"] if hasil else None,
        "perlu_tes_urine": perlu,
        "catatan": hasil[::-1],
        "tes_urine": [{**u.data, "id": u.id, "tanggal": u.tanggal, "usia_minggu": u.usia_minggu} for u in urine[::-1]],
    }


def _simpan(db: Session, model, id_ibu: int, body: BaseModel) -> dict:
    data = body.model_dump(mode="json", exclude={"tanggal", "usia_minggu"})
    db.add(model(id_ibu=id_ibu, tanggal=body.tanggal, usia_minggu=body.usia_minggu, data=data))
    db.commit()
    return _ringkasan(db, id_ibu)


@router.get("/catatan-anc")
def baca(id_ibu: int, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    ibu_milik(db, id_ibu, bidan)
    return _ringkasan(db, id_ibu)


@router.post("/catatan-anc", status_code=201)
def tambah(id_ibu: int, body: CatatanIn, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    ibu_milik(db, id_ibu, bidan)
    hasil = _simpan(db, CatatanAnc, id_ibu, body)
    # label di dashboard dan kartu nama mengikuti pemeriksaan terbaru
    ibu = ibu_milik(db, id_ibu, bidan)
    ibu.status_risiko = "high risk" if hasil["status"] == aturan.BERISIKO else "low risk"
    db.commit()
    return hasil


@router.post("/tes-urine", status_code=201)
def tambah_urine(id_ibu: int, body: UrineIn, db: Session = Depends(get_db), bidan: Bidan = Depends(get_current_bidan)):
    ibu_milik(db, id_ibu, bidan)
    return _simpan(db, TesUrine, id_ibu, body)
