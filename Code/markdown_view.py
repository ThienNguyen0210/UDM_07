"""Render Markdown using Tk tags. Never execute HTML or load resources."""
from desktop import GOLD, MINT, MUTED, PANEL, TEXT

try:
    import mistune
except ImportError:
    mistune = None

parse = mistune.create_markdown(renderer='ast', plugins=['table', 'strikethrough']) if mistune else None


def configure(widget):
    for i, size in enumerate((17, 15, 13, 12, 11, 11), 1):
        widget.tag_configure(f'h{i}', font=('Segoe UI', size, 'bold'), foreground=TEXT,
                             spacing1=9, spacing3=5)
    for name, style in [('strong', 'bold'), ('emphasis', 'italic')]:
        widget.tag_configure(name, font=('Segoe UI', 11, style))
    widget.tag_configure('strikethrough', overstrike=True)
    widget.tag_configure('quote', lmargin1=14, lmargin2=14, foreground=MUTED)
    widget.tag_configure('link', foreground=MINT, underline=True)
    widget.tag_configure('code', font=('Consolas', 10), background=PANEL, foreground=GOLD)
    widget.tag_configure('table', font=('Consolas', 10), background=PANEL, foreground=TEXT,
                         tabs=('100p', '200p', '300p', '400p', '500p', '600p'), spacing3=4)
    widget.tag_configure('thead', font=('Consolas', 10, 'bold'), foreground=GOLD)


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
                visit(children, tags + ('h' + str(attrs['level']),))
                widget.insert('end', '\n', tags)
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
                    visit(child['children'], tags)
                    widget.insert('end', '\n')
            elif kind in ('table_head', 'table_row'):
                row = tags + (('table', 'thead') if kind == 'table_head' else ('table',))
                for i, cell in enumerate(children):
                    if i:
                        widget.insert('end', '\t', row)
                    visit(cell.get('children', []), row)
                widget.insert('end', '\n', row)
            elif kind == 'block_quote':
                visit(children, tags + ('quote',))
            elif kind in ('linebreak', 'softbreak', 'blank_line'):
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
