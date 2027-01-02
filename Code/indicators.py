"""Wilder RSI calculated on the full candle series before viewport slicing."""


def rsi(closes, period=14):
    if period < 1:
        raise ValueError('Invalid RSI period')
    result = [None] * len(closes)
    gain = loss = 0.0
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i-1]
        up, down = max(0, delta), max(0, -delta)
        if i <= period:
            gain += up / period
            loss += down / period
        else:
            gain = (gain*(period-1)+up)/period
            loss = (loss*(period-1)+down)/period
        if i >= period:
            result[i] = 100*gain/(gain+loss) if gain+loss else 50.0
    return result
