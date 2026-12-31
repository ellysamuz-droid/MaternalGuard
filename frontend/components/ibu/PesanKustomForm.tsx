"use client";

import { useEffect, useRef, useState } from "react";
import {
  useKirimKustomMutation,
  usePreviewKustomQuery,
  useTemplatePesanQuery,
} from "@/hooks/useIbuQueries";
import type { IbuHamil } from "@/lib/api/types";
import { WaBadge } from "../ui/Badges";
import { FormError } from "../ui/FormBits";

export type TujuanPesan = Pick<
  IbuHamil,
  "id_ibu" | "nama" | "no_wa" | "persetujuan_wa" | "status_persalinan"
>;

const MAKS = 500;
const SISIPAN = ["{nama}", "{bidan}", "{no_hp_bidan}"];

function alasanNonaktif(ibu: TujuanPesan): string | null {
  if (!ibu.persetujuan_wa) return "Persetujuan WhatsApp ibu belum aktif.";
  if (!/^62\d{8,13}$/.test(ibu.no_wa)) return "Nomor WhatsApp tidak valid.";
  if (ibu.status_persalinan === "sudah lahir") return "Ibu sudah melahirkan.";
  return null;
}

const labelJenis = (jenis: string) => {
  const t = jenis.replaceAll("_", " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
};

export default function PesanKustomForm({ ibu }: { ibu: TujuanPesan }) {
  const [teks, setTeks] = useState("");
  const [teksTunda, setTeksTunda] = useState("");
  const [konfirmasi, setKonfirmasi] = useState(false);
  const kotak = useRef<HTMLTextAreaElement>(null);
  const alasan = alasanNonaktif(ibu);
  const template = useTemplatePesanQuery();
  const pratinjau = usePreviewKustomQuery(ibu.id_ibu, teksTunda);
  const kirim = useKirimKustomMutation(ibu.id_ibu);

  useEffect(() => {
    const t = setTimeout(() => setTeksTunda(teks), 400);
    return () => clearTimeout(t);
  }, [teks]);

  // Pratinjau hanya dipakai bila sesuai dengan teks yang sedang tampil di kotak.
  const terkini = teks === teksTunda && !pratinjau.isPlaceholderData && !pratinjau.isFetching;
  const ditolak = teks.trim() && terkini && pratinjau.isError ? pratinjau.error.message : null;
  const isi = teks.trim() && !pratinjau.isError ? pratinjau.data?.isi_pesan : undefined;
  const bolehKirim =
    !alasan &&
    Boolean(teks.trim()) &&
    terkini &&
    pratinjau.data?.dapat_dikirim === true &&
    !ditolak;

  function ubah(nilai: string) {
    setTeks(nilai.slice(0, MAKS));
    setKonfirmasi(false);
    if (!kirim.isIdle) kirim.reset();
  }

  function sisipkan(tanda: string) {
    const el = kotak.current;
    const awal = el?.selectionStart ?? teks.length;
    const akhir = el?.selectionEnd ?? teks.length;
    const hasil = teks.slice(0, awal) + tanda + teks.slice(akhir);
    if (hasil.length > MAKS) return;
    ubah(hasil);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(awal + tanda.length, awal + tanda.length);
    });
  }

  function kirimSekarang() {
    setKonfirmasi(false);
    kirim.mutate(teks, {
      onSuccess: () => {
        setTeks("");
        setTeksTunda("");
      },
    });
  }

  return (
    <div className="card">
      <div className="card-body d-grid gap-3">
        <div>
          <h3 className="h6 mb-1">Tulis pesan kustom</h3>
          <p className="small text-muted-mg mb-0">
            Pesan manual yang dikirim satu kali, di luar jadwal otomatis.
          </p>
        </div>
        <div className="d-flex flex-wrap align-items-center gap-2">
          <span className="small text-muted-mg">Kepada</span>
          <strong>{ibu.nama}</strong>
          <span className="small">{ibu.no_wa}</span>
          <WaBadge aktif={ibu.persetujuan_wa} />
        </div>
        {alasan ? <div className="alert mg-alert pink small mb-0">{alasan}</div> : null}

        <fieldset className="d-grid gap-3" disabled={Boolean(alasan) || kirim.isPending}>
          <div>
            <label className="form-label small" htmlFor="kustom-template">
              Mulai dari template (opsional)
            </label>
            <select
              id="kustom-template"
              className="form-select"
              value=""
              onChange={(e) => {
                const t = template.data?.find((x) => String(x.id_template) === e.target.value);
                if (t) ubah(t.isi_template);
              }}
            >
              <option value="">
                {template.isError ? "Template gagal dimuat" : "Pilih template..."}
              </option>
              {template.data?.map((t) => (
                <option key={t.id_template} value={t.id_template}>
                  {labelJenis(t.jenis_pesan)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="form-label small" htmlFor="kustom-teks">
              Isi pesan
            </label>
            <div className="d-flex flex-wrap gap-2 mb-2">
              {SISIPAN.map((s) => (
                <button
                  key={s}
                  type="button"
                  className="btn btn-outline-primary btn-sm"
                  onClick={() => sisipkan(s)}
                >
                  Sisipkan {s}
                </button>
              ))}
            </div>
            <textarea
              id="kustom-teks"
              ref={kotak}
              className={`form-control ${ditolak ? "is-invalid" : ""}`}
              rows={4}
              maxLength={MAKS}
              value={teks}
              onChange={(e) => ubah(e.target.value)}
              placeholder="Halo Bu {nama}, ..."
              aria-describedby="kustom-bantuan"
            />
            {ditolak ? (
              <div className="text-danger small mt-1" role="alert">
                {ditolak}
              </div>
            ) : null}
            <div
              id="kustom-bantuan"
              className="form-text d-flex justify-content-between align-items-start gap-3"
            >
              <span>
                Jangan menulis diagnosis atau hasil pemeriksaan. Kalimat penutup untuk berhenti
                berlangganan ditambahkan otomatis.
              </span>
              <span className="text-nowrap">
                {teks.length}/{MAKS}
              </span>
            </div>
          </div>
        </fieldset>

        {isi ? (
          <div>
            <div className="small text-muted-mg mb-1">Pratinjau</div>
            <div className="wa-bubble">{isi}</div>
          </div>
        ) : null}

        <FormError message={kirim.isError ? kirim.error.message : undefined} />
        {kirim.isSuccess ? (
          <output className="alert mg-alert small mb-0 d-block">
            <i className="bi bi-check-circle me-2" />
            Pesan dikirim. Statusnya bisa dipantau di riwayat di bawah.
          </output>
        ) : null}

        {konfirmasi && bolehKirim ? (
          <div className="alert mg-alert pink mb-0">
            <p className="mb-2">
              Kirim pesan ini ke {ibu.nama} ({ibu.no_wa})? Tidak dapat ditarik kembali.
            </p>
            <div className="d-flex gap-2">
              <button type="button" className="btn btn-primary btn-sm" onClick={kirimSekarang}>
                Ya, kirim
              </button>
              <button
                type="button"
                className="btn btn-outline-primary btn-sm"
                onClick={() => setKonfirmasi(false)}
              >
                Batal
              </button>
            </div>
          </div>
        ) : (
          <div>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!bolehKirim || kirim.isPending}
              onClick={() => setKonfirmasi(true)}
            >
              <i className="bi bi-send me-2" />
              {kirim.isPending ? "Mengirim..." : "Kirim pesan"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
