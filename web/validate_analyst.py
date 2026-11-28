"""Conservative allowlist validator for untrusted analyst output.

Only a statement identical to a single source data cell is accepted. This deliberately
rejects paraphrases and aggregates: occurrence of tokens cannot validate a claim.
"""
import json
from pathlib import Path
from web.api import SITUATIONS, dataset

ROOT = Path(__file__).resolve().parent.parent

def statements(value):
    if isinstance(value, str):
        if value.strip(): yield value
    elif isinstance(value, list):
        for item in value: yield from statements(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key not in ('z_coho', 'istota'):
                yield from statements(item)

def validate(raw):
    if set(raw) != set(SITUATIONS):
        raise ValueError('Analyst situation IDs do not match the API')
    result = {}
    for identifier, value in raw.items():
        _, _, case, scenario, seed, _, _ = SITUATIONS[identifier]
        ds = dataset(case, 'obvious' if scenario == 'obvious' else 'hidden', seed, 0.9 if scenario == 'noisy' else 0.3)
        cells = {str(v).strip() for frame in ds.tables.values() for col in frame.columns
                 if frame[col].dtype == object for v in frame[col].dropna().unique()}
        all_statements = list(statements(value))
        kept = [s for s in all_statements if s.strip() in cells]
        result[identifier] = {'statements': kept, 'kept': len(kept), 'dropped': len(all_statements) - len(kept)}
    return result

if __name__ == '__main__':
    raw = json.loads((ROOT / '_reference/analyst_raw.json').read_text(encoding='utf-8'))
    (ROOT / 'web/analyst.json').write_text(json.dumps(validate(raw), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
