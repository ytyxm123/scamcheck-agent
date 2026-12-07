"""TraceRecorder creates a Trace, collects spans in memory and persists them."""
import contextlib
import json
import uuid

from django.db import transaction
from django.utils.timezone import now

from web.models.observability import Span, Trace
from .pricing import calculate_cost

MAX_OUTPUT_CHARS = 5000
MAX_FIELD_CHARS = 2000


def truncate(value, limit):
    if not isinstance(value, str):
        value = str(value)
    return value[:limit]


def json_safe(data):
    try:
        json.dumps(data)
        return data
    except (TypeError, ValueError):
        return {'repr': truncate(data, MAX_FIELD_CHARS)}


class SpanRecord:
    __slots__ = ('span_type', 'name', 'status', 'started_at', 'ended_at',
                 'input', 'output', 'model', 'input_tokens',
                 'output_tokens', 'error', 'order', 'span_id', 'parent_span_id', 'metadata')

    def __init__(self, span_type, name, input_data=None, model=''):
        self.span_type = span_type
        self.name = name
        self.status = Span.Status.RUNNING
        self.started_at = now()
        self.ended_at = None
        self.input = input_data if input_data is not None else {}
        self.output = ''
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0
        self.error = ''
        self.order = 0
        self.span_id = uuid.uuid4()
        self.parent_span_id = None
        self.metadata = {}


class TraceRecorder:
    def __init__(self, *, user, message, friend=None, practice_attempt=None, model='', durable=False, resume_trace_id=None):
        self.durable = durable
        self.trace = Trace.objects.filter(trace_id=resume_trace_id,user=user).first() if resume_trace_id else None
        if self.trace is None:self.trace = Trace.objects.create(
            user=user,
            friend=friend,
            practice_attempt=practice_attempt,
            input=message[:5000],
            model=model or '',
            status=Trace.Status.RUNNING,
        )
        self.spans = []
        self._counter = 0
        self._finished = False

    @property
    def trace_id(self):
        return self.trace.trace_id

    def start_span(self, span_type, name, input_data=None, model=''):
        record = SpanRecord(span_type, name, json_safe(input_data), model)
        record.order = self._counter
        self._counter += 1
        self.spans.append(record)
        return record

    def end_span(self, record, *, output='', status=Span.Status.SUCCESS,
                 input_tokens=0, output_tokens=0, error=''):
        record.status = status
        record.ended_at = now()
        record.output = truncate(output, MAX_OUTPUT_CHARS)
        record.input_tokens = input_tokens
        record.output_tokens = output_tokens
        record.error = truncate(error, MAX_FIELD_CHARS)
        if self.durable:self.flush(record)

    def flush(self, record):
        """Opt-in durable spans; legacy chat recording keeps its original batching."""
        obj=self._build_span(record)
        fields={f.name:getattr(obj,f.name) for f in Span._meta.fields if f.name not in ('id','span_id','trace')}
        Span.objects.update_or_create(span_id=record.span_id,defaults={'trace':self.trace,**fields})

    def durable_root(self, name, input_data=None):
        previous=self.trace.spans.filter(name=name,parent_span_id=None).first()
        record=self.start_span('tool',name,input_data)
        if previous:
            record.span_id=previous.span_id;record.started_at=previous.started_at
            # An interrupted child did not complete. Never silently mark it successful.
            for child in self.trace.spans.filter(status=Span.Status.RUNNING).exclude(span_id=record.span_id):
                child.status=Span.Status.FAILED;child.error='worker_interrupted';child.ended_at=now()
                child.duration_ms=int((child.ended_at-child.started_at).total_seconds()*1000);child.save()
        self.flush(record)
        return record

    @contextlib.contextmanager
    def span(self, span_type, name, input_data=None, model=''):
        record = self.start_span(span_type, name, input_data, model)
        try:
            yield record
        except Exception as exc:
            self.end_span(record, status=Span.Status.FAILED,
                          error=f'{type(exc).__name__}: {exc}')
            raise
        else:
            if record.status == Span.Status.RUNNING:
                self.end_span(record)

    def finish(self, *, output='', input_tokens=0, output_tokens=0,
               total_tokens=0, status=Trace.Status.SUCCESS, error=''):
        if self._finished:
            return self.trace
        self._finished = True
        ended_at = now()
        duration_ms = int((ended_at - self.trace.started_at).total_seconds() * 1000)
        if status == Trace.Status.SUCCESS:
            cost = calculate_cost(self.trace.model, input_tokens, output_tokens)
        else:
            cost = 0.0
        with transaction.atomic():
            for record in self.spans:
                if record.ended_at is None:
                    record.ended_at = ended_at
                    if record.status == Span.Status.RUNNING:
                        record.status = (
                            Span.Status.FAILED
                            if status == Trace.Status.FAILED
                            else Span.Status.SUCCESS
                        )
            if self.durable:
                for record in self.spans:self.flush(record)
            else:
                Span.objects.bulk_create([self._build_span(record) for record in self.spans])
            self.trace.output = truncate(output, MAX_OUTPUT_CHARS)
            self.trace.status = status
            self.trace.ended_at = ended_at
            self.trace.duration_ms = duration_ms
            self.trace.input_tokens = input_tokens
            self.trace.output_tokens = output_tokens
            self.trace.total_tokens = total_tokens or (input_tokens + output_tokens)
            self.trace.cost = cost
            self.trace.error = truncate(error, 200)
            self.trace.save()
        return self.trace

    def _build_span(self, record):
        if record.ended_at is not None:
            duration_ms = int(
                (record.ended_at - record.started_at).total_seconds() * 1000
            )
        else:
            duration_ms = 0
        return Span(
            span_id=record.span_id,
            parent_span_id=record.parent_span_id,
            metadata=record.metadata,
            trace=self.trace,
            span_type=record.span_type,
            name=record.name,
            status=record.status,
            started_at=record.started_at,
            ended_at=record.ended_at,
            duration_ms=duration_ms,
            input=record.input,
            output=record.output,
            model=record.model,
            input_tokens=record.input_tokens,
            output_tokens=record.output_tokens,
            error=record.error,
            order=record.order,
        )
