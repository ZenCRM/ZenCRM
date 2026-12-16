"""Store ordered choices for custom fields."""
from alembic import op
import sqlalchemy as sa

revision = '20261216_field_options'
down_revision = '20261006_plugins'
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns('custom_fields')
    if not any(c['name'] == 'options' for c in columns):
        op.add_column('custom_fields', sa.Column('options', sa.JSON(), nullable=True))


def downgrade():
    op.drop_column('custom_fields', 'options')
