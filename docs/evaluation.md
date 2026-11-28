# 驗收

執行 `.venv/Scripts/python.exe -m unittest discover -s tests -v`；只用合成SQLite。

語意解析以mock provider測試條件契約，不宣稱已測真實LLM的中文理解準確率。測試：口語／含舊攔截詞仍進外送預覽、預覽不先呼叫模型、四類工具守恆、錯字候選需選擇／確認、虛構名稱與SQL拒絕、澄清上下文／追問、四組上限、多年與規格、ISO跨年、nonce防重送、來源／設定revision失效。

設定測試：CRUD／預設／清除Key、金鑰不回傳、不明文落盤、編輯保留Key、供應商／地區變更需新Key、固定端點、非Windows記憶體保存、草稿清單不保存、測試連線無公司上下文。Windows DPAPI以合成secret實際加解密。三種工具協定mock：Claude、OpenAI Responses、相容Chat Completions，另測阿里雲思考選項。

保留數量與分組守恆、模板零量、負／空值、精確產品、唯讀hash不變、WAL／版本競態、CSRF／Host／Origin、Excel一致性／公式安全／下載隔離等回歸測試。

瀏覽器以合成DB、合成Key、mock transport檢查設定面板、清單、儲存後Key空白、測試連線、模型選單、外送預覽、額外客戶遮罩、錯字候選、條件確認及查詢結果。真實供應商的Key／帳號／模型須使用者設定後另測。
