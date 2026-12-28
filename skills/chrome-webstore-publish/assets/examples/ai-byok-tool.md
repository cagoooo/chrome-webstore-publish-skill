# 脫敏實戰範例 ①：AI 自備金鑰教學出題工具型

> 適用情境：讓老師在任何公開網頁、PDF 或影片頁面擷取文章／截圖／音訊，使用「老師自己申請的 AI API 金鑰」產生閱讀題組或學習單，並匯出檔案或帶入測驗平台。

---

## 一、核心 Manifest 權限寫法（節錄）

```json
{
  "manifest_version": 3,
  "minimum_chrome_version": "116",
  "name": "範例閱讀理解出題小幫手",
  "short_name": "閱讀出題幫手",
  "version": "1.0.0",
  "description": "擷取網頁正文、框選截圖或公開影片素材，用自己的免費 AI 金鑰產生閱讀理解題組並匯出測驗檔。",
  "permissions": [
    "activeTab",
    "storage",
    "unlimitedStorage",
    "contextMenus",
    "scripting"
  ],
  "host_permissions": [
    "https://generativelanguage.googleapis.com/*"
  ],
  "content_security_policy": {
    "extension_pages": "script-src 'self'; object-src 'self'"
  }
}
```

*(若含分頁音訊轉錄功能，才按需加入 `tabCapture` 與 `offscreen`，並在權限理由明確寫出「僅在使用者主動按下錄製按鈕時擷取當前分頁」。)*

---

## 二、單一用途與權限理由（過審實戰寫法）

- **單一用途**：讓教師從公開網頁截圖、讀取全文或選取文字，使用自己的 AI 金鑰產生閱讀理解題組，並匯出成可導入測驗平台的檔案。
- **`activeTab`**：僅在使用者主動點擊擴充功能圖示或右鍵選單當下讀取目前分頁或擷取畫面，不在背景收集資料。
- **`storage` / `unlimitedStorage`**：在本機儲存金鑰、設定、截圖與題組草稿（截圖檔案較大需突破預設儲存上限），不傳送至開發者伺服器。
- **`contextMenus`**：在網頁選取文字時提供右鍵「用這段文字出題」快速入口。
- **`scripting`**：僅在使用者主動觸發時於目前分頁注入正文擷取腳本。
- **`https://generativelanguage.googleapis.com/*`**：使用教師自己的金鑰直接連線 Google Gemini 產生題目，不經開發者伺服器中轉。

---

## 三、這類外掛必避 3 大雷區

1. **版本提醒踩 `Blue Argon`**：若另有離線手動安裝版會 `fetch` 靜態 `version.json`，絕不可把 `version.json` 的欄位塞進 `innerHTML` 或當 `<a href>`；版本號必用正則驗證，連結必寫死常數，渲染必用 `createElement` + `textContent`。
2. **免費金鑰提醒**：在設定頁、說明與隱私權頁同步寫清楚「**請用個人 Gmail 帳號申請免費金鑰，不要用學校信箱**，並切勿截取含學生姓名或成績的畫面」。
3. **審核員無金鑰測試說明**：後台測試步驟務必寫明「請使用審查員自己的測試金鑰；未輸入金鑰時仍可檢視設定頁與工作台介面」，且提醒 Chrome 內建頁與商店頁不可截圖。
