from collections import Counter, defaultdict

from grabber import RANKED_QUEUE


def recent_ranked(matches, days=14):
    ranked = [m for m in matches.values() if m['queue_id'] == RANKED_QUEUE]
    if not ranked:
        raise SystemExit('No ranked matches to analyze.')
    current_set = max(m['tft_set_number'] for m in ranked)
    # shortcut: Riot sends no usable patch number ("?.?.?.?"), so a date window stands in for it.
    cutoff = max(m['game_datetime'] for m in ranked) - days * 86400_000
    return [m for m in ranked if m['tft_set_number'] == current_set and m['game_datetime'] >= cutoff]


def similarity(a, b):
    return len(a & b) / len(a | b)


def find_comps(matches, threshold=0.45, limit=12, min_share=0.02):
    """Group late-game boards (level 8+) that share units. Returns (comps, boards considered)."""
    boards = [({u['character_id'] for u in p['units']}, p) for m in recent_ranked(matches)
              for p in m['participants'] if p['level'] >= 8 and p['units']]
    total, comps = len(boards), []
    while boards and len(comps) < limit:
        # shortcut: only ~300 evenly spaced boards are tried as the centre, to stay fast on big pulls.
        candidates = boards[::max(1, len(boards) // 300)]
        centre = max(candidates, key=lambda c: sum(similarity(c[0], b[0]) >= threshold for b in boards))[0]
        group = [b for b in boards if similarity(centre, b[0]) >= threshold]
        if len(group) < max(2, min_share * total):
            break
        boards = [b for b in boards if similarity(centre, b[0]) < threshold]
        comps.append(describe(group))
    return sorted(comps, key=lambda c: c['average']), total


def describe(group):
    n = len(group)
    seen = Counter(unit for units, _ in group for unit in units)
    holders, held = Counter(), defaultdict(Counter)
    levels = defaultdict(Counter)
    for _, p in group:
        for t in p['traits']:
            # One-tier traits belong to a single unit, so they have no level to show.
            if t['tier_current'] > 0 and t['tier_total'] > 1:
                levels[t['name']][t['num_units'], t['style']] += 1
    # Traits active on at least half the group, each at its most common unit count.
    synergies = [(name, *c.most_common(1)[0][0]) for name, c in levels.items() if sum(c.values()) / n >= 0.5]
    for _, p in group:
        carrying = set()
        for u in p['units']:
            if len(u['itemNames']) >= 2:
                carrying.add(u['character_id'])
                held[u['character_id']].update(u['itemNames'])
        holders.update(carrying)
    return {
        'boards': n,
        'synergies': sorted(synergies, key=lambda s: (-s[2], -s[1], s[0])),
        'average': sum(p['placement'] for _, p in group) / n,
        'top4': sum(p['placement'] <= 4 for _, p in group) / n,
        'wins': sum(p['placement'] == 1 for _, p in group) / n,
        'core': [u for u, c in seen.most_common() if c / n >= 0.7],
        'flex': [(u, c / n) for u, c in seen.most_common() if 0.25 <= c / n < 0.7],
        'carries': [(u, [i for i, _ in held[u].most_common(3)]) for u, _ in holders.most_common(3)],
    }


def analyze_matches(matches, days=14):
    """Ranked games of the newest set, from the last `days` days of data.

    Returns (match_count, stats). Every leaf of stats is (average placement, boards):
    stats['units'|'items'|'traits'][id], stats['stars'][unit][star level], stats['builds'][unit][item].
    """
    ranked = recent_ranked(matches, days)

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
