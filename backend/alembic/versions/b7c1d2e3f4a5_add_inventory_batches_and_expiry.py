\"\"\"add inventory batches and expiry

Revision ID: b7c1d2e3f4a5
Revises: 2069c8da37d7
Create Date: 2026-12-19 00:00:00.000000

\"\"\"
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.core.database

# revision identifiers, used by Alembic.
revision: str = 'b7c1d2e3f4a5'
down_revision: Union[str, None] = '2069c8da37d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'inventory_batches',
        sa.Column('id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('tenant_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('outlet_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('product_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('batch_code', sa.String(length=120), nullable=True),
        sa.Column('expiry_date', sa.Date(), nullable=True),
        sa.Column('quantity_on_hand', sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('source_system', sa.String(length=80), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['outlet_id'], ['outlets.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_inv_batch_tenant_outlet_product', 'inventory_batches', ['tenant_id', 'outlet_id', 'product_id'], unique=False)
    op.create_index('ix_inv_batch_tenant_expiry', 'inventory_batches', ['tenant_id', 'expiry_date'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_inv_batch_tenant_expiry', table_name='inventory_batches')
    op.drop_index('ix_inv_batch_tenant_outlet_product', table_name='inventory_batches')
    op.drop_table('inventory_batches')
