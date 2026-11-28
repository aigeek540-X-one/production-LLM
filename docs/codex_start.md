# 新 Codex 聊天起始指令

production-LLM為內部實際完成件數報表與受控LLM查詢，不做排程。先讀AGENTS.md、README.md、PLANS.md與docs，合成測試後回報現況。

qty使用者已確認是實際完成量、件；DB唯讀，不修改data/raw，不將原始公司資料貼入開發聊天。Windows本機、免登入、手動快照更新。

聊天已取消Python關鍵字規則與未知詞彙白名單。使用者在網頁模型設定輸入Key／ID；Windows DPAPI加密，前端不回傳Key。OpenAI Responses／Claude Messages／阿里雲與DeepSeek相容介面。預覽與客戶遮罩確認後才呼叫模型，未設定時不回退規則模式。

LLM處理語意／錯字／澄清；後端驗證精確名稱與產品配對，確認後執行固定SQL。數字與範本回覆在本機，不接受任意SQL／公式。最多四組上下文；未識別客戶用字需在外送預覽補遮罩，不宣稱自動匿名。

本次未用真實Key或公司資料呼叫外部API；RAG、訂單、向量／圖資料庫未接入。新增dependency先說明，跨模組先更新PLANS，修改需合成測試與文件。
