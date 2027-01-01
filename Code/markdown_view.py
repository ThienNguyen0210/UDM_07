"""Readable, non-executable Markdown for Tk, including incremental AI replies."""
import re
from tkinter import font

from desktop import GOLD, MINT, MUTED, PANEL, TEXT

try:
    import mistune
except ImportError:
    mistune = None

parse = mistune.create_markdown(renderer='ast', plugins=['table', 'strikethrough']) if mistune else None


def configure(widget):
    for i, size in enumerate((17, 15, 13, 12, 11, 11), 1):
        widget.tag_configure(f'h{i}', font=('Segoe UI', size, 'bold'), foreground=TEXT,
                             spacing1=12, spacing3=6)
    for name, style in [('strong', 'bold'), ('emphasis', 'italic')]:
        widget.tag_configure(name, font=('Segoe UI', 11, style))
    widget.tag_configure('strikethrough', overstrike=True)
    widget.tag_configure('quote', lmargin1=16, lmargin2=16, foreground=MUTED)
    widget.tag_configure('link', foreground=MINT, underline=True)
    widget.tag_configure('code', font=('Consolas', 10), background=PANEL, foreground=GOLD)
    widget.tag_configure('table', font=('Segoe UI', 10), foreground=TEXT, background='#1b222c',
                         lmargin1=10, lmargin2=10, rmargin=8, spacing1=5, spacing3=5)
    widget.tag_configure('stripe', background='#161d26')
    widget.tag_configure('thead', font=('Segoe UI', 10, 'bold'), foreground='#e1e9f2', background='#293441')
    widget.tag_configure('positive', foreground=MINT)
    widget.tag_configure('negative', foreground='#ff7187')
    widget.tag_configure('gap', font=('Segoe UI', 4), spacing1=0, spacing3=0)
    widget.md_font = font.Font(root=widget, family='Segoe UI', size=10, weight='bold')


def plain(node):
    if 'raw' in node:
        return node['raw']
    return ''.join(plain(c) for c in node.get('children', []))


def table_rows(table):
    rows = []
    for item in table.get('children', []):
        entries = [item] if item['type'] == 'table_head' else item.get('children', [])
        for entry in entries:
            rows.append([plain(c).strip() for c in entry.get('children', [])])
    return rows


def draw_table(widget, rows):
    if not rows or not rows[0]:
        return
    width = max(260, widget.winfo_width() - 78)
    # Bound measurement work for long reports. Wide tables become labelled rows.
    n = len(rows[0])
    widths = [max((widget.md_font.measure(r[i][:90]) for r in rows[:60] if len(r)>i), default=0)+26
              for i in range(n)]
    stacked = sum(widths) > width or n > 6
    if stacked and len(rows) > 1 and widget.winfo_width() > 1:
        for row in rows[1:]:
            for label, cell in zip(rows[0], row):
                widget.insert('end', label + '   ', ('table', 'thead'))
                widget.insert('end', cell+'\n', ('table',))
            widget.insert('end', '\n', ('gap',))
        return
    extra = max(0, width-sum(widths)) // n
    stops, pos = [], 0
    for length in widths[:-1]:
        pos += length+extra
        stops.append(pos)
    tab_tag = 'cols_' + '_'.join(map(str, stops))
    widget.tag_configure(tab_tag, tabs=tuple(stops), tabstyle='wordprocessor')
    for i, cells in enumerate(rows):
        tags = ('table', tab_tag) + (('thead',) if not i else ('stripe',) if i % 2 == 0 else ())
        for j, cell in enumerate(cells):
            if j:
                widget.insert('end', '\t', tags)
            tint = ()
            if i and re.match(r'^[+−-]\d', cell):
                tint = ('positive' if cell.startswith('+') else 'negative',)
            widget.insert('end', cell, tags + tint)
        widget.insert('end', '\n', tags)


def render(widget, source):
    if not parse:
        widget.insert('end', source + '\n')
        return
    try:
        nodes = parse(source)
    except (ValueError, RecursionError, IndexError):
        widget.insert('end', source + '\n')
        return

    def visit(items, tags=()):
        for node in items:
            kind = node['type']
            children = node.get('children', [])
            attrs = node.get('attrs', {})
            if kind == 'heading':
                header = tags + ('h' + str(attrs['level']),)
                visit(children, header)
                widget.insert('end', '\n', header)
            elif kind in ('strong', 'emphasis', 'strikethrough', 'link'):
                visit(children, tags + (kind,))
                if kind == 'link' and attrs.get('url', '').startswith(('https://', 'http://')):
                    widget.insert('end', ' (' + attrs['url'] + ')', tags)
            elif kind in ('block_code', 'codespan'):
                widget.insert('end', node.get('raw', ''), tags + ('code',))
                if kind == 'block_code':
                    widget.insert('end', '\n')
            elif kind == 'list':
                for i, child in enumerate(children, attrs.get('start', 1)):
                    marker = f'{i}. ' if attrs.get('ordered') else '•  '
                    widget.insert('end', marker, tags)
                    visit(child.get('children', []), tags)
                    widget.insert('end', '\n')
            elif kind == 'table':
                draw_table(widget, table_rows(node))
            elif kind == 'block_quote':
                visit(children, tags + ('quote',))
            elif kind == 'blank_line':
                widget.insert('end', '\n', ('gap',))
            elif kind in ('linebreak', 'softbreak'):
                widget.insert('end', '\n', tags)
            elif kind == 'thematic_break':
                widget.insert('end', '─' * 30 + '\n', ('quote',))
            elif 'raw' in node:
                widget.insert('end', node['raw'], tags)
            else:
                visit(children, tags)
                if kind == 'paragraph':
                    widget.insert('end', '\n', tags)
    visit(nodes)
