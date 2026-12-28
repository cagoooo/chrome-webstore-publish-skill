# 階段 2 輔助：三大教學／行政外掛過審架構對照指南

教育現場與行政人員開發的 Chrome 擴充功能，九成都能歸類到以下三種典型架構。先對應自己的外掛屬於哪一類，就能直接套用對應的脫敏實戰範例，大幅降低試錯成本。

---

## 三類過審外掛快速對照表

| 類型 | 代表場景 | 典型介面 | 核心權限組合 | 審查最常關注的重點 | 對應脫敏範例 |
|---|---|---|---|---|---|
| **類型 ①：AI 自備金鑰工具型** | 網頁截圖出題、文章摘要、音訊轉逐字稿、批次匯出題庫檔 | Popup ＋ 獨立工作台頁（Workbench）＋ 設定頁 | `activeTab`、`storage`、`unlimitedStorage`、`contextMenus`、`scripting`（選配 `tabCapture`、`offscreen`）＋ 明確的 AI API 與目標教學平台網域 | 金鑰是否只存本機？是否清楚告知資料送到哪個 AI 服務？是否提醒勿截含學生個資畫面？是否誤用 `innerHTML` 渲染版本檢查 JSON（`Blue Argon`）？ | [ai-byok-tool.md](../assets/examples/ai-byok-tool.md) |
| **類型 ②：側邊欄伴讀互動型** | 把自家教學網站放進 Chrome 側邊欄，讓老師邊看網頁／影片邊互動、截圖或派送連結 | `sidePanel`（iframe 載入自有網站）＋ 右鍵選單 | `sidePanel`、`activeTab`、`scripting`、`contextMenus`、`storage` ＋ 自有網站網域 ＋ **`optional_host_permissions: ["<all_urls>"]`** | 為什麼要申請廣泛網站權限？（用 `optional_host_permissions` 按下才問最易過審）；iframe 是顯示既有網站而非載入遠端外掛程式碼 | [sidepanel-companion.md](../assets/examples/sidepanel-companion.md) |
| **類型 ③：行政／網頁自動化型** | 公文系統一鍵填表、批次核對歸檔、轉無障礙校網公告草稿、本機轉檔 | 目標網站注入按鈕（Content Script＋MAIN world 橋接）＋ 寬版設定頁 | `storage`、`downloads`（必要時才加 `debugger`、`nativeMessaging`）＋ 限縮到特定政府／教育網域 | 高敏感權限（如 `debugger`、`nativeMessaging`）的具體用途與安全邊界（絕不讀密碼／PIN 碼、僅草稿不自動發文）；名稱與說明是否堆疊職稱關鍵字（`Yellow Argon`）；改版是否鎖住權限基線 | [web-automation-helper.md](../assets/examples/web-automation-helper.md) |

---

## 選型與合規補充提醒

1. **類型 ①（AI 金鑰型）別忘記兩條提醒**：
   - 在設定頁、商店說明與隱私權政策都提醒使用者：**用個人 Gmail 申請免費 Gemini 金鑰（不要用學校信箱）**，且**切勿截取含學生姓名、成績等個資畫面**。
   - 若有離線手動安裝版檢查 `version.json`，務必嚴守 `Blue Argon` 安全渲染（寫死連結常數＋`textContent`）。
2. **類型 ②（側邊欄型）別忘記草稿保存**：
   - 關閉 Chrome 側邊欄會直接銷毀裡面的頁面，若老師在側邊欄填了長文本或剛生成完題目，建議在內嵌網頁端自動暫存到 `localStorage`，重開可還原。
3. **類型 ③（網頁自動化型）別忘記去校化與人工最後確認**：
   - 公開上架前清空單一學校專屬網址與真實同仁姓名，改用角色佔位範本；會影響正式公文或對外公告的動作，原則上只填草稿或提供清楚的核對視窗，保留人工最後確認權。
