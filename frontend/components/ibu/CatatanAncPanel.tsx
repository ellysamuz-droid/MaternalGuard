"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { bff } from "@/lib/clientApi";
import { FormError } from "../ui/FormBits";

type Status = "normal" | "berisiko";
type Catatan = {
  id: number;
  tanggal: string;
  usia_minggu: number;
  status: Status;
  map: number;
  alasan: string[];
  segera_rujuk: boolean;
  sistolik: number;
  diastolik: number;
  berat_badan: number;
  [kolom: string]: unknown;
};
type Urine = { id: number; tanggal: string; protein: string; hb: number | null };
type Ringkasan = {
  status: Status | null;
  perlu_tes_urine: string[];
  catatan: Catatan[];
  tes_urine: Urine[];
};

// nama kolom, label, jenis input, wajib, min, max
type Kolom = [string, string, "date" | "number" | "text", boolean, number?, number?];
const KOLOM: Kolom[] = [
  ["tanggal", "Tanggal periksa", "date", true],
  ["usia_minggu", "Usia kehamilan (minggu)", "number", true, 1, 45],
  ["sistolik", "Sistolik (mmHg)", "number", true, 60, 260],
  ["diastolik", "Diastolik (mmHg)", "number", true, 30, 180],
  ["berat_badan", "Berat badan (kg)", "number", true, 25, 250],
  ["lila", "LILA (cm)", "number", false, 10, 60],
  ["tinggi_fundus", "Tinggi fundus (cm)", "number", false, 0, 60],
  ["letak_janin", "Letak janin", "text", false],
  ["djj", "Denyut jantung janin", "number", false, 60, 240],
  ["keluhan", "Keluhan", "text", false],
  ["tindakan", "Tindakan", "text", false],
  ["nasihat", "Nasihat", "text", false],
  ["tanggal_kontrol", "Kontrol berikutnya", "date", false],
];

const hariIni = () => new Date().toLocaleDateString("en-CA");
const label = (s: Status) => (s === "berisiko" ? "Berisiko preeklamsia" : "Normal");

function Lencana({ status }: { status: Status }) {
  return (
    <span className={`badge ${status === "berisiko" ? "text-bg-danger" : "text-bg-success"}`}>
      {label(status)}
    </span>
  );
}

export default function CatatanAncPanel({ idIbu, boleh }: { idIbu: number; boleh: boolean }) {
  const klien = useQueryClient();
  const router = useRouter();
  const kunci = ["catatan-anc", idIbu];
  const data = useQuery({
    queryKey: kunci,
    queryFn: () => bff<Ringkasan>(`/ibu-hamil/${idIbu}/catatan-anc`),
  });
  const [isi, setIsi] = useState<Record<string, string>>({ tanggal: hariIni() });
  const [bengkak, setBengkak] = useState(false);
  const [urine, setUrine] = useState({ protein: "negatif", hb: "" });

  const simpan = useMutation({
    mutationFn: ({ jalur, body }: { jalur: string; body: unknown }) =>
      bff<Ringkasan>(`/ibu-hamil/${idIbu}/${jalur}`, { method: "POST", body }),
    onSuccess: (hasil, { jalur }) => {
      klien.setQueryData(kunci, hasil);
      router.refresh(); // perbarui label di kartu nama
      if (jalur === "catatan-anc") {
        setIsi({ tanggal: hariIni() });
        setBengkak(false);
      }
    },
  });

  // Hitungan langsung di layar. Status resmi tetap dari server.
  const sis = Number(isi.sistolik);
  const dia = Number(isi.diastolik);
  const lalu = data.data?.catatan[0];
  const selang = lalu
    ? (Date.parse(isi.tanggal ?? hariIni()) - Date.parse(lalu.tanggal)) / 86_400_000
    : 0;
  const naik =
    lalu && isi.berat_badan
      ? ((Number(isi.berat_badan) - lalu.berat_badan) * 30) / Math.max(selang, 30)
      : 0;
  const berisiko = sis + 2 * dia > 270 || sis >= 140 || dia >= 90 || naik > 3;

  function kirimCatatan(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, unknown> = { bengkak };
    for (const [nama, , jenis] of KOLOM) {
      const v = isi[nama];
      if (v) body[nama] = jenis === "number" ? Number(v) : v;
    }
    simpan.mutate({ jalur: "catatan-anc", body });
  }

  function kirimUrine(e: FormEvent) {
    e.preventDefault();
    const dasar = data.data?.catatan[0];
    if (!dasar) return;
    simpan.mutate({
      jalur: "tes-urine",
      body: {
        tanggal: hariIni(),
        usia_minggu: dasar.usia_minggu,
        protein: urine.protein,
        hb: urine.hb ? Number(urine.hb) : null,
      },
    });
  }

  if (data.isPending) return <div className="skeleton" style={{ height: 240 }} />;
  if (data.isError) return <FormError message={data.error.message} />;
  const r = data.data;

  return (
    <div className="d-grid gap-3">
      {r.status ? (
        <div className="d-flex align-items-center gap-2">
          <span className="text-muted-mg">Status saat ini</span>
          <Lencana status={r.status} />
        </div>
      ) : null}
      {r.catatan[0]?.segera_rujuk ? (
        <div className="alert alert-danger mb-0" role="alert">
          <strong>Segera rujuk ke dokter SpOG.</strong> Tensi mencapai 160/110 atau lebih.
        </div>
      ) : null}
      <FormError message={simpan.isError ? simpan.error.message : undefined} />

      {r.perlu_tes_urine.length > 0 ? (
        <form className="card card-body d-grid gap-2" onSubmit={kirimUrine}>
          <h3 className="h6 mb-0">Tes urine diperlukan</h3>
          <div className="small text-muted-mg">{r.perlu_tes_urine.join(" · ")}</div>
          <label className="form-label small mb-0">
            Protein urin
            <select
              className="form-select"
              value={urine.protein}
              onChange={(e) => setUrine({ ...urine, protein: e.target.value })}
            >
              {["negatif", "+1", "+2", "+3", "+4"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <label className="form-label small mb-0">
            Hb (g/dL, opsional)
            <input
              className="form-control"
              type="number"
              step="0.1"
              min={3}
              max={25}
              value={urine.hb}
              onChange={(e) => setUrine({ ...urine, hb: e.target.value })}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={simpan.isPending}>
            Simpan tes urine
          </button>
        </form>
      ) : null}

      {boleh ? (
        <form className="card card-body" onSubmit={kirimCatatan}>
          <h3 className="h6">Catat pemeriksaan (buku KIA)</h3>
          <div className="row g-2">
            {KOLOM.map(([nama, judul, jenis, wajib, min, max]) => (
              <label key={nama} className="col-sm-6 col-lg-4 form-label small mb-0">
                {judul}
                <input
                  className="form-control"
                  type={jenis}
                  step={nama === "berat_badan" || min === 10 || min === 0 ? "0.1" : undefined}
                  required={wajib}
                  min={min}
                  max={max}
                  maxLength={jenis === "text" ? (nama === "letak_janin" ? 50 : 500) : undefined}
                  value={isi[nama] ?? ""}
                  onChange={(e) => setIsi({ ...isi, [nama]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <label className="form-check mt-2">
            <input
              className="form-check-input"
              type="checkbox"
              checked={bengkak}
              onChange={(e) => setBengkak(e.target.checked)}
            />
            <span className="form-check-label">Kaki bengkak</span>
          </label>
          {sis && dia ? (
            <output className="d-flex align-items-center gap-2 my-2">
              <span>MAP {((sis + 2 * dia) / 3).toFixed(1)}</span>
              <Lencana status={berisiko ? "berisiko" : "normal"} />
            </output>
          ) : null}
          <div>
            <button type="submit" className="btn btn-primary mt-2" disabled={simpan.isPending}>
              {simpan.isPending ? "Menyimpan..." : "Simpan pemeriksaan"}
            </button>
          </div>
        </form>
      ) : null}

      <h3 className="h6 mb-0">Riwayat pemeriksaan</h3>
      {r.catatan.length === 0 ? <p className="text-muted-mg">Belum ada catatan.</p> : null}
      {r.catatan.map((c) => (
        <div key={c.id} className="card card-body">
          <div className="d-flex justify-content-between flex-wrap gap-2">
            <strong>
              {c.tanggal} · {c.usia_minggu} minggu
            </strong>
            <Lencana status={c.status} />
          </div>
          <div className="small">
            Tensi {c.sistolik}/{c.diastolik} · MAP {c.map} · BB {c.berat_badan} kg
          </div>
          {c.alasan.length > 0 ? (
            <div className="small text-danger">{c.alasan.join(", ")}</div>
          ) : null}
          {KOLOM.slice(5)
            .filter(([nama]) => c[nama])
            .map(([nama, judul]) => (
              <div key={nama} className="small text-muted-mg">
                {judul}: {String(c[nama])}
              </div>
            ))}
        </div>
      ))}
      {r.tes_urine.map((u) => (
        <div key={u.id} className="small">
          Tes urine {u.tanggal}: protein {u.protein}
          {u.hb ? `, Hb ${u.hb}` : ""}
        </div>
      ))}
    </div>
  );
}
