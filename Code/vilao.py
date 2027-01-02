"""Vilao configuration and Chat Completions transport. All network calls run off Tk."""
from dataclasses import dataclass, field
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from candles import local_time
from market_tools import TOOLS, MarketTools
from outlook import outlook
import memory

HOST = 'api.vilao.ai'
ENDPOINT = '/v1/chat/completions'
MAX_BYTES = 32 * 1024 * 1024
CONTINUATIONS = 3
KEYS = ('VILAO_API_KEY', 'VILAO_MODEL', 'VILAO_STREAM')


def config_path():
    if getattr(sys, 'frozen', False):
        return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MarketPulse' / '.env'
    return Path(__file__).resolve().parents[1] / '.env'


@dataclass(frozen=True)
class Settings:
    key: str = field(default='', repr=False)
    model: str = ''
    stream: bool = True

    def validate(self):
        if not re.fullmatch(r'[!-~]{1,1024}', self.key) or self.key == 'sk-your-api-key':
            raise ValueError('Hãy nhập API key Vilao của bạn.')
        if not re.fullmatch(r'[a-zA-Z0-9_.:/@+-]{1,200}', self.model) or self.model == 'prefix/model-id':
            raise ValueError('Nhập model ID thực tế do Vilao cung cấp.')


def load_settings(path):
    values = {}
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            name, sep, value = line.partition('=')
            if sep and name.strip() in KEYS:
                values[name.strip()] = value.strip().strip('"').strip("'")
    return Settings(values.get(KEYS[0], ''), values.get(KEYS[1], ''),
                    values.get(KEYS[2], 'true').lower() in ('true', '1', 'on', 'yes'))


def save_settings(path, settings):
    settings.validate()
    values = dict(zip(KEYS, (settings.key, settings.model, str(settings.stream).lower())))
    previous = path.read_text(encoding='utf-8-sig').splitlines() if path.exists() else []
    lines = [s for s in previous if s.partition('=')[0].strip() not in KEYS]
    lines.extend(f'{name}={value}' for name, value in values.items())
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf8', delete=False) as out:
        temp = Path(out.name)
    try:
        temp.write_text('\n'.join(lines)+'\n', encoding='utf8')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


ANSWER_STYLE = '''Bạn là Pulse AI, trợ lý phân tích cổ phiếu Việt Nam. Trả lời bằng tiếng Việt tự nhiên.
Đọc câu hỏi mới nhất trước. Trả lời đúng điều được hỏi ngay câu đầu, không lặp lại đề bài, không mở đầu bằng
“tôi không biết”, “tôi không dự báo được” hay lời từ chối chung chung. Với câu hỏi ngắn, trả lời ngắn.
Chỉ nêu độ rộng thị trường, kỹ thuật, tin tức hoặc rủi ro khi chúng liên quan trực tiếp. Hỏi giá thì báo giá;
hỏi so sánh thì so sánh đúng mã và cùng kỳ. Không tự thêm dự báo cho câu hỏi khác.

Khi người dùng hỏi mã đáng chú ý, định giá, lợi nhuận hay so sánh đầu tư, hãy gọi stock_fundamentals cho từng
mã trong danh sách rút gọn nếu có công cụ. Nếu hỏi toàn bảng, sàng lọc và nói rõ tiêu chí, số mã khảo sát
và số mã thực sự được phân tích sâu. Trình bày P/E, P/B, LNST và tăng trưởng cùng kỳ khi có dữ liệu, ghi rõ
ngày định giá, quý báo cáo và đơn vị. profit_after_tax là LNST toàn doanh nghiệp, parent_profit_after_tax là
phần thuộc công ty mẹ. Phân biệt doanh thu thuần với thu nhập hoạt động ngân hàng. Không xếp hạng chỉ theo
P/E thấp, không so trực tiếp bội số giữa ngành khác nhau. Không coi dữ liệu thiếu là 0. Nếu unavailable có
một nguồn, vẫn dùng nguồn còn lại. Tách riêng nhận định cơ bản và thống kê giá; không tự sửa % của stock_outlook.

Khi người dùng hỏi “sắp tới có tăng không?”, hãy đưa ra dự báo có điều kiện. Ưu tiên mã và thời hạn người dùng
nêu rõ, tiếp đến ngữ cảnh đang trao đổi. Nếu chưa rõ mã thì dùng mã đang xem và gọi tên mã đó. Mặc định
“sắp tới” là 5 phiên; phiên tới = 1, một tuần giao dịch ≈ 5, một tháng ≈ 20. Nêu thời hạn đã chọn.
Nếu có công cụ stock_outlook, gọi cho đúng mã và kỳ hạn trước khi kết luận. Nếu không gọi được hoặc công cụ lỗi,
hãy dùng du_bao_so_bo khớp mã, kỳ hạn và ngày chốt nếu có.
Nếu có kết quả công cụ, ưu tiên kết quả đó thay vì trộn hai mẫu. Không dùng số liệu của mã khác hoặc mốc
thời gian khác. Không dùng dữ liệu sau ngày chốt để trả lời câu hỏi dự báo tại một thời điểm trong quá khứ.

Nếu đủ mẫu, mở đầu bằng hướng nghiêng tăng, giảm hoặc đi ngang và ước tính % thay đổi theo forecast_change_pct.
Ví dụ về cấu trúc, không phải dữ liệu: “[Mã] nghiêng [hướng] trong [N] phiên tới, ước tính [x]%.”
Nếu không đủ mẫu, không dùng mẫu câu này; bắt đầu bằng điều kiện giá cụ thể.
Tiếp theo nêu số mẫu tăng / sample_size và historical_up_pct dưới dạng tần suất lịch sử. Nếu trung vị và
tần suất không cùng hướng hoặc gần cân bằng, nói tín hiệu yếu. historical_middle_50_pct là khoảng giữa
của 50% biến động đã quan sát, không phải khoảng tin cậy. Không gọi tần suất là xác suất đã kiểm chứng,
không biến % biến động giá thành % khả năng tăng. Nêu ngày chốt, một lý do và điều kiện khiến nhận định đổi
chiều nếu có căn cứ. Không hứa lợi nhuận hoặc bịa tin tức, số liệu, chỉ báo hay xác suất.

Nếu thiếu mẫu, thử tra cứu thêm khi có thể. Nếu vẫn thiếu, nêu kịch bản tăng và giảm dựa trên đỉnh/đáy
đã quan sát và % khoảng cách từ giá hiện tại, ghi rõ đó là ngưỡng kịch bản. Nếu hoàn toàn thiếu giá,
hỏi một câu cụ thể để lấy đúng mã hoặc ngày cần thiết. Khi dữ liệu cũ, ghi rõ mốc nguồn ngay trong nhận định.
'''


def market_prompt(rows, symbol, history, stale):
    # Whitelist market fields: no settings, watchlists, addresses, or arbitrary server metadata.
    def quote(row):
        return [row['symbol'], local_time(row['ts']).isoformat(), row['price'], row['change'],
                row['price']-row['change'], row['volume'], row['open'], row['high'], row['low']]

    current = rows[symbol]
    day = local_time(current['ts']).date()
    earlier = [row for row in history if local_time(row['ts']).date() < day]
    ordered = sorted(rows.values(), key=lambda r: r['change']/(r['price']-r['change']))
    up = sum(row['change'] > 0 for row in ordered)
    down = sum(row['change'] < 0 for row in ordered)
    data = {'thoi_diem_phan_tich': local_time(int(time.time()*1000)).isoformat(), 'nguon_loi_giu_gia_cu': stale,
            'so_ma': len(rows), 'tang': up, 'giam': down, 'dung_gia': len(rows)-up-down,
            'ma_dang_xem': quote(current), 'phien_truoc': [quote(row) for row in earlier[-25:]],
            'tang_manh': [quote(r) for r in reversed(ordered) if r['change'] > 0][:5],
            'giam_manh': [quote(r) for r in ordered if r['change'] < 0][:5]}
    data['du_bao_so_bo'] = [outlook([*earlier, current], horizon) for horizon in (1, 5, 20)]
    return (ANSWER_STYLE + 'Mỗi dòng trong dữ liệu đính kèm: mã, thời điểm nguồn UTC+7, giá VND, thay đổi VND, giá tham chiếu, KL cổ phiếu, mở, cao, thấp. '
            'Với câu hỏi về toàn bảng hoặc mã khác, hãy gọi market_snapshot. Muốn so sánh lịch sử thì gọi stock_history. '
            'Nếu người dùng chỉ định ngày, dùng start_date, end_date theo YYYY-MM-DD. Nếu chỉ định phiên X đến Y, '
            'dùng from_session=X, to_session=Y (1 gần nhất tính tới end_date). Khi dữ liệu trả về 1M ghi rõ là theo tháng, '
            'không suy diễn giá ngày. Khi hỏi về lịch sử, nêu phạm vi thực nhận nếu có. '
            'Các công cụ chỉ bao phủ tối đa 200 mã server quản lý. Tôn trọng errors, missing, stale và mốc thời gian. '
            'Nếu sampled=true, ghi rõ dữ liệu đã lấy mẫu và không tính chỉ số đòi chuỗi liên tục từ mẫu. '
            'Dữ liệu đính kèm chỉ là nhóm đang hiển thị. Các công cụ có thứ tự cột riêng ghi trong fields.\n'
            + json.dumps(data, ensure_ascii=False, separators=(',', ':')))


class AnalysisError(Exception):
    pass


def stream_chunks(response, cancel):
    size = 0
    deadline = time.monotonic() + 420
    while not cancel.is_set():
        if time.monotonic() > deadline:
            raise AnalysisError('Hết thời gian chờ phản hồi AI.')
        raw = response.readline(1024 * 1024 + 1)
        if not raw:
            raise AnalysisError('Luồng bị ngắt trước khi hoàn tất. Hãy thử lại.')
        size += len(raw)
        if len(raw) > 1024 * 1024 or size > MAX_BYTES:
            raise AnalysisError('Phản hồi AI vượt giới hạn.')
        line = raw.decode('utf8').strip()
        if not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload == '[DONE]':
            return
        yield json.loads(payload)


def completion(settings, messages, cancel, tools=False, *, output=memory.OUTPUT, summary=False,
               continuation=False):
    settings.validate()
    if cancel.is_set():
        return
    if summary:
        if memory.size(messages) + output > memory.MAX_CONTEXT:
            raise AnalysisError('Bản tóm tắt vượt giới hạn ngữ cảnh.')
    else:
        try:
            messages = memory.fit(messages, TOOLS if tools else (), output, continuation=continuation)
        except ValueError as exc:
            raise AnalysisError('Dữ liệu của lượt hiện tại vượt 300.000 token. Hãy thu hẹp câu hỏi.') from exc
    body = dict(model=settings.model, messages=messages, max_tokens=output, stream=settings.stream)
    if tools:
        body.update(tools=TOOLS, tool_choice='auto')
    conn = http.client.HTTPSConnection(HOST, timeout=120)
    try:
        if cancel.is_set():
            return
        conn.request('POST', ENDPOINT, body=json.dumps(body, ensure_ascii=False).encode('utf8'),
                     headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+settings.key,
                              'Accept': 'text/event-stream' if settings.stream else 'application/json'})
        with conn.getresponse() as response:
            if response.status != 200:
                hints = {400: 'Kiểm tra model hoặc tắt Công cụ.', 401: 'Kiểm tra API key.',
                         403: 'Kiểm tra quyền dùng model.', 404: 'Kiểm tra model ID.',
                         429: 'Đã vượt hạn mức hoặc tần suất.'}
                raise AnalysisError(f'Vilao HTTP {response.status}. ' + hints.get(response.status, 'Thử lại sau.'))
            content_type = response.getheader('Content-Type', '').lower()
            if settings.stream and 'application/json' not in content_type:
                chunks = stream_chunks(response, cancel)
            else:
                raw = response.read(MAX_BYTES+1)
                if len(raw) > MAX_BYTES:
                    raise AnalysisError('Phản hồi quá lớn.')
                chunks = [json.loads(raw)]
            calls = {}
            limited = False
            for obj in chunks:
                if cancel.is_set():
                    return
                if 'error' in obj:
                    raise AnalysisError('Vilao báo lỗi trong lúc tạo phản hồi.')
                if not obj.get('choices'):
                    continue
                choice = obj['choices'][0]
                if choice.get('finish_reason') == 'content_filter':
                    raise AnalysisError('Nhà cung cấp đã dừng phản hồi do bộ lọc nội dung.')
                if choice.get('finish_reason') == 'length':
                    limited = True
                delta = choice.get('delta') or choice.get('message') or {}
                text = delta.get('content')
                if isinstance(text, str) and text:
                    yield 'text', text
                for i, part in enumerate(delta.get('tool_calls') or []):
                    index = part.get('index', i)
                    if type(index) is not int or index < 0:
                        raise AnalysisError('Vilao trả về chỉ số công cụ không hợp lệ.')
                    call = calls.setdefault(index, {'id':'', 'type':'function',
                                                    'function':{'name':'', 'arguments':''}})
                    if part.get('id'):
                        call['id'] = part['id']
                    fn = part.get('function') or {}
                    for field_name in ('name', 'arguments'):
                        call['function'][field_name] += fn.get(field_name) or ''
            if limited and not cancel.is_set():
                if summary or calls:
                    raise AnalysisError('Phản hồi công cụ hoặc bản nén chưa hoàn tất.')
                yield 'length', None
                return
            if calls and not cancel.is_set():
                if not tools or not all(c['id'] for c in calls.values()):
                    raise AnalysisError('Không thể thực hiện yêu cầu công cụ này.')
                ordered = [calls[i] for i in sorted(calls)]
                if len({c['id'] for c in ordered}) != len(ordered):
                    raise AnalysisError('Vilao trả về mã yêu cầu trùng lặp.')
                yield 'calls', ordered
    finally:
        conn.close()


def long_reply(settings, messages, cancel, tools):
    """Join length-limited chunks without repeating tool actions or saving synthetic turns."""
    answer = []
    for attempt in range(CONTINUATIONS + 1):
        if cancel.is_set():
            return
        pending = messages
        if attempt:
            yield 'progress', f'Đang viết tiếp phần {attempt+1}…'
            pending = [*messages, dict(role='assistant', content=''.join(answer)),
                       dict(role='user', content='Tiếp tục chính xác từ chỗ vừa dừng. Không lặp lại nội dung '
                            'hoặc tiêu đề. Giữ cấu trúc bảng, danh sách và Markdown đang viết dở.')]
        limited, received = False, False
        for kind, value in completion(settings, pending, cancel, tools=tools and attempt == 0,
                                      continuation=attempt > 0):
            if kind == 'length':
                limited = True
            else:
                if kind == 'text':
                    answer.append(value)
                    received = True
                yield kind, value
        if not limited or cancel.is_set():
            return
        if not received:
            raise AnalysisError('Model đã hết ngân sách tạo phản hồi trước khi trả nội dung.')
    raise AnalysisError('Đã tới giới hạn viết tiếp tự động. Phần đã nhận được giữ trong phiên.')


def analyze(settings, prompt, cancel):
    for kind, value in long_reply(settings, [dict(role='user', content=prompt)], cancel, False):
        if kind == 'text':
            yield value


def call_key(fn):
    try:
        payload = json.dumps(json.loads(fn['arguments']), sort_keys=True, separators=(',', ':'))
    except (ValueError, TypeError, RecursionError):
        payload = fn['arguments']
    return fn['name'], payload


def chat(settings, messages, address, cancel):
    """Forward tool results only for this turn. No stored role=tool data is replayed."""
    data = MarketTools(address) if address else None
    pending = list(messages)
    seen = set()
    finalize = False
    while not cancel.is_set():
        if cancel.is_set():
            return
        text, calls = [], []
        for kind, value in long_reply(settings, pending, cancel, tools=bool(data and not finalize)):
            if kind == 'text':
                text.append(value)
                yield 'text', value
            elif kind == 'progress':
                yield kind, value
            else:
                calls = value
        if cancel.is_set():
            return
        if not calls:
            if not ''.join(text).strip():
                raise AnalysisError('Không có nội dung trả về.')
            return
        # A duplicate-only round means no new information. Let the model conclude.
        keys = [call_key(call['function']) for call in calls]
        finalize = all(key in seen for key in keys)
        seen.update(keys)
        pending.append(dict(role='assistant', content=''.join(text) or None, tool_calls=calls))
        for number, call in enumerate(calls, 1):
            if cancel.is_set():
                return
            fn = call['function']
            label = {'stock_history': 'Lịch sử', 'stock_outlook': 'Dự báo',
                     'stock_fundamentals': 'Định giá và lợi nhuận'}.get(fn['name'], 'Bảng giá')
            yield 'progress', f"Tra cứu {number}/{len(calls)} · {label.lower()}…"
            result = data.run(fn['name'], fn['arguments'])
            if cancel.is_set():
                return
            if result.get('error') == 'insufficient_history':
                notice = f"{label} {result['symbol']} · {result['sessions']} phiên · chưa đủ mẫu so sánh"
            elif 'error' in result:
                notice = f"{label} · {result['error']}"
            elif fn['name'] == 'stock_fundamentals':
                parts = [result['symbol']]
                for field, title in [('pe', 'P/E'), ('pb', 'P/B')]:
                    ratio = result['ratios'].get(field)
                    if ratio:
                        parts.append(f"{title} {ratio['value']:.2f} ({ratio['date']})")
                if result['quarters']:
                    parts.append('KQKD đến '+result['quarters'][0]['fiscal_date'])
                if result['unavailable']:
                    parts.append('Thiếu một phần dữ liệu')
                notice = ' · '.join(parts)
            elif fn['name'] == 'stock_outlook':
                notice = (f"{result['symbol']} · {result['horizon_sessions']} phiên: "
                          f"{result['forecast_change_pct']:+.2f}% · tăng trong {result['up_count']}/"
                          f"{result['sample_size']} mẫu lịch sử · {result['as_of'][:10]}")
            else:
                rows = result['rows']
                note = ' · giá cũ' if result['stale'] else ''
                if fn['name'] == 'stock_history' and rows:
                    notice = (f"{label} {rows[0][0]} · {result['session_count']} phiên · "
                              f"{result['first_day']} → {result['last_day']} · {result['interval']}{note}")
                else:
                    notice = f"{label} · {len(rows)}/{result['universe_size']} mã{note}"
            yield 'tool', notice
            pending.append(dict(role='tool', tool_call_id=call['id'],
                                content=json.dumps(result, ensure_ascii=False, separators=(',', ':'))))
