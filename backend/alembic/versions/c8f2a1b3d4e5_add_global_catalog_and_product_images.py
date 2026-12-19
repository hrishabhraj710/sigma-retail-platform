"""add global catalog and product image fields

Revision ID: c8f2a1b3d4e5
Revises: b7c1d2e3f4a5
Create Date: 2026-12-19 00:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import app.core.database

# revision identifiers, used by Alembic.
revision: str = 'c8f2a1b3d4e5'
down_revision: Union[str, None] = 'b7c1d2e3f4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'catalog_products',
        sa.Column('id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('barcode', sa.String(length=100), nullable=False),
        sa.Column('normalized_barcode', sa.String(length=100), nullable=False),
        sa.Column('product_name', sa.String(length=255), nullable=True),
        sa.Column('brand', sa.String(length=120), nullable=True),
        sa.Column('category', sa.String(length=120), nullable=True),
        sa.Column('pack_size', sa.String(length=64), nullable=True),
        sa.Column('unit', sa.String(length=32), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('source', sa.String(length=80), nullable=True),
        sa.Column('source_product_id', sa.String(length=150), nullable=True),
        sa.Column('source_product_url', sa.String(length=500), nullable=True),
        sa.Column('verification_status', sa.String(length=32), nullable=False),
        sa.Column('last_lookup_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('lookup_payload', app.core.database.JSONType(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('normalized_barcode', name='uq_catalog_products_norm_barcode')
    )
    op.create_index('ix_catalog_products_barcode', 'catalog_products', ['barcode'], unique=False)
    op.create_index('ix_catalog_products_name', 'catalog_products', ['product_name'], unique=False)

    op.create_table(
        'catalog_product_images',
        sa.Column('id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('catalog_product_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('image_url', sa.String(length=1000), nullable=False),
        sa.Column('storage_path', sa.String(length=500), nullable=True),
        sa.Column('image_type', sa.String(length=32), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('source_name', sa.String(length=120), nullable=True),
        sa.Column('source_url', sa.String(length=1000), nullable=True),
        sa.Column('license', sa.String(length=255), nullable=True),
        sa.Column('attribution', sa.Text(), nullable=True),
        sa.Column('uploaded_by_tenant_id', app.core.database.GUID(length=36), nullable=True),
        sa.Column('verification_status', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['catalog_product_id'], ['catalog_products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by_tenant_id'], ['tenants.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_catalog_product_images_product', 'catalog_product_images', ['catalog_product_id'], unique=False)
    op.create_index('ix_catalog_product_images_primary', 'catalog_product_images', ['catalog_product_id', 'is_primary'], unique=False)

    op.create_table(
        'product_images',
        sa.Column('id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('tenant_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('product_id', app.core.database.GUID(length=36), nullable=False),
        sa.Column('storage_path', sa.String(length=500), nullable=False),
        sa.Column('content_type', sa.String(length=80), nullable=False),
        sa.Column('is_primary', sa.Boolean(), nullable=False),
        sa.Column('share_consent', sa.Boolean(), nullable=False),
        sa.Column('review_status', sa.String(length=32), nullable=False),
        sa.Column('uploaded_by_user_id', app.core.database.GUID(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_product_images_tenant_product', 'product_images', ['tenant_id', 'product_id'], unique=False)
    op.create_index('ix_product_images_primary', 'product_images', ['product_id', 'is_primary'], unique=False)

    with op.batch_alter_table('products') as batch_op:
        batch_op.add_column(sa.Column('catalog_product_id', app.core.database.GUID(length=36), nullable=True))
        batch_op.add_column(sa.Column('pack_size', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('image_url', sa.String(length=1000), nullable=True))
        batch_op.add_column(sa.Column('image_source', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('image_attribution', sa.Text(), nullable=True))
        batch_op.create_index('ix_products_catalog_product_id', ['catalog_product_id'], unique=False)
        batch_op.create_foreign_key('fk_products_catalog_product_id', 'catalog_products', ['catalog_product_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    with op.batch_alter_table('products') as batch_op:
        batch_op.drop_constraint('fk_products_catalog_product_id', type_='foreignkey')
        batch_op.drop_index('ix_products_catalog_product_id')
        batch_op.drop_column('image_attribution')
        batch_op.drop_column('image_source')
        batch_op.drop_column('image_url')
        batch_op.drop_column('pack_size')
        batch_op.drop_column('catalog_product_id')
    op.drop_index('ix_catalog_product_images_primary', table_name='catalog_product_images')
    op.drop_index('ix_catalog_product_images_product', table_name='catalog_product_images')
    op.drop_index('ix_product_images_primary', table_name='product_images')
    op.drop_index('ix_product_images_tenant_product', table_name='product_images')
    op.drop_table('product_images')
    op.drop_table('catalog_product_images')
    op.drop_index('ix_catalog_products_name', table_name='catalog_products')
    op.drop_index('ix_catalog_products_barcode', table_name='catalog_products')
    op.drop_table('catalog_products')
