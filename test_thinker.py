import os
import tempfile

from grabber import load_matches, open_db, save_match
from thinker import analyze_matches, find_comps

unit = {'character_id': 'A', 'itemNames': ['X', 'X'], 'tier': 1}
traits = [{'name': 'on', 'tier_current': 1}, {'name': 'off', 'tier_current': 0}]
game = {'queue_id': 1100, 'tft_set_number': 19, 'game_datetime': 10**12,
        'participants': [{'placement': 2, 'units': [unit, {**unit, 'tier': 2}], 'traits': traits}]}
count, stats = analyze_matches({
    'a': game,
    'old set': {**game, 'tft_set_number': 17},
    'unranked': {**game, 'queue_id': 1090},
    'stale': {**game, 'game_datetime': 0},
})
assert count == 1
assert stats == {'units': {'A': (2, 1)}, 'items': {'X': (2, 1)}, 'traits': {'on': (2, 1)},
                 'stars': {'A': {2: (2, 1)}}, 'builds': {'A': {'X': (2, 1)}}}

def board(units, placement):
    brawler = {'name': 'B', 'num_units': 2, 'style': 1, 'tier_current': 1, 'tier_total': 3}
    unique = {**brawler, 'name': 'U', 'tier_total': 1}
    return {'placement': placement, 'level': 8, 'traits': [brawler, unique],
            'units': [{'character_id': u, 'itemNames': [], 'tier': 1} for u in units]}


lobby = {**game, 'participants': [board('ABCD', 1), board('ABCE', 3), board('WXYZ', 8), board('WXYZ', 6)]}
comps, total = find_comps({'a': lobby})
assert total == 4 and [c['average'] for c in comps] == [2, 7]
assert comps[0]['synergies'] == [('B', 2, 1)]
assert sorted(comps[0]['core']) == ['A', 'B', 'C'] and sorted(u for u, _ in comps[0]['flex']) == ['D', 'E']

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, 't.db')
    db = open_db(path)
    save_match(db, 'a', game)
    save_match(db, 'a', game)  # duplicates are ignored
    save_match(db, 'stale', {**game, 'game_datetime': 0})
    db.commit()
    db.close()
    assert load_matches(path=path) == {'a': game}
print('ok')
