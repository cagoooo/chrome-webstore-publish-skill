# 階段 1：Manifest V3、最小權限、基線鎖定與開發期避雷

這個階段檢查的是「會直接影響過審速度、甚至讓已安裝老師外掛突然被停用」的關鍵技術設計。

---

## 一、Manifest V3 必過基礎規格

- `"manifest_version": 3`（Chrome 商店已全面要求 MV3）。
- `"version"`：1 至 4 段由點分隔的整數（每段 `0～65535`，例如 `1.0.0`），每次上傳新版都必須嚴格高於商店既有版本。
- **字元上限**：
  - `name`：≤ 75 字元，**不可用 `｜`、`|` 或多重頓號／斜線堆疊功能**（會觸發 `Yellow Argon`）。
  - `short_name`：≤ 12 字元。
  - `description`：≤ 132 字元（建議 60～90 字自然白話，避免內部工程術語）。
- **商店版不可有 `update_url`**：Chrome 商店會自動為商店版寫入更新來源，自行填寫會被退件或打包驗證擋下。
- **明確宣告安全原則**：
  ```json
  "content_security_policy": {
    "extension_pages": "script-src 'self'; object-src 'self'"
  }
  ```

---

## 二、最小權限設計與 `optional_host_permissions`

Google 審核對權限最敏感，原則是「**沒用到的一律不寫、能用 `activeTab` 就不用 `<all_urls>`、能選用的就不寫死**」：

1. **優先用 `activeTab`**：只要使用者主動點圖示或右鍵才讀取當下分頁，不需要申請全域網站讀取權限，審核速度會快非常多。
2. **跨校／多站點改用 `optional_host_permissions`**：
   - 若工具要給全國不同學校使用（例如各校獨立子網域校網），把廣泛網域放進 `optional_host_permissions`，等使用者在設定頁輸入自家網址或第一次點按鈕時才呼叫 `chrome.permissions.request(...)` 動態請求該站點授權。
   - 這樣既符合最小權限原則，也省去審查員質疑為何要讀取所有網站。
3. **跨校公開版去校化**：不要把單一學校網域或真實職員範例寫死在公開版預設值裡，改留空白預設值＋設定頁一鍵套用去識別化角色範例，並利用 `normalizeUrl` 讓老師只要貼學校首頁網址就自動補齊後台路徑。

---

## 三、權限基線鎖定（`store-baseline.json`）— 保護已安裝的使用者

### 為什麼一定要鎖定權限基線？

只要改版時比已上架版本**多出任何一條** `permissions`、`host_permissions` 或 `content_scripts.matches` 網域：
- Chrome 會在所有老師的電腦上**自動停用這個外掛**，跳出「需要新增權限，請重新啟用」的通知。
- 許多老師沒注意到通知，會直接以為外掛壞掉！

### 正確防護做法

1. 首次上架前就把長期需要的權限與網域一次規劃清楚。
2. 首次上架後，立刻執行以下指令建立權限基線檔：
   ```bash
   python scripts/preflight_check.py --ext-dir ./extension --baseline ./release/store-baseline.json --init-baseline
   ```
3. 日後每次改版送審前都帶上 `--baseline ./release/store-baseline.json`，只要不小心多出一條權限或網域，腳本會立刻中止並列出新增項目，強制人工確認。

---

## 四、未封裝擴充功能的 `key` 陷阱（重開 Chrome 就消失）

如果外掛先用「載入未封裝項目（Load unpacked）」在團隊或校內試用，**切勿事後在 `manifest.json` 加上 `key` 欄位來固定 ID**：

- **踩雷原理**：未封裝外掛原本的 ID 是由「資料夾絕對路徑的 SHA-256」算出。事後加 `key` 等於換成另一個 ID，按重新載入當下看似正常，但 Chrome 名冊會同時殘留新舊兩筆指向同一資料夾的紀錄，**關掉 Chrome 重開後因 ID 衝突，外掛會從清單整張消失且本機設定歸零**。
- **正解**：
  - 商店版上傳時不需要（也不應該）保留私自塞入的 `key`。
  - 若本機 Native Messaging 的 `allowed_origins` 需要預先知道未封裝 ID，由安裝程式直接用資料夾路徑（磁碟代號大寫、UTF-16LE 的 SHA-256 前 32 個 hex 轉 `a-p`）計算，同時也把正式上架後的商店 32 碼 ID 一併列入 `allowed_origins`。

---

## 五、免開開發人員模式的原生一鍵更新

一般老師不會開 `chrome://extensions` 打開開發人員模式按「更新」，改版後常要等 Chrome 背景輪詢數小時。

可以純用 Chrome 原生 API 在設定頁放一顆「🔄 檢查更新」與「⚡ 立即套用更新」按鈕（程式碼範本見 `assets/templates/native-update-snippet.js`）：
- **不新增任何權限**
- **不連線任何外部伺服器**
- **完全不踩 `Blue Argon` 遠端程式碼紅線**

原理：`background.js` 監聽 `chrome.runtime.onUpdateAvailable` 記下待套用的新版號；使用者按按鈕時呼叫 `chrome.runtime.requestUpdateCheck()`，確認有新版就呼叫 `chrome.runtime.reload()` 瞬間換上新版。

---

## 六、商店版 ZIP 與離線手動安裝版 ZIP 必須分流

若某些學校網路會封鎖 Chrome 商店，需要另外在官網放「手動安裝備用 ZIP」：
- **商店版 ZIP**：壓縮檔根目錄**直接是 `manifest.json`**（不可再包一層資料夾），且不含 `README.md` 與 `請先讀我.txt`。
- **手動安裝備用 ZIP**：外層包一層中文資料夾（方便老師解壓後直接「載入未封裝項目」），並由 `chrome.runtime.getManifest().update_url` 判斷：
  - **商店安裝版**（有 `update_url`）：絕不顯示「去官網下載新版 ZIP」，避免干擾 Chrome 自動更新。
  - **手動安裝版**（無 `update_url`）：才可讀取官網靜態 `version.json` 顯示更新提醒，且務必遵守 `Blue Argon` 安全渲染原則（只驗證版號格式、連結寫死常數、用 `textContent` 組 DOM）。
