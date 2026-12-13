"""Blind review of local crops; never queries decisions or hypotheses."""
import argparse
import re
import sqlite3
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.evidence_integrity import check_evidence, ensure_schema

ROOT = Path(__file__).resolve().parents[1] / 'research' / 'benchmarks' / 'real_private' / 'observation_lab'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('pendientes')
    review = sub.add_parser('anotar')
    review.add_argument('--evidencia', required=True)
    review.add_argument('--estado', required=True, choices=('legible','ambiguo','ilegible'))
    review.add_argument('--precio', default='')
    review.add_argument('--revisor', required=True, help='Usar seudónimo')
    args = parser.parse_args()
    if not Path(args.db).is_file(): parser.error('La base debe existir.')
    db = sqlite3.connect(args.db)
    db.execute('PRAGMA foreign_keys=ON')
    ensure_schema(db)
    try:
        if args.command == 'pendientes':
            for eid, relative in db.execute('SELECT e.id,e.file FROM window_evidence e LEFT JOIN evidence_reviews r ON r.evidence_id=e.id WHERE e.file IS NOT NULL AND r.evidence_id IS NULL ORDER BY e.id'):
                data, reason = check_evidence(db, ROOT, eid, record=True)
                path = (ROOT / relative).resolve()
                if data is not None:
                    print(eid, path, sep=' | ')
                else:
                    print(eid, reason, sep=' | ')
        else:
            if not args.revisor.strip() or (args.estado == 'legible' and not re.fullmatch(r'\d{1,8}[.,]\d{2,8}', args.precio)) or (args.estado != 'legible' and args.precio):
                parser.error('Revisor y anotación incompatibles con el estado.')
            if not db.execute('SELECT 1 FROM window_evidence WHERE id=? AND file IS NOT NULL', (args.evidencia,)).fetchone():
                parser.error('Evidencia inexistente o sin recorte.')
            data, reason = check_evidence(db, ROOT, args.evidencia, record=True)
            if data is None:
                parser.error('Evidencia rechazada: ' + reason)
            with db:
                db.execute('INSERT INTO evidence_reviews VALUES (?,?,?,?,?)', (args.evidencia,time.time(),args.estado,args.precio or None,args.revisor.strip()))
            print('Anotación guardada; la referencia permanece no verificada.')
    finally:
        db.close()

if __name__ == '__main__': main()
