from collections import OrderedDict
from contextlib import closing
from io import BytesIO
import json
import mimetypes
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from openpyxl import load_workbook
from production_llm.analytics import Database, QueryError, latest_periods
from production_llm.chat import ChatService, resolve_plan
from production_llm.llm import CustomerMask, prepare_plan, remote_plan, test_connection as connection_probe, list_provider_models
from production_llm.web import create_app
from production_llm.settings import ModelStore, SecretVault, PROVIDERS
import base64
import os

class TestVault:
    persistent=True
    def protect(self,value):return base64.b64encode(('test-only:'+value).encode()).decode()
    def unprotect(self,value):return base64.b64decode(value).decode().removeprefix('test-only:')


def configured_store(path):
    store=ModelStore(path,vault=TestVault())
    store.save({'provider':'anthropic','label':'合成測試模型','model':'configured-model','api_key':'synthetic-test-key','is_default':True})
    return store


class DataCase(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]/'outputs'
        root.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'synthetic.db'
        self.write_rows([
            ('2026-08-10','八月來源第二週','DEMO-A','P','S1','L1','白',10,999,9999),
            ('2026-08-11','八月來源第二週','DEMO-A','P','S1','L1','夜',20,999,9999),
            ('2026-08-11','八月來源第二週','DEMO-A','P','S2','L2','白',30,999,9999),
            ('2026-08-13','八月來源第二週','DEMO-B','Q',None,'L1','白',40,999,9999),
            ('2026-08-14','八月來源第二週','TEMPLATE','Z','','IDLE','白',0,999,9999),
            ('2026-08-14','八月來源第二週','DEMO-A','P','S1','L1','白',-2,999,9999),
            ('2026-08-14','八月來源第二週','DEMO-A','P','S1','L1','白',None,999,9999),
        ])
        self.db = Database(self.path)

    def write_rows(self, rows):
        with closing(sqlite3.connect(self.path)) as con:
            con.execute('CREATE TABLE IF NOT EXISTS daily_production(date TEXT,week_label TEXT,customer TEXT,model TEXT,spec TEXT,line_name TEXT,shift TEXT,qty INTEGER,shift_total INTEGER,grand_total INTEGER)')
            con.executemany('INSERT INTO daily_production VALUES(?,?,?,?,?,?,?,?,?,?)',rows)
            con.commit()

    def chat(self):
        return ChatService(self.db,configured_store(Path(self.tmp.name)/'settings.json')), {'history':[]}


class AnalyticsTests(DataCase):
    def test_latest_periods_follow_source_calendar_boundaries(self):
        p=latest_periods('2021-01-01')
        self.assertEqual((p['week']['start'],p['week']['end']),('2020-12-28','2021-01-03'))
        self.assertIn('2020-W53',p['week']['label'])
        self.assertEqual((p['day']['start'],p['day']['end']),('2021-01-01','2021-01-01'))
        leap=latest_periods('2024-02-29')
        self.assertEqual((leap['month']['start'],leap['month']['end']),('2024-02-01','2024-02-29'))
        self.assertEqual((leap['quarter']['start'],leap['quarter']['end']),('2024-01-01','2024-03-31'))
        q4=latest_periods('2026-12-31')['quarter']
        self.assertEqual((q4['start'],q4['end']),('2026-10-01','2026-12-31'))

    def test_metadata_months_latest_zero_date_and_replacement(self):
        self.write_rows([('2025-12-31','synthetic','DEMO-A','P','S1','L1','白',1,0,0),
                         ('2026-06-30','synthetic','DEMO-A','P','S1','L1','白',1,0,0),
                         ('invalid','synthetic','DEMO-A','P','S1','L1','白',1,0,0)])
        m=self.db.metadata()
        self.assertEqual(m['months'],['2025-12','2026-06','2026-08'])
        self.assertEqual(m['latest_date'],'2026-08-14')
        self.assertEqual(m['latest_periods']['day']['start'],'2026-08-14')
        self.assertEqual(self.db.analyze({k:v for k,v in m['latest_periods']['day'].items() if k in ('start','end')})['total_qty'],0)
        self.write_rows([('2027-01-01','synthetic','DEMO-A','P','S1','L1','白',1,0,0)])
        refreshed=self.db.metadata()
        self.assertEqual(refreshed['months'][-1],'2027-01')
        self.assertEqual(refreshed['latest_date'],'2027-01-01')
        self.assertEqual(refreshed['latest_periods']['week']['start'],'2026-12-28')

    def test_counts_conserve_without_repeated_totals(self):
        r=self.db.analyze({'start':'2026-08-10','end':'2026-08-16'})
        self.assertEqual((r['total_qty'],r['model_count'],r['product_count'],r['customer_count'],r['line_count']),(100,2,3,2,2))
        for k in ['daily','lines','customers','products','customer_products','heatmap','shifts']:
            self.assertEqual(sum(x['qty'] for x in r[k]),100,k)
        self.assertEqual((r['zero_rows'],r['negative_rows'],r['null_qty_rows']),(1,1,1))
        self.assertEqual(r['coverage'],{'requested_days':7,'available_days':4})
        self.assertEqual((r['metric'],r['unit']),('實際完成量','件'))

    def test_exact_customer_line_shift_and_product(self):
        self.assertEqual(self.db.analyze({'customer':'DEMO-A'})['total_qty'],60)
        self.assertEqual(self.db.analyze({'line':'L1'})['total_qty'],70)
        self.assertEqual(self.db.analyze({'shift':'夜'})['total_qty'],20)
        self.assertEqual(self.db.analyze({'model':'P','spec':'S2'})['total_qty'],30)
        self.assertEqual(self.db.analyze({'model':'Q','spec':''})['total_qty'],40)
        with self.assertRaises(QueryError):self.db.analyze({'model':'P'})
        with self.assertRaises(QueryError):self.db.analyze({'customer':"' OR 1=1--"})
        with self.assertRaises(QueryError):self.db.analyze({'sql':'SELECT *'})

    def test_empty_and_invalid_dates(self):
        r=self.db.analyze({'start':'2027-01-01','end':'2027-01-31'})
        self.assertEqual(r['total_qty'],0)
        self.assertEqual(r['customers'],[])
        self.assertTrue(any('無符合' in w for w in r['warnings']))
        for q in [{'start':'2026-8-1'},{'start':'2026-08-99'},{'start':'2026-09-01','end':'2026-08-01'}]:
            with self.assertRaises(QueryError):self.db.analyze(q)

    def test_version_refresh_and_source_unchanged(self):
        before=self.db.version()
        self.db.analyze({})
        self.assertEqual(before,self.db.version())
        self.write_rows([('2027-01-01','2027-W01','DEMO-A','P','S1','L1','白',5,5,5)])
        with self.assertRaises(QueryError):self.db.analyze({},before)
        self.assertEqual(self.db.metadata()['years'],[2026,2027])
        self.assertNotEqual(self.db.version(),before)

    def test_wal_and_changed_during_read(self):
        with patch('production_llm.analytics.fingerprint',side_effect=['a','b']):
            with self.assertRaises(QueryError):
                with self.db.read():pass
        Path(str(self.path)+'-wal').touch()
        with self.assertRaises(QueryError):self.db.metadata()

    def test_non_numeric_quantity_rejected(self):
        self.write_rows([('2026-08-15','八月來源第二週','DEMO-A','P','S1','L1','白','oops',0,0)])
        with self.assertRaises(QueryError):self.db.metadata()

    def test_signals_only_adjacent_days_no_downtime_claim(self):
        r=self.db.analyze({})
        self.assertEqual(len(r['signals']['swings']),1)
        self.assertEqual(r['signals']['swings'][0]['change_pct'],100)
        self.assertEqual(r['signals']['no_positive_dates'],['2026-08-14'])
        self.assertIn({'line':'L2','date':'2026-08-10'},r['signals']['missing_line_dates'])
        self.assertEqual(sum(x['share_pct'] for x in r['shifts']),100)

    def test_group_limit_rejects_entire_result(self):
        with patch('production_llm.analytics.MAX_GROUPS',1):
            with self.assertRaises(QueryError):self.db.analyze({})


class ChatTests(DataCase):
    def planned(self,chat,state,question,plan,finish=True,private_terms=None):
        with patch('production_llm.chat.remote_plan',return_value=plan) as model:
            preview=chat.ask(state,question,private_terms=private_terms)
            self.assertEqual(preview['status'],'outbound')
            model.assert_not_called()
            result=chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
        if finish and result['status']=='confirm':result=chat.ask(state,confirm=True)
        return result

    def test_four_question_types_are_llm_plans_with_same_sql_totals(self):
        chat,state=self.chat()
        cases=[('幫我瞧瞧W33都做了啥',{'intent':'overview','year':2026,'week':33},100,3),
               ('八月DEMO-A做幾種東西呀',{'intent':'customer','customer':'DEMO-A','month':8},60,2),
               ('DEMO-A之前都在哪些線跑過',{'intent':'customer_lines','customer':'DEMO-A'},60,2),
               ('L1線一共出了多少件',{'intent':'line','line':'L1'},70,2)]
        for text,plan,total,count in cases:
            result=self.planned(chat,state,text,plan)
            self.assertEqual(result['result']['total_qty'],total)
            self.assertEqual(result['result']['product_count'],count)
        self.assertEqual(len(state['history']),4)

    def test_keyword_and_word_projection_no_longer_block_semantics(self):
        chat,state=self.chat()
        text='不是要你做比較或SQL；幫我撈撈八月的完成數就好，key錯也請先問我'
        preview=chat.ask(state,text)
        self.assertEqual(preview['preview']['question'],text)
        with patch('production_llm.chat.remote_plan',return_value={'intent':'overview','month':8}) as model:
            reply=chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
        model.assert_called_once()
        self.assertEqual(reply['status'],'confirm')

    def test_unknown_typo_candidates_must_be_selected_then_confirmed(self):
        chat,state=self.chat()
        plan={'intent':'clarify','query_intent':'line','year':2026,'month':8,'clarification':'是否想查L1產線？','candidates':[{'field':'line','value':'L1'}]}
        reply=self.planned(chat,state,'八月Ll的量',plan)
        self.assertEqual(reply['status'],'clarify')
        self.assertNotIn('result',reply)
        reply=chat.ask(state,choice=reply['choices'][0])
        self.assertEqual(reply['status'],'confirm')
        self.assertEqual(chat.ask(state,confirm=True)['result']['total_qty'],70)

    def test_invented_candidates_and_arbitrary_sql_rejected(self):
        chat,state=self.chat()
        for plan in [{'intent':'clarify','candidates':[{'field':'line','value':'NONEXISTENT'}]},
                     {'intent':'overview','sql':'DROP TABLE daily_production'},
                     {'intent':'overview','week':True}]:
            with self.assertRaises(QueryError):self.planned(chat,state,'合成問題',plan)
        self.assertEqual(self.db.analyze({})['total_qty'],100)

    def test_multi_year_and_spec_still_require_exact_conditions(self):
        self.write_rows([('2027-08-10','2027來源','DEMO-A','P','S1','L1','白',5,5,5)])
        chat,state=self.chat()
        reply=self.planned(chat,state,'八月DEMO-A的量',{'intent':'customer','customer':'DEMO-A','month':8})
        self.assertEqual([c['value'] for c in reply['choices']],[2026,2027])
        chat.ask(state,choice=reply['choices'][0])
        self.assertEqual(chat.ask(state,confirm=True)['result']['total_qty'],60)
        reply=self.planned(chat,state,'2026八月P型號',{'intent':'overview','year':2026,'month':8,'model':'P'})
        self.assertEqual({x['value'] for x in reply['choices']},{'S1','S2'})

    def test_free_text_clarification_and_followup_go_back_to_llm(self):
        chat,state=self.chat()
        self.planned(chat,state,'DEMO-A的量',{'intent':'clarify','query_intent':'customer','customer':'DEMO-A','clarification':'請問查哪一個月份？'})
        preview=chat.ask(state,'就是八月呀')
        self.assertIn('pending',preview['preview'])
        self.assertIn('請問查哪一個月份',preview['preview']['pending']['clarification'])
        with patch('production_llm.chat.remote_plan',return_value={'intent':'customer','customer':'DEMO-A','month':8}):
            chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
        self.assertEqual(chat.ask(state,confirm=True)['result']['total_qty'],60)
        reply=self.planned(chat,state,'九月呢',{'intent':'customer','customer':'DEMO-A','year':2026,'month':9})
        self.assertEqual(reply['result']['total_qty'],0)

    def test_outbound_nonce_review_and_no_double_call(self):
        chat,state=self.chat();preview=chat.ask(state,'W33量')
        with patch('production_llm.chat.remote_plan',return_value={'intent':'overview','week':33}) as model:
            with self.assertRaises(QueryError):chat.ask(state,send=True,outbound_id=preview['outbound_id'])
            with self.assertRaises(QueryError):chat.ask(state,send=True,reviewed=True,outbound_id='wrong')
            model.assert_not_called()
            chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
            with self.assertRaises(QueryError):chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
            self.assertEqual(model.call_count,1)

    def test_history_bounded_and_versions_invalidate_pending(self):
        chat,state=self.chat()
        for _ in range(6):self.planned(chat,state,'W33完成量',{'intent':'overview','week':33})
        self.assertEqual(len(state['history']),4)
        self.assertNotIn('total_qty',json.dumps(state['history']))
        preview=chat.ask(state,'九月呢')
        self.write_rows([('2027-01-01','2027-W01','DEMO-A','P','S1','L1','白',5,5,5)])
        with self.assertRaises(QueryError):chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
        self.assertEqual(state['history'],[])

    def test_settings_change_invalidates_pending_and_during_request(self):
        chat,state=self.chat();preview=chat.ask(state,'八月量')
        config=chat.models.public()['profiles'][0]
        chat.models.save({**{k:config[k] for k in ['id','provider','label','model','endpoint']},'label':'new'})
        with self.assertRaises(QueryError):chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])
        preview=chat.ask(state,'八月量')
        def change(*args):
            chat.models.revision='changed-during-request'
            return {'intent':'overview','month':8}
        with patch('production_llm.chat.remote_plan',side_effect=change):
            with self.assertRaises(QueryError):chat.ask(state,send=True,reviewed=True,outbound_id=preview['outbound_id'])

    def test_no_model_never_falls_back_to_keyword_rules(self):
        chat=ChatService(self.db,ModelStore(Path(self.tmp.name)/'empty.json',vault=TestVault()))
        with self.assertRaises(QueryError):chat.ask({},'W33生產多少')

    def test_iso_boundary_and_invalid_week(self):
        q=resolve_plan(self.db,{'intent':'overview','year':2026,'week':1},self.db.metadata())
        self.assertEqual((q['start'],q['end']),('2025-12-29','2026-01-04'))
        with self.assertRaises(QueryError):resolve_plan(self.db,{'intent':'overview','year':2025,'week':53},self.db.metadata())


class PrivacyTests(DataCase):
    def test_known_and_user_supplied_redactions_preserve_language(self):
        meta=self.db.metadata()
        prepared=prepare_plan('麻煩撈撈DEMO-A跟德模阿的資料；客戶新名稱ABCXYZ',[],meta,
            [{'text':'德模阿','customer':'DEMO-A'},{'text':'ABCXYZ'}])
        wire=prepared['content']
        self.assertNotIn('DEMO-A',wire);self.assertNotIn('德模阿',wire);self.assertNotIn('ABCXYZ',wire)
        self.assertIn('麻煩撈撈',wire)
        alias=prepared['payload']['catalog']['customers'][0]
        self.assertEqual(prepared['mask'].restore(alias),'DEMO-A')
        self.assertNotIn('qty',prepared['payload'])

    def test_prior_redactions_retained_in_reviewed_context(self):
        p=prepare_plan('九月呢',[{'question':'德模阿的量','plan':{'customer':'DEMO-A'},'private_terms':[{'text':'德模阿','customer':'DEMO-A'}]}],self.db.metadata())
        self.assertNotIn('德模阿',p['content']);self.assertNotIn('DEMO-A',p['content'])

    def test_mask_never_creates_permanent_alias_or_accepts_fake_customer(self):
        with self.assertRaises(QueryError):CustomerMask(['DEMO-A'],[{'text':'typo','customer':'FAKE'}])
        with self.assertRaises(QueryError):prepare_plan('x',[],self.db.metadata(),{'text':'bad'})
        with self.assertRaises(QueryError):CustomerMask(['DEMO-A'],[{'text':'a','customer':[]}])

    def test_provider_tool_transports_and_no_quantity_payload(self):
        for protocol,provider in [('anthropic','anthropic'),('responses','openai'),('chat_completions','deepseek')]:
            config={'protocol':protocol,'provider':provider,'endpoint':PROVIDERS[provider]['endpoints'][0],'model':'configured-model','api_key':'synthetic-test-key'}
            def fake(endpoint,headers,body):
                wire=json.dumps(body,ensure_ascii=False)
                self.assertNotIn('DEMO-A',wire);self.assertNotIn('total_qty',wire)
                if protocol=='anthropic':
                    self.assertEqual(body['tool_choice'],{'type':'auto'})
                    return {'content':[{'type':'thinking'},{'type':'tool_use','name':'plan_query','input':{'intent':'overview','week':33}}]}
                if protocol=='responses':
                    self.assertFalse(body['store'])
                    return {'status':'completed','output':[{'type':'reasoning'},{'type':'function_call','name':'plan_query','arguments':'{"intent":"overview","week":33}'}]}
                self.assertEqual(body['tool_choice'],'auto')
                return {'choices':[{'message':{'tool_calls':[{'function':{'name':'plan_query','arguments':'{"intent":"overview","week":33}'}}]}}]}
            with patch('production_llm.llm.request_json',side_effect=fake):
                self.assertEqual(remote_plan(config,prepare_plan('W33的量',[],self.db.metadata()))['week'],33)

    def test_invalid_or_extra_tools_are_not_executed(self):
        config={'protocol':'anthropic','endpoint':PROVIDERS['anthropic']['endpoints'][0],'model':'configured','api_key':'synthetic-test-key'}
        for response in [{},{'content':[{'type':'tool_use','name':'execute_sql','input':{}}]}, {'content':[{'type':'tool_use','name':'plan_query','input':{}},{'type':'tool_use','name':'plan_query','input':{}}]}]:
            with patch('production_llm.llm.request_json',return_value=response):
                with self.assertRaises(QueryError):remote_plan(config,prepare_plan('x',[],self.db.metadata()))


class SettingsTests(DataCase):
    def test_secret_write_only_encrypted_and_edit_keeps_key(self):
        path=Path(self.tmp.name)/'models.json';store=configured_store(path)
        public=store.public();profile=public['profiles'][0]
        self.assertNotIn('synthetic-test-key',json.dumps(public))
        self.assertNotIn('synthetic-test-key',path.read_text(encoding='utf-8'))
        self.assertNotIn('key_blob',json.dumps(public))
        store.save({**{k:profile[k] for k in ['id','provider','label','model','endpoint']},'label':'更名'})
        self.assertEqual(store.get(profile['id'])['api_key'],'synthetic-test-key')
        restored=ModelStore(path,vault=TestVault())
        self.assertEqual(restored.get()['api_key'],'synthetic-test-key')
        store.delete(profile['id']);self.assertEqual(store.public()['profiles'],[])

    def test_provider_or_region_change_needs_new_key_and_endpoints_fixed(self):
        store=configured_store(Path(self.tmp.name)/'models.json');p=store.public()['profiles'][0]
        with self.assertRaises(QueryError):store.save({'id':p['id'],'provider':'openai','label':'x','model':'x'})
        with self.assertRaises(QueryError):store.save({'provider':'anthropic','label':'x','model':'x','endpoint':'https://attacker.invalid/messages','api_key':'synthetic'})
        for bad in [{'id':[]},{'provider':[]},{'provider':'openai','label':7}]:
            with self.assertRaises(QueryError):store.save(bad)

    def test_memory_only_non_windows_does_not_serialize_key(self):
        vault=TestVault();vault.persistent=False
        path=Path(self.tmp.name)/'models.json';store=ModelStore(path,vault=vault)
        store.save({'provider':'openai','label':'x','model':'configured','api_key':'synthetic-memory-key'})
        self.assertNotIn('synthetic-memory-key',path.read_text(encoding='utf-8'))
        self.assertTrue(store.public()['profiles'][0]['enabled'])
        restored=ModelStore(path,vault=vault)
        self.assertFalse(restored.public()['profiles'][0]['enabled'])

    def test_discovery_draft_is_not_persisted_and_probe_contains_no_db(self):
        store=ModelStore(Path(self.tmp.name)/'models.json',vault=TestVault())
        config=store.discovery_config({'provider':'openai','endpoint':PROVIDERS['openai']['endpoints'][0],'api_key':'synthetic-discovery'})
        self.assertFalse(store.path.exists())
        with patch('production_llm.llm.request_json',return_value={'data':[{'id':'model-A'},{'id':'model-B'}]}):
            self.assertEqual(list_provider_models(config)['models'],['model-A','model-B'])
        config['protocol']='anthropic'
        def fake(endpoint,headers,body):
            wire=json.dumps(body)
            self.assertNotIn('DEMO',wire);self.assertNotIn('catalog',wire);self.assertNotIn('history',wire)
            return {'content':[{'type':'tool_use','name':'connection_probe','input':{'ok':True}}]}
        with patch('production_llm.llm.request_json',side_effect=fake):self.assertEqual(connection_probe(config)['status'],'ok')

    def test_alibaba_thinking_option_and_clear_key(self):
        store=ModelStore(Path(self.tmp.name)/'models.json',vault=TestVault())
        result=store.save({'provider':'alibaba','label':'合成Qwen','model':'configured','api_key':'synthetic-key','thinking_mode':'off'})
        config=store.get()
        response={'choices':[{'message':{'tool_calls':[{'function':{'name':'connection_probe','arguments':'{"ok":true}'}}]}}]}
        with patch('production_llm.llm.request_json',return_value=response) as transport:
            connection_probe(config)
            self.assertFalse(transport.call_args.args[2]['enable_thinking'])
        p=result['profiles'][0]
        store.save({**{k:p[k] for k in ['id','provider','label','model','endpoint','thinking_mode']},'clear_key':True})
        self.assertFalse(store.public()['profiles'][0]['has_key'])

    @unittest.skipUnless(os.name=='nt','Windows-only DPAPI')
    def test_actual_dpapi_roundtrip_synthetic_secret(self):
        vault=SecretVault();sealed=vault.protect('synthetic-dpapi-test')
        self.assertNotIn('synthetic-dpapi-test',sealed)
        self.assertEqual(vault.unprotect(sealed),'synthetic-dpapi-test')


class WebTests(DataCase):
    def setUp(self):
        super().setUp()
        self.store=configured_store(Path(self.tmp.name)/'settings.json')
        self.app=create_app(self.path,models=self.store,testing=True)
        self.client=self.app.test_client()
        html=self.client.get('/').get_data(as_text=True)
        self.csrf=re.search(r'name="csrf-token" content="([^"]+)"',html)[1]

    def post(self,url,body):
        return self.client.post(url,json=body,headers={'X-CSRF-Token':self.csrf})

    def test_latest_period_reports_and_historical_july_without_model_key(self):
        self.write_rows([('2026-07-15','synthetic-july','DEMO-A','P','S1','L1','白',7,0,0)])
        app=create_app(self.path,models={},testing=True,settings_path=Path(self.tmp.name)/'no-models.json')
        client=app.test_client()
        html=client.get('/').get_data(as_text=True)
        token=re.search(r'name="csrf-token" content="([^"]+)"',html)[1]
        headers={'X-CSRF-Token':token,'Origin':'null','Sec-Fetch-Site':'same-origin'}
        self.assertEqual(client.get('/api/models',headers=headers).get_json()['models'],[])
        meta=client.get('/api/metadata',headers=headers).get_json()
        self.assertEqual(meta['months'],['2026-07','2026-08'])
        for period,total in [('day',0),('week',100),('month',100),('quarter',107)]:
            filters={k:meta['latest_periods'][period][k] for k in ('start','end')}
            response=client.post('/api/report',json={'filters':filters,'version':meta['source']['sha256']},headers=headers)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.get_json()['result']['total_qty'],total)
        july=client.post('/api/report',json={'filters':{'start':'2026-07-01','end':'2026-07-31'},'version':meta['source']['sha256']},headers=headers)
        self.assertEqual(july.status_code,200)
        self.assertEqual(july.get_json()['result']['total_qty'],7)

    def test_versioned_assets_and_mime_independent_of_windows_associations(self):
        mimetypes.init()
        root=Path(__file__).resolve().parents[1]
        expected={'dashboard.css':'text/css','i18n.js':'text/javascript','dashboard.js':'text/javascript','settings.js':'text/javascript',
                  'brand/company-logo.jpg':'image/jpeg','brand/favicon.jpg':'image/jpeg'}
        for page in ('/','/engineering'):
            html=self.client.get(page).get_data(as_text=True)
            self.assertIn('class="brand-logo"',html)
            self.assertIn('rel="icon" type="image/jpeg"',html)
            self.assertNotIn('class="brand-icon"',html)
            for name in expected:
                version=sha256((root/'static'/name).read_bytes()).hexdigest()[:16]
                self.assertIn('/static/'+name+'?v='+version,html)
        # Reproduce incorrect machine MIME associations without changing the OS.
        with patch.dict(mimetypes.types_map,{'.css':'text/plain','.js':'text/plain','.jpg':'text/plain'}):
            for name,content_type in expected.items():
                with self.client.get('/static/'+name+'?v=old-cache') as response:
                    self.assertEqual(response.status_code,200)
                    self.assertEqual(response.mimetype,content_type)
                    self.assertEqual(response.data,(root/'static'/name).read_bytes())
                    self.assertEqual(response.headers['X-Content-Type-Options'],'nosniff')
                    self.assertEqual(response.headers['Referrer-Policy'],'same-origin')
                    self.assertIn("script-src 'self'",response.headers['Content-Security-Policy'])
        self.assertEqual(self.client.get('/static/missing.js').status_code,404)

    def test_routes_csrf_host_and_origin(self):
        self.assertEqual(self.client.get('/engineering').status_code,200)
        with self.client.get('/static/dashboard.js') as response:
            self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.post('/api/refresh',json={}).status_code,403)
        self.assertEqual(self.client.get('/',headers={'Host':'attacker.invalid'}).status_code,403)
        self.assertEqual(self.client.post('/api/refresh',json={},headers={'Origin':'https://attacker.invalid','X-CSRF-Token':self.csrf}).status_code,403)
        self.assertEqual(self.post('/api/report',{'filters':{'sql':'SELECT *'}}).status_code,400)
        self.assertEqual(self.post('/api/chat',{'question':'W33共生產多少量','model':'unconfigured'}).status_code,400)

    def test_public_assets_do_not_use_private_api_origin_or_session_guard(self):
        for origin in ('null','https://external.invalid','http://localhost:8765'):
            for name,mime in (('dashboard.css','text/css'),('dashboard.js','text/javascript'),('settings.js','text/javascript'),
                              ('brand/company-logo.jpg','image/jpeg'),('brand/favicon.jpg','image/jpeg')):
                for method in ('GET','HEAD'):
                    with self.client.open('/static/'+name,method=method,headers={'Origin':origin}) as response:
                        self.assertEqual(response.status_code,200)
                        self.assertEqual(response.mimetype,mime)
                        self.assertNotIn('Set-Cookie',response.headers)
                        self.assertNotIn('Access-Control-Allow-Origin',response.headers)
                        self.assertEqual(response.headers['X-Content-Type-Options'],'nosniff')
            with self.client.get('/favicon.ico',headers={'Origin':origin}) as response:
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.mimetype,'image/jpeg')
                self.assertEqual(response.data,(Path(__file__).resolve().parents[1]/'static/brand/favicon.jpg').read_bytes())
                self.assertNotIn('Set-Cookie',response.headers)
            for path in ('/api/metadata','/api/settings/models','/api/models','/'):
                self.assertEqual(self.client.get(path,headers={'Origin':origin}).status_code,403)
            self.assertEqual(self.client.post('/api/refresh',json={},headers={'Origin':origin,'X-CSRF-Token':self.csrf}).status_code,403)
        for path in ('/static/dashboard.css','/static/dashboard.js','/favicon.ico'):
            self.assertEqual(self.client.get(path,headers={'Host':'attacker.invalid'}).status_code,403)

    def test_opaque_same_origin_api_requires_existing_session_and_page_token(self):
        headers={'Origin':'null','Sec-Fetch-Site':'same-origin','X-CSRF-Token':self.csrf}
        for path in ('/api/metadata','/api/models','/api/settings/models'):
            self.assertEqual(self.client.get(path,headers=headers).status_code,200)
        report=self.client.post('/api/report',json={'filters':{}},headers=headers)
        self.assertEqual(report.status_code,200)
        self.assertEqual(report.get_json()['result']['total_qty'],100)
        export='/api/export/'+report.get_json()['export_id']+'.xlsx'
        self.assertEqual(self.client.get(export,headers=headers).status_code,200)
        saved=self.client.post('/api/settings/models/save',json={'provider':'deepseek','label':'Synthetic','model':'configured','api_key':'synthetic-only'},headers=headers)
        self.assertEqual(saved.status_code,200)
        self.assertNotIn('synthetic-only',saved.get_data(as_text=True))
        self.assertNotIn('Access-Control-Allow-Origin',saved.headers)

    def test_opaque_api_missing_proof_cannot_create_or_borrow_session(self):
        valid={'Origin':'null','Sec-Fetch-Site':'same-origin','X-CSRF-Token':self.csrf}
        cases=[{k:v for k,v in valid.items() if k!='X-CSRF-Token'},
               {**valid,'X-CSRF-Token':'wrong'}, {**valid,'X-CSRF-Token':'非ASCII'},
               {k:v for k,v in valid.items() if k!='Sec-Fetch-Site'},
               *[{**valid,'Sec-Fetch-Site':site} for site in ('cross-site','same-site','none','unknown')]]
        for headers in cases:
            for method,path,kwargs in [('GET','/api/metadata',{}),('POST','/api/report',{'json':{'filters':{}}})]:
                response=self.client.open(path,method=method,headers=headers,**kwargs)
                self.assertEqual(response.status_code,403)
                self.assertEqual(response.get_json()['code'],'origin_rejected')
                self.assertNotIn('Set-Cookie',response.headers)
        stranger=self.app.test_client()
        self.assertEqual(stranger.get('/api/metadata',headers=valid).status_code,403)
        stranger.get('/')
        self.assertEqual(stranger.get('/api/metadata',headers=valid).status_code,403)
        sid=self.client.get_cookie('production_sid').value
        self.app.extensions['production_sessions'][sid]['touched']=time.monotonic()-3601
        self.assertEqual(self.client.get('/api/metadata',headers=valid).status_code,403)

    def test_explicit_foreign_origin_is_not_overridden_by_page_token(self):
        headers={'Origin':'https://foreign.invalid/private?secret=do-not-echo',
                 'Sec-Fetch-Site':'same-origin','X-CSRF-Token':self.csrf}
        for path in ('/api/metadata','/api/settings/models','/'):
            response=self.client.get(path,headers=headers)
            self.assertEqual(response.status_code,403)
            self.assertNotIn('do-not-echo',response.get_data(as_text=True))
            self.assertNotIn(self.csrf,response.get_data(as_text=True))
        self.assertEqual(self.client.post('/api/report',json={'filters':{}},headers=headers).status_code,403)

    def test_actual_chrome_origin_omits_port_with_same_origin_metadata(self):
        # Captured browser request: Origin=http://127.0.0.1, Host=:8765.
        base='http://127.0.0.1:8765'
        client=self.app.test_client()
        html=client.get('/',base_url=base).get_data(as_text=True)
        token=re.search(r'name="csrf-token" content="([^"]+)"',html)[1]
        headers={'Origin':'http://127.0.0.1','Sec-Fetch-Site':'same-origin','X-CSRF-Token':token}
        for path in ('/api/metadata','/api/models','/api/settings/models'):
            self.assertEqual(client.get(path,base_url=base,headers=headers).status_code,200)
        report=client.post('/api/report',base_url=base,json={'filters':{}},headers=headers)
        self.assertEqual(report.status_code,200)
        self.assertEqual(report.get_json()['result']['total_qty'],100)
        export='/api/export/'+report.get_json()['export_id']+'.xlsx'
        self.assertEqual(client.get(export,base_url=base,headers=headers).status_code,200)
        for changes in ({'X-CSRF-Token':'wrong'},{'X-CSRF-Token':''},
                        {'Sec-Fetch-Site':'cross-site'},{'Sec-Fetch-Site':'same-site'},
                        {'Sec-Fetch-Site':''},{'Origin':'http://127.0.0.1:80'},
                        {'Origin':'http://127.0.0.1:8766'},{'Origin':'http://localhost'},
                        {'Origin':'https://127.0.0.1'},{'Origin':'http://external.invalid'},
                        {'Origin':'http://127.0.0.1/'},{'Origin':'http://127.0.0.1?x=1'}):
            for method,path,kwargs in [('GET','/api/metadata',{}),('POST','/api/report',{'json':{'filters':{}}})]:
                response=client.open(path,method=method,base_url=base,headers={**headers,**changes},**kwargs)
                self.assertEqual(response.status_code,403,changes)
        stranger=self.app.test_client()
        self.assertEqual(stranger.get('/api/metadata',base_url=base,headers=headers).status_code,403)

    def test_report_excel_snapshot_consistency_and_isolation(self):
        reply=self.post('/api/report',{'filters':{'customer':'DEMO-A'}}).get_json()
        url='/api/export/'+reply['export_id']+'.xlsx'
        data=self.client.get(url)
        self.assertEqual(data.status_code,200)
        wb=load_workbook(BytesIO(data.data))
        self.assertEqual(wb['查詢與來源']['B6'].value,60)
        self.assertEqual(sum(row[2] for row in list(wb['型號與規格'].values)[1:]),60)
        second=self.app.test_client();second.get('/')
        self.assertEqual(second.get(url).status_code,400)
        self.write_rows([('2027-01-01','2027-W01','DEMO-A','P','S1','L1','白',5,5,5)])
        self.assertEqual(self.client.get(url).status_code,400)
        self.assertEqual(self.post('/api/refresh',{}).status_code,200)
        self.assertEqual(self.client.get(url).status_code,400)

    def test_formula_like_customer_is_literal_in_excel(self):
        self.write_rows([('2026-08-15','八月來源第二週','=SUM(1,2)','P','S1','L1','白',5,5,5)])
        reply=self.post('/api/report',{'filters':{}}).get_json()
        wb=load_workbook(BytesIO(self.client.get('/api/export/'+reply['export_id']+'.xlsx').data))
        cells=[c for row in wb['客戶'] for c in row if c.value=='=SUM(1,2)']
        self.assertEqual(cells[0].data_type,'s')

    def test_chat_reset_and_no_response_data_in_cookie(self):
        reply=self.post('/api/chat',{'question':'八月份DEMO-A客戶生產多少量'}).get_json()
        self.assertEqual(reply['status'],'outbound')
        self.assertNotIn('DEMO',self.client.get_cookie('production_sid').value)
        self.assertEqual(self.post('/api/chat/reset',{}).status_code,200)
        states=list(self.app.extensions['production_sessions'].values())
        self.assertEqual(states[0]['history'],[])


    def test_settings_api_never_returns_key_and_checks_csrf(self):
        public=self.client.get('/api/settings/models').get_json()
        self.assertNotIn('synthetic-test-key',json.dumps(public))
        self.assertEqual(self.client.post('/api/settings/models/save',json={}).status_code,403)
        reply=self.post('/api/settings/models/save',{'provider':'openai','label':'OpenAI synthetic','model':'configured','api_key':'synthetic-openai-key','is_default':True})
        self.assertEqual(reply.status_code,200)
        self.assertNotIn('synthetic-openai-key',reply.get_data(as_text=True))
        profile=next(p for p in reply.get_json()['profiles'] if p['provider']=='openai')
        self.assertEqual(self.client.get('/api/models').get_json()['default_id'],profile['id'])
        self.assertEqual(self.post('/api/settings/models/delete',{'id':profile['id']}).status_code,200)

    def test_chat_preview_requires_explicit_review_before_network(self):
        with patch('production_llm.chat.remote_plan',return_value={'intent':'overview','month':8}) as model:
            reply=self.post('/api/chat',{'question':'八月的量'}).get_json()
            model.assert_not_called()
            self.assertEqual(reply['status'],'outbound')
            denied=self.post('/api/chat',{'send':True,'outbound_id':reply['outbound_id']})
            self.assertEqual(denied.status_code,400);model.assert_not_called()
            reply=self.post('/api/chat',{'send':True,'outbound_id':reply['outbound_id'],'reviewed':True}).get_json()
            self.assertEqual(reply['status'],'confirm')
            self.assertEqual(self.post('/api/chat',{'confirm':True}).get_json()['result']['total_qty'],100)

    def test_settings_probe_and_discovery_do_not_read_source(self):
        profile=self.store.public()['profiles'][0]
        with patch.object(self.app.extensions['production_db'],'metadata',side_effect=AssertionError('DB must not be accessed')):
            with patch('production_llm.web.test_connection',return_value={'status':'ok'}):
                self.assertEqual(self.post('/api/settings/models/test',{'id':profile['id']}).status_code,200)
            with patch('production_llm.web.list_provider_models',return_value={'models':['synthetic']}):
                self.assertEqual(self.post('/api/settings/models/list',{'provider':'openai','endpoint':PROVIDERS['openai']['endpoints'][0],'api_key':'synthetic-draft'}).status_code,200)


if __name__=='__main__':unittest.main()
