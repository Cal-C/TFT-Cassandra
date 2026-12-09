import csv
import json
import os
import sqlite3
import time
from collections import deque

import requests

DB_PATH = 'Data/matches.db'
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


def open_db(path=DB_PATH):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, game_datetime INTEGER, '
               'queue_id INTEGER, tft_set INTEGER, info TEXT)')
    db.execute('CREATE INDEX IF NOT EXISTS by_queue_date ON matches (queue_id, game_datetime)')
    # One-time import of the old JSON store next to it, which is left on disk.
    old_json = os.path.splitext(path)[0] + '.json'
    if os.path.exists(old_json) and not db.execute('SELECT 1 FROM matches LIMIT 1').fetchone():
        with open(old_json) as f:
            for match_id, info in json.load(f).items():
                save_match(db, match_id, info)
        db.commit()
    return db


def save_match(db, match_id, info):
    db.execute('INSERT OR IGNORE INTO matches VALUES (?, ?, ?, ?, ?)',
               (match_id, info['game_datetime'], info['queue_id'], info['tft_set_number'], json.dumps(info)))


def load_matches(days=14, path=DB_PATH):
    """Ranked matches from the last `days` days of stored data, as {id: info}."""
    db = open_db(path)
    rows = db.execute(
        'SELECT id, info FROM matches WHERE queue_id = ? AND game_datetime >= '
        '(SELECT MAX(game_datetime) FROM matches WHERE queue_id = ?) - ?',
        (RANKED_QUEUE, RANKED_QUEUE, days * 86400_000))
    matches = {match_id: json.loads(info) for match_id, info in rows}
    db.close()
    return matches


def fetch_matches(target=300, days=14):
    """Start at the players in usernames.csv and walk out through their opponents."""
    with open('APIkey.txt') as f:
        key = f.read().strip()
    db = open_db()
    since = int(time.time()) - days * 86400
    recent = {i for i, in db.execute('SELECT id FROM matches WHERE queue_id = ? AND game_datetime >= ?',
                                     (RANKED_QUEUE, since * 1000))}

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

    seen = {'BOT'}  # bots fill some lobbies and have no match history
    new = 0
    while queue and len(recent) < target:
        puuid = queue.popleft()
        if puuid in seen:
            continue
        seen.add(puuid)
        for match_id in match_ids(puuid, startTime=since, count=10):
            if len(recent) >= target:
                break
            stored = db.execute('SELECT info FROM matches WHERE id = ?', (match_id,)).fetchone()
            if stored:
                info = json.loads(stored[0])
            else:
                info = match(match_id)
                save_match(db, match_id, info)
                new += 1
            queue.extend(p['puuid'] for p in info['participants'])
            if info['queue_id'] == RANKED_QUEUE:
                recent.add(match_id)
        db.commit()
        print(f'{len(recent)}/{target} recent ranked matches ({new} new)')
