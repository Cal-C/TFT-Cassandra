from collections import defaultdict

from grabber import RANKED_QUEUE


def analyze_matches(matches, days=14):
    """Ranked games of the newest set, from the last `days` days of data.

    Returns (match_count, {'units'|'items'|'traits': {id: (average placement, boards)}}).
    """
    ranked = [m for m in matches.values() if m['queue_id'] == RANKED_QUEUE]
    if not ranked:
        raise SystemExit('No ranked matches to analyze.')
    current_set = max(m['tft_set_number'] for m in ranked)
    # shortcut: Riot sends no usable patch number ("?.?.?.?"), so a date window stands in for it.
    cutoff = max(m['game_datetime'] for m in ranked) - days * 86400_000
    ranked = [m for m in ranked if m['tft_set_number'] == current_set and m['game_datetime'] >= cutoff]

    totals = {kind: defaultdict(lambda: [0, 0]) for kind in ('units', 'items', 'traits')}
    for m in ranked:
        for p in m['participants']:
            # Sets, so that two copies on one board count once.
            board = {
                'units': {u['character_id'] for u in p['units']},
                'items': {i for u in p['units'] for i in u['itemNames']},
                'traits': {t['name'] for t in p['traits'] if t['tier_current'] > 0},
            }
            for kind, ids in board.items():
                for i in ids:
                    totals[kind][i][0] += p['placement']
                    totals[kind][i][1] += 1

    return len(ranked), {kind: {i: (total / n, n) for i, (total, n) in rows.items()}
                         for kind, rows in totals.items()}
