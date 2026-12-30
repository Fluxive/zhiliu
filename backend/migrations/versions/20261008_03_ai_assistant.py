"""Store encrypted configuration for the article reading assistant."""

import sqlalchemy as sa
from alembic import op

revision = "20261008_03"
down_revision = "20261008_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("ai_assistant_configs"):
        return
    op.create_table(
        "ai_assistant_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("base_url", sa.String(length=500), nullable=False, server_default="https://api.openai.com/v1"),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("api_key_hint", sa.String(length=16), nullable=True),
        sa.Column("model", sa.String(length=160), nullable=False, server_default="gpt-4o-mini"),
        sa.Column("last_status", sa.String(length=32), nullable=False, server_default="unconfigured"),
        sa.Column("last_message", sa.String(length=500), nullable=False, server_default="尚未配置AI问答服务"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ai_assistant_configs")
