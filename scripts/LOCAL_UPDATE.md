# 開機、離線與連線恢復更新

本機入口是 `scripts/update_539_local_report.ps1`，工作目錄固定為
`D:\Users\User\Documents\Project Numeris`。使用專案 `.venv` 和既有 Node、PowerShell 7，
不依賴 Codex 開啟才能進行本機重算或同步。
Windows任務會直接解析已安裝Codex runtime內的Node及PowerShell 7路徑，
不依賴互動終端的PATH；新期別使三組8碼快取失效時也可完整重搜。

- `Numeris Local Offline Startup`：Windows 開機後約30秒，S4U、最低權限，
  使用 `-Offline`，不儲存密碼。用已保存的官方獎號重建兩款總表。
- `Numeris-California-Daily-Report`：保留原有每日時段及登入後1分鐘的觸發器，
  加入網路連線事件後30秒的觸發器。正常模式先更新官方來源，再重算與發布。
- 既有 Codex 開獎日23:40任務保持原時間與同一任務，只整合回報一次。

離線時沒有新獎號下載。兩款使用本機最後有效的最新308期，保留實際截止日期、
期別、三組8碼與明細；第一格下方仍只有一列累計次數，按多到少排列，浮水印沿用原編號。
官方資料驗證失敗時不捏造補期。加州資料也只讀快取，不修改上次成功檢查時間。

`scripts/run_local_report_update.py` 寫入下列 D 槽專案檔案：

- `outputs/local-update/status.json`：最近批次、資料截止、離線／線上狀態。
- `outputs/local-update/pending.json`：是否仍須補同步。
- `outputs/local-update/STATUS.md`：可直接閱讀的最近結果。
- `outputs/local-update/runs/<批次>/`：每次執行結果、發布逐檔核對。
- `logs/539-local-report.log`：既有共用日誌。

只有 `local_verified=true`、`pages_verified=true`、`needs_sync=false` 才代表
本機、GitHub和正式網站全部完成。離線重算是 `offline_rebuilt_sync_pending`，
不能當成取得新開獎結果或發布成功。網路恢復或登入後自動補抓、重算和同步；
原有排程也會再次補跑。線上工作失敗時由Windows每5分鐘重試，最多3次。

`scripts/publish_local_reports.py` 只發布明列的公開網站資料與報表，使用獨立
Git repository/index、正常 fast-forward push，保留遠端歷史與使用者分支、原索引。
遠端獎號較新或同一期號碼衝突時停止，避免舊資料覆蓋新資料。發布後等候正式網站
版本檔及PDF、PNG、JSON與頁面逐檔相符才完成；逾時或不同仍保留待同步狀態。

重新套用設定：`scripts/install_california_report_task.ps1`，會先備份既有任務XML，
不重複加入相同網路事件觸發器。兩種Windows工作與人工執行共用既有檔案鎖。
登入或連線補同步撞到開機離線重算時，會等候最多3分鐘；逾時回傳失敗碼，
由既有Windows重試設定再補跑，不再把「鎖仍被占用」當成更新成功而略過。
事件觸發器依 [Microsoft EventTrigger schema](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-eventtriggertype-complextype) 設定。

人工離線測試：`scripts/update_539_local_report.ps1 -Offline`。
正常更新及同步：`scripts/update_539_local_report.ps1`。
離線期間聊天通知與網站發布也需待連線後處理。
