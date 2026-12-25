"""pesan kustom: riwayat_notifikasi boleh tanpa jadwal

Menambah kolom id_ibu dan sumber, serta membuat id_jadwal boleh kosong supaya pesan kustom
(yang tidak punya jadwal) bisa dicatat. Baris lama tidak berubah (sumber = 'otomatis').
"""

import sqlalchemy as sa
from alembic import op

# CEK: samakan dengan nilai "revision" di 0002_tabel_log_persetujuan.py (buka file itu dan salin nilainya).
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("riwayat_notifikasi") as batch:
        batch.alter_column("id_jadwal", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("id_ibu", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("sumber", sa.String(10), nullable=False, server_default="otomatis"))
        batch.create_foreign_key("fk_riwayat_id_ibu", "ibu_hamil", ["id_ibu"], ["id_ibu"])
        batch.create_index("ix_riwayat_notifikasi_id_ibu", ["id_ibu"])
        batch.create_check_constraint("ck_riwayat_punya_tautan", "id_jadwal IS NOT NULL OR id_ibu IS NOT NULL")


def downgrade() -> None:
    # PERHATIAN: menghapus semua pesan kustom (baris tanpa jadwal) dari riwayat.
    op.execute("DELETE FROM riwayat_notifikasi WHERE id_jadwal IS NULL")
    with op.batch_alter_table("riwayat_notifikasi") as batch:
        batch.drop_constraint("ck_riwayat_punya_tautan", type_="check")
        batch.drop_index("ix_riwayat_notifikasi_id_ibu")
        batch.drop_constraint("fk_riwayat_id_ibu", type_="foreignkey")
        batch.drop_column("sumber")
        batch.drop_column("id_ibu")
        batch.alter_column("id_jadwal", existing_type=sa.Integer(), nullable=False)