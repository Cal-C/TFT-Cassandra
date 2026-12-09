import argparse
from datetime import date

from grabber import fetch_matches, load_matches
from grapher import make_graphs
from thinker import analyze_matches, find_comps

parser = argparse.ArgumentParser()
parser.add_argument('--matches', type=int, default=300, help='recent ranked matches to collect')
parser.add_argument('--no-fetch', action='store_true', help='redraw from saved data')
args = parser.parse_args()

if not args.no_fetch:
    fetch_matches(args.matches)
matches = load_matches()
newest = date.fromtimestamp(max(m['game_datetime'] for m in matches.values()) / 1000)
make_graphs(*analyze_matches(matches), find_comps(matches), newest)
