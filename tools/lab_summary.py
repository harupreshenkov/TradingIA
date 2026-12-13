"""Resumen descriptivo local, sin precios ni tasas de acierto."""
import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.evidence_integrity import check_evidence
from src.observation_lab import PRIVATE_ROOT


def summarize(db, run, root=PRIVATE_ROOT):
    row = db.execute('SELECT state FROM observation_runs WHERE id=?',(run,)).fetchone()
    if not row:
        raise ValueError('Experimento inexistente')
    windows = db.execute('''SELECT w.id,d.state,
        i.file,i.verification,ir.status,p.file,p.verification,pr.status,i.id,p.id
        FROM observation_windows w LEFT JOIN window_decisions d ON d.window_id=w.id
        LEFT JOIN window_evidence i ON i.window_id=w.id AND i.phase='inicial'
        LEFT JOIN evidence_reviews ir ON ir.evidence_id=i.id
        LEFT JOIN window_evidence p ON p.window_id=w.id AND p.phase='posterior'
        LEFT JOIN evidence_reviews pr ON pr.evidence_id=p.id
        WHERE w.run_id=?''',(run,)).fetchall()
    states = {}
    integrity = {}
    for w in windows:
        name = w[1] or 'INCOMPLETA'
        states[name] = states.get(name,0)+1
        for eid in w[8:10]:
            if eid:
                integrity[eid] = check_evidence(db, root, eid)[1]
    return {'estado':row[0], 'ventanas':len(windows), 'estados':states,
            'iniciales':sum(bool(w[2]) for w in windows), 'posteriores':sum(bool(w[5]) for w in windows),
            'evidencias_revisadas':sum((w[4] is not None)+(w[7] is not None) for w in windows),
            'pares_legibles_sin_validar':sum(w[4]=='legible' and w[7]=='legible' and w[8] in integrity and w[9] in integrity and integrity[w[8]] is None and integrity[w[9]] is None for w in windows),
            'pares_con_revision_y_verificacion':sum(w[1] in ('ALZA','BAJA') and w[3]=='verificado' and w[6]=='verificado' and w[4]=='legible' and w[7]=='legible' and w[8] in integrity and w[9] in integrity and integrity[w[8]] is None and integrity[w[9]] is None for w in windows),
            'integridad_no_disponible':sum(reason is not None for reason in integrity.values()),
            'casos_evaluables':0, 'limitacion':'Falta validar la correspondencia entre interpretación y frame y verificar referencias.'}


def main():
    import json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',required=True); parser.add_argument('--run',required=True)
    args=parser.parse_args()
    path=Path(args.db).resolve()
    if not path.is_file(): parser.error('La base debe existir.')
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try: print(json.dumps(summarize(db,args.run),ensure_ascii=False,indent=2))
    finally: db.close()

if __name__=='__main__': main()
