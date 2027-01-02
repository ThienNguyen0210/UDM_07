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
                CREATE TABLE IF NOT EXISTS partial_replies (
                    turn_id INTEGER PRIMARY KEY REFERENCES turns(id) ON DELETE CASCADE,
                    body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chat_memory (
                    conversation INTEGER PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
                    through_id INTEGER NOT NULL, summary TEXT NOT NULL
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
            # A second window may finish an older pending turn after compaction.
            db.execute('''DELETE FROM chat_memory WHERE through_id >= ? AND conversation IN
                          (SELECT t.conversation FROM turns t JOIN conversations c ON c.id=t.conversation
                           WHERE t.id=? AND c.profile=?)''', (turn, turn, self.profile))
            result = db.execute('''UPDATE turns SET answer=?,tools=? WHERE id=? AND conversation IN
                                   (SELECT id FROM conversations WHERE profile=?)''',
                                (answer, tools, turn, self.profile))
            if not result.rowcount:
                raise sqlite3.DatabaseError('Session unavailable')

    def save_activity(self, turn, lines):
        with closing(self.connect()) as db, db:
            db.execute("""UPDATE turns SET tools=? WHERE id=? AND conversation IN
                          (SELECT id FROM conversations WHERE profile=?)""",
                       ('\n'.join(lines), turn, self.profile))

    def keep_partial(self, turn, body):
        with closing(self.connect()) as db, db:
            db.execute("""INSERT OR REPLACE INTO partial_replies(turn_id,body)
                          SELECT t.id, ? FROM turns t JOIN conversations c ON c.id=t.conversation
                          WHERE t.id=? AND c.profile=? AND t.answer IS NULL""", (body, turn, self.profile))

    def messages(self, session):
        with closing(self.connect()) as db:
            return db.execute('''SELECT t.*, p.body AS partial FROM turns t JOIN conversations c ON c.id=t.conversation
                                 LEFT JOIN partial_replies p ON p.turn_id=t.id
                                 WHERE c.profile=? AND c.id=? ORDER BY t.id''',
                              (self.profile, session)).fetchall()

    def memory(self, session):
        with closing(self.connect()) as db:
            db.execute('BEGIN')
            head = db.execute("""SELECT m.through_id, m.summary FROM chat_memory m
                                 JOIN conversations c ON c.id=m.conversation
                                 WHERE c.profile=? AND c.id=?""", (self.profile, session)).fetchone()
            cursor, summary = tuple(head) if head else (0, '')
            rows = db.execute("""SELECT t.* FROM turns t JOIN conversations c ON c.id=t.conversation
                                 WHERE c.profile=? AND c.id=? AND t.id>? AND t.answer IS NOT NULL
                                 ORDER BY t.id""", (self.profile, session, cursor)).fetchall()
            return cursor, summary, rows

    def save_memory(self, session, expected, through, summary):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("""SELECT COALESCE(m.through_id,0) FROM conversations c
                                LEFT JOIN chat_memory m ON c.id=m.conversation
                                JOIN turns t ON t.conversation=c.id AND t.answer IS NOT NULL
                                WHERE c.id=? AND c.profile=? AND t.id=?""",
                             (session, self.profile, through)).fetchone()
            if not row or row[0] != expected or through <= expected or not summary.strip():
                return False
            db.execute('INSERT OR REPLACE INTO chat_memory VALUES (?,?,?)', (session, through, summary))
            return True
