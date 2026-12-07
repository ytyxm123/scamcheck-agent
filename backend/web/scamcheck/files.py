"""Validate before storage/parsing. Never execute links, macros or Office objects."""
import hashlib
from io import BytesIO
from pathlib import Path
import zipfile
from PIL import Image
from django.conf import settings

MAX_FILE_BYTES = 20 * 1024 * 1024
TYPES = {'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp',
         'pdf':'application/pdf','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         'pptx':'application/vnd.openxmlformats-officedocument.presentationml.presentation',
         'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
         'txt':'text/plain','md':'text/markdown','csv':'text/csv','eml':'message/rfc822'}


def private_root():
    path=Path(getattr(settings,'SCAMCHECK_PRIVATE_ROOT',settings.BASE_DIR/'private/scamcheck')).resolve()
    path.mkdir(parents=True,exist_ok=True)
    return path


def controlled_path(name):
    root=private_root()
    result=(root/name).resolve()
    if not result.is_relative_to(root) or result==root:
        raise ValueError('非法文件路径')
    return result


def validate_file(name, data):
    limit=int(getattr(settings,'SCAMCHECK_MAX_FILE_BYTES',MAX_FILE_BYTES))
    if not data or len(data)>limit:
        raise ValueError('文件为空或超过单文件大小限制')
    ext=Path(name).suffix.lower().lstrip('.')
    if ext not in TYPES:
        raise ValueError('不支持此格式；旧版 DOC 和宏文档不受支持')
    if ext in ['png','jpg','jpeg','webp']:
        with Image.open(BytesIO(data)) as im:
            if im.width*im.height>25_000_000:
                raise ValueError('图片像素过大')
            expected={'png':'PNG','jpg':'JPEG','jpeg':'JPEG','webp':'WEBP'}[ext]
            if im.format!=expected:raise ValueError('图片扩展名与实际内容不符')
            im.verify()
    elif ext=='pdf':
        if not data.startswith(b'%PDF-'):raise ValueError('PDF文件标识无效')
        # A magic header alone accepts truncated/forged PDFs. Parse structure, not content.
        from pypdf import PdfReader
        try:
            reader=PdfReader(BytesIO(data),strict=True)
            if reader.is_encrypted or not 0<len(reader.pages)<=50:raise ValueError('PDF加密或页数不符合限制')
        except Exception as exc:raise ValueError('PDF结构无效或不受支持') from exc
    elif ext in ['docx','pptx','xlsx']:
        if not data.startswith(b'PK'):raise ValueError('Office文件标识无效')
        with zipfile.ZipFile(BytesIO(data)) as z:
            items=z.infolist()
            if len(items)>3000 or sum(x.file_size for x in items)>80*1024*1024:
                raise ValueError('压缩内容超过限制')
            for item in items:
                path=Path(item.filename.replace('\\','/'))
                if path.is_absolute() or '..' in path.parts or ':' in item.filename:
                    raise ValueError('Office包包含非法路径')
                if 'vbaproject' in item.filename.lower() or item.flag_bits & 1:
                    raise ValueError('不接受宏或加密的Office文件')
                if item.file_size/max(1,item.compress_size)>300:
                    raise ValueError('压缩比异常')
            prefix={'docx':'word/','pptx':'ppt/','xlsx':'xl/'}[ext]
            if not any(x.filename.startswith(prefix) for x in items):raise ValueError('Office类型不匹配')
    else:
        if b'\x00' in data:raise ValueError('文本内容包含二进制数据')
        data.decode('utf-8-sig')
    return {'extension':ext,'mime_type':TYPES[ext],'sha256':hashlib.sha256(data).hexdigest()}
