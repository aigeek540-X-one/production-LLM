# 資料字典

原始 schema 依唯讀檢查為準；不記錄真實資料列。

- daily_production：來源產品列 × 班別 × 產線長表；id、week_label、sheet_name、date、sheet_date_label、weekday、weekday_name、customer、model、spec、remarks、shift、line_name、qty、shift_total、grand_total。
- weekly_summary：週 × 客戶 × model × spec × day_index；id、week_label、customer、model、spec、total_qty、day_index、date、weekday_name、qty_day、qty_night。
- import_batches：匯入稽核；id、week_label、source_file、imported_at、sales_plan_rows、weekly_summary_rows、daily_production_rows、warnings。

新版報表最小所需欄位：daily_production 的 date、week_label、customer、model、spec、line_name、shift、qty。啟動時檢查。新版合成示範具備這些欄位，不冒充完整來源。

- date：YYYY-MM-DD，包含年份。metadata日期清單會排除無效日期值並計數；目前analyze的WHERE僅用字串範圍，未再限制有效日期集合。落進字串區間的髒日期可能導致查詢失敗，不能宣稱所有報表均已安全排除無效日期；來源需交付合法ISO日期，詳見RD技術手冊限制。
- week_label：來源週別名稱；不視為 ISO 週編號。ISO 週由 date 計算。
- customer：精確名稱。沒有核准別名；模糊候選需選擇確認。
- model、spec：精確配對。NULL spec 按空字串處理；相同型號不同規格分開列示。
- line_name：來源產線名稱，不自動合併改名紀錄。
- shift：此快照為白、夜；UI 顯示白班、夜班；早班／晚班查詢映射至白／夜。其他值依來源保留，不硬猜。
- qty：使用者確認為實際完成件數。只加總正整數；非數字／非整數拒絕此來源；負數／NULL 暫不納入並回報。

shift_total、grand_total、weekly_summary 均不加入明細 qty 的總和。remarks 不加入模型提示。來源未提供正式訂單明細或出貨狀態，不能從 customer／qty 推論。

Dashboard metadata（由唯讀查詢衍生，不新增 DB 欄位）：months 為有效 date 對應的 YYYY-MM 排序去重清單；latest_date 為最大有效 date，含零量／模板日期；latest_periods.day／week／month／quarter 各含 start、end、label，分別為該日期所在單日、ISO 週、曆月及曆季。來源版本變更後重新計算，不以今天或匯入列順序決定最新。
