"""Explain the visible contents of an HTTP link without visiting it."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from .privacy import redact

URL_START = re.compile(r'https?://', re.IGNORECASE)
EXPLANATION = (
    r'(?:(?:请|帮我|请帮我)?(?:解释|解读|解析|解码)(?:一下|下)?(?:这个|这条|这段)?(?:网址|链接|URL)?'
    r'|(?:这个|这条|这段)?(?:网站|网址|链接|URL)(?:是(?:个)?什么|是什么意思|是啥(?:意思)?|是做什么的|是干嘛的|怎么解码)'
    r'|这是(?:个)?什么(?:网站|网址|链接|URL)|这是什么意思)'
)
PREFIX = re.compile(EXPLANATION + r'[？?：:，,。\s]*', re.IGNORECASE)
SUFFIX = re.compile(r'[\s，,：:。]*' + EXPLANATION + r'[？?！!。\s]*$', re.IGNORECASE)


def inline_text(value):
    # Render user-supplied URL data as a bounded literal, even after decoding.
    value = ''.join(char if char.isprintable() else ' ' for char in value)
    return '\x60' + redact(value).replace('\x60', '｀').strip()[:160] + '\x60'


def link_explanation(text):
    matches = list(URL_START.finditer(text))
    if len(matches) != 1:
        return None
    start = matches[0].start()
    prefix = text[:start].strip()
    tail = text[start:].strip()
    suffix = SUFFIX.search(tail)
    if prefix:
        if not PREFIX.fullmatch(prefix) or suffix:
            return None
    elif suffix is None:
        return None
    raw_url = (tail[:suffix.start()] if suffix else tail).rstrip('，,。；;？?）)')
    if any(char.isspace() for char in raw_url):
        return None
    try:
        url = urlsplit(raw_url)
        host = url.hostname
        port = url.port
        params = parse_qs(url.query, max_num_fields=50)
    except ValueError:
        return None
    if not host:
        return None

    domain = host.lower().rstrip('.')
    if (domain == 'xiaohongshu.com' or domain.endswith('.xiaohongshu.com')) and url.path in {
        '/search_result', '/search_result_ai',
    }:
        answer = '从链接结构看，这是小红书的搜索结果链接。'
    else:
        endpoint = f'{host}:{port}' if port is not None else host
        answer = f'这个链接指向域名 {inline_text(endpoint)}，路径是 {inline_text(url.path or "/")}。'
    keyword = next((params[key][0] for key in ('keyword', 'q', 'query') if params.get(key)), '')
    if keyword:
        answer += f'\n\n搜索词是 {inline_text(unquote(keyword))}。'
    if params.get('source'):
        answer += f'\n\n{inline_text(params["source"][0])} 是链接带上的来源参数。'
    if url.username is not None:
        answer += f'\n\n链接还带有登录信息，实际目标域名是 {inline_text(host)}。'
    return answer
