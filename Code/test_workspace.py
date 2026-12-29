import time
import unittest

from app import Workspace


class WorkspaceTest(unittest.TestCase):
    def test_child_ready_and_shutdown(self):
        # Explicit integration test: uses the real HTTPS source and TCP client.
        app = Workspace()
        app.withdraw()
        child = app.process
        errors = []
        app.report_callback_exception = lambda kind, error, trace: errors.append(error)

        def wait_until(predicate):
            until = time.monotonic() + 35
            while not predicate():
                app.update()
                self.assertFalse(errors, str(errors))
                self.assertTrue(child.is_alive(), app.footer['text'])
                self.assertLess(time.monotonic(), until, app.footer['text'])
                time.sleep(.02)

        try:
            wait_until(lambda: len(app.rows) == 30 and len(app.history) > 1)
            self.assertEqual(app.feed.address, ('127.0.0.1', app.local_port))
            app.pipe.send((12, 5))
            wait_until(lambda: len(app.rows) == 12)
        finally:
            app.close()
        self.assertFalse(child.is_alive())
