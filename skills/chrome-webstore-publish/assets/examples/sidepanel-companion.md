# 脫敏實戰範例 ②：側邊欄（Side Panel）伴讀互動工具型

> 適用情境：把自家教學互動網站放進 Chrome 右側側邊欄，讓老師不用頻繁切換分頁，就能一鍵把目前網頁或影片字幕轉成測驗、截圖出題或派送網址給學生。

---

## 一、核心 Manifest 權限寫法（最小權限典範）

```json
{
  "manifest_version": 3,
  "minimum_chrome_version": "116",
  "name": "範例課堂側邊欄互動助手",
  "short_name": "課堂互動助手",
  "version": "1.0.0",
  "description": "在 Chrome 側邊欄直接使用課堂互動系統，一鍵將目前網頁文字或截圖整理成閱讀測驗並派送網址給學生。",
  "side_panel": {
    "default_path": "sidepanel.html"
  },
  "permissions": [
    "sidePanel",
    "activeTab",
    "scripting",
    "contextMenus",
    "storage"
  ],
  "host_permissions": [
    "https://your-org.github.io/*"
  ],
  "optional_host_permissions": [
    "<all_urls>"
  ]
}
```

> **過審關鍵**：把廣泛網站權限放進 `optional_host_permissions`（而非直接寫死在 `host_permissions`），等老師第一次按側邊欄按鈕時才彈出 Chrome 授權提示，審查員一眼就看出符合最小權限原則！

---

## 二、單一用途與權限理由（過審實戰寫法）

- **單一用途**：讓教師在 Chrome 側邊欄操作課堂互動系統，並於主動點擊按鈕時將目前分頁的文字、截圖或網址傳入側邊欄備課與派送。
- **`sidePanel`**：在瀏覽器側邊欄顯示課堂互動網頁，免切換分頁操作。
- **`activeTab` / `scripting`**：僅在教師主動點擊按鈕或右鍵選單當下讀取目前分頁的正文或選取文字。
- **`contextMenus`**：提供右鍵選單快速將選取文字帶入側邊欄或派送連結。
- **`storage`**：於本機記住介面偏好，並透過 `storage.session` 將右鍵動作安全傳遞給側邊欄。
- **主機權限**：`https://your-org.github.io/*` 為側邊欄內嵌之教學互動網站，讓側邊欄與一般分頁共用教師登入狀態；選用之所有網站權限僅在教師首次按下擷取按鈕時請求，不在背景收集任何資料。
- **遠端程式碼**：勾選「否」。所有擴充功能邏輯都在套件內，側邊欄僅透過 iframe 顯示既有互動網站並以 `postMessage` 驗證來源後傳遞文字素材。

---

## 三、這類外掛必避 2 大雷區

1. **關閉側邊欄等於頁面銷毀**：老師在側邊欄出好題目若誤點右上角 ✕，再打開會是全新畫面。務必在內嵌網頁端自動將表單草稿暫存到 `localStorage`，重開即顯示「已還原上次草稿」。
2. **影片字幕擷取**：若要讀影片字幕，不應呼叫未公開的內部私有介面或偽裝用戶端，而應模擬使用者操作開啟公開轉錄稿面板讀取文字後再還原畫面。
