"""Administrative commands; passwords are collected interactively, never as command arguments."""
import argparse
import getpass
import os
from pathlib import Path
from werkzeug.security import generate_password_hash
from .db import connect


def password_hash():
    value=getpass.getpass('Nowe hasło (minimum 12 znaków): ')
    confirmation=getpass.getpass('Powtórz hasło: ')
    if value != confirmation or not 12 <= len(value) <= 256:
        raise SystemExit('Hasła muszą być zgodne i mieć 12–256 znaków.')
    return generate_password_hash(value)


def main():
    parser=argparse.ArgumentParser(description='Administracja sklepu pluginów ZenCRM')
    commands=parser.add_subparsers(dest='command',required=True)
    commands.add_parser('hash-password',help='Wygeneruj hash do STORE_ADMIN_PASSWORD_HASH')
    reset=commands.add_parser('reset-password',help='Odzyskaj dostęp, kończąc wszystkie sesje administratora')
    reset.add_argument('--email',required=True)
    backup=commands.add_parser('backup',help='Utwórz spójny snapshot SQLite, także podczas pracy sklepu')
    backup.add_argument('destination')
    args=parser.parse_args()
    if args.command=='hash-password':
        print(password_hash());return
    path=os.environ.get('STORE_DATABASE_PATH','/data/store.db')
    if not Path(path).is_file():raise SystemExit('Nie znaleziono bazy sklepu.')
    db=connect(path)
    try:
        if args.command=='reset-password':
            email=args.email.strip().lower();admin=db.execute('SELECT id FROM admins WHERE email=?',(email,)).fetchone()
            if admin is None:raise SystemExit('Nie znaleziono administratora.')
            value=password_hash()
            db.execute('UPDATE admins SET password_hash=? WHERE id=?',(value,admin['id']))
            db.execute('DELETE FROM sessions WHERE admin_id=?',(admin['id'],));db.commit()
            print('Hasło zmienione; sesje zakończone.')
        else:
            destination=Path(args.destination)
            if destination.exists():raise SystemExit('Plik docelowy już istnieje; wybierz inną nazwę.')
            destination.parent.mkdir(parents=True,exist_ok=True)
            target=connect(str(destination))
            try:db.backup(target)
            finally:target.close()
            destination.chmod(0o600)
            print('Kopia bazy zapisana.')
    finally:db.close()


if __name__=='__main__':main()
