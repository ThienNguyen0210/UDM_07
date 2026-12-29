"""Local watchlists. Separate demo tiles share a database, not their selections."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path


class Watchlist:
    def __init__(self, profile=0, directory=None):
        root = directory or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MarketPulse'
        self.path = Path(root) / 'watchlists.sqlite3'
        self.profile = profile

    def load(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=.15)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS stars ('
                       'profile INTEGER, symbol TEXT, PRIMARY KEY(profile, symbol))')
            return {row[0] for row in db.execute('SELECT symbol FROM stars WHERE profile=?',
                                                  (self.profile,))}

    def set_star(self, symbol, enabled):
        # One transaction per click, so separate windows cannot overwrite the whole list.
        query = ('INSERT OR IGNORE INTO stars(profile, symbol) VALUES (?, ?)' if enabled else
                 'DELETE FROM stars WHERE profile=? AND symbol=?')
        with closing(sqlite3.connect(self.path, timeout=.15)) as db, db:
            db.execute(query, (self.profile, symbol))
