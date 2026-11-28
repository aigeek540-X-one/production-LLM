# 查詢契約

同源POST須cookie與X-CSRF-Token；token由首頁meta提供。後端不接受SQL或DB路徑。

- GET /api/metadata：年份／日期／目錄／產品配對／來源指紋。
- GET /api/models：models、default_id；模型含id/provider/label/model/endpoint/enabled/has_key/is_default，不含金鑰。
- GET /api/settings/models：profiles/default_id/providers/key_storage。providers提供固定端點、協定與部分model建議，不代表帳號已開通。
- POST /api/settings/models/save：provider,label,model,endpoint?,api_key?,id?,is_default?,clear_key?,thinking_mode?。Key空字串保留；clear_key清除。thinking_mode=default/off，off僅阿里雲。
- POST /api/settings/models/delete：{id}。
- POST /api/settings/models/test：{id}，固定connection_probe，不傳DB資料；可能產生供應商費用。
- POST /api/settings/models/list：{id}，或{provider,endpoint,api_key?,profile_id?}草稿讀清單；不保存草稿Key。
- POST /api/chat：{question,model?,private_terms?}先回status=outbound、outbound_id與preview，不呼叫模型。private_terms=[{text,customer?}]，customer須為精確DB名稱。
- POST /api/chat：{send:true,outbound_id,reviewed:true}，送出已預覽內容至模型。成功後status=clarify或confirm；虛構工具／候選拒絕。
- POST /api/chat：{choice:先前完整選項物件}處理本機候選；{confirm:true}執行已確認精確條件。ok含同一result、export_id與memory_turns。
- POST /api/chat/reset：清除問答與待處理。
- POST /api/refresh：重讀快照、清除當前對話／下載。
- POST /api/report：{filters:{start,end,customer,line,model,spec,shift,source_week},version?}，共用查詢核心。
- GET /api/export/<id>.xlsx：同一瀏覽器且來源版本未變才可下載。

plan_query只接受意圖、受控篩選／期間、clarification、candidates、query_intent（澄清後目標）、needs_confirmation。LLM不寫SQL；工具有意圖與欄位上限，不是任意統計引擎。

報表結果含實際完成量／件、filters、source、total_qty、品質筆數、種類／客戶／產線數、coverage、各維度群組、signals、warnings、details與details_truncated。群組超過2000整次拒絕；明細最多500並標示。原core.summary保留，舊HTTP /api/summary不再提供。
