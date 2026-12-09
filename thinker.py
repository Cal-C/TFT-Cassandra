from collections import defaultdict

from grabber import RANKED_QUEUE


def analyze_matches(matches, days=14):
    """Ranked games of the newest set, from the last `days` days of data.

    Returns (match_count, stats). Every leaf of stats is (average placement, boards):
    stats['units'|'items'|'traits'][id], stats['stars'][unit][star level], stats['builds'][unit][item].
    """
    ranked = [m for m in matches.values() if m['queue_id'] == RANKED_QUEUE]
    if not ranked:
        raise SystemExit('No ranked matches to analyze.')
    current_set = max(m['tft_set_number'] for m in ranked)
    # shortcut: Riot sends no usable patch number ("?.?.?.?"), so a date window stands in for it.
    cutoff = max(m['game_datetime'] for m in ranked) - days * 86400_000
    ranked = [m for m in ranked if m['tft_set_number'] == current_set and m['game_datetime'] >= cutoff]

    def tally():
        return defaultdict(lambda: [0, 0])

    def add(row, placement):
        row[0] += placement
        row[1] += 1

    def average(rows):
        return {key: (total / n, n) for key, (total, n) in rows.items()}

    totals = {kind: tally() for kind in ('units', 'items', 'traits')}
    stars, builds = defaultdict(tally), defaultdict(tally)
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
                    add(totals[kind][i], p['placement'])
            best_star = {}
            for u in p['units']:
                best_star[u['character_id']] = max(u['tier'], best_star.get(u['character_id'], 0))
            for unit, star in best_star.items():
                add(stars[unit][star], p['placement'])
            for unit, item in {(u['character_id'], i) for u in p['units'] for i in u['itemNames']}:
                add(builds[unit][item], p['placement'])

    stats = {kind: average(rows) for kind, rows in totals.items()}
    stats['stars'] = {unit: average(rows) for unit, rows in stars.items()}
    stats['builds'] = {unit: average(rows) for unit, rows in builds.items()}
    return len(ranked), stats
