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

    def test_seven_columns_stay_aligned_and_pan_together(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry('880x470')
        output = tk.Text(root, wrap='word')
        output.pack(fill='both', expand=True)
        markdown_view.configure(output)
        output.bind('<Configure>', lambda _: markdown_view.resize_tables(output))
        root.update()
        source = ('| Mã | Giá (VND) | P/E | P/B | LNST quý gần nhất (tỷ VND) | LNST mẹ YoY | Ghi chú |\n'
                  '|---|---|---|---|---|---|---|\n' +
                  '| POW | 12.750 | 5,58 | 0,91 | **2.073** | +129,8% | Doanh thu tăng mạnh trong ba quý liên tiếp |\n'*6)
        markdown_view.render(output, source)
        root.update()
        tables = [output.nametowidget(name) for name in output.window_names()]
        first = next(grid for grid in tables if grid.cells[0][1]['text']=='Mã')
        self.assertEqual(sum(len(grid.cells) for grid in tables), 49)
        self.assertEqual(first.cells[7][1].winfo_y(), first.cells[13][1].winfo_y())
        self.assertEqual(first.cells[11][1]['text'], '2.073')
        root.geometry('430x470')
        root.update()
        first.pan('moveto', .5)
        root.update()
        self.assertTrue(all(grid.viewport.xview()[0]>0 for grid in tables))
        output.delete('1.0','end')
        root.update()
        self.assertFalse(output.window_names())
