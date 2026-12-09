import csv
import json
import os
import time
from collections import deque

import requests

MATCHES_PATH = 'Data/matches.json'
RANKED_QUEUE = 1100


def get(key, host, path, **params):
    while True:
        r = requests.get(f'https://{host}.api.riotgames.com{path}', params=params,
                         headers={'X-Riot-Token': key}, timeout=30)
        if r.status_code == 429:
            wait = int(r.headers.get('Retry-After', 10))
            print(f'Rate limited, waiting {wait}s')
        elif r.status_code >= 500:
            wait = 5
        else:
            break
        time.sleep(wait + 1)
    if r.status_code in (401, 403):
        raise SystemExit('Riot rejected the API key. Dev keys expire daily: put a new one in APIkey.txt.')
    r.raise_for_status()
    return r.json()


def load_matches():
    if not os.path.exists(MATCHES_PATH):
        return {}
    with open(MATCHES_PATH) as f:
        return json.load(f)


def save_matches(matches):
    os.makedirs('Data', exist_ok=True)
    with open(MATCHES_PATH + '.tmp', 'w') as f:
        json.dump(matches, f)
    os.replace(MATCHES_PATH + '.tmp', MATCHES_PATH)


def fetch_matches(target=300, days=14):
    """Start at the players in usernames.csv and walk out through their opponents."""
    with open('APIkey.txt') as f:
        key = f.read().strip()
    matches = load_matches()
    since = int(time.time()) - days * 86400
    recent = {i for i, m in matches.items()
              if m['game_datetime'] / 1000 >= since and m['queue_id'] == RANKED_QUEUE}

    def match_ids(puuid, **params):
        return get(key, 'americas', f'/tft/match/v1/matches/by-puuid/{puuid}/ids', **params)

    def match(match_id):
        return get(key, 'americas', f'/tft/match/v1/matches/{match_id}')['info']

    queue = deque()
    with open('usernames.csv', newline='') as f:
        rows = list(csv.reader(f, skipinitialspace=True))[1:]
    for name, tag, *_ in filter(None, rows):
        try:
            puuid = get(key, 'americas', f'/riot/account/v1/accounts/by-riot-id/{name}/{tag}')['puuid']
        except requests.HTTPError as e:
            print(f'Skipping {name}#{tag}: {e.response.status_code}')
            continue
        queue.append(puuid)
        if not match_ids(puuid, startTime=since, count=1):
            # Inactive seed: borrow the opponents from their older games.
            for match_id in match_ids(puuid, count=3):
                queue.extend(p['puuid'] for p in match(match_id)['participants'])

    seen = set()
    new = 0
    while queue and len(recent) < target:
        puuid = queue.popleft()
        if puuid in seen:
            continue
        seen.add(puuid)
        for match_id in match_ids(puuid, startTime=since, count=10):
            if len(recent) >= target:
                break
            if match_id not in matches:
                matches[match_id] = match(match_id)
                new += 1
            queue.extend(p['puuid'] for p in matches[match_id]['participants'])
            if matches[match_id]['queue_id'] == RANKED_QUEUE:
                recent.add(match_id)
        save_matches(matches)
        print(f'{len(recent)}/{target} recent ranked matches ({new} new)')
