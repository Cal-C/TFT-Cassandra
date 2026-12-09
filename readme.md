TFT comps, plus average placement of units, items and traits, from recent ranked games (NA).

1. `pip install -r requirements.txt`
2. Put a key from https://developer.riotgames.com/ in `APIkey.txt` (development keys expire daily).
3. List starting players in `usernames.csv` as `name, tag` under a header line. Their opponents are collected too.
4. `python main.py` (`--matches 1000` for more data, `--no-fetch` to redraw). Opens `Orb.html`.
