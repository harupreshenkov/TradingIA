"""Evaluate the frozen 17-D configuration against manually labelled local crops."""
import argparse
import csv
import hashlib
import io
import json
import re
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'real_private'
NUMBER = re.compile(r'^\d{1,8}[.,]\d{2,8}$')


def load_labels(root):
    root = Path(root).resolve()
    path = root / 'labels.csv'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError('No hay muestras etiquetadas.')
    seen = set()
    for row in rows:
        sid, status, price = row['sample_id'], row['label_status'], row['manual_price']
        image = (root / row['file']).resolve()
        if not sid or sid in seen or not image.is_relative_to(root / 'images') or not image.is_file():
            raise ValueError('ID repetido, imagen ausente o ruta no autorizada.')
        if status not in ('verified', 'ambiguous', 'illegible') or (status == 'verified' and not NUMBER.fullmatch(price)) or (status != 'verified' and price):
            raise ValueError('Etiqueta inválida o ambigua con precio.')
        seen.add(sid)
        row['_image'] = image
    return rows, digest


def evaluate(root, exe, output):
    root = Path(root).resolve()
    output = Path(output).resolve()
    if not output.is_relative_to(root) or output == root / 'labels.csv':
        raise ValueError('La salida debe estar dentro de real_private y no sobrescribir etiquetas.')
    rows, digest = load_labels(root)
    cases = []
    version = subprocess.run([exe, '--version'], capture_output=True, text=True, check=True).stdout.splitlines()[0]
    for row in rows:
        start = time.perf_counter()
        result = subprocess.run([exe, str(row['_image']), 'stdout', '--psm', '7', '-l', 'eng', 'tsv'],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30, check=True)
        elapsed = (time.perf_counter() - start) * 1000
        words = [x for x in csv.DictReader(io.StringIO(result.stdout), delimiter='\t') if x.get('text', '').strip()]
        text = words[0]['text'].strip() if len(words) == 1 else None
        confidence = float(words[0]['conf']) if len(words) == 1 else None
        accepted = bool(text and NUMBER.fullmatch(text) and confidence >= 85)
        cases.append({'sample_id': row['sample_id'], 'status': row['label_status'], 'expected': row['manual_price'],
                      'text': text, 'confidence': confidence, 'accepted': accepted, 'elapsed_ms': elapsed,
                      'first_digit_missing': bool(accepted and row['manual_price'] and len(text) + 1 == len(row['manual_price']) and row['manual_price'][1:] == text),
                      'conditions': row.get('conditions', '')})
    if hashlib.sha256((root / 'labels.csv').read_bytes()).hexdigest() != digest:
        raise ValueError('Las etiquetas cambiaron durante la evaluación; no se guardaron resultados.')
    valid = [c for c in cases if c['status'] == 'verified']
    negative = [c for c in cases if c['status'] != 'verified']
    times = sorted(c['elapsed_ms'] for c in cases)
    summary = {'engine': version, 'configuration': {'psm': 7, 'language': 'eng', 'min_confidence': 85, 'whitelist': None},
               'labels_sha256': digest, 'verified': len(valid), 'ambiguous_or_illegible': len(negative),
               'exact': sum(c['accepted'] and c['text'] == c['expected'] for c in valid),
               'incorrect_accepted': sum(c['accepted'] and c['text'] != c['expected'] for c in valid),
               'rejected_valid': sum(not c['accepted'] for c in valid), 'negative_accepted': sum(c['accepted'] for c in negative),
               'median_ms': statistics.median(times), 'p95_ms': times[(95 * len(times) + 99) // 100 - 1]}
    with output.open('x', encoding='utf-8') as f:
        json.dump({'summary': summary, 'cases': cases}, f, ensure_ascii=False, indent=2)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--output', default=str(ROOT / 'results.json'))
    args = parser.parse_args()
    print(json.dumps(evaluate(ROOT, args.exe, args.output), ensure_ascii=False))
