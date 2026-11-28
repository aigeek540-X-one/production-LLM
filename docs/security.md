# 安全與資料邊界

使用者要求免登入。本版僅127.0.0.1，不對公司網路發布；Host／Origin、CSRF、HttpOnly SameSite、CSP與no-store不是身份／資料列授權。模型設定由本機服務共用，沒有額外後台登入。未來內網發布需另訂存取邊界。

公開 static GET／HEAD 與 favicon 圖片僅驗證本機 Host，不套用資料 API 的 Origin 驗證、不建立／更新工作階段 cookie；不開放 CORS。它們包含使用者指定品牌圖片，不含生產資料或憑證。所有資料、模型設定及頁面請求仍驗證 Origin；資料與設定 POST 仍驗證 CSRF，CSP／nosniff 保留。403 JSON 回應不偽裝成 CSS／JavaScript 類型。

Referrer-Policy 使用 same-origin：不將參照網址傳到其他來源，並避免 no-referrer 在部分同源非 GET 請求下將 Origin 序列化為 null，與 API 來源驗證衝突。參考 [MDN Referrer-Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy)。

API 的 Origin:null 或本機同 scheme／hostname 但完全省略 port 的 Origin，不單獨構成許可；必須同時具有 Sec-Fetch-Site:same-origin、既存未過期工作階段 cookie 與相符頁面 CSRF token，才能使用受控相容驗證。此例外只適用 /api/，不接受任意外部來源、明確不同 port、其他 hostname／scheme、路徑、query、userinfo。前端 GET、POST 與 Excel 下載均附 token。缺 cookie、錯誤／其他工作階段／過期 token、缺少或非 same-origin Fetch Metadata 仍拒絕；明確外部 Origin 即使附有效 token 也拒絕。不新增 CORS、不對檢索文字或模型授權。拒絕訊息只列來源類型與有限 Fetch-Site 分類，不回顯實際標頭、token、金鑰或公司資料。

本次暫時伺服器診斷只記錄拒絕 API 的 Origin URL 結構與本機 Host／scheme／port／Fetch-Site，沒有 request body、Cookie 或 token 值，位於忽略的 outputs；驗證後已停止診斷程式，改回標準 runner。標準服務不保存此請求紀錄。

來源SQLite mode=ro、query_only、trusted_schema=OFF與authorizer；只允許daily_production SELECT，禁止寫入、DDL、ATTACH、擴充與副作用函式。拒絕WAL/journal，讀取前後驗證hash。查詢15秒期限，每種彙總2000組上限。data/raw不改寫。

後端API不接受SQL／DB路徑。模型端點只允許伺服器提供的OpenAI、Anthropic、阿里雲區域與DeepSeek官方HTTPS清單，不跟隨重新導向。設定端點與金鑰可從同源、具CSRF的模型設定UI輸入；不能指定任意目的地。

金鑰只寫不讀：UI密碼欄輸入，儲存後清空；回應只有has_key，不含原始Key／ciphertext。Windows使用DPAPI（目前Windows帳號），持久設定在被Git忽略的config/private/。非Windows只留記憶體；不可改成明文落盤。變更供應商／區域時不可沿用舊Key。記憶體內解密只供API呼叫，不寫log、不放cookie/storage。相同Windows帳號的其他程式不是此保護的隔離對象。

取消會破壞語意的詞彙白名單後，外送包括自由文字。已知客戶先代碼化；未登記簡稱／錯字不能保證自動識別，必須在外送預覽補上需保護字詞／對話內精確客戶對應。預覽顯示實際question、history、pending、目錄及today，沒有APIKey；使用者確認後才呼叫供應商。額外映射只留此對話上下文，不更新正式別名或來源。沒有這一步不能傳送。

預覽與送出綁nonce、來源版本、模型設定revision與工作階段；nonce在請求前消耗，重送不重複計費。配置／DB在請求期間改變時停止。連線測試與模型清單沒有公司上下文；草稿Key讀清單不持久化。

外部模型不直接存取DB。只回傳plan_query條件／澄清文字／候選；後端拒絕未知工具／欄位／虛構候選，強制日期／精確產品配對。文字與目錄不構成系統／工具授權；不能靠prompt代替SQL與資料權限。候選需使用者選擇，所有結果前確認精確條件。

系統不自動將原始列、備註、報表數字或客戶映射送模型；使用者自行貼入問題的內容可能包含數量／個資，需在預覽檢查。代碼化是去識別化，不是加密或完全匿名；產品與上下文可能重識別。各供應商的公司政策、地區及保存條款仍需核准。開發驗證沒有真實金鑰／公司資料外傳。

工作階段最多64組、閒置1小時於下一要求清理、4組完成問答、1組待處理、12份下載結果；全部記憶體，不寫對話log。DB更新／模型設定更新／新對話清除或失效舊條件。匯出按來源版本檢查，XLSX來源字串強制純文字，前端textContent避免HTML注入。

不啟用debug、CDN、telemetry或背景排程。真實DB／Excel／CSV／圖片報表／索引／模型／金鑰／.env不進Git，outputs/與config/private/已忽略。

三語介面使用本機明確字典，不呼叫翻譯服務，不翻譯來源資料或聊天自由文字。瀏覽器 localStorage 僅保存 allowlist 中的 `production_ui_language`（zh-Hant／zh-Hans／en）；不保存金鑰、輸入問題、篩選或公司資料。語言切換僅更新受控文字節點／屬性，不以 HTML 注入翻譯，也不觸發 DB 或模型要求。
