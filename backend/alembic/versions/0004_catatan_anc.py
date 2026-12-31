"""Catatan ANC seperti buku KIA dan tes urine. Hanya menambah tabel; data lama tidak disentuh."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _dasar():
    return [
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("id_ibu", sa.Integer, sa.ForeignKey("ibu_hamil.id_ibu"), nullable=False),
        sa.Column("tanggal", sa.Date, nullable=False),
        sa.Column("usia_minggu", sa.Integer, nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("dibuat", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade():
    for t in ("catatan_anc", "tes_urine"):
        op.create_table(t, *_dasar())
        op.create_index(f"ix_{t}_id_ibu", t, ["id_ibu"])


def downgrade():
    op.drop_table("tes_urine")
    op.drop_table("catatan_anc")
