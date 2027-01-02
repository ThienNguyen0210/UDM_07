"""Readable, non-executable Markdown for Tk, including incremental AI replies."""
import re
import tkinter as tk
from tkinter import font, ttk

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


class WideTable(tk.Frame):
    """One shared grid for all rows, with scrolling confined to this table."""
    def __init__(self, widget, rows, start, end, natural, group):
        super().__init__(widget, bg='#293441', bd=0)
        self.host = widget
        self.viewport = tk.Canvas(self, bg=PANEL, highlightthickness=0, bd=0, width=1, height=1)
        self.viewport.pack(fill='x')
        self.grid_body = tk.Frame(self.viewport, bg='#293441')
        self.viewport.create_window(0, 0, window=self.grid_body, anchor='nw')
        self.group = group
        group.append(self)
        self.bottom = end >= len(rows)
        self.scroll = ttk.Scrollbar(self, orient='horizontal', command=self.pan)
        self.viewport.configure(xscrollcommand=self.scroll.set)
        self.cells = []
        self.n = len(rows[0])
        self.natural = natural
        self.minimum = [min(w, 165 if i == self.n-1 else 112) for i, w in enumerate(self.natural)]
        for i, row in enumerate(rows[start:end],start):
            for j, value in enumerate(row):
                bg = '#293441' if not i else ('#161d26' if i%2 else '#1b222c')
                color = '#e1e9f2' if not i else TEXT
                if i and re.match(r'^[+−-]\d', value):
                    color = MINT if value.startswith('+') else '#ff7187'
                cell = tk.Label(self.grid_body, text=value, bg=bg, fg=color, bd=0, anchor='w',
                                justify='left', padx=9, pady=7, font=('Segoe UI', 10, 'bold' if not i else 'normal'))
                cell.grid(row=i-start, column=j, sticky='nsew', padx=(0,1), pady=(0,1))
                cell.bind('<MouseWheel>', self.wheel)
                cell.bind('<Shift-MouseWheel>', self.horizontal)
                self.cells.append((j,cell))
        self.grid_body.bind('<Configure>', self.measure)
        self.viewport.bind('<Shift-MouseWheel>', self.horizontal)
        self.bind('<Configure>', self.layout)
        self.last_width = None
        self.resize()

    def wheel(self, event):
        self.host.yview_scroll(-3 if event.delta > 0 else 3, 'units')
        return 'break'

    def pan(self, *args):
        for table in self.group:
            table.viewport.xview(*args)

    def horizontal(self, event):
        self.pan('scroll', -1 if event.delta > 0 else 1, 'units')
        return 'break'

    def resize(self):
        self.viewport.config(width=max(120, self.host.winfo_width()-54))

    def layout(self, event):
        if event.width == self.last_width:
            return
        self.last_width = event.width
        if sum(self.minimum) <= event.width:
            self.scroll.pack_forget()
            self.viewport.xview_moveto(0)
        elif self.bottom:
            self.scroll.pack(fill='x')
        extra = max(0, event.width-sum(self.minimum))
        demand = [w-lo for w,lo in zip(self.natural,self.minimum)]
        total = sum(demand)
        widths = [lo + min(extra,total)*d//max(1,total) + max(0,extra-total)//self.n
                  for lo,d in zip(self.minimum,demand)]
        widths[-1] += max(0, event.width-sum(widths))
        for j,width in enumerate(widths):
            self.grid_body.columnconfigure(j, minsize=width)
        for j,cell in self.cells:
            cell.configure(wraplength=max(30,widths[j]-23))

    def measure(self, event):
        self.viewport.configure(height=event.height, scrollregion=(0,0,event.width,event.height))
        if event.width > self.winfo_width()+1:
            if self.bottom:
                self.scroll.pack(fill='x')
        else:
            self.scroll.pack_forget()
            self.viewport.xview_moveto(0)


def resize_tables(widget):
    for name in widget.window_names():
        child = widget.nametowidget(name)
        if isinstance(child, WideTable):
            child.resize()


def draw_table(widget, rows):
    if not rows or not rows[0]:
        return
    n = len(rows[0])
    # Embedded windows taller than a Tk Text viewport scroll as one line. Split
    # grids into small blocks with the same column widths for vertical scrolling.
    if n > 3 or any(len(cell)>22 for row in rows for cell in row):
        natural = [min(290, max(66, max((widget.md_font.measure(r[i][:90])+24
                                         for r in rows if i < len(r)), default=66))) for i in range(n)]
        group = []
        for start in range(0,len(rows),4):
            table = WideTable(widget, rows, start, start+4, natural, group)
            widget.window_create('end', window=table, align='top')
            widget.insert('end','\n',('gap',))
        return
    stops = tuple(i*max(90, (max(360,widget.winfo_width())-60)//n) for i in range(1,n))
    tab_tag = 'cols_' + '_'.join(map(str, stops))
    widget.tag_configure(tab_tag, tabs=stops, tabstyle='wordprocessor')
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
