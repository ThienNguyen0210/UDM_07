"""Market workspace: ticker, session tape and local position calculator."""
import tkinter as tk
from decimal import Decimal, InvalidOperation
from desktop import BG, PANEL, TEXT, MUTED, GOLD, MINT, RED
from candles import local_time

LINE = '#2b3139'
FIELD = '#252c35'


def shade(change):
    return MINT if change > 0 else RED if change < 0 else GOLD


def value(parent, text='', color=TEXT, bold=False, size=9):
    return tk.Label(parent, text=text, bg=parent['bg'], fg=color, anchor='w',
                    font=('Segoe UI', size, 'bold' if bold else 'normal'), bd=0)


def estimate(price, shares, current, sell):
    if not all(s.strip().isdecimal() and len(s.strip()) <= 10 for s in (price, shares)):
        raise ValueError
    price, shares = Decimal(price.strip()), Decimal(shares.strip())
    if any(not x.is_finite() or x < 1 or x > 10**9 or x != x.to_integral_value() for x in (price,shares)):
        raise ValueError
    total = int(price)*int(shares)
    difference = (current-int(price))*int(shares)
    return total, -difference if sell else difference


class Terminal:
    def __init__(self, board, before):
        self.board = board
        self.last = None
        self.symbol = None
        self.sell = False
        self.expanded = None
        self.strip = tk.Frame(board, bg=PANEL, padx=10, pady=4)
        self.strip.pack(fill='x', before=before, pady=(0, 1))
        value(self.strip, '★', GOLD, True, 11).pack(side='left', padx=(0, 6))
        self.tickers = []
        self.drawer = board.button(self.strip, 'Tính thử', self.toggle, 'right')
        self.drawer.config(fg=GOLD, bg=FIELD)
        self.panel = tk.Frame(board.body, bg=PANEL, width=272)
        self.panel.pack_propagate(False)
        top = tk.Frame(self.panel, bg=PANEL, padx=12, pady=10)
        top.pack(fill='x')
        value(top, 'Tính giá trị', TEXT, True, 11).pack(side='left')
        self.unit = value(top, 'VND', GOLD, True)
        self.unit.pack(side='right')
        self.form = tk.Frame(self.panel, bg=PANEL, padx=12)
        self.form.pack(fill='x')
        switch = tk.Frame(self.form, bg=PANEL)
        switch.pack(fill='x', pady=(0, 8))
        self.sides = []
        for side, text in enumerate(('Mua', 'Bán')):
            button = board.button(switch, text, lambda s=side: self.side(s))
            button.pack_configure(fill='x', expand=True)
            self.sides.append(button)
        self.price = tk.StringVar(board)
        self.shares = tk.StringVar(board, value='100')
        for label, var, suffix in [('Giá dự tính', self.price, '₫'), ('Số lượng', self.shares, 'CP')]:
            value(self.form, label, MUTED).pack(anchor='w', pady=(2, 4))
            field = tk.Frame(self.form, bg=FIELD, padx=9, pady=6)
            field.pack(fill='x', pady=(0, 5))
            value(field, suffix, MUTED).pack(side='right')
            tk.Entry(field, textvariable=var, bg=FIELD, fg=TEXT, relief='flat', font=('Consolas',11),
                     width=12, insertbackground=GOLD).pack(fill='x', expand=True, side='left')
            var.trace_add('write', self.calc)
        shortcuts = tk.Frame(self.form, bg=PANEL)
        shortcuts.pack(fill='x', pady=3)
        board.button(shortcuts, 'Giá hiện tại', self.reset_price).config(fg=GOLD, padx=3)
        for n in (100,500,1000):
            board.button(shortcuts,str(n),lambda qty=n: self.shares.set(str(qty))).config(bg=FIELD,padx=4)
        self.total = self.pair('Giá trị')
        self.diff = self.pair('So với giá hiện tại')
        value(self.form, 'Chưa gồm phí, thuế • Chỉ tính thử', MUTED, size=8).pack(anchor='w', pady=(3,12))
        self.side(False)
        tk.Frame(self.panel, bg=LINE, height=1).pack(fill='x')
        self.tape = tk.Frame(self.panel, bg=PANEL, padx=11, pady=8)
        self.tape.pack(fill='both',expand=True)
        value(self.tape, 'Lịch sử phiên',TEXT,True,10).pack(anchor='w',pady=(0,7))
        self.lines = []
        for i in range(20):
            line = tk.Frame(self.tape,bg=PANEL)
            line.pack(fill='x',pady=1)
            cells = []
            for j, label in enumerate(('Ngày', 'Đóng cửa', 'KL (CP)')):
                line.columnconfigure(j,weight=(3,3,4)[j],uniform='cells')
                cell = value(line,label if i==0 else '',MUTED,size=8 if not i else 9)
                cell.config(anchor='e' if j else 'w',width=1)
                cell.grid(row=0,column=j,sticky='ew')
                cells.append(cell)
            if i: self.lines.append(cells)
        self.mode = None
        self.layout()

    def pair(self, name):
        line = tk.Frame(self.form,bg=PANEL)
        line.pack(fill='x',pady=3)
        value(line,name,MUTED,size=8).pack(side='left')
        label = value(line,'—',TEXT,True)
        label.pack(side='right')
        return label

    def side(self, sell):
        self.sell = bool(sell)
        for i, btn in enumerate(self.sides):
            selected = i == self.sell
            btn.config(bg=(RED if i else MINT) if selected else FIELD, fg=BG if selected else MUTED)
        self.calc()

    def reset_price(self):
        if self.symbol in self.board.rows:
            self.price.set(str(self.board.rows[self.symbol]['price']))

    def calc(self,*args):
        row = self.board.rows.get(self.symbol)
        try:
            if not row:
                raise ValueError
            amount, diff = estimate(self.price.get(),self.shares.get(),row['price'],self.sell)
        except (ValueError,InvalidOperation):
            self.total.config(text='Nhập số nguyên' if row else '—',fg=MUTED)
            self.diff.config(text='—',fg=MUTED)
            return
        self.total.config(text=f'{amount:,} ₫',fg=TEXT)
        self.diff.config(text=f'{diff:+,} ₫',fg=shade(diff))

    def toggle(self):
        self.expanded = not bool(self.panel.winfo_manager())
        self.layout()

    def layout(self):
        b = self.board
        width = b.winfo_width()
        wide = width >= 1170
        active = wide if self.expanded is None else self.expanded
        show = active and not b.full_table and b.winfo_height() >= 440
        mode = (wide, show, width<1030, b.full_table)
        if self.mode != mode:
            self.mode = mode
            self.panel.pack_forget()
            if not b.full_table:
                if show and width<1030:
                    b.book.pack_forget()
                elif not b.book.winfo_manager():
                    b.book.pack(side='right',fill='y',before=b.plot)
                if show:
                    self.panel.pack(side='right',fill='y',before=b.book if b.book.winfo_manager() else b.plot,padx=(2,0))
            self.drawer.config(text='Ẩn tính thử' if show else 'Tính thử',state='disabled' if b.full_table else 'normal')
        self.update_tickers()

    def select(self,key):
        b = self.board
        b.query.set('')
        if b.only_stars and key not in b.favorites:
            b.filter_stars()
        b.select_symbol(key)
        if b.full_table:
            b.switch_view()
        if b.table.exists(key):
            b.table.see(key)

    def update_tickers(self):
        b = self.board
        limit = max(1,min(15,(b.winfo_width()-155)//117))
        names = sorted(b.rows, key=lambda key: key not in b.favorites)[:limit]
        state = (b.symbol,tuple((k,b.rows[k]['pct']) for k in names))
        if self.last == state:
            return
        self.last = state
        for item in self.tickers:
            item.destroy()
        self.tickers = []
        for key in names:
            pct = b.rows[key]['pct']
            item = tk.Button(self.strip,text=f'{key}  {pct:+.2f}%',bg=FIELD if key==b.symbol else PANEL,
                             fg=shade(pct),activebackground=LINE,activeforeground=GOLD,bd=0,
                             font=('Segoe UI',9,'bold'),relief='flat',padx=9,pady=4,cursor='hand2',
                             command=lambda s=key:self.select(s))
            item.pack(side='left',padx=1)
            self.tickers.append(item)

    def render(self):
        b = self.board
        self.update_tickers()
        if self.symbol != b.symbol or not b.rows:
            self.symbol = b.symbol if b.rows else None
            self.price.set('')
            self.reset_price()
        self.unit.config(text=f'{self.symbol} / VND' if self.symbol else 'VND')
        self.calc()
        dates = {local_time(r['ts']).date():r for r in b.history if r['symbol']==self.symbol}
        if self.symbol in b.rows:
            row = b.rows[self.symbol]
            day = local_time(row['ts']).date()
            dates = {d:r for d,r in dates.items() if d < day}
            dates[day]=row
        sorted_days = sorted(dates,reverse=True)
        for i,cells in enumerate(self.lines):
            values = ('','','')
            color = MUTED
            if i < len(sorted_days):
                day = sorted_days[i]
                r = dates[day]
                values = (day.strftime('%d/%m/%y'), f"{r['price']:,}", f"{r['volume']:,}")
                color = shade(r.get('change') or 0)
            for j,cell in enumerate(cells):
                cell.config(text=values[j],fg=color if j==1 else MUTED if not j else TEXT)
