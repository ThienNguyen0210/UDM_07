import json
import threading
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from history_range import ICT, day
from market_tools import MarketTools
from outlook import outlook
from vilao import ANSWER_STYLE, Settings, chat, market_prompt


def history(prices, symbol='FPT'):
    start = datetime(2021, 1, 1, 15, tzinfo=ICT)
    return [dict(symbol=symbol, ts=int((start + timedelta(days=i)).timestamp()*1000),
                 price=p, open=p, high=p+1, low=p-1, volume=200, change=p-prices[i-1] if i else 0)
            for i,p in enumerate(prices)]


class OutlookTests(unittest.TestCase):
    def test_magnitude_is_not_frequency(self):
        # Exactly 12 one-session outcomes: 7 up, 2 unchanged, 3 down.
        data = history([100]*6 + [101,102,103,104,105,106,107,107,107,106,105,104])
        answer = outlook(data, 1)
        self.assertEqual(answer['sample_size'],12)
        self.assertEqual((answer['up_count'],answer['down_count'],answer['flat_count']), (7,3,2))
        self.assertEqual(answer['historical_up_pct'],58.3)
        self.assertTrue(0 < answer['forecast_change_pct'] < 1)
        self.assertEqual(outlook(history([100]*70),5)['historical_flat_pct'],100)
        self.assertLess(outlook(history(range(150,50,-1)),5)['forecast_change_pct'],0)

    def test_small_sample_supplies_levels_not_fake_odds(self):
        result = outlook(history([100,120,110]), 5)
        self.assertEqual(result['error'],'insufficient_history')
        self.assertNotIn('historical_up_pct', result)
        self.assertNotIn('forecast_change_pct', result)
        self.assertEqual((result['recent_low_vnd'],result['recent_high_vnd']), (99,121))
        self.assertEqual(outlook([]), {'error':'no_sessions'})

    def test_no_future_prices_or_mixed_tickers_in_asof_request(self):
        rows = history(range(200,300), 'VCB')
        future = history([99999], 'VCB')[0]
        packet = dict(stale=False,fetched=rows[-1]['ts'],rows=[future])
        with patch('market_tools.request_universe',return_value=packet), \
                patch('market_tools.request_range',return_value=rows) as fetch:
            tool = MarketTools(('127.0.0.1', 9070))
            cutoff = day(rows[-1]).isoformat()
            result = tool.run('stock_outlook',json.dumps(dict(symbol='VCB',end_date=cutoff)))
            self.assertEqual(fetch.call_args.args[1].end_date,cutoff)
            self.assertEqual(result['price_vnd'],299)
            self.assertEqual(result['horizon_sessions'],5)
            self.assertGreater(result['forecast_change_pct'],0)
            self.assertEqual(tool.run('stock_outlook','{"symbol":"FPT"}')['error'],'unknown_symbol')
            for bad in (True,0,-1,2.5,251):
                self.assertIn('error',tool.run('stock_outlook',json.dumps(dict(symbol='VCB',horizon=bad))))
            self.assertEqual(fetch.call_count,1)

    def test_preview_and_tool_dialog(self):
        rows = history([100+i for i in range(180)])
        snapshot = market_prompt({'FPT':rows[-1]},'FPT',rows,False)
        previews = json.loads(snapshot.splitlines()[-1])['du_bao_so_bo']
        self.assertEqual([r['horizon_sessions'] for r in previews], [1,5,20])
        self.assertEqual(previews[1]['sessions'],180)
        self.assertEqual(previews[1]['sample_size'],17)
        self.assertIn('stock_outlook',ANSWER_STYLE)
        call = {'id':'call_fpt','type':'function','function':{'name':'stock_outlook',
                                                             'arguments':'{"symbol":"FPT","horizon":5}'}}
        packet = dict(stale=False,fetched=rows[-1]['ts'],rows=[rows[-1]])
        seen = []

        def model(settings, messages, cancel, tools):
            if not seen:
                seen.append(True)
                yield 'calls', [call]
            else:
                self.assertEqual(messages[-1]['tool_call_id'],'call_fpt')
                evidence = json.loads(messages[-1]['content'])
                self.assertEqual(evidence['historical_up_pct'],100)
                yield 'text', 'FPT nghiêng tăng.'

        with patch('market_tools.request_universe',return_value=packet), \
                patch('market_tools.request_range',return_value=rows), patch('vilao.long_reply', model):
            stream = list(chat(Settings('test-only','demo/model'), [dict(role='system',content=snapshot),
                               dict(role='user',content='Sắp tới có tăng không?')], ('127.0.0.1',9070),threading.Event()))
        self.assertIn('17/17',next(value for kind,value in stream if kind=='tool'))
        self.assertEqual(stream[-1], ('text','FPT nghiêng tăng.'))
