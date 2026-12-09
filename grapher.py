import os
import webbrowser
from html import escape

import requests
from bokeh.core.properties import value as font_value
from bokeh.document import Document
from bokeh.events import DocumentReady
from bokeh.io import output_file, save
from bokeh.layouts import column, row
from bokeh.models import (CheckboxButtonGroup, ColumnDataSource, CustomJS, Div, FactorRange,
                          HoverTool, Range1d, Select, Span, Spinner, TabPanel, Tabs)
from bokeh.plotting import figure

DDRAGON = 'https://ddragon.leagueoflegends.com'
REPO_URL = 'https://github.com/Cal-C/TFT-Cassandra'
MIN_GAMES = 20
KINDS = {'units': 'champion', 'items': 'item', 'traits': 'trait'}
# Bauhaus: primary colours, black rules, hard shadows.
INK, CREAM, PAPER, BLUE, RED, YELLOW = '#151515', '#f3eee2', '#fffdf7', '#1f4fa3', '#d6331f', '#f2b705'
FONT = "Futura, 'Century Gothic', 'Trebuchet MS', sans-serif"
# Bokeh isolates each widget, so each gets its own stylesheet.
TABS_CSS = f"""
:host {{ background: {CREAM}; font-family: {FONT}; }}
.bk-header {{ border-bottom: 4px solid {INK} !important; }}
.bk-tab {{ text-transform: uppercase; letter-spacing: 1px; font-weight: bold; padding: 8px 18px; }}
.bk-tab.bk-active {{ background: {INK} !important; color: {CREAM} !important; }}
@media (max-width: 600px) {{ .bk-tab {{ padding: 8px 5px; font-size: 11px; letter-spacing: 0; }} }}
"""
CONTROL_CSS = f"""
:host {{ font-family: {FONT}; font-weight: bold; max-width: 100%; }}
.bk-btn-group {{ flex-wrap: wrap; }}
.bk-input {{ background: {PAPER}; border: 2px solid {INK}; border-radius: 0; font-family: {FONT}; }}
.bk-btn {{ background: {PAPER}; border: 2px solid {INK} !important; border-radius: 0 !important; font-family: {FONT}; }}
.bk-btn.bk-active {{ background: {YELLOW} !important; box-shadow: none; }}
"""
HEADING_CSS = f"""
:host {{ width: calc(100% - 10px) !important; }}
:host > div, .bk-clearfix {{ width: 100%; }}
h2 {{ margin: 0; padding: 8px 0; border-bottom: 6px solid {INK}; font-family: {FONT};
     text-transform: uppercase; letter-spacing: 1px; }}
"""
# The comps page lives inside one Div.
COMPS_CSS = """
:host { width: calc(100% - 10px) !important; }  /* 10px is Bokeh's margin */
:host > div, .bk-clearfix { width: 100%; }
.comps { font-family: Futura, 'Century Gothic', 'Trebuchet MS', sans-serif; color: #151515;
         background: #f3eee2; padding: 16px; box-sizing: border-box; }
.comps > h2 { border-bottom: 6px solid #151515; padding-bottom: 8px; }
h2, h3, h4 { margin: 0; text-transform: uppercase; letter-spacing: 1px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 760px), 1fr)); gap: 18px; align-items: start; padding-right: 6px; }
article { background: #fffdf7; border: 3px solid #151515; box-shadow: 6px 6px 0 #151515; padding: 12px;
          display: flex; flex-direction: column; gap: 10px; }
article header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 18px; }
.pair { display: flex; flex-wrap: wrap; gap: 10px; align-items: stretch; }
.pair .box { flex-basis: 0; }  /* flex-grow is set to the unit count */
.box { box-sizing: border-box; border: 2px solid #151515; border-top-width: 10px; padding: 8px; }
.box.blue { background: #dce6f7; border-top-color: #1f4fa3; }
.box.yellow { background: #fcefc2; border-top-color: #f2b705; }
.box.red { background: #f8ddd8; border-top-color: #d6331f; }
.row { display: flex; flex-wrap: wrap; gap: 6px 4px; margin-top: 6px; }
.unit { width: 68px; text-align: center; font-size: 11px; }
.unit img { border: 2px solid #151515; }
.synergies { display: flex; flex-wrap: wrap; gap: 6px; }
.synergy { display: flex; align-items: center; gap: 6px; border: 2px solid #151515; padding-right: 8px; font-size: 12px; }
.synergy img { padding: 3px; background: #333; }  /* the icons are white on transparent */
.style1 img { background: #8c5a34; }
.style2 img { background: #6f7f8c; }
.style3 img { background: #a33d1f; }
.style4 img { background: #b58900; }
.style5 img, .style6 img { background: #6b3fa0; }
.holder { display: flex; align-items: center; gap: 4px; margin-right: 28px; }
.holder b { margin-right: 4px; }
"""


def group_of(kind, item_id):
    """Which toggle button a row belongs to (units use their cost instead)."""
    if kind == 'traits':
        return 'Unique' if item_id.endswith(('_UniqueTrait', 'IndieTrait', 'StarTrait')) else 'Shared'
    for part, group in (('Artifact_', 'Artifact'), ('Component_', 'Component'),
                        ('_Emblem', 'Emblem'), ('Radiant', 'Radiant'),
                        ('19_', 'Set special'), ('Consumable', 'Set special')):
        if part in item_id:
            return group
    return 'Completed'


def load_dragon_data():
    version = requests.get(f'{DDRAGON}/api/versions.json', timeout=30).json()[0]
    dragon = {}
    for kind, name in KINDS.items():
        data = requests.get(f'{DDRAGON}/cdn/{version}/data/en_US/tft-{name}.json', timeout=30).json()['data']
        dragon[kind] = {
            i: {'name': d['name'], 'cost': d.get('cost'),
                'icon': f"{DDRAGON}/cdn/{version}/img/tft-{name}/{d['image'].get('icon', d['image']['full'])}"}
            for i, d in data.items()
        }
    return dragon


def make_tab(kind, rows, dragon):
    data = {key: [] for key in ('name', 'icon', 'avg', 'games', 'group', 'label', 'color', 'icon_x')}
    # Worst first: Bokeh draws the last category at the top.
    for item_id, (avg, games) in sorted(rows.items(), key=lambda r: -r[1][0]):
        info = dragon.get(item_id, {'name': item_id, 'icon': '', 'cost': None})
        group = f"{info['cost']} cost" if kind == 'units' else group_of(kind, item_id)
        # Names are the axis categories, so they must be unique (e.g. there are two Akalis).
        name = info['name']
        if name in data['name']:
            name = f"{name} ({group})"
        if name in data['name']:
            name = f"{name} {item_id}"
        for key, value in zip(data, (name, info['icon'], avg, games, group,
                                     f'{avg:.2f}  ({games})', BLUE if avg < 4.5 else RED, 0.6)):
            data[key].append(value)

    groups = sorted(set(data['group']))
    source = ColumnDataSource(data)
    p = figure(y_range=FactorRange(), x_range=Range1d(0.3, 8), sizing_mode='stretch_width', toolbar_location=None,
               tools='', x_axis_location='above', x_axis_label='Average placement (shorter is better)')
    p.hbar(y='name', left=1, right='avg', height=0.7, fill_color='color', line_color=INK, line_width=2,
           source=source)
    if kind == 'traits':  # their icons are white on transparent
        p.scatter(x='icon_x', y='name', marker='square', size=24, color='#333333', source=source)
    p.image_url(url='icon', x='icon_x', y='name', w=22, h=22, w_units='screen', h_units='screen',
                anchor='center', source=source)
    p.text(x='avg', y='name', text='label', x_offset=5, text_baseline='middle', text_font_size='11px',
           text_font=font_value(FONT), source=source)
    p.add_layout(Span(location=4.5, dimension='height', line_dash='dashed', line_color='gray'))
    p.xaxis.ticker = list(range(1, 9))
    p.ygrid.grid_line_color = None
    paint(p)
    p.add_tools(HoverTool(tooltips=[('Name', '@name'), ('Average placement', '@avg{0.00}'),
                                    ('Boards', '@games')]))

    min_games = Spinner(title='Minimum boards', low=1, step=5, value=MIN_GAMES, width=120,
                        stylesheets=[CONTROL_CSS])
    buttons = CheckboxButtonGroup(labels=groups, active=list(range(len(groups))), stylesheets=[CONTROL_CSS])
    update = CustomJS(args=dict(full=dict(data), source=source, p=p, spin=min_games, buttons=buttons), code="""
        const on = new Set(buttons.active.map(i => buttons.labels[i]))
        const keep = full.games.map((g, i) => i).filter(i => full.games[i] >= spin.value && on.has(full.group[i]))
        const next = {}
        for (const k in full) next[k] = keep.map(i => full[k][i])
        source.data = next
        p.y_range.factors = next.name
        p.height = 80 + 28 * keep.length
    """)
    min_games.js_on_change('value', update)
    buttons.js_on_change('active', update)

    # Same filter as the JS, for the first render.
    keep = [i for i, games in enumerate(data['games']) if games >= MIN_GAMES]
    source.data = {k: [v[i] for i in keep] for k, v in data.items()}
    p.y_range.factors = source.data['name']
    p.height = 80 + 28 * len(keep)

    return TabPanel(title=kind.title(), child=column(heading(kind.title()), row(min_games, buttons, styles={'flex-wrap': 'wrap'}, sizing_mode='stretch_width'), p, sizing_mode='stretch_width'))


def heading(title):
    return Div(text=f'<h2>{title}</h2>', sizing_mode='stretch_width', stylesheets=[HEADING_CSS])


def paint(p):
    p.background_fill_color, p.border_fill_color = PAPER, CREAM
    p.outline_line_color, p.outline_line_width = INK, 3
    p.axis.axis_line_color = p.axis.major_tick_line_color = INK
    p.axis.major_label_text_font = p.axis.axis_label_text_font = FONT
    p.title.text_font = FONT


def bar_figure(source, reference):
    p = figure(y_range=FactorRange(), x_range=Range1d(0.3, 8), sizing_mode='stretch_width', toolbar_location=None,
               tools='', x_axis_location='above')
    p.hbar(y='name', left=1, right='avg', height=0.7, fill_color='color', line_color=INK, line_width=2,
           source=source)
    p.image_url(url='icon', x=0.6, y='name', w=22, h=22, w_units='screen', h_units='screen',
                anchor='center', source=source)
    p.text(x='avg', y='name', text='label', x_offset=5, text_baseline='middle', text_font_size='11px',
           text_font=font_value(FONT), source=source)
    line = Span(location=reference, dimension='height', line_dash='dashed', line_color='gray')
    p.add_layout(line)
    p.xaxis.ticker = list(range(1, 9))
    p.ygrid.grid_line_color = None
    paint(p)
    return p, line


def unit_view(stats, dragon):
    """One unit at a time: placement by star level and by item held, against the unit's own average."""
    def bars(entries, reference):
        # entries: (name, icon, average, boards), already ordered bottom to top
        return {'name': [e[0] for e in entries], 'icon': [e[1] for e in entries],
                'avg': [e[2] for e in entries], 'label': [f'{e[2]:.2f}  ({e[3]})' for e in entries],
                'color': [BLUE if e[2] < reference else RED for e in entries]}

    units = {}
    for unit, (average, boards) in stats['units'].items():
        info = dragon['units'].get(unit, {'name': unit, 'icon': ''})
        items = []
        names = set()
        for item, (avg, n) in sorted(stats['builds'].get(unit, {}).items(), key=lambda r: -r[1][0]):
            if group_of('items', item) == 'Component':
                continue
            found = dragon['items'].get(item, {'name': item, 'icon': ''})
            name = found['name'] if found['name'] not in names else f"{found['name']} {item}"
            names.add(name)
            items.append((name, found['icon'], avg, n))
        star_rows = [(f'{star} star', info['icon'], avg, n)
                     for star, (avg, n) in sorted(stats['stars'][unit].items(), reverse=True)]
        units[unit] = {'name': info['name'], 'average': average, 'boards': boards,
                       'stars': bars(star_rows, average), 'items': bars(items, average)}

    names = [u['name'] for u in units.values()]
    options = sorted(((i, u['name'] if names.count(u['name']) == 1 else f"{u['name']} ({i})")
                      for i, u in units.items()), key=lambda o: o[1])
    select = Select(title='Unit', options=options, value=options[0][0], width=250, stylesheets=[CONTROL_CSS])
    min_boards = Spinner(title='Minimum boards per item', low=1, step=5, value=10, width=160, stylesheets=[CONTROL_CSS])
    star_source = ColumnDataSource(bars([], 0))
    item_source = ColumnDataSource(bars([], 0))
    star_plot, star_line = bar_figure(star_source, 4.5)
    item_plot, item_line = bar_figure(item_source, 4.5)
    update = CustomJS(args=dict(units=units, select=select, spin=min_boards, ss=star_source,
                                its=item_source, sp=star_plot, ip=item_plot, sl=star_line, il=item_line),
                      code="""
        const u = units instanceof Map ? units.get(select.value) : units[select.value]
        const get = (o, k) => o instanceof Map ? o.get(k) : o[k]
        const show = (plot, line, source, data, keep, title) => {
            const next = {}
            for (const k of ['name', 'icon', 'avg', 'label', 'color']) next[k] = keep.map(i => get(data, k)[i])
            source.data = next
            plot.y_range.factors = next.name
            plot.height = 90 + 28 * keep.length
            plot.title.text = title
            line.location = get(u, 'average')
        }
        const stars = get(u, 'stars'), items = get(u, 'items')
        const all = get(stars, 'name').map((_, i) => i)
        const boards = i => Number(get(items, 'label')[i].match(/\\((\\d+)\\)/)[1])
        const kept = get(items, 'name').map((_, i) => i).filter(i => boards(i) >= spin.value)
        const avg = get(u, 'average').toFixed(2)
        show(sp, sl, ss, stars, all, `Star level (dashed line: this unit's average, ${avg}, over ${get(u, 'boards')} boards)`)
        show(ip, il, its, items, kept, 'Items held, best first')
    """)
    for plot in (star_plot, item_plot):
        plot.title.text = 'Pick a unit'
    select.js_on_change('value', update)
    min_boards.js_on_change('value', update)
    return TabPanel(title='Unit detail', child=column(heading('Unit detail'), row(select, min_boards, styles={'flex-wrap': 'wrap'}, sizing_mode='stretch_width'), star_plot, item_plot, sizing_mode='stretch_width')), update, select


def comps_tab(comps, total, dragon):
    def icon(kind, item_id, size, caption=''):
        info = dragon[kind].get(item_id, {'name': item_id, 'icon': ''})
        name = escape(info['name'])
        picture = f'<img src="{escape(info["icon"])}" alt="{name}" title="{name}" width="{size}" height="{size}">'
        if not caption:
            return picture
        return f'<span class="unit">{picture}<br>{name}<br><b>{caption}</b></span>'

    def name_of(unit):
        return escape(dragon['units'].get(unit, {'name': unit})['name'])

    def box(colour, title, content, units=1):
        return (f'<section class="box {colour}" style="flex-grow:{max(units, 1)};min-width:min(100%, {min(max(units, 2), 4) * 72 + 24}px)">'
                f'<h4>{title}</h4><div class="row">{content}</div></section>')

    covered = sum(c['boards'] for c in comps)
    cards = []
    for c in comps:
        title = ' + '.join(name_of(u) for u, _ in c['carries'][:2]) or 'No clear carry'
        core = ''.join(icon('units', u, 52, '&nbsp;') for u in c['core'])
        flex = ''.join(icon('units', u, 52, f'{share:.0%}') for u, share in c['flex'])
        carries = ''.join(
            f'<span class="holder">{icon("units", u, 40)}<b>{name_of(u)}</b>'
            f'{"".join(icon("items", i, 30) for i in items)}</span>' for u, items in c['carries'])
        synergies = ''.join(
            f'<span class="synergy style{style}">{icon("traits", t, 22)}<b>{count}</b>'
            f'{escape(dragon["traits"].get(t, {"name": t})["name"])}</span>' for t, count, style in c['synergies'])
        cards.append(
            f'<article><header><h3>{title}</h3><span>average <b>{c["average"]:.2f}</b></span>'
            f'<span>top 4 <b>{c["top4"]:.0%}</b></span><span>wins <b>{c["wins"]:.0%}</b></span>'
            f'<span>{c["boards"]} boards</span></header>'
            f'<div class="synergies">{synergies}</div>'
            f'<div class="pair">{box("blue", "Core", core, len(c["core"]))}{box("yellow", "Flex", flex, len(c["flex"]))}</div>'
            f'{box("red", "Item holders", carries)}</article>')
    note = (f'<p>Level 8+ boards only, so averages run better than 4.5. These groups cover '
            f'{covered} of {total} such boards. Core: on 70% or more of a group. Flex: 25-70%. '
            f'Synergies: active on half the group or more, at the most common unit count.</p>')
    page = (f'<style>{COMPS_CSS}</style><div class="comps"><h2>Comps</h2>{note}'
            f'<div class="cards">{"".join(cards)}</div></div>')
    return TabPanel(title='Comps', child=Div(text=page, sizing_mode='stretch_width'))


def add_page_chrome(path, match_count, as_of):
    """Things Bokeh's template lacks: a phone viewport, the code link and the footer."""
    top = (f'<meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<style>body {{ background: {CREAM}; font-family: {FONT}; color: {INK}; }}'
           f'.code-link {{ position: absolute; top: 14px; right: 18px; z-index: 10; color: {INK}; font-weight: bold;'
           f' text-transform: uppercase; letter-spacing: 1px; font-size: 13px; }}'
           f'@media (max-width: 600px) {{ .code-link {{ top: 52px; right: 20px; }} }}'
           f'footer {{ margin: 24px 16px; padding-top: 12px; border-top: 4px solid {INK}; font-size: 12px; }}</style>')
    footer = (f'<footer><p>{match_count} ranked NA matches, newest from {as_of:%B %d, %Y}.</p>'
              '<p>TFT-Cassandra isn&#39;t endorsed by Riot Games and doesn&#39;t reflect the views or opinions of '
              'Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, '
              'and all associated properties are trademarks or registered trademarks of Riot Games, Inc.</p>'
              '<p><a href="https://calcrompton.com">calcrompton.com</a></p></footer>')
    link = f'<a class="code-link" href="{REPO_URL}">Code</a>'
    with open(path, encoding='utf-8') as f:
        page = f.read()
    page = page.replace('</head>', top + '</head>', 1)
    page = page.replace('<body>', '<body>' + link, 1)
    # The last </body> is the real one: Bokeh's embedded data comes before it.
    page = (footer + '</body>').join(page.rsplit('</body>', 1))
    with open(path, 'w', encoding='utf-8') as f:
        f.write(page)


def make_graphs(match_count, stats, comps, as_of, path='Orb.html', open_browser=True):
    dragon = load_dragon_data()
    output_file(path, title='TFT comps and stats')
    detail, update, select = unit_view(stats, dragon)
    page = Tabs(tabs=[comps_tab(*comps, dragon)] + [make_tab(kind, stats[kind], dragon[kind]) for kind in KINDS] + [detail], sizing_mode='stretch_width',
                stylesheets=[TABS_CSS])
    doc = Document()
    doc.add_root(page)
    # Fill the unit view on load, with the same code the dropdown uses.
    doc.js_on_event(DocumentReady, update)
    save(doc)
    add_page_chrome(path, match_count, as_of)
    print(f'{match_count} matches charted in {path}')
    if open_browser:
        webbrowser.open(os.path.abspath(path))
