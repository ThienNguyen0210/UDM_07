from datetime import datetime, timedelta
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from history_range import Range, ICT, select_rows, day
from market_tools import MarketTools, range_result
from protocol import parse_request, encode
from feed import read_range


def row(i):
    ts = datetime(2020, 1, 1, 15, tzinfo=ICT) + timedelta(days=i)
    return dict(symbol='FPT',price=47000,open=45000,high=48000,low=44000,
                ts=int(ts.timestamp()*1000), change=100,volume=200)


class RangeTests(unittest.TestCase):
    def test_date_and_ordinal_windows_across_pages(self):
        records = [row(i) for i in range(750) if day(row(i)).weekday()<5]
        def fetch(symbol,start,end,size):
            return [r for r in reversed(records) if start <= day(r).isoformat() <= end][:size]
        query = Range.parse(dict(symbol='FPT',start_date='2020-01-01',end_date='2022-01-19'))
        self.assertEqual(parse_request(encode(query.request())),query)
        self.assertEqual(select_rows(query,fetch),records)
        window = Range.parse(dict(symbol='FPT',from_session=491,to_session=510))
        self.assertEqual(select_rows(window,fetch), records[-510:-490])
        weekend = Range.parse(dict(symbol='FPT',start_date='2020-01-04',end_date='2020-01-05'))
        self.assertEqual(select_rows(weekend,fetch),[])
        at = Range.parse(dict(symbol='FPT',end_date='2020-01-05',sessions=2))
        self.assertEqual(select_rows(at,fetch),[row(1),row(2)])

    def test_reject_invalid_ranges_without_network(self):
        tools = MarketTools(None)
        with patch('market_tools.request_universe') as call:
            for bad in [dict(start_date='2020-02-30'),dict(start_date='2021-01-01',end_date='2020-01-01'),
                        dict(from_session=30,to_session=10),dict(from_session=True),dict(to_session=0),
                        dict(from_session=1,sessions=50),dict(end_date=1)]:
                self.assertIn('error',tools.run('stock_history',json.dumps(dict(symbol='FPT',**bad))))
            call.assert_not_called()

    def test_tcp_requires_complete_monotonic_range(self):
        query = Range.parse(dict(symbol='FPT',sessions=2))
        part = encode(dict(type='history',rows=[row(0)]))
        end = encode(dict(type='history_end',symbol='FPT',count=2))
        self.assertRaises(EOFError,read_range,BytesIO(part),query)
        self.assertRaises(ValueError,read_range,BytesIO(part+end),query)
        self.assertRaises(ValueError,read_range,BytesIO(part+part+end),query)
        self.assertEqual(read_range(BytesIO(part+encode(dict(type='history',rows=[row(1)]))+end),query),[row(0),row(1)])

    def test_missing_reference_is_only_allowed_for_historical_prices(self):
        from market_data import normalize
        from protocol import check_row
        raw = dict(code='FPT', date='2019-01-02', time='15:01:01', basicPrice=0,
                   close=41.2, open=41.8, high=42.15, low=41.15, nmVolume=459120)
        with self.assertRaises(ValueError):
            normalize(raw)
        archived = normalize(raw, historical=True)
        self.assertRaises(ValueError, check_row, archived)
        window = Range.parse(dict(symbol='FPT',start_date='2019-01-02',end_date='2019-01-02'))
        wire = encode(dict(type='history',rows=[archived])) + encode(dict(type='history_end',symbol='FPT',count=1))
        result = range_result(window,read_range(BytesIO(wire),window))
        self.assertEqual(result['rows'][0][2:6], [41200, None, None, 459120])
        self.assertEqual(result['missing_reference'],1)

    def test_long_range_aggregates_all_volume(self):
        records=[row(i) for i in range(2001)]
        result = range_result(Range.parse(dict(symbol='FPT')),records)
        self.assertEqual(result['interval'],'1M')
        self.assertEqual(result['session_count'],2001)
        self.assertEqual(sum(r[5] for r in result['rows']),2001*200)
