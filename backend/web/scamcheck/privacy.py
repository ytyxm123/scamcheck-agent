import re


def redact(text):
    text = str(text)
    text = re.sub(r'(https?://)[^/\s@]+@', r'\1[凭证已隐藏]@', text)
    text = re.sub(r'(?<!\d)\d{17}[\dXx](?!\d)', '[身份证已隐藏]', text)
    text = re.sub(r'(?<!\d)\d{16,19}(?!\d)', '[银行卡号已隐藏]', text)
    text = re.sub(r'(?i)(密码|password|验证码|verification code)\s*[:：=]\s*[^\s，。；;]{3,}', r'\1：[敏感值已隐藏]', text)
    text = re.sub(r'(?i)(bearer\s+|sk-)[A-Za-z0-9_-]{12,}', '[密钥已隐藏]', text)
    return text


def safe_metadata(value):
    """Logs hold shapes/counts, not source contents or credentials."""
    if not isinstance(value, dict):
        return {'type':type(value).__name__}
    return {str(k): (v if isinstance(v,(int,float,bool,type(None))) else redact(str(v))[:120])
            for k,v in value.items() if k in {'tool','server','status','count','attempt','engine','model','duration_ms','parent_span_id'}}
