from datetime import timedelta

from django.db.models import Avg, Sum, OuterRef, Subquery
from django.utils.timezone import localtime, now
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from web.models.observability import Trace
from web.models.scamcheck import InvestigationJob


def _fmt_time(value):
    return localtime(value).strftime('%Y-%m-%d %H:%M:%S') if value else ''


def _traces_with_scene():
    # Join the authoritative job type in one query; UUID is not a Trace FK.
    jobs=InvestigationJob.objects.filter(
        trace_id=OuterRef('trace_id'),case__owner_id=OuterRef('user__user_id'))
    return Trace.objects.annotate(investigation_kind=Subquery(
        jobs.order_by('created_at','id').values('kind')[:1]))


def _trace_scene(trace):
    kind=getattr(trace,'investigation_kind',None)
    if kind=='parse':return 'material_parsing','材料解析'
    if kind in ['chat','investigate']:return 'information_check','信息核验'
    if trace.friend_id:return 'character_chat',trace.friend.character.name
    if trace.practice_attempt_id:return 'practice','错题复盘'
    # Historical records can outlive their Case/Job. Preserve raw records and
    # recognize the old system-generated prefixes without rewriting input.
    if trace.input.startswith('Parse artifact='):return 'material_parsing','材料解析'
    if trace.input.startswith(('信息核验 case=','ScamCheck case=')):
        return 'information_check','信息核验'
    return 'other','其他任务'


class TraceStatsView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        days = min(max(int(request.GET.get('days', 7)), 1), 90)
        since = now() - timedelta(days=days)
        qs = Trace.objects.filter(started_at__gte=since)
        if request.GET.get('scope') == 'practice':
            qs = qs.filter(practice_attempt__isnull=False)
        total = qs.count()
        success = qs.filter(status=Trace.Status.SUCCESS).count()
        failed = qs.filter(status=Trace.Status.FAILED).count()
        running = qs.filter(status=Trace.Status.RUNNING).count()
        agg = qs.aggregate(
            avg_duration=Avg('duration_ms'),
            total_input=Sum('input_tokens'),
            total_output=Sum('output_tokens'),
            total_cost=Sum('cost'),
        )
        return Response({
            'result': 'success',
            'days': days,
            'total': total,
            'success': success,
            'failed': failed,
            'running': running,
            'success_rate': round(success / total * 100, 1) if total else 0.0,
            'avg_duration_ms': round(agg['avg_duration'] or 0),
            'total_input_tokens': agg['total_input'] or 0,
            'total_output_tokens': agg['total_output'] or 0,
            'total_cost': round(agg['total_cost'] or 0, 4),
        })


def _serialize_trace(trace):
    scene,label=_trace_scene(trace)
    return {
        'trace_id': str(trace.trace_id),
        'username': trace.user.user.username,
        'scene':scene,'scene_label':label,
        'character':label,  # Compatibility with older clients.
        'input': trace.input[:100],
        'status': trace.status,
        'model': trace.model,
        'started_at': _fmt_time(trace.started_at),
        'duration_ms': trace.duration_ms,
        'total_tokens': trace.total_tokens,
        'cost': trace.cost,
    }


class TraceListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        days = min(max(int(request.GET.get('days', 7)), 1), 90)
        offset = int(request.GET.get('items_count', 0))
        page_size = 20
        qs = _traces_with_scene().filter(started_at__gte=now() - timedelta(days=days))
        if request.GET.get('scope') == 'practice':
            qs = qs.filter(practice_attempt__isnull=False)
        status = request.GET.get('status')
        if status in dict(Trace.Status.choices):
            qs = qs.filter(status=status)
        model = request.GET.get('model', '').strip()
        if model:
            qs = qs.filter(model__icontains=model)
        keyword = request.GET.get('keyword', '').strip()
        if keyword:
            qs = qs.filter(user__user__username__icontains=keyword)
        traces = list(
            qs.select_related('user__user', 'friend__character')
            [offset:offset + page_size]
        )
        return Response({
            'result': 'success',
            'traces': [_serialize_trace(trace) for trace in traces],
            'has_more': len(traces) == page_size,
        })


class TraceDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, trace_id):
        trace = _traces_with_scene().select_related(
            'user__user', 'friend__character'
        ).filter(trace_id=trace_id).first()
        if trace is None:
            return Response({'result': 'error', 'message': '记录不存在'},
                            status=404)
        spans = [
            {
                'span_id': str(span.span_id),
                'parent_span_id': str(span.parent_span_id) if span.parent_span_id else None,
                'metadata': span.metadata,
                'span_type': span.span_type,
                'name': span.name,
                'status': span.status,
                'started_at': _fmt_time(span.started_at),
                'offset_ms': int(
                    (span.started_at - trace.started_at).total_seconds() * 1000
                ),
                'duration_ms': span.duration_ms,
                'input': span.input,
                'output': span.output,
                'model': span.model,
                'input_tokens': span.input_tokens,
                'output_tokens': span.output_tokens,
                'error': span.error,
                'order': span.order,
            }
            for span in trace.spans.all()
        ]
        scene,label=_trace_scene(trace)
        return Response({
            'result': 'success',
            'trace': {
                'trace_id': str(trace.trace_id),
                'username': trace.user.user.username,
                'scene':scene,'scene_label':label,'character':label,
                'input': trace.input,
                'output': trace.output,
                'status': trace.status,
                'model': trace.model,
                'started_at': _fmt_time(trace.started_at),
                'ended_at': _fmt_time(trace.ended_at),
                'duration_ms': trace.duration_ms,
                'input_tokens': trace.input_tokens,
                'output_tokens': trace.output_tokens,
                'total_tokens': trace.total_tokens,
                'cost': trace.cost,
                'error': trace.error,
            },
            'spans': spans,
        })
