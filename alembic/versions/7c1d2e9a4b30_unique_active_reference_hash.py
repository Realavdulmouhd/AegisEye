"""Allow one active template per protected reference

Revision ID: 7c1d2e9a4b30
Revises: 5bd868dc10a9
Create Date: 2026-12-02

The service checks for an existing reference before inserting, but two
concurrent enrollments can both pass that check. This index makes the
database the final arbiter. Inactive templates are excluded so a revoked
template does not block a later enrollment.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c1d2e9a4b30"
down_revision: str | None = "5bd868dc10a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE = sa.text("is_active")


def upgrade() -> None:
    op.create_index(
        "uq_biometric_templates_active_reference_hash",
        "biometric_templates",
        ["reference_hash"],
        unique=True,
        postgresql_where=ACTIVE,
        sqlite_where=ACTIVE,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_biometric_templates_active_reference_hash",
        table_name="biometric_templates",
    )
