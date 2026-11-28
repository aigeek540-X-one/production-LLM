# GitHub 協作

## 範圍

僅 production-LLM 使用 GitHub 私人儲存庫 `aigeek540-X-one/production-LLM`。其他專案維持本機 Git，不設定或推送 GitHub 遠端。私人儲存庫仍不得提交 AGENTS.md 禁止的資料、報表、模型、索引與憑證。

GitHub CLI 可放在本專案被忽略的 `outputs/tools/gh/bin/gh.exe`。它不是應用依賴，也不進 Git。每位成員自行安裝 Git、GitHub CLI，並使用自己的帳號登入；不得交換 Token 或私人設定。瀏覽器登入與 CLI 授權需分別確認。

## 日常流程

1. 開工前請 Codex 檢查本機修改與遠端最新狀態，保留未提交工作，從最新 main 建立工作分支。
2. 修改後執行相關合成測試，更新文件，審查待提交內容，再 commit、push 並建立 PR。
3. 另一位成員用 Codex 取得 PR，檢查差異與測試；由負責人確認後合併 main。
4. 合併後各自同步本機 main。發生衝突先處理，不使用強制推送覆蓋共同歷史。

GitHub 不會自動收到本機未推送的修改，本機也不會自動取得他人已推送的修改。每次要求同步時，應指明上傳、下載或審查 PR。

## 首次上傳檢查

- 初始化前本目錄不是 Git 儲存庫，因此沒有本機歷史提交可掃描。若遠端已有歷史，必須先取得並審查，不直接覆蓋。
- 只提交程式碼、核准文件、靜態介面素材與合成測試；data 只保留 .gitkeep，合成 DB 也由腳本在本機產生。
- .gitignore 排除私人設定、來源資料、outputs、模型、索引、報表與常見憑證檔案；新增檔案仍須人工／Codex 審查，忽略規則不是秘密掃描的替代品。
- Python 合成測試：`.venv/Scripts/python.exe -m unittest discover -s tests -v`。
- JavaScript 測試：`node --test tests/test_i18n.js`。
- 逾時測試使用相對 monotonic 時間，避免電腦開機未滿一小時時誤判；應用邏輯不變。
