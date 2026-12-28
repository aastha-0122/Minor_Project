"""Small idempotent additive schema upgrades for existing MediTrack databases."""
from sqlalchemy import inspect, text
from extensions import db
import secrets


def upgrade_batch_lifecycle_schema():
    """Add lifecycle columns without dropping or rewriting existing inventory rows."""
    inspector = inspect(db.engine)
    if 'batches' not in inspector.get_table_names():
        return
    existing = {column['name'] for column in inspector.get_columns('batches')}
    statements = {
        'lifecycle_status': "ALTER TABLE batches ADD COLUMN lifecycle_status VARCHAR(20) NOT NULL DEFAULT 'Active'",
        'status_reason': 'ALTER TABLE batches ADD COLUMN status_reason TEXT NULL',
        'status_changed_by': 'ALTER TABLE batches ADD COLUMN status_changed_by INTEGER NULL',
        'status_changed_at': 'ALTER TABLE batches ADD COLUMN status_changed_at DATETIME NULL',
        'qr_token': 'ALTER TABLE batches ADD COLUMN qr_token VARCHAR(64) NULL'
    }
    with db.engine.begin() as connection:
        for column, statement in statements.items():
            if column not in existing:
                connection.execute(text(statement))
        connection.execute(text("UPDATE batches SET lifecycle_status = 'Active' WHERE lifecycle_status IS NULL OR lifecycle_status = ''"))
        connection.execute(text('UPDATE batches SET status_changed_at = CURRENT_TIMESTAMP WHERE status_changed_at IS NULL'))
        rows = connection.execute(text('SELECT id FROM batches WHERE qr_token IS NULL OR qr_token = \'\'')).fetchall()
        for row in rows:
            connection.execute(text('UPDATE batches SET qr_token = :token WHERE id = :id'), {'token':secrets.token_urlsafe(32), 'id':row[0]})
        index_names = {index['name'] for index in inspector.get_indexes('batches')}
        if 'ix_batches_lifecycle_status' not in index_names:
            connection.execute(text('CREATE INDEX ix_batches_lifecycle_status ON batches (lifecycle_status)'))
        if 'ix_batches_qr_token' not in index_names:
            connection.execute(text('CREATE UNIQUE INDEX ix_batches_qr_token ON batches (qr_token)'))
