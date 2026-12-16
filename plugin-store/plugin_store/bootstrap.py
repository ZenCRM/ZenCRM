"""One-time owner setup, serialized with SQLite and persisted on the data volume."""
import os
import secrets
from pathlib import Path
from .security import digest


def private_value(path):
    path = Path(path)
    if path.exists():
        value = path.read_text(encoding='ascii').strip()
        if len(value) < 32:
            raise RuntimeError('Nieprawidłowy plik konfiguracji instalacji.')
        return value
    value = secrets.token_urlsafe(48)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='ascii') as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    return value


def initialize(connection, database_path, configured_secret):
    # create_app holds BEGIN IMMEDIATE: simultaneous starts share one key/token.
    folder = Path(database_path).parent
    secret = configured_secret or private_value(folder / '.secret-key')
    state = connection.execute('SELECT * FROM installation WHERE id=1').fetchone()
    token = None
    if state is None:
        token = private_value(folder / '.setup-token')
        connection.execute('INSERT INTO installation(id,completed,token_hash) VALUES(1,0,?)', (digest(token),))
    elif not state['completed']:
        token = private_value(folder / '.setup-token')
        if not secrets.compare_digest(digest(token), state['token_hash']):
            raise RuntimeError('Kod instalacji nie pasuje do bazy sklepu.')
    return secret, token


def remove_setup_token(database_path):
    (Path(database_path).parent / '.setup-token').unlink(missing_ok=True)
