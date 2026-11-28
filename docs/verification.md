# 公司Logo與Favicon（2026-10-26）

- 使用者提供的兩張JPG原樣複製，來源與static/brand檔案hash各自一致，未重繪／轉檔。頁首改公司Logo；分頁rel=icon採Website Icon，favicon.ico也回200 image/jpeg。兩圖使用內容版本碼，保留原公開資源Host／CSP／nosniff規則。
- 53項Python與5項Node通過；既有靜態資源測試擴充兩圖：兩頁正確引用、錯誤Windows JPEG MIME關聯下仍正確、位元組一致；外部／null Origin的公開資源不建立session，非本機Host仍拒絕。
- 合成瀏覽器：Logo原始475×127、桌面顯示190×51，390px下160×約42.77，保留比例；兩頁報表正常、無整頁水平溢出、無已觀察到的JS錯誤／警告。瀏覽器可解碼Favicon的98×127原圖；未宣稱已控制使用者實際Chrome的分頁快取。預覽outputs/company-logo-preview.jpg為合成報表。
- 已重啟8765標準服務並核對build 2026.10.26-brand-1、管理／工程頁、兩圖與favicon.ico的HTTP內容／JPEG MIME、metadata與實際最新週查詢皆正常。沒有呼叫外部模型或修改來源／金鑰設定，臨時QA服務驗證後停止。

# 四類查詢HTML文件（2026-10-26）

- 獨立離線HTML：系統架構、通用順序、四個原始問題各14步表格、遮罩payload、示意plan、精確filters、固定SQL、逐列計入／排除、分組與範本回覆。全部6列合成資料，本頁無fetch／外部資源／DB或模型呼叫。
- 合成SQLite透過實際resolve_plan／normalize／analyze核對四例總量與各計數，以及七類分組守恆；外送例確認精確客戶不出現在prepare_plan內容。HTML錨點與唯一ID、JS語法通過。
- 測試瀏覽器確認四例各14步且總量450／330／370／340、逐步切換、鍵盤分頁、全部展開；正常畫面無整頁水平溢出，未觀察到JS錯誤／警告。提供列印全四例的CSS與window.print按鈕，未實際匯出PDF或逐頁印刷驗收。預覽截圖outputs/query-flow-table-preview.jpg（合成資料）。
- 文件與應用分離；正式8765、來源DB與金鑰設定無變更，臨時預覽服務驗證後停止。

# 架構與雙手冊核對（2026-10-26）

- 依chat、llm、analytics、core、web、settings與前端逐段核對，產出完整架構與流程圖、操作員使用手冊、RD技術手冊；共7個Mermaid區塊。檢查Markdown檔案連結與圍欄成對；未宣稱已在Notion實際匯入或驗證所有渲染器。
- 合成範例確認：精確客戶在payload中代碼化、未知簡稱仍可能保留、補精確映射後遮罩、客戶代碼還原、只遮罩不等於客戶映射，以及2026-W30為07-20～07-26。沒有讀取真實客戶列、金鑰或呼叫外部模型。
- 重跑53項Python與5項Node測試通過。另以獨立合成探測確認既有無效日期邊界：metadata排除無效日期值，但落進SQL字串區間的髒日期可造成analyze失敗；已明列RD手冊、資料字典與待確認事項，未修改執行程式／來源資料。53項測試通過不代表此邊界已修復。
- 文件明確區分強制schema／SQL檢查與LLM語意提示；不宣稱訂單量已有資料／強制指標閘、客戶名稱全面DLP、RAG／reranker或第二個LLM裁判已實作。

# 完整運作複驗（2026-10-26）

- 已補完前次額度中斷的實際服務驗證。8765 build為2026.10.25-i18n-1，管理／工程頁、指定品牌／標題、三語選項與四個版本靜態檔正常；CSS／JS MIME正確。
- 實際DB metadata、最新天／週／月／季與歷史七月報表皆200。以來源mode=ro、query_only連線執行固定參數化SUM(qty)比對，每種報表總量及七種分組守恆；七月Excel的總量與七種彙總工作表亦一致。只回報驗證狀態，未輸出原始列；來源SHA-256前後相同。
- 重播先前缺port的Origin＋同源Fetch Metadata＋有效頁面token成功；外部Origin仍403。未變更安全規則、來源或使用者模型設定。
- 重跑53項Python與5項Node測試通過，三個JS語法檢查通過。發現venv中MarkupSafe 3.0.4帶cp314標記而Python為3.12；以相同版本的cp312-win_arm64套件重新安裝後，53項Python再次通過，pip check顯示No broken requirements found。無新增dependency、未修改全域環境。標準8765服務已重啟載入相容套件。
- 真實Claude／其他供應商帳號、額度與付費連線未測；LLM工具協定、語意流程及設定連線測試僅以合成資料／mock transport驗證。沒有將真實公司資料送外部服務。三語瀏覽器流程沿用下節已完成紀錄，此輪未重新操作使用者Chrome。

# 品牌與三語介面驗證（2026-10-25）

- 53 項 Python 合成 unittest、5 項 Node i18n 測試及三個 JavaScript 語法檢查通過；無新增 production dependency。Node 測試包含語言 allowlist、storage 受阻、動態日期／數字、資料字串不誤譯及文字更新保留輸入節點。
- 合成瀏覽器確認指定品牌、原標語移除，主標在 1280px 視窗為 25.6px；右上角提供三語。管理／工程頁與刷新沿用語言偏好，報表總量及歷史篩選不因切換改變。
- 特別加入與 UI 欄名完全相同的合成客戶／型號／規格，確認英文欄名下原始中文資料仍保持原文；使用者自訂模型顯示名稱同樣保留。模型設定內切換語言不重建表單，草稿與輸入節點保留。
- 測試 API middleware 重播先前實際 Chrome 的缺少 port Origin，並使用瀏覽器實際同源 Fetch Metadata 與頁面 token，正常載入報表。一般流程未觀察到 JS 錯誤。使用合成 Key，未呼叫付費模型、連線測試或外部翻譯 API。
- 合成畫面預覽：outputs/production-ui-zhHant.jpg。Excel 仍維持既有中文欄名；自由聊天及未收錄診斷不翻譯。此輪瀏覽器驗證使用測試瀏覽器，沒有宣稱已操作使用者原 Chrome。
- 實際8765已重啟，HTTP確認新版build 2026.10.25-i18n-1、品牌、刪除標語及三語選項。最後DB API重播尚未完成：驗證腳本起初誤將有效text/javascript排除，調整驗證器後，重跑遭自動審核額度上限阻擋，並非應用測試失敗；此輪不宣稱實際DB API已驗證完成。標準服務仍運作，合成QA服務已停止。

# Phase 2 驗證（2026-10-25）

- 44 項合成 unittest 全部通過；Python compileall、dashboard.js／settings.js 的 node --check、pip check 通過。沒有新增 production dependency。
- 語意解析僅以 mock provider 驗證契約與狀態：取消關鍵字攔截／詞彙投影、四類工具、澄清上下文、錯字候選需選擇、精確條件確認、四組記憶、nonce防重送、來源／模型設定版本失效。不宣稱真實模型已達指定正確率。
- 設定 CRUD／預設模型、Key只寫不讀、加密保存／編輯保留／清除、固定端點、跨供應商／地區禁止沿用舊Key、非Windows僅記憶體、草稿Key取模型清單不落盤、連線測試不讀DB與不傳公司上下文均有測試。
- Windows DPAPI以合成secret實際加密／解密通過；其餘設定測試以測試專用vault隔離，不把測試vault用於應用。
- Claude auto工具、OpenAI Responses與相容Chat Completions以mock transport驗證；阿里雲off思考模式會送enable_thinking=false。未使用真實供應商Key、帳號或公司資料驗證連線／計費／語意品質。
- 瀏覽器：合成DB、合成Key、所有網路模型呼叫mock。驗證新增設定、Key欄保存後為空、讀模型清單、測試工具呼叫、側欄模型更新、外送預覽、對話內字詞遮罩重建、Ll錯字候選→精確產線選擇→條件確認→SQL結果；模擬連線成功不代表真實帳號測試。
- 桌面1280px與390px窄螢幕模型設定面板可操作，觀察無JS錯誤／警告。預覽截圖在outputs/model-settings-preview.jpg，內容僅合成設定。未在真實DB上做寫入／覆蓋／破壞性測試。
- 本機真實來源服務更新後仍綁127.0.0.1。首次未設定模型時，報表可用，聊天引導設定，不回退Python規則。使用者需在面板輸入實際Key與帳號可用ID後自行按測試連線。

官方API參考：

- [OpenAI Responses 工具呼叫](https://developers.openai.com/api/docs/guides/function-calling)：Responses函式工具與參數回應。
- [Claude Sonnet 5.5 變更](https://platform.claude.com/docs/en/models/sonnet-5-5/whats-new-sonnet-5-5)：auto工具相容，不再假設強制工具可用。
- [阿里雲端點](https://help.aliyun.com/en/model-studio/base-url)、[思考模式](https://www.alibabacloud.com/help/en/model-studio/deep-thinking)：區域Key／端點與非串流模型限制。
- [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)：工具呼叫結構。

以下保留Phase 1歷史驗證，描述當時版本；目前以本節與README為準。

---

# 本次驗證

驗證日期：2026-10-24～25。執行環境 Python 3.14 / Windows ARM64；程式目標 Python 3.11+，未逐版驗證。

- 32 項合成 unittest 通過；涵蓋既有核心與新 Flask／AI／匯出流程，細項見 evaluation.md。
- Python compileall、JavaScript node --check 通過；pip check 無破損依賴。
- 已安裝 Flask 3.1.3、openpyxl 3.1.5、Waitress 3.0.2 到專案 .venv；未修改全域 production 套件。
- 真實 DB 僅 mode=ro 本機彙總：2026-06-22～2026-08-30、9個來源週別、679728列；八月來源涵蓋28/31天。產品與客戶分組加總守恆，驗證前後SHA-256相同。不在文件記錄原始列、名稱或完成數量，不做外部模型呼叫。
- 真實快照 metadata 與八月報表冷讀合計約7.66秒（單次觀測，不作效能保證）。不改來源索引；後續大量同時使用需再評估版本化快照與查詢效能。
- 合成瀏覽器驗證：1440px桌面側欄展開與內容重新排版、收合、W33問答與客戶／產品表、週別篩選、更新DB、工程分析門檻與產線無正量日期；390px可操作對話。瀏覽器無已觀察到的JS警告／錯誤。
- PNG已經由瀏覽器下載並視覺檢查；含條件、件數、圖表與來源SHA-256，長條圖前12名。XLSX在Flask整合測試中重新讀取、核對總量與多工作表，並驗證公式字串為純文字、跨瀏覽器隔離與來源更新失效。
- Claude與Chat Completions相容工具協定採mock transport驗證，包括客戶遮罩與未知文字投影。尚未設定使用者真實key／模型ID，未驗證帳號連線、帳務、速率或各供應商相容性。
- 來源覆蓋競態與WAL拒絕以合成測試驗證；未對真實DB執行覆蓋或破壞性測試。重複匯入與填報完整性仍需業務對帳。
- 本機服務使用Waitress、無登入、無debug、無CDN。RAG、訂單、預測與排程不在本次範圍。未建立Git commit（此目錄沒有Git repository）。

## 官方介面參考

- [Claude Messages API](https://platform.claude.com/docs/en/api/messages/create)：模型、messages、tools、tool_choice與回應工具區塊。
- [Claude 工具定義](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)：input_schema與工具名稱。
- [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)：相容adapter的function工具與tool_choice；不宣稱所有模型或供應商都相容。
- [Flask Waitress部署](https://flask.palletsprojects.com/en/stable/deploying/waitress/)：Windows WSGI服務。

# 最新 Dashboard 與初始化驗證（2026-10-25）

後續實際驗收：原Chrome仍失敗後，從暫時本機診斷取得 Origin=http://127.0.0.1（省略port），Host=127.0.0.1:8765、Fetch-Site=same-origin；這與先前模擬null不同。新增同主機／scheme省略port＋同源Fetch Metadata＋有效頁面token的受控例外與回歸；53項合成測試通過。清理重複專案程序並確認8765的X-Production-Build為2026.10.25-origin-port-1後，以該實際標頭對真實來源重播：metadata／模型設定、最新天／週／月／季、七月、Excel下載皆200；分組守恆、Excel總量一致、來源hash不變。使用者已明確確認實際Chrome顯示數字與圖表。Windows操作工具因無法辨識瀏覽器URL而中止，未將其描述為實際操作成功；暫時診斷服務已停止，標準runner運作中。

- Python 3.12.7 / Windows ARM64；52項合成 unittest、兩個 JavaScript 語法檢查與 Python compileall 通過。
- 合成測試涵蓋 ISO 跨年週、閏年二月、Q4、月份缺口／無效日期、來源最後一天零量、來源更新後最新期間重算；無模型 Key 下最新天／週／月／季與歷史七月 API 查詢。
- 瀏覽器測試服務只用合成 DB、空模型設定，在測試 middleware 將 API Origin 改為 null，實際同源 Fetch Metadata 與頁面 token 通過受控相容驗證；不改 production runner、不呼叫外部模型。
- 管理與工程頁自動最新週，最新天／月／季直接載入；歷史查詢有資料與無資料皆無 null.source；歷史模式按更新DB會回最新週；Excel／PNG下載成功。
- 注入一次 metadata 503：查詢與最新期間均停用、顯示讀取失敗及重試；按重試後自動恢復最新週。注入模型清單503：DB／報表仍正常。一般流程無已觀察到的JS錯誤／警告；預期注入故障不視為一般流程。
- 真實指定 DB 僅唯讀驗證：月份為2026-06／07／08，最新日期2026-08-30、最新ISO週2026-W35；七月彙總查詢成功且分組加總守恆，來源涵蓋26／31天；驗證前後來源hash相同，不輸出原始資料列或呼叫外部API。
- 合成截圖：outputs/latest-dashboard-preview.jpg。尚需使用者重啟其8765服務後驗收Chrome；本機Waitress沒有自動重載，僅重新整理瀏覽器不足以載入後端修改。
