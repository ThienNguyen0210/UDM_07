import tkinter as tk
import unittest

import markdown_view


class MarkdownTests(unittest.TestCase):
    def test_heading_table_code_list_and_literal_html(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        output = tk.Text(root)
        markdown_view.configure(output)
        markdown_view.render(output, '# Giá\n\n**VIC** và *FPT*\n\n- A\n- B\n\n'
                             '| Mã | Giá |\n| --- | --- |\n| FPT | 100 |\n\n'
                             '```py\nprint("ok")\n```\n\n<script>x</script>')
        for tag in ('h1', 'strong', 'emphasis', 'table', 'thead', 'code'):
            self.assertTrue(output.tag_ranges(tag), tag)
        text = output.get('1.0', 'end-1c')
        self.assertIn('FPT\t100', text)
        self.assertIn('•  B', text)
        self.assertIn('<script>x</script>', text)
        self.assertNotIn('**', text)
