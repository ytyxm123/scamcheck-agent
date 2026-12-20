"""Rank current-case evidence across all parsed pages before truncating the result."""
import re
from heapq import nlargest

from .attachment_vectors import MIN_SEGMENTS, semantic_hits
from .conversation_memory import encode

PAGE = re.compile(r'第\s*(\d{1,3})\s*页')
TERMS = re.compile(r'[a-z\d]+|[\u4e00-\u9fff]+', re.IGNORECASE)
QUERY_GROUPS = (
    ('押金', '保证金', '可退', '退还', '退款', '退费'),
    ('培训费', '收费', '付款', '支付', '转账', '费用', '缴纳'),
    ('电话', '手机', '联系', '邮箱', '热线'),
    ('截止', '期限', '多久', '几天', '工作日', '到账'),
)
GENERIC = {'看看', '这个', '一下', '可以', '怎么', '一下', '是不是', '有没', '没有', '帮我', '第几'}


def fuse_attachment_ranks(lexical, candidates, hits):
    if not hits:
        return lexical
    ranked = {row[2]['pk']: row for row in lexical}
    scores = {row[2]['pk']: 1 / (20 + rank) for rank, row in enumerate(lexical, 1)}
    # PostgreSQL is only an index. Reload all semantic matches against the active,
    # case-scoped evidence query before using the text or exposing a citation.
    live = {item['pk']: item for item in candidates.filter(pk__in=hits) if item['artifact_id']}
    for rank, (evidence_id, offset) in enumerate(hits.items(), 1):
        item = live.get(evidence_id)
        if item is None:
            continue
        ranked[evidence_id] = (0, 0, {**item, 'semantic_offset': offset})
        scores[evidence_id] = scores.get(evidence_id, 0) + 1.6 / (20 + rank)
    return sorted(ranked.values(), key=lambda row: scores[row[2]['pk']], reverse=True)[:45]


def select_evidence(case, question, attached_ids, message_id, *, current_only=False, semantic_lookup=None):
    page = PAGE.search(question)
    page_number = int(page[1]) if page else None
    words = set()
    for word in TERMS.findall(question[:1600].lower()):
        if word.isascii():
            words.add(word)
        else:
            words.update(word[i:i + 2] for i in range(len(word) - 1))
    words -= GENERIC
    related = set()
    for group in QUERY_GROUPS:
        if any(term in question for term in group):
            related.update(group)
    query = case.evidence.filter(active=True).exclude(content='')
    query = query.filter(artifact__case_id=case.pk) | query.filter(artifact__isnull=True)
    if current_only:
        query = query.filter(artifact_id__in=attached_ids)
    candidates = query.order_by('created_at', 'pk').values(
        'pk', 'artifact_id', 'artifact__original_filename', 'artifact__artifact_type', 'source_location',
        'confidence', 'content', 'extraction_method', 'verification_status', 'invocation_id',
    )

    def ranked():
        for index, item in enumerate(candidates.iterator(chunk_size=256)):
            location = item['source_location']
            # The current question reaches the model separately. Avoid spending evidence
            # space quoting it unless it is the only available user statement.
            current_question = item['artifact_id'] is None and location.get('message_id') == message_id
            text = item['content'].lower()
            score = sum(2 if w.isascii() else 1 for w in words if w in text)
            score += 2 * sum(term in text for term in related)
            if page_number and location.get('page_number') == page_number:
                score += 40
            attachment = str(item['artifact_id']) if item['artifact_id'] else None
            score += 3 if attachment in attached_ids else 0
            score -= 5 if current_question and attached_ids else 0
            yield score, -index, item

    top = nlargest(45, ranked(), key=lambda row: row[:2])
    if (not current_only and not page_number and len(top) >= MIN_SEGMENTS
            and any(row[2]['artifact__artifact_type'] == 'document' for row in top)):
        hits = semantic_lookup() if semantic_lookup else semantic_hits(case, question)
        top = fuse_attachment_ranks(top, candidates, hits)
    if attached_ids and not any(str(item['artifact_id']) in attached_ids for _, _, item in top):
        # Re-scan only when history crowded out all current attachments.
        first = candidates.filter(artifact_id__in=attached_ids).first()
        if first:
            top = [(0, 0, first), *top[:44]]
    elif attached_ids:
        # The answer requires at least one current-attachment citation.
        first = next(i for i, row in enumerate(top) if str(row[2]['artifact_id']) in attached_ids)
        top.insert(0, top.pop(first))
    evidence = []
    for _, _, item in top:
        content = item['content']
        if len(content) > 600:
            # Anchor long single segments near the strongest local query match.
            points = [content.lower().find(term) for term in words | related]
            match = min((point for point in points if point >= 0), default=0)
            start = item.get('semantic_offset', max(0, match - 150))
            content = content[start:start + 600]
        evidence.append({
            'evidence_id': str(item['pk']),
            'artifact_id': str(item['artifact_id']) if item['artifact_id'] else None,
            'original_filename': item['artifact__original_filename'],
            'content': content,
            'source_location': item['source_location'],
            'confidence': item['confidence'],
            'extraction_method': item['extraction_method'],
            'verification_status': item['verification_status'],
        })
    return evidence


def material_excerpt(evidence):
    return encode([{k: item[k] for k in ('evidence_id', 'content', 'source_location')} for item in evidence])
