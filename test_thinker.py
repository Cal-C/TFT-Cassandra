from thinker import analyze_matches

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
print('ok')
