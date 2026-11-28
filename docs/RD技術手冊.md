# 三星机电生产资讯：RD技術手冊

文件基準：2026-10-26，目前服務build `2026.10.26-brand-1`。本文件描述現有程式，不代表規劃中的功能已完成；虛構範例不包含真實客戶、資料列或金鑰。

閱讀入口：[完整架構與流程圖](完整架構與流程圖.md)、[操作員使用手冊](操作員使用手冊.md)。資料定義另見 `data_dictionary.md`、`metric_definitions.md`；安全邊界見 `security.md`；測試紀錄見 `verification.md`。

## 1. 需求與技術邊界

- Windows本機、Python 3.11+、Flask／Waitress，預設127.0.0.1:8765。
- 來源為手動替換的SQLite完整快照；不修改來源、不產生排程、不提供任意SQL代理。
- 結構化查詢以SQL為主；LLM只解析自然語言條件，不計算完成數字。
- 沒有RAG文件檢索、向量DB、Graph DB、本機模型、自動模型路由、reranker、第二次模型解說或多代理工作流。
- 無應用登入，工作階段只隔離暫時聊天／下載；此版本不是企業內網多使用者權限系統。
- 使用者已確認qty是實際完成量，單位件；負值語意仍待確認，因此目前只計正值。

## 2. 程式與責任對照

| 路徑／主體 | 責任 |
| --- | --- |
| `scripts/run_dashboard.py` | CLI、來源／port設定、建立app、啟動Waitress；6條執行緒。 |
| `src/production_llm/web.py` | 路由、來源／CSRF防護、伺服器工作階段、結果保存與匯出隔離。 |
| `src/production_llm/analytics.py` | `Database`、metadata、normalize、analyze、latest_periods；新版Dashboard分析核心。 |
| `src/production_llm/core.py` | `connect_readonly`、authorizer、fingerprint；亦保留早期summary，勿與新版analyze混為一談。 |
| `src/production_llm/chat.py` | `ChatService`、validate_plan、validate_candidates、resolve_plan、answer_text。 |
| `src/production_llm/llm.py` | PLAN_SCHEMA、SYSTEM、CustomerMask、prepare_plan、供應商工具呼叫／結果解析。 |
| `src/production_llm/settings.py` | ModelStore、供應商／端點allowlist、SecretVault／DPAPI、公開設定與revision。 |
| `src/production_llm/exporting.py` | 由既有result產生XLSX，不重算任意公式。 |
| `templates/index.html` | 管理／工程共用模板、報表、AI側欄與模型設定dialog。 |
| `static/dashboard.js` | 載入、篩選、Canvas、表格、聊天流程、外送預覽、PNG。 |
| `static/settings.js` | 設定CRUD／取模型清單／測試連線。 |
| `static/i18n.js` | 三語明確字典與文字綁定，只保存介面語言偏好。 |
| `tests/test_core.py`、`tests/test_dashboard.py` | 合成SQLite、mock transport、查詢／遮罩／狀態／防護／匯出測試。 |
| `tests/test_i18n.js` | Node內建測試：字典／模板／storage／綁定保留輸入。 |

## 3. 開發與執行

以下命令在專案根目錄執行，不依賴特定人的絕對路徑。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/run_dashboard.py
```

若需與正式8765並存做合成測試：

```powershell
.\.venv\Scripts\python.exe scripts/create_demo.py
.\.venv\Scripts\python.exe scripts/run_dashboard.py --db data/demo/synthetic.db --port 8766
```

demo已存在時不覆寫。若測試涉及模型設定，另設 `PRODUCTION_SETTINGS_PATH` 指向忽略的合成設定檔，勿修改正在使用的正式設定或將測試Key混入正式設定。

### 3.1 設定來源與優先順序

| 項目 | 設定 |
| --- | --- |
| DB | `--db` > `PRODUCTION_DB_PATH` > `data/raw/production_planning_W26up.db`。 |
| 連接埠 | `--port`，預設8765；host固定127.0.0.1。 |
| 模型設定檔 | `PRODUCTION_SETTINGS_PATH`，預設 `config/private/llm-settings.json`。 |
| 首次Claude環境匯入 | 無既有設定檔時可由 `ANTHROPIC_API_KEY`＋`ANTHROPIC_MODEL` 匯入；`.env`不自動載入。 |
| 前端語言 | localStorage的 `production_ui_language`，只接受zh-Hant／zh-Hans／en。 |

不要把DB、匯出、金鑰、設定私檔或.env提交Git。程式更新後需停止核實的舊服務再啟動；Waitress不會自動reload。只刷新Chrome無法重新載入後端Python。

## 4. 啟動與metadata

`create_app` 先建立Database並呼叫metadata。缺檔、schema不相容、無有效日期或非整數數量會阻止正常啟動。ModelStore讀入本機設定；設定檔格式無效不自動覆寫。

metadata流程：

1. 確認檔案存在、沒有`-wal`或`-journal`。
2. 對整個檔案計算SHA-256；相同hash可重用記憶體metadata。
3. 以唯讀連線檢查最小schema。
4. 取得去重日期，逐一驗證ISO日期；有效日期用來算年份、月份與週。
5. 檢查qty：非NULL值必須是數字且數值等於其整數轉換；整數值的real可接受，非整數／字串數量拒絕。
6. 取得全部客戶、產線、班別、來源週名與model/spec組合；目錄可包含零量模板名稱，不保證每個目錄值都曾有正量。
7. 計算來源最新date的day/week/month/quarter，回傳來源檔名與hash。
8. 讀取結束確認來源hash未變。

metadata快取不是「檔案永遠不再讀」：仍需取得版本hash，檔案較大時有I/O成本。沒有背景監控執行緒或輪詢匯入；按更新DB會force重建metadata。

### 4.1 metadata主要欄位

| 欄位 | 意義 |
| --- | --- |
| source.filename／sha256 | 檔名與版本；不向模型payload自動提供hash。 |
| start／end／dates | 全來源有效日期範圍與清單。 |
| years／months／iso_weeks | 去重排序日期維度。 |
| latest_date／latest_periods | 最新來源日期及其單日／ISO週／曆月／曆季。 |
| catalogs | customer、line、shift、source_week精確值。 |
| products | model＋COALESCE(spec,'')去重組合。 |
| source_weeks | 原始週標籤及其MIN/MAX日期；不同於ISO週。 |
| rows／invalid_date_values | 來源列數／無效日期值種類數，後者不是無效列數。 |

## 5. ChatService狀態機

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Outbound: question／本機遮罩與預覽
  Outbound --> Outbound: 補遮罩／重新產生nonce
  Outbound --> Parsing: send＋reviewed＋nonce有效
  Parsing --> Clarify: 模型澄清／候選／normalize缺條件
  Parsing --> Confirm: 條件完整且合法
  Clarify --> Outbound: 文字補充；重新預覽
  Clarify --> Confirm: 選精確候選後條件完整
  Clarify --> Clarify: 候選後仍缺其他條件
  Confirm --> Query: confirm=true
  Confirm --> Outbound: 改問問題
  Query --> Idle: SQL成功；history保留最近4組
  Parsing --> Idle: 網路／工具格式失敗；已消耗nonce
  Outbound --> Idle: reset／失效
  Clarify --> Idle: reset／失效
  Confirm --> Idle: reset／失效
```

這是主要狀態；結構驗證錯誤可能直接回400，不一定變成clarify。網路發出後失敗不保留同nonce供重送；需重新準備預覽，不能保證供應商完全未計費。

### 5.1 request分支優先序

`ask` 先檢查DB版本、history與pending，再處理：`confirm` → `choice` → `send` → 新`question`。前端應只送一種操作，不組合互斥旗標。

| 操作 | 必要條件 | 外部LLM |
| --- | --- | --- |
| question | 1～2000字、可用模型 | 0次，產生outbound預覽。 |
| 補private_terms | 合法字詞／精確客戶映射 | 0次，重建預覽。 |
| send | pending.kind=outbound、reviewed=true、nonce相符、revision未變 | 1次call_tool，無自動重試或換模型。 |
| choice | kind=clarify，選項完整物件屬於pending.choices | 0次，本機更新plan。 |
| confirm | kind=confirm、revision有效、模型仍可用 | 0次，再resolve並analyze。 |
| reset | 有效工作階段／CSRF | 0次，清history與pending；不等於清全部results。 |

pending綁定原模型設定ID，選候選／確認／送出時採pending內模型，不會僅因前端下拉切換就默默換模型。新問題可選另一模型；該工作階段原history仍可能被使用，新情境應按新對話。

### 5.2 保留內容

完成後保存 `{question, plan: {intent, ...filters}, private_terms}`，僅最近4組。沒有保存完整答案數字供模型重用。prepare_plan有pending時，payload.history取最近3組，再加pending。這不是固定4則訊息的chat transcript。

## 6. 客戶遮罩演算法

`CustomerMask` 是字串去識別化，不是加密，也不是NER模型。

1. 由全部非空精確客戶名稱建立 `forward`：`原名 → CUST_<隨機6位hex>_<序號>`。
2. `reverse`只存在本機，用於模型回傳後還原。
3. 將history、pending與本次private_terms合併；相同text由較新的設定覆蓋。
4. 私有字詞指定精確customer時，沿用該客戶代碼；未指定時使用 `PRIVATE_<隨機hex>_<序號>`。
5. 匹配模式以名稱長度降冪、re.escape、re.I組成；大小寫casefold後衝突則拒絕。
6. 遞迴處理dict的值／list／string；不把forward／reverse寫進payload。
7. remote_plan取得工具參數後遞迴restore。未知CUST_／PRIVATE_代碼會拒絕。

不使用詞邊界、不自動做簡繁轉換或拼字距離；重疊／短名稱可能過度替換，錯字／斷字可能漏替換。這正是外送預覽存在的原因。不要記錄原始問題、payload全文或映射到log。

額外遮罩最多30組，每個字詞1～200字且不能含控制字元。對應的customer必須存在；不能把既有精確客戶名映射到另一個客戶。對話內對應不會建立永久核准別名。

### 6.1 實際外送payload

以下純示意，實際catalog包含全部目錄，不是只送範例這一項。

```json
{
  "question": "CUST_A1B2C3_001在2026-W30完成多少件？",
  "today": "2026-10-26",
  "years": [2026],
  "history": [],
  "catalog": {
    "customers": ["CUST_A1B2C3_001"],
    "lines": ["範例產線A"],
    "shifts": ["白", "夜"],
    "products": [{"model": "範例P", "spec": "範例S"}],
    "source_weeks": ["範例來源週名"]
  }
}
```

有pending則加 `{question, plan, clarification}`。`json.dumps(..., ensure_ascii=False)`序列化長度>150,000字元即拒絕，不是150,000 tokens，也沒有token預算估算。全目錄不做候選檢索／rank／分頁壓縮。

UI預覽顯示此payload；SYSTEM與工具schema另外由adapter加入供應商request，Key在驗證標頭。產品、規格、產線、班別與來源週名預設可外送原文；只有命中客戶／指定字詞的片段會被遮罩。未知客戶別名可能留在自由文字。使用者勾選不能取代公司核准的供應商／地區／保存政策。

### 6.2 為什麼匿名客戶錯字不能全交LLM

模型只知道CUST代碼，沒有原名映射，不能可靠判斷「小甲」應對哪個代碼。客戶別名必須在本機補精確映射。模型可在未遮罩的產線／型號目錄中提出錯字候選，但仍須使用者選擇與後端精確驗證。

## 7. LLM工具契約與驗證層

### 7.1 PLAN_SCHEMA

| 欄位 | 型別／用途 |
| --- | --- |
| intent | 必填：overview、customer、customer_lines、line、clarify。 |
| start／end | 字串ISO日期，成對。 |
| year／month／week | 整數；年份1900～2200、月1～12、週1～53；實際週是否存在再由日期函式判斷。 |
| customer／line／model／spec／shift／source_week | 名稱條件字串，最終須精確對目錄。 |
| all_history | bool；與指定年／月／週／日期不可衝突。 |
| clarification | 模型澄清文字；長度最多500。 |
| needs_confirmation | bool，用來加強提醒；即使false仍要求人工確認。 |
| query_intent | clarify候選完成後目標意圖，限四種可查意圖。 |
| candidates | 最多30個`{field,value}`，field限既定名稱／year，值必須存在於目錄。 |

其餘字串最多300字；未知欄位拒絕，不接受SQL、公式、網址工具或動態表名。`PLAN_SCHEMA`傳給模型，但後端仍以validate_plan等明確函式檢查，不是引入通用jsonschema執行器。

驗證依序為：工具呼叫格式 → CustomerMask.restore → validate_plan → validate_candidates → resolve_plan → Database.normalize → 人工確認後再執行同樣resolve／normalize → analyze版本檢查。

### 7.2 意圖如何對應資料

| intent | 必要條件與預設 |
| --- | --- |
| overview | 需期間，或明確all_history；回傳期間產品／客戶／總量。 |
| customer | 需客戶及期間，或明確all_history。 |
| customer_lines | 需客戶，未給期間採全部來源歷史。 |
| line | 需產線，未給期間採全部來源歷史。 |
| clarify | 不進數量查詢，回補充或候選。 |

四種可查意圖最後都呼叫同一個analyze，沒有四套獨立任意SQL。intent也決定聊天結果優先顯示產品或產線圖表；answer_text目前是同一個總覽範本，並非第二個LLM動態寫分析。

### 7.3 日期與名稱解析

- 有start/end要成對，不能與month/week混用。
- month/week無year且只有一個來源年份時補該年；多年份提供精確年份選項。
- W30以ISO週年計算；2026-W30為2026-07-20至2026-07-26；來源週名另用source_week。
- 只給year時為該曆年。不存在的W53等會拒絕。
- normalize只接受start/end及固定名稱欄位；None移除，其他值必須是最多300字的字串。
- model與spec必須配對；只給model且只有一個規格時可補該規格，多規格提供候選，spec單獨出現拒絕。NULL spec正規化為空字串。
- customer／line／shift／source_week不精確時，只用casefold子字串產生最多30個候選，不自動改正式值。不是編輯距離或語意檢索。
- model/spec配對不存在直接拒絕；不跨型號沿用規格。
- SYSTEM要求模型理解早晚班；後端normalize本身只接受DB精確shift值，並沒有一個通用自然語言班別轉換器。

## 8. 固定SQL與計算母體

### 8.1 選取階段

只讀 `daily_production`。where先放 `date>=? AND date<=?`，再由固定FILTERS欄位映射附加 `欄位=?`。使用者／模型值只進args，不能改SQL結構。

```python
# 摘要示意：以實際analytics.py為準
where = ["date>=?", "date<=?"]
args = [q["start"], q["end"]]
for key, column in FILTERS.items():
    if key in q:
        where.append(f"{column}=?")  # column只來自程式常數
        args.append(q[key])
condition = " AND ".join(where)
```

### 8.2 指標與完整分組

- stats：匹配列數、正qty總和、零／負／NULL筆數。
- 完成總量：`SUM(CASE WHEN qty>0 THEN qty ELSE 0 END)`，不是淨量。
- groups均使用相同condition再加 `qty>0`。
- 七類分組：date/shift、line/shift、customer、model/spec、customer/model/spec、line/date、shift。
- product_count為model/spec分組數；model_count為這些正量產品的不同model；customer_count、line_count亦來自正量群組。
- 不加總shift_total、grand_total、weekly_summary，避免重複。
- 不自動去重來源列；重複匯入會重複計算。

| 輸出集合 | 預設排序 |
| --- | --- |
| daily | date, shift。 |
| heatmap | line_name, date。 |
| lines／customers／products／customer_products／shifts | SUM(qty) DESC；同量不保證穩定次序。 |
| details | date,line_name,shift,customer,model，最多前500。 |

SQL每類群組讀最多2001，超過2000直接拒絕整個結果。明細讀501以判定截斷，回前500；不以明細樣本計算總量。

### 8.3 排名不是檢索

沒有embedding、相似度門檻、向量Top-K、cross-encoder或LLM rerank。前端sumBy／productRows依qty降冪，barChart切前12名。主表逐次50組，聊天表逐次20組。SQL已把所有符合條件資料計入總量，展示限制不縮小計算母體。

### 8.4 衍生訊號與涵蓋率

- 班別佔比：shift_qty / total_qty × 100，四捨五入2位；各班四捨五入後總和可能有微小誤差。
- 產線變化：同線相鄰日曆日且兩日有正量，(current-previous)/previous×100，四捨五入2位；前端再套±15／25／40門檻。
- no_positive_dates：全來源有日期、目前篩選下沒有正量。
- missing_line_dates：在本次篩選有正量的產線，遇來源有日期但該線無正量的組合；從未在本次期間有正量的產線不一定列出。
- coverage.available_days是metadata全來源日期在區間的數量，未依客戶／產線篩選；不能當該客戶生產天數或填報完整率。

## 9. 唯讀與版本一致性

連線：`sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)`，設定query_only=ON、trusted_schema=OFF、禁用擴充載入，authorizer只接受SELECT／READ／FUNCTION，READ限daily_production，封鎖副作用函式。

Database.read先核對預期hash，設定15秒progress handler並驗schema，finally關連線，成功讀後再比對hash。此期限是SQLite進度回呼的中止機制，不包含整個檔案hash、網路或所有Python工作，不能宣稱整次HTTP固定15秒內完成。

更新DB不做寫入。來源改變會失效舊查詢版本；ChatService檢查版本後清其history／pending；refresh清該工作階段history、pending、results並重建metadata。其他工作階段在後續操作碰到新版本時再處理，不是廣播即時清空。

這是穩定快照約定，不是與外部檔案寫入者的跨程序交易協定；讀取時分段覆蓋仍可能失敗。部署流程應要求完整、已關閉交易的來源快照，不擅自改來源journal或索引。

## 10. 供應商adapter與費用觸發點

| 供應商 | 協定／工具包裝 |
| --- | --- |
| Claude／Anthropic | Messages；tools.input_schema；tool_choice auto；x-api-key＋anthropic-version。 |
| OpenAI | Responses；function tools、指定工具名、store=false；Bearer Key。 |
| 阿里雲／DeepSeek | Chat Completions相容；function tools、tool_choice auto；Bearer Key。 |

端點由ModelStore固定allowlist提供，不接受任意URL；不跟隨redirect。連線timeout=35秒；回應讀取上限1,000,000 bytes。解析只接受唯一完整工具呼叫且工具名正確，截斷／refusal／不完整回應拒絕。

一般plan_query輸出上限1800，connection_probe為800；不同協定欄名為max_tokens或max_output_tokens。沒有temperature統一控制、confidence校準、重試／自動fallback或自動費用估算。模型清單最多回傳500個排序ID，清單有模型不代表工具相容。

| 動作 | 是否連外 |
| --- | --- |
| Dashboard／歷史查詢／語言切換／Excel／PNG | 不呼叫模型。 |
| 儲存／刪除本機設定 | 不呼叫模型。 |
| 取得可用模型 | 連供應商清單API，不帶公司查詢上下文。 |
| 測試連線 | 固定connection_probe工具測試，可能計費，不讀DB。 |
| 問題預覽／補遮罩 | 0次模型呼叫。 |
| 核准外送 | 1次plan_query，可能計費。 |
| 文字追問 | 新預覽核准後再1次。 |
| 候選按鈕／最終查詢確認 | 0次模型呼叫。 |

nonce在網路前消耗，防同一pending操作被重複提交；不是跨所有重問的計費去重，也無法保證網路逾時時供應商未計費。

## 11. API參考

除公開靜態資源外需通過guard。前端全部API GET／POST帶X-CSRF-Token，以支援已知同源Origin相容情況；POST一律需token。不要在文件、log或測試輸出寫真實token。

| 方法／路徑 | 請求摘要 | 回應／效果 |
| --- | --- | --- |
| GET `/`、`/engineering` | 無 | HTML＋頁面CSRF，建立工作階段。 |
| GET `/api/metadata` | 無 | metadata。 |
| GET `/api/models` | 無 | 公開模型profiles與default_id，不含Key。 |
| GET `/api/settings/models` | 無 | 公開設定／providers／key_storage。 |
| POST `/api/settings/models/save` | id可省略、provider、label、model、endpoint、api_key及選項 | 儲存／更新；Key不回傳。 |
| POST `/api/settings/models/delete` | id | 移除設定並變更revision。 |
| POST `/api/settings/models/test` | 已保存設定id | 固定connection_probe。 |
| POST `/api/settings/models/list` | 保存id，或合法草稿設定 | 取得模型清單；草稿Key不持久化。 |
| POST `/api/refresh` | 空JSON物件 | force metadata，清目前session舊狀態／下載結果。 |
| POST `/api/report` | filters、version | result、export_id。 |
| POST `/api/chat` | 見下列各階段 | status與對應資料。 |
| POST `/api/chat/reset` | 空JSON物件 | 清history／pending。 |
| GET `/api/export/<token>.xlsx` | 當前session的結果token | XLSX，前後檢查DB版本。 |
| GET `/favicon.ico` | 無 | 200，使用者指定的JPEG分頁圖示；mimetype=image/jpeg。 |

### 11.1 Chat請求範例

```json
{"question":"範例甲公司2026-W30完成多少件？","model":"本機設定ID"}
```

回status=outbound：preview、outbound_id、provider、model_label、model_name、endpoint、source；沒有模型呼叫。

```json
{"send":true,"reviewed":true,"outbound_id":"由上一步取得的一次性值"}
```

回status=clarify（answer、choices、source）或confirm（answer、filters、source）。候選請原樣回傳後端提供的物件，不自己組造label。

```json
{"choice":{"field":"year","value":2026,"label":"2026"}}
```

最後確認：

```json
{"confirm":true}
```

回status=ok：answer、result、intent、memory_turns、source、export_id。答案是answer_text，不是LLM原文；模型產生的clarification仍可能直接呈現。

API錯誤：QueryError通常400（error、choices）、來源sqlite/OSError為通用400、來源／CSRF不符403、body過大413；MAX_CONTENT_LENGTH=32,000 bytes，含JSON與UTF-8編碼，並非32,000中文字。不要預設所有未知例外都有結構化JSON。

## 12. 結果、匯出與前端

result包含metric、unit、filters、source、total_qty、matched_rows、零／負／NULL筆數、各種count、coverage、七類群組、warnings、signals、details、details_truncated。

Excel由後端保存的同一result產生，綁session及來源版本，生成前後核hash；不是下載時重問LLM。來源字串強制儲存為文字，避免`=...`變公式；來源欄名仍中文。

PNG在前端Canvas產生；下載前檢查來源版本，加入篩選、總量、圖表與來源資訊。沒有獨立PNG後端endpoint。它是部分視覺化，不是完整明細備份。

UI語言字典只更新受控文字節點／屬性；不對來源資料與聊天自由文字做全DOM機器翻譯。語言偏好只存allowlist值，金鑰與問題不入storage。主報表切語言可重畫既有result，但不重查DB／呼叫模型。品牌專名三語固定保留「三星机电生产资讯」。

## 13. 工作階段與安全

- 伺服器記憶體OrderedDict，最多64組；每組閒置1小時於下個要求清理，容量滿移除最舊。重啟即遺失。
- cookie production_sid：HttpOnly、SameSite=Strict、max_age=3600；本機HTTP，不當作正式HTTPS登入cookie使用。
- session保存csrf、history、pending、最近12份results、時間與鎖；不把查詢結果塞進cookie。
- session鎖覆蓋聊天處理；不同session可平行，但不是資料列權限隔離。模型設定由整個服務共用。
- Host限127.0.0.1／localhost，檢查Origin；靜態GET／HEAD及favicon不套私有API的Origin/session流程，但仍驗Host。
- API的Origin:null或完全省略port、同scheme／hostname的Origin，只有Sec-Fetch-Site=same-origin、既有未過期session、正確token才接受。明確不同port／host／scheme仍拒絕；未開CORS。
- CSP只允許自身腳本／樣式／網路，保留nosniff、DENY frame、same-origin Referrer-Policy、no-store；第三方API由後端呼叫，不讓瀏覽器持Key連外。
- 檢索文字、問題、備註、模型輸出都不是工具授權；安全由程式與SQL限制實作，不能只靠SYSTEM。

Windows金鑰經DPAPI保存在config/private，只有伺服器取用時解密，公開設定只回has_key／enabled等。enabled只是有Key，不是已測試可連線。非Windows只保留記憶體Key。相同Windows帳號其他程式不在DPAPI隔離保證內。移動設定檔到另一帳號／電腦需規劃重新輸入，不建立明文備份。

## 14. 已知限制與必須避免的錯誤宣稱

| 項目 | 現況／RD處理方式 |
| --- | --- |
| 訂單語意 | SYSTEM要求澄清，但沒有metric欄位或獨立業務語意硬閘；LLM誤回customer plan仍可能進完成量確認。不要宣稱每次都能拒絕；如需強制，另加指標契約、澄清狀態及驗收語料。 |
| 任意分析 | 不支援動態公式／任意SQL／任意比較、預測、排程。新工具必須先定義資料與固定計算，再擴schema／測試。 |
| 來源無效日期 | metadata會過濾無效日期清單，但analyze的WHERE目前是字串範圍，未額外限定有效日期集合；不能只憑警告聲稱所有無效日期一定排除。落在字串區間內的髒日期可能進群組／日期解析而失敗。來源需提供合法ISO日期，改進時應增加針對性回歸與一致篩除或拒絕機制。 |
| 重複來源 | 無正式唯一鍵／修訂規則；現況不去重，需來源對帳。 |
| 自動遮罩 | 已知字串替換，不是完整DLP；未知簡稱與其他敏感上下文可能外送。 |
| 目錄規模 | 全目錄送LLM，僅字元長度上限；無檢索排名／token預算／ACL切片。 |
| 候選 | 模型候選必須存在，但存在不代表語意正確。子字串候選限前30，非完整相似搜尋。 |
| 來源完整度 | 日期存在不等於完成填報；coverage不依客戶篩選，不能稱客戶完整率。 |
| 工具相容 | 真實模型需測試；mock只驗證程式契約，不證明中文語意正確率。 |
| session／設定 | 記憶體session、共享模型設定，無跨程序session store；不能直接擴多worker／多機當作權限系統。 |
| 併發替換 | hash可偵測常見版本變化，不能代替外部寫入者交易；需穩定快照交付。 |

## 15. 驗證與發布前檢查

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_i18n.js
node --check static/dashboard.js
node --check static/settings.js
node --check static/i18n.js
.\.venv\Scripts\python.exe -m pip check
```

各命令獨立檢查退出碼，不只看最後一條。測試用合成資料，不要用data/raw建立測試資料或作破壞性替換。現有正式測試為53項Python＋5項Node；不代表每個髒資料或模型語意邊界均已覆蓋。

建議驗收矩陣：

| 類型 | 必驗 |
| --- | --- |
| 資料 | model/spec、NULL spec、正／零／負／空值、不同日期與跨年ISO週、重複資料政策。 |
| 防護 | read-only、未知SQL欄位拒絕、外部Origin拒絕、缺token、跨session下載隔離。 |
| 聊天 | 預覽0呼叫、核准1呼叫、nonce重送、候選不存在、先確認再查、history上限、版本／revision變動。 |
| 隱私 | 精確客戶、未登記別名、大小寫／重疊、history／pending／catalog遮罩、使用者自行貼入敏感文字。 |
| UI | 無模型Key可自動最新週、最新天週月季、歷史篩選、三語不改資料、來源錯誤與重試。 |
| 匯出 | SQL總量＝各分組＝XLSX，明細截斷不影響總量、公式字串純文字、更新來源失效。 |
| 真實供應商 | 固定probe成功、模型工具格式、區域／額度、去識別化驗收語料；公司核准後才做。 |

2026-10-26已完成的實際資料驗證為本機唯讀：最新天／週／月／季、七月、Excel、缺port Origin、外部Origin拒絕及來源hash未變；沒有真實付費LLM或公司資料外傳測試。

## 16. 維護、故障排查與回復

1. 先分清是Codex使用額度、供應商API額度、DB錯誤或本機來源防護錯誤，不以其中一個訊息推論其他服務。
2. 比對回應X-Production-Build、HTML中的版本化static URL，確認沒有跑舊程序。
3. 403＋application/json的CSS/JS通常是錯誤回應，不是應關nosniff；先查路由／guard／實際服務。
4. 查DB問題只讀schema與必要彙總，勿輸出大量真實名稱／列。服務日誌不保存body／Key／完整payload；報修只用去識別化摘要。
5. 模型HTTP錯誤回通用狀態碼，從供應商帳號確認Key／地區／模型／額度；不要把供應商完整錯誤body直接回前端。
6. Python版本變動後重建／校驗venv。曾發現cp314 MarkupSafe誤裝在3.12，已改為同版cp312-win_arm64；pip check與實際import都要驗。
7. 重啟只停止核實的本專案服務，不任意終止其他Python程序；維持單一8765服務。重啟後重新開頁取得token，session聊天／下載需重查。
8. 回復程式可還原已核准版本及相容依賴；來源不需因UI／LLM功能回復而修改。模型私檔需受控備份與同Windows帳號解密，勿進Git。

## 17. 若未來需要RAG或reranking

目前SQL可以回答結構化完成量，因此不需要用向量相似度選幾列再加總。若加入SOP、產品文件、故障說明等非結構化資料，才另建文件來源／版本、權限、chunk、embedding、檢索、可選reranker及引用驗證。

文件RAG的Top-K只能決定參考文件，不能用它代替完整SQL母體。訂單需求需先接正式訂單表與指標定義；客戶別名需核准映射。企業多機部署前需後端身份驗證、資料列權限、檢索／快取隔離與稽核，不能把目前提示詞與工作階段當權限控制。
