"""Dated VNDIRECT valuation ratios and quarterly results, always read by the TCP server."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.client import HTTPException
import math

from market_data import request_records

BASE = 'https://api-finfo.vndirect.com.vn/v4/'
RATIOS = {'PRICE_TO_EARNINGS': 'pe', 'PRICE_TO_BOOK': 'pb', 'PRICE_TO_SALES': 'ps',
          'BVPS_CR': 'bvps_vnd', 'MARKETCAP': 'market_cap_vnd'}
# VNDIRECT financial_models: 23003 is total PAT, 23000 is attributable to the parent.
ITEMS = {21001: 'net_revenue', 421701: 'operating_income_bank', 421900: 'net_interest_income_bank',
         23800: 'profit_before_tax', 23003: 'profit_after_tax', 23000: 'parent_profit_after_tax'}


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def stamp(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def valuation(rows, request):
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.get('code') != request.symbol:
            continue
        key = RATIOS.get(str(row.get('ratioCode')))
        when = stamp(row.get('reportDate'))
        value = number(row.get('value'))
        if not key or not when or when > request.end_date or value is None:
            continue
        if key not in result or when > result[key]['date']:
            result[key] = dict(date=when, value=round(value, 4))
    return result


def earnings(rows, request):
    periods = {}
    for row in rows:
        if not isinstance(row, dict) or row.get('code') != request.symbol or row.get('reportType') != 'QUARTER':
            continue
        key = ITEMS.get(number(row.get('itemCode')))
        amount = number(row.get('numericValue'))
        fiscal = stamp(row.get('fiscalDate'))
        created = stamp(row.get('createdDate'))
        modified = stamp(row.get('modifiedDate')) or created
        if not key or amount is None or not fiscal or not created or max(fiscal, created, modified) > request.end_date:
            continue
        if key.endswith('_bank') and number(row.get('modelType')) != 102:
            continue
        period = periods.setdefault(fiscal, {})
        updated = max(created, modified)
        if key not in period or updated > period[key][0]:
            period[key] = (updated, amount)
    results = []
    for fiscal in sorted(periods, reverse=True)[:4]:
        prior = periods.get(str(int(fiscal[:4])-1) + fiscal[4:], {})
        current = periods[fiscal]
        result = dict(fiscal_date=fiscal, data_date=max(d for d,_ in current.values()),
                      billion_vnd={}, yoy_pct={})
        for key, (_, value) in current.items():
            result['billion_vnd'][key] = round(value / 1e9, 3)
            if key in prior and prior[key][1] > 0:
                result['yoy_pct'][key] = round((value / prior[key][1] - 1)*100, 2)
        results.append(result)
    return results


def fetch_fundamentals(request):
    symbol, cutoff = request.symbol, request.end_date
    queries = {
        'ratios': (valuation, f'ratios?sort=reportDate:desc&q=code:{symbol}~reportDate:lte:{cutoff}'
                              f'~ratioCode:{",".join(RATIOS)}&size=40'),
        'quarters': (earnings, f'financial_statements?sort=fiscalDate:desc&q=code:{symbol}'
                              f'~reportType:QUARTER~fiscalDate:lte:{cutoff}'
                              f'~itemCode:{",".join(map(str, ITEMS))}&size=72')}
    result = dict(symbol=symbol, end_date=cutoff, source='VNDIRECT', unavailable=[])
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = {key: workers.submit(request_records, BASE+query) for key, (_, query) in queries.items()}
        for key, job in jobs.items():
            try:
                values = queries[key][0](job.result(), request)
            except (OSError, ValueError, HTTPException, RecursionError):
                values = None
            if values:
                result[key] = values
            else:
                result['unavailable'].append(key)
    if not result.get('ratios') and not result.get('quarters'):
        raise ValueError('fundamentals_unavailable')
    return result


def validate_result(data, request):
    """Accept only known fields, finite values and dates no later than the requested day."""
    def valid_day(value):
        return isinstance(value,str) and stamp(value)==value and value <= request.end_date

    def numeric(value):
        return type(value) in (float, int) and number(value) is not None

    if (not isinstance(data, dict) or data.get('type') != 'fundamentals'
            or data.get('symbol') != request.symbol or data.get('end_date') != request.end_date):
        raise ValueError('invalid_fundamentals')
    ratios, periods = data.get('ratios', {}), data.get('quarters', [])
    if not isinstance(ratios, dict) or not isinstance(periods, list) or len(periods)>4 or not (ratios or periods):
        raise ValueError('invalid_fundamentals')
    for k, v in ratios.items():
        if (k not in RATIOS.values() or not isinstance(v,dict) or set(v) != {'date','value'}
                or not valid_day(v['date']) or not numeric(v['value'])):
            raise ValueError('invalid_ratio')
    for row in periods:
        if (not isinstance(row, dict) or set(row) != {'fiscal_date','data_date','billion_vnd','yoy_pct'}
                or not valid_day(row['fiscal_date']) or not valid_day(row['data_date'])):
            raise ValueError('invalid_quarter')
        for metric in (row['billion_vnd'], row['yoy_pct']):
            if not isinstance(metric,dict) or any(k not in ITEMS.values() or not numeric(v) for k,v in metric.items()):
                raise ValueError('invalid_metric')
    return dict(symbol=request.symbol, end_date=request.end_date, source='VNDIRECT', ratios=ratios,
                quarters=periods, unavailable=[k for k in ('ratios','quarters') if not data.get(k)])
