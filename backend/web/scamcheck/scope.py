"""Fail closed if a persisted job or graph state belongs to another conversation."""


def assert_job_scope(job):
    for related in (job.message, job.response_message, job.artifact):
        if related is not None and related.case_id != job.case_id:
            raise ValueError('conversation_scope_mismatch')
    if job.message and job.message.artifacts.exclude(case_id=job.case_id).exists():
        raise ValueError('conversation_scope_mismatch')


def assert_state_scope(case, state, job=None):
    if state.get('case_id') is not None and str(state['case_id']) != str(case.id):
        raise ValueError('conversation_scope_mismatch')
    if job is not None and state.get('job_id') is not None and str(state['job_id']) != str(job.id):
        raise ValueError('conversation_job_mismatch')
