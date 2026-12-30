# 539：308期全39碼組合統計與逐期第一格

入口：`docs/539-frequency-top8.html`，總表頁及試算工具頁亦有連結。
每次開啟讀取現有 `539-workbench.json`，並與官方200期快照核對。

## 全39碼組合統計

取最近308期實際開獎5碼。每期拆成1組5碼、5組4碼、10組3碼；
將相同號碼組合合併計次，附上全部命中期別及日期，由近到遠排列。
組合不分號碼先後，使用01～39全部號碼，不以前8名篩選組合。
可切換5／4／3碼、只看重複組合、按出現次數排序及下載CSV。
預設合併列出3／4／5碼中出現2次以上的全部組合，次數由多到少，同次數依最近命中日排序；可分碼數檢視。
依目前選擇的碼數與篩選條件計算組合統計順位，金色整列標出第1～8名組合。
次數相同時依最近命中日、碼數、號碼排序；切換顯示為日期排序時仍保留統計順位。

## 每期第一格完整39碼

另外列出全部308期，每期用開獎前18期重建39碼頻次、漏期與順位；
依頻次降序、漏期降序、球號升序排列，漏期整窗未出現為19。
每格左上角以淡色浮水印標示順位1～39；綠色球為當期獎號。
308期核對之外另需18期暖身資料，共至少326期。

## 驗證與離線匯出

```powershell
node tests/verify_539_frequency_top8.cjs
node scripts/build_539_frequency_top8.cjs
```

輸出至專案 `outputs/539-frequency-top8/`：單檔離線 `index.html`、
`analysis.json`、`all-308.csv`、`combinations-5.csv`、`combinations-4.csv`、`combinations-3.csv`。
另匯出已按次數排序的 `repeated-combinations-all.csv` 及分碼數的 `repeated-combinations-3.csv`、`repeated-combinations-4.csv`、`repeated-combinations-5.csv`。
組合CSV包含統計順位與「組合榜前8名」欄位，各分碼數檔案獨立排名。
逐期A4算法及每組的全部命中期別均有核對。
網站沿用既有每日更新資料，不新增排程。
