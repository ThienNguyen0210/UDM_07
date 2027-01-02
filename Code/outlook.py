"""A reproducible, descriptive baseline for short-term price outlooks."""
from statistics import median, quantiles

from candles import local_time


def outlook(rows, horizon=5):
    """Compare today's five-session momentum with past, fully observed windows.

    Rows are daily quotes in ascending order. A date appears at most once. Only
    the close is used; these are raw price moves, not dividend-adjusted returns.
    """
    if type(horizon) is not int or horizon < 1:
        raise ValueError('invalid_horizon')
    if not rows:
        return {'error': 'no_sessions'}
    prices = [row['price'] for row in rows]
    last = len(prices)-1
    result = dict(symbol=rows[-1]['symbol'], as_of=local_time(rows[-1]['ts']).isoformat(),
                  horizon_sessions=horizon, price_vnd=prices[-1], sessions=len(rows),
                  price_basis='Giá đóng cửa chưa điều chỉnh',
                  recent_low_vnd=min(r['low'] for r in rows[-20:]),
                  recent_high_vnd=max(r['high'] for r in rows[-20:]),
                  range_sessions=min(20, len(rows)))
    # Working backwards gives disjoint forward-return intervals. Never use an
    # outcome beyond the last observed close or select neighbours by outcome.
    anchors = list(range(last-horizon, 4, -horizon))
    if len(anchors) < 12:
        return dict(result, error='insufficient_history', available_windows=len(anchors),
                    required_sessions=6+12*horizon)

    def momentum(i):
        return prices[i] / prices[i-5] - 1

    current = momentum(last)
    anchors.sort(key=lambda i: abs(momentum(i)-current))
    neighbours = anchors[:min(60, max(12, len(anchors)//2))]
    moves = [100*(prices[i+horizon]/prices[i]-1) for i in neighbours]
    q1, _, q3 = quantiles(moves, n=4, method='inclusive')
    midpoint = median(moves)
    up = sum(v > 0 for v in moves)
    down = sum(v < 0 for v in moves)
    size = len(moves)
    return dict(result, method='Trung vị biến động sau các giai đoạn có đà 5 phiên gần nhất với hiện tại',
                momentum_5_pct=round(current*100, 2), sample_size=size,
                up_count=up, down_count=down, flat_count=size-up-down,
                historical_up_pct=round(up*100/size, 1),
                historical_down_pct=round(down*100/size, 1),
                historical_flat_pct=round((size-up-down)*100/size, 1),
                forecast_change_pct=round(midpoint, 2),
                historical_middle_50_pct=[round(q1, 2), round(q3, 2)],
                first_day=local_time(rows[0]['ts']).date().isoformat())
