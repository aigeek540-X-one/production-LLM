# 架構

完整現行文件（2026-10-26）：[完整架構與流程圖](完整架構與流程圖.md)含7張圖中的主要架構／查詢流程、客戶外送邊界與W30案例；另見[操作員使用手冊](操作員使用手冊.md)、[RD技術手冊](RD技術手冊.md)。以下為摘要。

瀏覽器 → Flask / Waitress（127.0.0.1）→ 受控 Database.analyze → 唯讀SQLite穩定快照。

聊天：完整問題／四組歷史／待澄清條件 → 本機客戶遮罩與對話內字詞映射 → 外送預覽與確認 → LLM plan_query → 後端型別／日期／目錄驗證 → 澄清／精確候選 → 使用者確認 → 同一Database.analyze → 本機範本回答、圖表與下載。

移除local_plan、UNSUPPORTED、FOLLOWUP與詞彙白名單投影。語意、錯字與追問交給LLM；schema、日期範圍、名稱存在與產品配對仍是後端責任。沒有模型時提示設定，不回退Regex解析。LLM不能生成任意SQL或公式，不做第二次結果解說呼叫。

ModelStore提供動態設定與金鑰解析；Windows以DPAPI加密保存，非Windows暫存記憶體。公開設定回應只含模型資料與has_key。修改／移除設定會變更revision，失效舊預覽／待確認條件。模型端點由供應商固定白名單選擇，不接受任意URL。

設定UI可新增／編輯／移除／指定預設、取得模型清單、測試連線。清單可用尚未保存的草稿Key查詢；測試只送固定文字，沒有DB上下文。OpenAI Responses、Claude Messages(auto)、阿里雲／DeepSeek Chat Completions(auto)。不同模型的工具／思考／串流支援仍需測試。

metadata依來源hash快取；查詢與匯出每次驗證版本。數字／群組／下載共用同一結果。工作階段四組完成問答＋一組待處理狀態，舊數字不放模型上下文。預覽nonce一次消耗，防止重複送出多次計費。

核心模組：analytics.py查詢／版本；chat.py狀態／驗證；llm.py遮罩／供應商工具協定；settings.py設定／DPAPI；web.py路由／工作階段；exporting.py匯出。static/settings.js與settings dialog為模型設定介面。
