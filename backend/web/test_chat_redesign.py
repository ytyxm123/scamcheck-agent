import uuid,json,tempfile
from unittest.mock import patch,Mock
from django.test import TestCase,override_settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from langchain_core.messages import AIMessage,AIMessageChunk
from web.models.scamcheck import InvestigationCase,CaseMessage,InvestigationJob,Artifact,Evidence
from web.scamcheck.chat import ChatInvestigation
from web.management.commands.scamcheck_worker import run_one

class ChatRedesignTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        over=override_settings(SCAMCHECK_PRIVATE_ROOT=self.temp.name);over.enable();self.addCleanup(over.disable)
        self.user=User.objects.create_user('chat-owner');self.other=User.objects.create_user('chat-other')
        self.client=APIClient();self.client.force_authenticate(self.user)
        self.case=InvestigationCase.objects.create(owner=self.user,title='新聊天');self.url=f'/api/scamcheck/cases/{self.case.id}/turns/'
    def submit(self,text='你好',**kwargs):return self.client.post(self.url,{'request_id':str(uuid.uuid4()),'message':text,**kwargs},format='multipart')
    def models(self,text='你好！有什么想核验的信息？'):
        planner=patch('web.scamcheck.agent.MemoryGraph.create_app');answer=patch('web.scamcheck.chat.answer_model')
        p=planner.start();a=answer.start();self.addCleanup(planner.stop);self.addCleanup(answer.stop)
        p.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true}')]}
        a.return_value.stream.return_value=[AIMessageChunk(content=text[:2]),AIMessageChunk(content=text[2:])]
        return p,a
    def test_rename_owner_only(self):
        base=f'/api/scamcheck/cases/{self.case.id}/';self.assertEqual(self.client.patch(base,{'title':'合同分析'}).status_code,200)
        self.client.force_authenticate(self.other);self.assertEqual(self.client.patch(base,{'title':'x'}).status_code,404)
    def test_atomic_text_two_attachments_binding(self):
        r=self.submit('检查这两份文件',attachments=[SimpleUploadedFile('a.txt',b'one',content_type='text/plain'),SimpleUploadedFile('b.txt',b'two',content_type='text/plain')])
        self.assertEqual(r.status_code,202);m=CaseMessage.objects.get(pk=r.data['message_id']);self.assertEqual(m.artifacts.count(),2)
        j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);self.assertEqual(j.message,m);self.assertEqual(j.response_message.role,'assistant');self.assertEqual(self.case.jobs.filter(kind='parse').count(),2)
    def test_file_only_is_user_turn(self):
        r=self.submit('',attachments=[SimpleUploadedFile('a.txt',b'content',content_type='text/plain')]);self.assertEqual(r.status_code,202)
        self.assertTrue(CaseMessage.objects.get(pk=r.data['message_id']).metadata['file_only'])
    def test_invalid_second_file_creates_no_partial_turn(self):
        r=self.submit(attachments=[SimpleUploadedFile('ok.txt',b'hello',content_type='text/plain'),SimpleUploadedFile('bad.exe',b'MZ',content_type='text/plain')])
        self.assertEqual(r.status_code,400);self.assertFalse(self.case.artifacts.exists());self.assertFalse(self.case.messages.exists())
    def test_request_id_idempotency(self):
        payload={'request_id':str(uuid.uuid4()),'message':'你好'}
        first=self.client.post(self.url,payload);second=self.client.post(self.url,payload)
        self.assertEqual(first.data['message_id'],second.data['message_id']);self.assertTrue(second.data['deduplicated']);self.assertEqual(self.case.jobs.count(),1)
    def test_same_request_changed_content_rejected(self):
        payload={'request_id':str(uuid.uuid4()),'message':'one'};self.client.post(self.url,payload);payload['message']='two';self.assertEqual(self.client.post(self.url,payload).status_code,409)
    def test_foreign_artifact_rejected(self):
        c=InvestigationCase.objects.create(owner=self.other);a=Artifact.objects.create(case=c,original_filename='x',file_hash='x')
        self.assertEqual(self.submit(artifact_ids=json.dumps([str(a.id)])).status_code,400)
    def test_blank_and_missing_request_rejected(self):
        self.assertEqual(self.submit('').status_code,400);self.assertEqual(self.client.post(self.url,{'message':'hi'}).status_code,400)
    def test_auto_title_from_first_turn(self):
        self.submit('帮我核验招聘信息');self.case.refresh_from_db();self.assertEqual(self.case.title,'帮我核验招聘信息')
    def test_manual_title_not_overwritten(self):
        self.case.title='我命名的聊天';self.case.save();self.submit('其他内容');self.case.refresh_from_db();self.assertEqual(self.case.title,'我命名的聊天')
    def test_greeting_real_graph_no_tool_report(self):
        self.models();r=self.submit();j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run()
        j.response_message.refresh_from_db();self.assertIn('你好',j.response_message.content);self.assertEqual(j.response_message.status,'completed');self.assertFalse(self.case.reports.exists());self.assertFalse(j.tool_invocations.exists())
    def test_answer_context_case_isolation(self):
        self.models();foreign=InvestigationCase.objects.create(owner=self.user);Evidence.objects.create(case=foreign,content='FOREIGN_SENTINEL',evidence_type='text',extraction_method='test')
        r=self.submit();j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);agent=ChatInvestigation(j)
        self.assertNotIn('FOREIGN_SENTINEL',json.dumps(agent.context({})))
    def test_valid_reference_preserved_unknown_reference_removed(self):
        e=Evidence.objects.create(case=self.case,content='要求先交培训费',evidence_type='text',extraction_method='test');unknown=uuid.uuid4()
        self.models(f'存在收费要求[证据:{e.id}]。无效引用[证据:{unknown}]')
        r=self.submit('分析收费要求');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertEqual(j.response_message.metadata['evidence_ids'],[str(e.id)]);self.assertNotIn(str(unknown),j.response_message.content)
    def test_pending_cancel_preserves_files_and_partial(self):
        r=self.submit();j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);self.assertEqual(self.client.post(f'/api/scamcheck/jobs/{j.id}/cancel/').status_code,200);j.refresh_from_db();self.assertEqual(j.status,'cancelled');j.response_message.refresh_from_db();self.assertEqual(j.response_message.status,'stopped')
    def test_foreign_cancel_and_stream_forbidden(self):
        r=self.submit();jid=r.data['job']['job_id'];self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(f'/api/scamcheck/jobs/{jid}/cancel/').status_code,404);self.assertEqual(self.client.post(f'/api/scamcheck/jobs/{jid}/chat-events/').status_code,404)
    def test_cancel_during_stream_keeps_partial(self):
        p,a=self.models()
        r=self.submit();j=InvestigationJob.objects.get(pk=r.data['job']['job_id'])
        def chunks(*args,**kwargs):
            yield AIMessageChunk(content='已保存部分')
            InvestigationJob.objects.filter(pk=j.pk).update(cancel_requested=True)
            yield AIMessageChunk(content='不应写入')
        a.return_value.stream.side_effect=chunks
        run_one();j.refresh_from_db();j.response_message.refresh_from_db();self.assertEqual(j.status,'cancelled',str(j.response_message.metadata));self.assertEqual(j.response_message.content,'已保存部分')
    def test_completed_sse_replays_without_new_jobs(self):
        self.models();r=self.submit();run_one();count=self.case.jobs.count();response=self.client.post(f'/api/scamcheck/jobs/{r.data["job"]["job_id"]}/chat-events/');text=b''.join(response.streaming_content).decode();self.assertIn('message_delta',text);self.assertIn('[DONE]',text);self.assertEqual(self.case.jobs.count(),count)
    def test_history_has_artifacts_and_streamed_content(self):
        self.models();r=self.submit();run_one();data=self.client.get(f'/api/scamcheck/cases/{self.case.id}/').data;self.assertEqual(len(data['messages']),2);self.assertTrue(data['messages'][1]['content']);self.assertIn('artifact_ids',data['messages'][0])
    def test_uncited_material_answer_replaced_by_grounded_excerpts(self):
        a=Artifact.objects.create(case=self.case,original_filename='offer.txt',file_hash='x',artifact_type='document')
        e=Evidence.objects.create(case=self.case,artifact=a,content='要求先交培训费3000元',evidence_type='text',extraction_method='test')
        self.models('此公司已被官方证明诈骗，手机号属于虚拟运营商。')
        r=self.submit('分析文件');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertNotIn('虚拟运营商',j.response_message.content);self.assertIn(str(e.id),j.response_message.content);self.assertTrue(j.response_message.metadata['grounding_fallback'])
    def test_text_only_risk_question_requires_grounding_too(self):
        self.models('该公司已确认诈骗。');r=self.submit('对方要求先交培训费3000元，帮我核验')
        j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertNotIn('已确认诈骗',j.response_message.content);self.assertTrue(j.response_message.metadata['evidence_ids'])

    def prior_file(self):
        a=Artifact.objects.create(case=self.case,original_filename='old-offer.png',file_hash='prior',artifact_type='image',extraction_status='completed')
        return Evidence.objects.create(case=self.case,artifact=a,content='历史材料要求先交培训费3000元',evidence_type='text',extraction_method='test')

    def test_coding_question_after_file_is_not_replaced_by_old_excerpts(self):
        self.prior_file();p,a=self.models('可以帮你编写示例代码。你想用什么语言，实现什么功能？')
        r=self.submit('帮我写代码，可以吗？');j=InvestigationJob.objects.get(pk=r.data['job']['job_id'])
        ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertIn('什么语言',j.response_message.content);self.assertNotIn('3000',j.response_message.content)
        self.assertFalse(j.response_message.metadata.get('grounding_fallback'));self.assertEqual(j.response_message.metadata['evidence_ids'],[])
        self.assertFalse(j.tool_invocations.exists());p.return_value.invoke.assert_not_called()
        context=json.loads(a.return_value.stream.call_args.args[0][1].content)
        self.assertEqual(context['response_scope'],'conversation');self.assertEqual(context['evidence'],[])

    def test_greeting_after_file_does_not_require_old_material_citation(self):
        self.prior_file();self.models('不客气，需要时继续问我就好。')
        r=self.submit('谢谢！');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertEqual(j.response_message.content,'不客气，需要时继续问我就好。')
        self.assertFalse(j.response_message.metadata.get('grounding_fallback'))

    def test_planner_can_recognize_unrelated_new_task(self):
        self.prior_file();p,a=self.models('可以，先告诉我你明天有几小时空闲。')
        p.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true,"answer_scope":"conversation"}')]}
        r=self.submit('帮我安排一下明天的学习时间');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertIn('几小时',j.response_message.content);self.assertFalse(j.response_message.metadata.get('grounding_fallback'))

    def test_material_followup_cannot_bypass_grounding_with_planner_scope(self):
        e=self.prior_file();p,a=self.models('该机构已被证实诈骗。')
        p.return_value.invoke.return_value={'messages':[AIMessage(content='{"finish":true,"answer_scope":"conversation"}')]}
        r=self.submit('有风险吗？');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertNotIn('已被证实诈骗',j.response_message.content);self.assertIn(str(e.id),j.response_message.content)
        self.assertTrue(j.response_message.metadata['grounding_fallback'])

    def test_new_file_keeps_material_scope_even_for_coding_request(self):
        e=self.prior_file();self.models('随便的无依据答复')
        r=self.submit('帮我写代码，可以吗？',artifact_ids=json.dumps([str(e.artifact_id)]))
        j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);agent=ChatInvestigation(j)
        self.assertEqual(agent.response_scope({'decision':{'answer_scope':'conversation'}}),'material')

    def test_conversation_model_failure_does_not_dump_old_material(self):
        self.prior_file();p,a=self.models();a.return_value.stream.side_effect=TimeoutError('offline')
        r=self.submit('帮我写代码，可以吗？');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);ChatInvestigation(j).run();j.response_message.refresh_from_db()
        self.assertTrue(j.response_message.metadata['degraded']);self.assertNotIn('3000',j.response_message.content)
        self.assertFalse(j.response_message.metadata.get('grounding_fallback'))

    def test_grounded_fallback_excludes_chitchat_and_repeated_filenames(self):
        e=self.prior_file()
        for text in ['你好','看看这个']:
            Evidence.objects.create(case=self.case,content=text,evidence_type='user_statement',extraction_method='direct_text')
        r=self.submit('有风险吗？');j=InvestigationJob.objects.get(pk=r.data['job']['job_id']);agent=ChatInvestigation(j)
        text=agent.grounded_fallback(agent.context({}))
        self.assertIn(str(e.id),text);self.assertNotIn('你好',text);self.assertNotIn('看看这个',text)
        self.assertNotIn('old-offer.png',text);self.assertNotIn('网址的基础记录',text)

    def test_unreadable_attachment_requests_material_without_using_old_evidence(self):
        self.prior_file()
        failed = Artifact.objects.create(case=self.case, original_filename='unreadable.png',
                                         file_hash='new', artifact_type='image', extraction_status='failed')
        planner, answer = self.models('旧材料内容不应进入回答。')
        turn = self.submit('看看新截图有没有风险', artifact_ids=json.dumps([str(failed.id)]))
        job = InvestigationJob.objects.get(pk=turn.data['job']['job_id'])
        run_one()
        job.refresh_from_db()
        self.assertEqual(job.status, 'completed')
        self.assertEqual(job.result['stop_reason'], 'no_attachment_evidence')
        self.assertEqual(job.result['verification']['status'], 'partial')
        self.assertIn('missing_evidence', job.result['verification']['gaps'])
        self.assertTrue(job.result['needs_input'])
        self.assertIn('更清晰', job.response_message.content)
        self.assertNotIn('3000元', job.response_message.content)
        planner.return_value.invoke.assert_not_called()
        answer.return_value.stream.assert_not_called()

    def test_new_attachment_stays_citable_after_many_old_segments(self):
        from web.scamcheck.chat import fit_answer_context
        from web.views.friend.message.memory.retrieval import token_count

        history = self.prior_file().artifact
        Evidence.objects.bulk_create([
            Evidence(case=self.case, artifact=history, content=f'历史资料{i}：' + '过期的材料' * 120)
            for i in range(205)
        ])
        new = Artifact.objects.create(case=self.case, original_filename='new.png', file_hash='new',
                                      artifact_type='image', extraction_status='completed')
        evidence = Evidence.objects.create(case=self.case, artifact=new, content='新材料所写金额为700元。')
        turn = self.submit('核验新图片', artifact_ids=json.dumps([str(new.id)]))
        job = InvestigationJob.objects.get(pk=turn.data['job']['job_id'])
        context, prompt = fit_answer_context(ChatInvestigation(job).context({}))
        self.assertEqual(context['evidence'][0]['evidence_id'], str(evidence.id))
        self.assertEqual(json.loads(prompt), context)
        self.assertLessEqual(token_count(prompt), 6500)

    def test_old_citation_alone_cannot_ground_a_new_attachment(self):
        old = self.prior_file()
        new = Artifact.objects.create(case=self.case, original_filename='new.png', file_hash='new',
                                      artifact_type='image', extraction_status='completed')
        evidence = Evidence.objects.create(case=self.case, artifact=new, content='新材料所写金额为700元。')
        self.models(f'新截图要求交3000元。[证据:{old.id}]')
        turn = self.submit('核验新图片', artifact_ids=json.dumps([str(new.id)]))
        job = InvestigationJob.objects.get(pk=turn.data['job']['job_id'])
        run_one()
        job.refresh_from_db()
        self.assertEqual(job.response_message.metadata['evidence_ids'], [str(evidence.id)])
        self.assertNotIn('3000元', job.response_message.content)
        self.assertIn('evidence_fallback', job.result['verification']['gaps'])

    def test_committed_empty_and_failed_tool_results_keep_distinct_statuses(self):
        planner, _ = self.models('目前没有足够依据。')
        actions = [
            {'name': 'search_anti_fraud_knowledge', 'arguments': {'query': '退款'}},
            {'name': 'search_anti_fraud_knowledge', 'arguments': {'query': '培训费'}},
        ]
        planner.return_value.invoke.side_effect = [
            {'messages': [AIMessage(content=json.dumps({'actions': actions}))]},
            {'messages': [AIMessage(content='{"finish":true}') ]},
        ]
        turn = self.submit('帮我查防范知识，分析培训费风险')
        job = InvestigationJob.objects.get(pk=turn.data['job']['job_id'])
        with patch('web.scamcheck.internal_tools.rag.search', side_effect=[{'documents': []}, TimeoutError()]):
            run_one()
        job.refresh_from_db()
        payload = json.loads(planner.return_value.invoke.call_args.args[0]['messages'][-1].content)
        observed = json.loads(payload['observations'])
        self.assertEqual([o['status'] for o in observed], ['empty', 'failed'])
        self.assertEqual(observed[1]['error'], 'TimeoutError')
        self.assertEqual({o['invocation_id'] for o in observed}, {str(i.id) for i in job.tool_invocations.all()})
        self.assertIn('tool_result_incomplete', job.result['verification']['gaps'])

    def test_unrelated_turn_preserves_investigation_state(self):
        self.case.state = {'summary': '材料提到培训费', 'pending_questions': ['是否已付款？']}
        self.case.save(update_fields=['state'])
        self.models('可以帮你写代码。')
        self.submit('帮我写代码，可以吗？')
        run_one()
        self.case.refresh_from_db()
        self.assertEqual(self.case.state['summary'], '材料提到培训费')
        self.assertEqual(self.case.state['pending_questions'], ['是否已付款？'])
