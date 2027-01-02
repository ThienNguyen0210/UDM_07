import asyncio
import json
import threading
import unittest
from unittest.mock import patch

from feed import request_fundamentals
from fundamentals import earnings, valuation, fetch_fundamentals, validate_result
from market_tools import MarketTools
from protocol import FundamentalsRequest, parse_request, encode, HOST, now_ms
from server import Market
from vilao import Settings, chat


QUERY = FundamentalsRequest('FPT','2026-12-31')


def report(year, amount, item=23003):
    return dict(code='FPT', reportType='QUARTER', modelType=2, itemCode=item,
                fiscalDate=f'{year}-09-30', createdDate=f'{year}-10-28 00:00:00',
                modifiedDate=f'{year}-10-28',numericValue=amount * 10**9)


def ratio(value, when='2026-12-31'):
    return dict(code='FPT',reportDate=when,ratioCode='PRICE_TO_EARNINGS',value=value)


class AccountsTests(unittest.TestCase):
    def test_date_cutoff_units_and_yoy(self):
        rows = [report(2026,125),report(2025,100),report(2026,50,23000),report(2025,-5,23000),
                dict(report(2026,999),modifiedDate='2027-01-01'),dict(report(2026,777),code='TCB')]
        q = earnings(rows,QUERY)[0]
        self.assertEqual(q['billion_vnd'],dict(profit_after_tax=125,parent_profit_after_tax=50))
        self.assertEqual(q['yoy_pct'],dict(profit_after_tax=25))
        r = valuation([ratio(8),ratio(7,'2026-12-30'),ratio(77,'2027-01-01'),ratio(float('nan'))],QUERY)
        self.assertEqual(r,dict(pe=dict(date='2026-12-31',value=8)))

    def test_partial_provider_failure_and_bad_frames(self):
        def source(url):
            if 'ratios?' in url:
                return [ratio(8)]
            raise TimeoutError
        with patch('fundamentals.request_records',source):
            result = fetch_fundamentals(QUERY)
        frame = dict(type='fundamentals',**result)
        self.assertEqual(validate_result(frame, QUERY)['unavailable'],['quarters'])
        for invalid in [dict(frame,symbol='VCB'),dict(frame,ratios={'pe':dict(date='2027-01-02',value=8)}),
                        dict(frame,quarters=[{'value':'not valid'}])]:
            self.assertRaises(ValueError,validate_result,invalid,QUERY)
        for bad in ['2026-02-30',None,'3000-01-01']:
            self.assertRaises(ValueError,parse_request,encode(dict(type='fundamentals',version=2,symbol='FPT',end_date=bad)))

    def test_model_tool_round(self):
        call = dict(id='fpt1',type='function',function=dict(name='stock_fundamentals',arguments='{"symbol":"FPT"}'))
        result = dict(symbol='FPT',ratios=valuation([ratio(8)],QUERY),quarters=[],unavailable=['quarters'])
        def model(settings, messages, cancel, tools):
            if messages[-1]['role']=='user':
                yield 'calls',[call]
            else:
                self.assertEqual(messages[-1]['tool_call_id'],'fpt1')
                self.assertEqual(json.loads(messages[-1]['content'])['ratios']['pe']['value'],8)
                yield 'text','P/E 8'
        with patch('vilao.long_reply',model), patch('market_tools.request_fundamentals',return_value=result), \
             patch('market_tools.request_universe',return_value=dict(rows=[dict(symbol='FPT')],stale=False,fetched=now_ms())):
            events=list(chat(Settings('test-only','demo/model'),[dict(role='user',content='P/E FPT?')],(HOST,1),threading.Event()))
        self.assertIn('P/E 8.00',next(v for k,v in events if k=='tool'))
        self.assertEqual(events[-1],('text','P/E 8'))


class FundamentalsTCP(unittest.IsolatedAsyncioTestCase):
    async def test_cache_and_allowed_symbols(self):
        market = Market(1,2,lambda _:None)
        market.rows = [dict(symbol='FPT')]
        server = await asyncio.start_server(market.session, HOST, 0, limit=512)
        address = server.sockets[0].getsockname()
        packet = dict(symbol='FPT',end_date=QUERY.end_date,ratios=valuation([ratio(8)],QUERY),quarters=[],unavailable=['quarters'])
        async with server:
            with patch('server.fetch_fundamentals',return_value=packet) as lookup:
                for _ in range(2):
                    result = await asyncio.to_thread(request_fundamentals,address,QUERY)
                    self.assertEqual(result['ratios']['pe']['value'],8)
                with self.assertRaises(ValueError):
                    await asyncio.to_thread(request_fundamentals,address,FundamentalsRequest('BAD',QUERY.end_date))
                lookup.assert_called_once_with(QUERY)
