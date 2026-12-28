"""Summarize just the width experiment. Read completed JSON or a live lift log."""
import json
from pathlib import Path

def rows(root):
    for prefix in ('width', 'trace'):
        for trial in (1, 2):
            for scale in ('1.5', '1', '2'):
                path = root / f'{prefix}_{scale}_{trial}.json'
                log = path.with_suffix('.txt')
                if not (path.exists() or log.exists()):
                    continue
                try:
                    d = json.loads(path.read_text()) if path.exists() else {}
                except json.JSONDecodeError:
                    continue
                lifts = d.get('lift', [])
                if not d and log.exists():
                    for line in log.read_text().splitlines():
                        if line.startswith('FLOAT_LIFT {'):
                            try:
                                lifts.append(json.loads(line.split(' ',1)[1]))
                            except json.JSONDecodeError:
                                continue
                last = lifts[-1] if lifts else {}
                check = d.get('first_failed_check') or {}
                bad = next((x for x in lifts if x.get('slip_mm',0)>8 or x.get('pad_area_mm2',0)<10), {})
                hold = d.get('hold_at_50mm') or []
                yield [path.stem, d.get('result','partial'), last.get('up_mm'),
                       check.get('up_mm', bad.get('up_mm')),last.get('slip_mm'),
                       last.get('wide_area_mm2',last.get('pad_area_mm2')),
                       max((x['exposure'] for x in lifts), default=None),
                       d.get('exposure_after'), hold[-1]['t'] if hold else None,
                       min((min(x['pen'][::2]) for x in lifts if 'pen' in x), default=None)]

if __name__ == '__main__':
    print('run result command_mm first_failed_mm slip_mm area_mm2 peak_exposure_pct final_pct hold_s min_lift_hull_gap_mm')
    for row in rows(Path(__file__).resolve().parent/'runs'):
        print(*('-' if x is None else x for x in row))
