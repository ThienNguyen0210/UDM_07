"""Local, profile-scoped market conversations. Never persist model credentials."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3


class ChatStore:
    def __init__(self, profile, directory=None):
        folder = Path(directory) if directory else Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MarketPulse'
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / 'chat.sqlite3'
        self.profile = profile
        with closing(self.connect()) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    profile INTEGER NOT NULL, title TEXT NOT NULL,
                    updated TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    question TEXT NOT NULL, symbol TEXT NOT NULL, observed TEXT NOT NULL,
                    answer TEXT, tools TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS turn_lookup ON turns(conversation, id);
            ''')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=.4)
        db.execute('PRAGMA foreign_keys=ON')
        db.row_factory = sqlite3.Row
        return db

    def sessions(self):
        with closing(self.connect()) as db:
            return db.execute('''SELECT id, title FROM conversations WHERE profile=?
                                 ORDER BY updated DESC, id DESC''', (self.profile,)).fetchall()

    def create(self, title):
        with closing(self.connect()) as db, db:
            return db.execute('INSERT INTO conversations(profile,title) VALUES (?,?)',
                              (self.profile, title)).lastrowid

    def delete(self, session):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM conversations WHERE id=? AND profile=?', (session, self.profile))

    def rename(self, session, title):
        with closing(self.connect()) as db, db:
            db.execute('UPDATE conversations SET title=? WHERE id=? AND profile=?',
                       (title, session, self.profile))

    def begin(self, session, question, symbol, observed):
        with closing(self.connect()) as db, db:
            changed = db.execute('''UPDATE conversations SET updated=CURRENT_TIMESTAMP
                                    WHERE id=? AND profile=?''', (session, self.profile))
            if not changed.rowcount:
                raise sqlite3.DatabaseError('Session unavailable')
            return db.execute('''INSERT INTO turns(conversation,question,symbol,observed)
                                 VALUES (?,?,?,?)''', (session, question, symbol, observed)).lastrowid

    def finish(self, turn, answer, tools):
        with closing(self.connect()) as db, db:
            result = db.execute('''UPDATE turns SET answer=?,tools=? WHERE id=? AND conversation IN
                                   (SELECT id FROM conversations WHERE profile=?)''',
                                (answer, tools, turn, self.profile))
            if not result.rowcount:
                raise sqlite3.DatabaseError('Session unavailable')

    def messages(self, session, completed_only=False):
        sql = '''SELECT t.* FROM turns t JOIN conversations c ON c.id=t.conversation
                 WHERE c.profile=? AND c.id=?'''
        if completed_only:
            sql += ' AND t.answer IS NOT NULL ORDER BY t.id DESC LIMIT 12'
        else:
            sql += ' ORDER BY t.id'
        with closing(self.connect()) as db:
            return db.execute(sql, (self.profile, session)).fetchall()

    def context(self, session):
        pairs = []
        remaining = 24000
        for row in self.messages(session, completed_only=True):
            question = f"[Đang xem {row['symbol']}, dữ liệu {row['observed']}] {row['question']}"
            remaining -= len(question) + len(row['answer'])
            if remaining < 0:
                break
            pairs.append([dict(role='user', content=question), dict(role='assistant', content=row['answer'])])
        return [item for pair in reversed(pairs) for item in pair]
