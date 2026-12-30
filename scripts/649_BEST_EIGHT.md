# 大樂透最新308期三組8碼

入口：`docs/lotto649/649-best-eight.html`，大樂透工作台第15項。
從01～49任選8碼，完整枚舉450,978,066個候選，獨立最大化同一期剛好命中6、5、4個主號的期數。
每期只計6主號，特別號另列；中6、5、4主號各自分類，互不重複。各目標同最高期數時按整組號碼由小到大選一組，保留同最高期數組數。

來源為 `docs/data/649-history.json` 的最新308期，並核對官方200期 `lotto649.json`。檢查日期、期別連續、主號及特別號互異後才搜尋。
輸出 `docs/data/649-best-eight.json`，包含來源308期、三組8碼、完整命中分布、目標命中紀錄及完整枚舉證據。網頁再獨立逐期核對來源與9項次數。

上方比較表、下方同頁三組，各依中6、5、4碼分類；0期明確顯示。日期由近到遠，完整6主號與特別號分列，勾號標示命中主號。
沿用白底、黑色細框、細體。離線HTML、比較CSV、分組全部命中CSV及驗證結果位於 D槽專案 `outputs/649-best-eight/`。

```powershell
.venv/Scripts/python.exe -m scripts.build_649_best_eight --force
node tests/verify_649_best_eight.cjs
.venv/Scripts/python.exe tests/verify_539_best_eight.py
```

搜尋使用既有PowerShell 7及共用C#引擎，支援39球5主號、49球6主號。測試以Python獨立枚舉小型案例，另用49球高位元案例解析驗證最高次數、同分數量及號碼排序。
本機 `update_649_local_report.py` 和既有每日GitHub更新流程都會重建或核對；不新增重複排程。
