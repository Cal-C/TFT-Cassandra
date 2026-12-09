import argparse

from grabber import fetch_matches, load_matches
from grapher import make_graphs
from thinker import analyze_matches

parser = argparse.ArgumentParser()
parser.add_argument('--matches', type=int, default=300, help='recent ranked matches to collect')
parser.add_argument('--no-fetch', action='store_true', help='redraw from saved data')
args = parser.parse_args()

if not args.no_fetch:
    fetch_matches(args.matches)
make_graphs(*analyze_matches(load_matches()))
