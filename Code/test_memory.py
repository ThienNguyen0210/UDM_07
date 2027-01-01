from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import memory
from chat_store import ChatStore
from vilao import Settings, AnalysisError, completion


class MemoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = ChatStore(1, Path(folder.name))
        self.sid = self.store.create('FPT')
        self.settings = Settings('local-test', 'test/model')
        self.prompt = [dict(role='system', content='market'), dict(role='user', content='next')]

    def add(self, text):
        turn = self.store.begin(self.sid, text, 'FPT', '01/01/2027')
        self.store.finish(turn, 'answer', '')
        return turn

    def test_real_threshold_and_background_checkpoint(self):
        self.assertEqual(memory.THRESHOLD, 225000)
        self.assertEqual(memory.MAX_CONTEXT, 300000)
        for _ in range(5):
            self.add(' price' * 46000)
        messages, state = memory.recall(self.store, self.sid, self.prompt)
        self.assertGreater(memory.size(messages), memory.THRESHOLD)
        started, finish, saved = threading.Event(), threading.Event(), threading.Event()

        def model(settings, payload, cancel, **kwargs):
            self.assertFalse(settings.stream)
            self.assertLessEqual(memory.size(payload)+kwargs['output'], memory.MAX_CONTEXT)
            started.set()
            finish.wait(8)
            yield 'text', 'FPT summary'

        def notify(label):
            if label.startswith('Đã nén'):
                saved.set()

        with patch('vilao.completion', model):
            self.assertTrue(memory.schedule(self.store, self.sid, state, self.settings, notify))
            self.assertTrue(started.wait(8))
            self.assertFalse(memory.schedule(self.store, self.sid, state, self.settings, notify))
            self.add('new turn while compressing')
            finish.set()
            self.assertTrue(saved.wait(8))
        reopened = ChatStore(1, self.store.path.parent)
        reduced, _ = memory.recall(reopened, self.sid, self.prompt)
        self.assertIn('FPT summary', reduced[0]['content'])
        self.assertIn('new turn while compressing', reduced[-3]['content'])
        self.assertLess(memory.size(reduced), memory.THRESHOLD)
        self.assertEqual(len(reopened.messages(self.sid)), 6)
        self.assertEqual(ChatStore(2,self.store.path.parent).memory(self.sid), (0,'',[]))

    def test_failure_and_delete_do_not_restore_old_summary(self):
        turn = self.add('original')
        self.assertTrue(self.store.save_memory(self.sid, 0, turn, 'old'))
        recent = self.add('follow up')
        state = self.store.memory(self.sid)
        failure = threading.Event()
        with patch('vilao.completion', side_effect=OSError('offline')):
            memory.schedule(self.store, self.sid, state, self.settings,
                            lambda note: failure.set() if 'chưa' in note else None)
            self.assertTrue(failure.wait(8))
        self.assertEqual(self.store.memory(self.sid)[1], 'old')
        self.store.delete(self.sid)
        self.assertFalse(self.store.save_memory(self.sid, turn, recent, 'late'))
        self.assertEqual(self.store.memory(self.sid), (0,'',[]))

    def test_limit_keeps_current_exchange_intact(self):
        old = [dict(role='user',content=' price'*160000), dict(role='assistant',content=' price'*145000)]
        now = [self.prompt[0], *old, self.prompt[1], dict(role='assistant',content=None,
               tool_calls=[dict(id='a')]),dict(role='tool',tool_call_id='a',content='latest')]
        trimmed = memory.fit(now)
        self.assertEqual(trimmed, [now[0],*now[3:]])
        self.assertLessEqual(memory.size(trimmed) + memory.OUTPUT, memory.MAX_CONTEXT)
        with patch('vilao.http.client.HTTPSConnection') as conn, self.assertRaises(AnalysisError):
            list(completion(self.settings, [self.prompt[0],dict(role='user', content=' price'*300000)],
                            threading.Event()))
        conn.assert_not_called()
