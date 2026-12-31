"use client";

import { useState } from "react";
import { useNotifikasiQuery } from "@/hooks/useIbuQueries";
import { formatWaktu } from "@/lib/format";
import { StatusKirimBadge } from "../ui/Badges";
import PesanKustomForm, { type TujuanPesan } from "./PesanKustomForm";

// FR-10. Client Component karena memakai TanStack Query (polling status webhook).
export default function NotifikasiPanel({ ibu }: { ibu: TujuanPesan }) {
  const idIbu = ibu.id_ibu;
  const [tulis, setTulis] = useState(false);
  const { data, isPending, isError, error, refetch, isFetching } = useNotifikasiQuery(idIbu);

  return (
    <div className="d-grid gap-3">
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2">
        <h2 className="h5 mb-0">Riwayat notifikasi WhatsApp</h2>
        <div className="d-flex gap-2">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => setTulis((v) => !v)}
            aria-expanded={tulis}
          >
            <i className={`bi ${tulis ? "bi-x-lg" : "bi-pencil-square"} me-1`} />
            {tulis ? "Tutup" : "Pesan kustom"}
          </button>
          <button
            type="button"
            className="btn btn-outline-primary btn-sm"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <i className={`bi bi-arrow-clockwise me-1 ${isFetching ? "spin" : ""}`} />
            Muat ulang
          </button>
        </div>
      </div>
      {tulis ? <PesanKustomForm ibu={ibu} /> : null}
      <div className="alert mg-alert small mb-0">
        Setiap upaya pengiriman tercatat dan tidak dapat diubah atau dihapus. Status berubah dari{" "}
        <strong>menunggu</strong> menjadi <strong>terkirim</strong>, lalu <strong>diterima</strong>{" "}
        atau <strong>gagal</strong> setelah laporan dari WhatsApp masuk.
      </div>

      {isPending ? (
        <div className="skeleton" style={{ height: 160 }} />
      ) : isError ? (
        <div className="alert mg-alert danger" role="alert">
          {error instanceof Error ? error.message : "Gagal memuat riwayat notifikasi."}
        </div>
      ) : data.length === 0 ? (
        <div className="card">
          <div className="card-body text-center text-muted-mg p-5">
            Belum ada pesan untuk ibu ini. Pesan otomatis dikirim saat kategori high risk dan ibu
            telah setuju. Anda juga bisa mengirim satu pesan lewat tombol Pesan kustom.
          </div>
        </div>
      ) : (
        <div className="d-grid gap-3">
          {data.map((n) => (
            <div className="card" key={n.id_notifikasi}>
              <div className="card-body">
                <div className="d-flex flex-wrap justify-content-between gap-2 mb-2">
                  <span className="small text-muted-mg">
                    <i className="bi bi-clock me-1" />
                    {formatWaktu(n.waktu_kirim)} &middot; ke {n.no_wa_tujuan}
                  </span>
                  <span className="d-flex align-items-center gap-2">
                    {n.sumber === "kustom" ? (
                      <span className="mg-badge mg-none">Kustom</span>
                    ) : null}
                    <StatusKirimBadge status={n.status_kirim} />
                  </span>
                </div>
                <div className="wa-bubble">{n.isi_pesan}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
