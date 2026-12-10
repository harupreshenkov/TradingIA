"""Laboratorio manual pasivo: referencias y ensayos locales de 30 segundos."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.lab_store import LabStore, utcnow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='Base SQLite local existente')
    commands = parser.add_subparsers(dest='command', required=True)
    listing = commands.add_parser('interpretaciones')
    listing.add_argument('--session', required=True)
    ref = commands.add_parser('referencia')
    ref.add_argument('--session', required=True)
    ref.add_argument('--instrumento', required=True)
    ref.add_argument('--precio', required=True, type=float)
    ref.add_argument('--revisor', required=True)
    ref.add_argument('--procedencia', required=True)
    trial = commands.add_parser('registrar')
    trial.add_argument('--interpretacion', required=True)
    trial.add_argument('--referencia')
    finish = commands.add_parser('evaluar')
    finish.add_argument('--ensayo', required=True)
    finish.add_argument('--referencia')
    finish.add_argument('--tolerancia', type=float, default=1.0)
    args = parser.parse_args()
    path = Path(args.db)
    if not path.is_file():
        parser.error('La base debe existir; selecciona la base local del laboratorio.')
    store = LabStore(path)
    try:
        if args.command == 'interpretaciones':
            rows = store.db.execute('SELECT id,created_at,data_json FROM interpretations WHERE session_id=? ORDER BY rowid DESC LIMIT 10', (args.session,)).fetchall()
            for row in rows:
                print(*row, sep=' | ')
        elif args.command == 'referencia':
            rid = store.add_reference(args.session, args.instrumento, utcnow(), args.precio, 'manual_independiente')
            store.verify_reference(rid, 'revision_manual_independiente', args.revisor, args.procedencia, args.precio)
            print('Referencia independiente declarada:', rid)
        elif args.command == 'registrar':
            print('Ensayo registrado:', store.register_trial(args.interpretacion, args.referencia))
        else:
            print(store.finish_trial(args.ensayo, args.referencia, args.tolerancia))
    finally:
        store.close()


if __name__ == '__main__':
    main()
