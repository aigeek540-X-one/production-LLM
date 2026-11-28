"""LLM semantic plans with local validation and explicit outbound review."""
from __future__ import annotations
import calendar
from datetime import date, timedelta
import secrets
from .analytics import QueryError
from .llm import PLAN_SCHEMA, prepare_plan, remote_plan


def validate_plan(plan):
    if not isinstance(plan,dict) or set(plan)-set(PLAN_SCHEMA['properties']):
        raise QueryError('模型條件含不支援欄位，已拒絕。')
    if plan.get('intent') not in PLAN_SCHEMA['properties']['intent']['enum']:
        raise QueryError('查詢意圖不支援。')
    for key,value in plan.items():
        typ=PLAN_SCHEMA['properties'][key]['type']
        if typ=='string' and (not isinstance(value,str) or len(value)>(500 if key=='clarification' else 300)):
            raise QueryError('查詢文字參數無效。')
        if typ=='integer' and type(value) is not int:raise QueryError('年份／月份／週數必須是整數。')
        if typ=='boolean' and type(value) is not bool:raise QueryError('查詢旗標無效。')
    if 'year' in plan and not 1900<=plan['year']<=2200:raise QueryError('年份超出支援範圍。')
    if 'month' in plan and not 1<=plan['month']<=12:raise QueryError('月份應為1～12。')
    if 'week' in plan and not 1<=plan['week']<=53:raise QueryError('ISO週應為W01～W53。')
    if 'month' in plan and 'week' in plan:raise QueryError('請選擇週別或月份其中一種期間。')
    if any(k in plan for k in ('start','end')) and any(k in plan for k in ('month','week')):
        raise QueryError('日期與週／月條件衝突，請確認期間。')
    if 'candidates' in plan and (not isinstance(plan['candidates'],list) or len(plan['candidates'])>30):
        raise QueryError('模型候選格式無效。')
    if 'query_intent' in plan and plan['query_intent'] not in {'overview','customer','customer_lines','line'}:
        raise QueryError('候選查詢意圖不合法。')


def validate_candidates(candidates,meta):
    result=[]
    for item in candidates:
        if not isinstance(item,dict) or set(item)!={'field','value'}:raise QueryError('模型候選欄位不合法。')
        field,value=item['field'],item['value']
        if not isinstance(field,str) or field not in {'customer','line','model','spec','shift','source_week','year'}:
            raise QueryError('模型候選類別不支援。')
        if field=='year':
            valid=type(value) is int and value in meta['years']
        else:
            if not isinstance(value,str):raise QueryError('模型候選名稱必須為文字。')
            options=meta['catalogs'].get(field)
            if field in {'model','spec'}:options=[p[field] for p in meta['products']]
            valid=value in options
        if not valid:raise QueryError('模型提出的候選不在目前DB目錄，已拒絕；請重新描述。')
        choice={'field':field,'value':value,'label':str(value) or '（空規格）'}
        if choice not in result:result.append(choice)
    return result


def resolve_plan(db, plan, meta):
    validate_plan(plan)
    intent = plan["intent"]
    if intent=="clarify":
        raise QueryError("目前支援期間產品／客戶總量、客戶產品數與量、客戶歷史產線、產線總量。請明確指定其中一種問題。")
    for field, label in (("customer", "客戶"), ("line", "產線")):
        required = (field=="customer" and intent in {"customer","customer_lines"}) or (field=="line" and intent=="line")
        if required and not plan.get(field):
            raise QueryError(f"請選擇要查詢的精確{label}。", [{"field":field,"value":x,"label":x} for x in meta["catalogs"][field]])
    q = {k: plan[k] for k in ("customer","line","model","spec","shift","source_week") if k in plan}
    if plan.get("all_history") and any(k in plan for k in ("start","end","month","week","year")):
        raise QueryError("全部歷史與指定期間衝突，請擇一查詢。")
    if "start" in plan or "end" in plan:
        if "start" not in plan or "end" not in plan:
            raise QueryError("請提供開始與結束日期。")
        q.update(start=plan["start"], end=plan["end"])
    elif "month" in plan or "week" in plan or "year" in plan:
        year = plan.get("year")
        if year is None:
            if len(meta["years"])!=1:
                raise QueryError("資料包含多個年份，請選擇查詢年份。", [{"field":"year","value":y,"label":str(y)} for y in meta["years"]])
            year = meta["years"][0]
            plan["year"] = year
        try:
            if "week" in plan:
                start = date.fromisocalendar(year, plan["week"], 1)
                end = start + timedelta(days=6)
            elif "month" in plan:
                start = date(year, plan["month"], 1)
                end = date(year, plan["month"], calendar.monthrange(year, plan["month"])[1])
            else:
                start, end = date(year,1,1), date(year,12,31)
        except ValueError:
            raise QueryError("該年份不存在此 ISO 週／月份。") from None
        q.update(start=start.isoformat(), end=end.isoformat())
    elif intent in {"line","customer_lines"} or plan.get("all_history"):
        q.update(start=meta["start"], end=meta["end"])
    else:
        raise QueryError("請提供日期區間、年份＋月份或 ISO 週別，例如 2026年8月、2026-W33。")
    return db.normalize(q, meta)


def answer_text(result, intent):
    q = result["filters"]
    scope = "、".join(f"{ {'customer':'客戶','line':'產線','model':'型號','spec':'規格','shift':'班別','source_week':'來源週別'}.get(k,k)}：{v or '（空值）'}" for k,v in q.items() if k not in {"start","end"})
    text = f"{q['start']} ～ {q['end']}" + (f"｜{scope}" if scope else "") + "\n"
    text += f"實際完成量 {result['total_qty']:,} 件；{result['model_count']} 個型號、{result['product_count']} 種型號＋規格、{result['customer_count']} 個客戶、{result['line_count']} 條有正量的產線。"
    if not result["total_qty"]:
        text += "\n查無符合條件的正量紀錄，請確認期間與篩選。"
    if result["warnings"]:
        text += "\n" + "\n".join(result["warnings"])
    return text


class ChatService:
    def __init__(self,db,models):
        self.db,self.models=db,models

    def ask(self,state,question='',model_id=None,choice=None,confirm=False,*,send=False,outbound_id=None,reviewed=False,private_terms=None):
        meta=self.db.metadata()
        version=meta['source']['sha256']
        if state.get('version') and state['version']!=version:
            state.update(history=[],pending=None,version=version)
            raise QueryError('DB已更新，舊條件與外送預覽已清除；請更新DB後重新提問。')
        state['version']=version
        history=state.setdefault('history',[])
        pending=state.get('pending')
        if confirm or choice is not None or send:
            if not pending:raise QueryError('此操作已過期，請重新提問。')
            if pending['revision']!=self.models.revision:
                state['pending']=None
                raise QueryError('模型設定已改變，請重新預覽與提問。')
            model_id=pending['model']
            self.models.get(model_id) # still configured and key available
        if confirm:
            if pending['kind']!='confirm':raise QueryError('沒有待確認的查詢條件。')
            return self._finish(state,pending['plan'],pending['question'],model_id,meta,pending['private_terms'],confirmed=True)
        if choice is not None:
            if pending['kind']!='clarify' or choice not in pending.get('choices',[]):raise QueryError('選項已過期或不合法。')
            plan=dict(pending['plan'])
            plan[choice['field']]=choice['value']
            if plan.get('query_intent'):plan['intent']=plan.pop('query_intent')
            plan.pop('candidates',None)
            plan.pop('clarification',None)
            return self._finish(state,plan,pending['question'],model_id,meta,pending['private_terms'])
        if send:
            if pending['kind']!='outbound' or not reviewed or not secrets.compare_digest(str(outbound_id or ''),pending['nonce']):
                raise QueryError('請先檢查外送預覽與客戶遮罩，再按送至模型。')
            # Consume nonce before network call; duplicate submissions cannot double bill.
            state['pending']=None
            config=self.models.get(model_id)
            plan=remote_plan(config,pending['prepared'])
            if pending['revision']!=self.models.revision:
                raise QueryError('模型請求期間設定已變更，請重新預覽後提問。')
            return self._finish(state,plan,pending['question'],model_id,meta,pending['private_terms'])
        if not isinstance(question,str) or not question.strip() or len(question)>2000:
            raise QueryError('請輸入1～2000字的問題。')
        config=self.models.get(model_id)
        context=pending.get('context') if pending and pending['kind']=='outbound' else pending
        prepared=prepare_plan(question,history,meta,private_terms,context)
        nonce=secrets.token_urlsafe(24)
        state['pending']={'kind':'outbound','nonce':nonce,'prepared':prepared,'question':question,
                          'private_terms':prepared['private_terms'],'model':config['id'],'revision':self.models.revision,'context':context}
        return {'status':'outbound','answer':'送至模型前，請檢查客戶名稱／簡稱是否都已替換成代碼。未登記或拼錯名稱可能未自動遮罩，可在下方加入單次對應。',
                'outbound_id':nonce,'preview':prepared['payload'],'provider':config['provider'],'model_label':config['label'],
                'model_name':config['model'],'endpoint':config['endpoint'],'source':meta['source']}

    def _finish(self,state,plan,question,model_id,meta,private_terms,confirmed=False):
        validate_plan(plan)
        choices=validate_candidates(plan.get('candidates',[]),meta)
        question_text=plan.get('clarification')
        common={'plan':plan,'question':question,'model':model_id,'private_terms':private_terms,'revision':self.models.revision}
        if choices or plan['intent']=='clarify' or question_text:
            text=question_text or '條件尚不明確，請補充期間、客戶、型號／規格或產線。'
            state['pending']={**common,'kind':'clarify','choices':choices,'answer':text}
            return {'status':'clarify','answer':text,'choices':choices,'source':meta['source']}
        try:
            filters=resolve_plan(self.db,plan,meta)
        except QueryError as error:
            state['pending']={**common,'kind':'clarify','choices':error.choices,'answer':str(error)}
            return {'status':'clarify','answer':str(error),'choices':error.choices,'source':meta['source']}
        if not confirmed:
            state['pending']={**common,'kind':'confirm'}
            text='模型已解析條件。請確認期間、客戶與型號／規格，再執行查詢。'
            if plan.get('needs_confirmation'):text='模型提出了可能的語意／名稱更正，請仔細確認下列精確條件。'
            return {'status':'confirm','answer':text,'filters':filters,'source':meta['source']}
        result=self.db.analyze(filters,meta['source']['sha256'])
        state['pending']=None
        history=state.setdefault('history',[])
        history.append({'question':question,'plan':{'intent':plan['intent'],**filters},'private_terms':private_terms})
        del history[:-4]
        return {'status':'ok','answer':answer_text(result,plan['intent']),'result':result,'intent':plan['intent'],
                'memory_turns':len(history),'source':meta['source']}
