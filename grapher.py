import os
import webbrowser

import requests
from bokeh.document import Document
from bokeh.events import DocumentReady
from bokeh.io import output_file, save
from bokeh.layouts import column, row
from bokeh.models import (CheckboxButtonGroup, ColumnDataSource, CustomJS, FactorRange,
                          HoverTool, Range1d, Select, Span, Spinner, TabPanel, Tabs)
from bokeh.plotting import figure

DDRAGON = 'https://ddragon.leagueoflegends.com'
MIN_GAMES = 20
KINDS = {'units': 'champion', 'items': 'item', 'traits': 'trait'}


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
                                     f'{avg:.2f}  ({games})', '#2a78d6' if avg < 4.5 else '#eb6834', 0.6)):
            data[key].append(value)

    groups = sorted(set(data['group']))
    source = ColumnDataSource(data)
    p = figure(y_range=FactorRange(), x_range=Range1d(0.3, 8), width=900, toolbar_location=None,
               tools='', x_axis_location='above', x_axis_label='Average placement (shorter is better)')
    p.hbar(y='name', left=1, right='avg', height=0.7, color='color', source=source)
    if kind == 'traits':  # their icons are white on transparent
        p.scatter(x='icon_x', y='name', marker='square', size=24, color='#333333', source=source)
    p.image_url(url='icon', x='icon_x', y='name', w=22, h=22, w_units='screen', h_units='screen',
                anchor='center', source=source)
    p.text(x='avg', y='name', text='label', x_offset=5, text_baseline='middle', text_font_size='11px',
           source=source)
    p.add_layout(Span(location=4.5, dimension='height', line_dash='dashed', line_color='gray'))
    p.xaxis.ticker = list(range(1, 9))
    p.ygrid.grid_line_color = None
    p.add_tools(HoverTool(tooltips=[('Name', '@name'), ('Average placement', '@avg{0.00}'),
                                    ('Boards', '@games')]))

    min_games = Spinner(title='Minimum boards', low=1, step=5, value=MIN_GAMES, width=120)
    buttons = CheckboxButtonGroup(labels=groups, active=list(range(len(groups))))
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

    return TabPanel(title=kind.title(), child=column(row(min_games, buttons), p))


def bar_figure(source, reference):
    p = figure(y_range=FactorRange(), x_range=Range1d(0.3, 8), width=900, toolbar_location=None,
               tools='', x_axis_location='above')
    p.hbar(y='name', left=1, right='avg', height=0.7, color='color', source=source)
    p.image_url(url='icon', x=0.6, y='name', w=22, h=22, w_units='screen', h_units='screen',
                anchor='center', source=source)
    p.text(x='avg', y='name', text='label', x_offset=5, text_baseline='middle', text_font_size='11px',
           source=source)
    line = Span(location=reference, dimension='height', line_dash='dashed', line_color='gray')
    p.add_layout(line)
    p.xaxis.ticker = list(range(1, 9))
    p.ygrid.grid_line_color = None
    return p, line


def unit_view(stats, dragon):
    """One unit at a time: placement by star level and by item held, against the unit's own average."""
    def bars(entries, reference):
        # entries: (name, icon, average, boards), already ordered bottom to top
        return {'name': [e[0] for e in entries], 'icon': [e[1] for e in entries],
                'avg': [e[2] for e in entries], 'label': [f'{e[2]:.2f}  ({e[3]})' for e in entries],
                'color': ['#2a78d6' if e[2] < reference else '#eb6834' for e in entries]}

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
    select = Select(title='Unit', options=options, value=options[0][0], width=250)
    min_boards = Spinner(title='Minimum boards per item', low=1, step=5, value=10, width=160)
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
    return TabPanel(title='Unit detail', child=column(row(select, min_boards), star_plot, item_plot)), update, select


def make_graphs(match_count, stats, path='Orb.html', open_browser=True):
    dragon = load_dragon_data()
    output_file(path, title=f'TFT stats ({match_count} ranked matches)')
    detail, update, select = unit_view(stats, dragon)
    page = Tabs(tabs=[make_tab(kind, stats[kind], dragon[kind]) for kind in KINDS] + [detail])
    doc = Document()
    doc.add_root(page)
    # Fill the unit view on load, with the same code the dropdown uses.
    doc.js_on_event(DocumentReady, update)
    save(doc)
    print(f'{match_count} matches charted in {path}')
    if open_browser:
        webbrowser.open(os.path.abspath(path))
