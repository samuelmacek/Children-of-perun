"""Transparent ticket priority: every point has a visible reason (first draft by PERUN, rewritten after review).

The weights are a proposal for the demo, not a validated operator policy.
"""
import re
import unicodedata
from datetime import datetime, timezone

CLOSED = {'CLOSED', 'CANCELLED', 'ARCHIVED'}
LEVELS = ('low', 'medium', 'high', 'critical')
THRESHOLDS = (('critical', 70), ('high', 45), ('medium', 25), ('low', 0))
MANUAL = {4: ('critical', 70, 'kritická'), 3: ('high', 45, 'vysoká'), 2: ('medium', 25, 'stredná'), 1: ('low', 5, 'nízka')}
SEVERITY_TAG = re.compile(r'\(zavaznost (\d)\)')
PLACE_TAG = re.compile(r'\(miesto \d+\)')
SENSITIVE = re.compile(r'\b(nemocnic|zachran|hasic|polici|tiesnov|skol|domov\w* seniorov|link\w* 112\b)')
OUTAGE = re.compile(r'\b(vypad|bez pripojenia|bez internetu|bez signalu|nefunguj)')


def _plain(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).lower()


def score(ticket, cluster_size=1, now=None):
    now = now or datetime.now(timezone.utc)
    description = ticket.get('description') or ''
    tags = [int(v) for v in SEVERITY_TAG.findall(description) if int(v) in MANUAL]
    manual = tags[-1] if tags else None
    # Tags and the generated "Miesto:" line are not part of what the user described.
    body = '\n'.join(line for line in description.splitlines() if not line.startswith('Miesto:'))
    words = _plain(f"{ticket.get('title') or ''}\n{PLACE_TAG.sub('', body)}")
    reasons = []

    def add(points, text):
        if points:
            reasons.append({'text': text, 'points': points})

    if manual:
        add(MANUAL[manual][1], f'Zadaná závažnosť: {MANUAL[manual][2]}')
    if SENSITIVE.search(words):
        add(30, 'V popise je citlivé miesto alebo služba')
    if OUTAGE.search(words):
        add(15, 'Popis hovorí o úplnom výpadku')
    if cluster_size > 1:
        add(min(32, 8 * (cluster_size - 1)), f'Ďalšie poruchy v okolí: {cluster_size - 1}')
    try:
        age = (now - datetime.fromisoformat(ticket['created_at'])).total_seconds()
    except (KeyError, TypeError, ValueError):  # invalid or naive time adds nothing
        age = 0
    if age > 0:
        add(min(20, int(age // (4 * 3600))), f'Otvorený {int(age // 3600)} h')
    if ticket.get('auto_close_enabled') is False:
        add(15, 'Problém sa vrátil, ticket bol znovu otvorený')
    total = sum(r['points'] for r in reasons)
    level = next(name for name, limit in THRESHOLDS if total >= limit)
    if manual:
        level = max(level, MANUAL[manual][0], key=LEVELS.index)
    return {'id': ticket['id'], 'score': total, 'level': level, 'manual': manual, 'reasons': reasons}


def rank(tickets, cluster_sizes=None, now=None):
    sizes = cluster_sizes or {}
    now = now or datetime.now(timezone.utc)
    scored = [(score(t, sizes.get(t['id'], 1), now), str(t.get('created_at') or ''))
              for t in tickets if t.get('status') not in CLOSED]
    scored.sort(key=lambda item: (-LEVELS.index(item[0]['level']), -item[0]['score'], item[1], item[0]['id']))
    return [item[0] for item in scored]
