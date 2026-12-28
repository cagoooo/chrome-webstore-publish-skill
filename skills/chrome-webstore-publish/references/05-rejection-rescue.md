# 階段 5：Google 審核退件救援手冊（Blue Argon／Yellow Argon 實戰）

收到「拒絕通知」信件或後台顯示退件時，**先讀原文、找出違規參照 ID 與被點名的確切片段**，切勿憑猜測大改或盲目申訴——多數情況下直接照違規點修改並重送新版，最快 1 天內就能重新過審。

> 提示：被退件的草稿**不需要先按取消審查**，改完程式升版後直接上傳新版即可送審。

---

## 一、退件代碼 `Blue Argon`：遠端代管的程式碼（MV3 嚴格審查）

### 常見症狀與誤區

- 退件理由：「Manifest V3 的其他規定：在 MV3 項目中加入遠端代管的程式碼」，信件通常會附上一小段被抓到的程式碼。
- **經典踩雷寫法**：
  1. HTML 裡引入外部 CDN `<script src="https://...">`。
  2. JS 裡使用 `eval(...)`、`new Function(...)` 或字串形式 `setTimeout("...", 100)`。
  3. **最容易被忽略的隱形地雷**：把從外部網站 `fetch` 回來的 JSON 或文字，直接組字串塞進 `innerHTML`／`insertAdjacentHTML`，或是把外部傳來的網址塞進 `<a href="${remote.url}">`。
- **切記**：Chrome 商店審查是抽查且規則會收緊。**「前五版都有過」絕不是免死金牌**，舊寫法可能在某次改版突然被抓。

### 5 步根治修法（修完通常 1 天內過審）

1. **外部資料白名單清洗**：從 `fetch` 讀回來的 JSON 只保留必要的純文字欄位並做嚴格格式驗證（例如版本號只接受 `/^\d+(\.\d+){0,3}$/`，更新說明只收字串陣列）。
2. **跳轉網址一律寫死在程式碼常數**：下載頁、官網、商店連結全部寫成常數（`const STORE_URL = '...'`），不用遠端 JSON 回傳的網址當 `href`。
3. **全面停用 `innerHTML` 渲染動態內容**：改用安全 DOM API：
   ```js
   const box = document.getElementById('update-banner');
   const text = document.createTextNode(`有新版本 v${info.version}，`);
   const link = document.createElement('a');
   link.href = INSTALL_URL; // 寫死常數，不取自遠端
   link.target = '_blank';
   link.rel = 'noopener noreferrer';
   link.textContent = '查看更新說明';
   box.replaceChildren(text, link);
   ```
4. **全專案清查每一處**：執行 `python scripts/preflight_check.py --ext-dir ./extension --strict`，把所有出現 `BLUE_ARGON_*` 的檔案與行號逐一清乾淨。
5. **補上防回歸測試**：餵入惡意假資料（例如說明文字夾帶 `<img id="pwn">`、網址指向不明網域），驗證頁面上沒有產生 `#pwn` 節點、文字按字面安全顯示、連結仍指向寫死常數。

---

## 二、退件代碼 `Yellow Argon`：商店垃圾內容與關鍵字堆疊

### 常見症狀與真實踩雷點

- 退件理由：「商店中的垃圾內容和刊登位置」「商品說明包含過多關鍵字」。
- 特別容易在**第一次送審**或**從不公開切換成公開**時觸發自動防垃圾掃描。
- **高機率踩雷寫法**：
  1. `manifest.json` 的 `name` 用分隔線塞多項功能，例如：`○○小幫手｜功能A、功能B、功能C`。
  2. 商店長說明連續用斜線列舉 4 個以上職稱或單位，例如：`專為資訊／教學／生教／事務／輔導組長設計`。
  3. 商店長說明連續用頓號堆疊 5 個以上功能或關鍵字詞。
  4. 商店長說明正文裡貼了一長串 4 條以上的外部網址清單。

### 4 步根治修法

1. **還原乾淨名稱與自然摘要**：
   - `name` 只留品牌名加必要括號（例如 `公文自動填入小幫手（○○市公文系統）`），拿掉所有 `｜`、`|`、頓號與斜線。
   - `description` 寫成 60～90 字順暢白話一句話。
2. **重寫商店長說明（600～950 字自然段落）**：
   - 職稱與對象改用自然統稱（例如「各級學校的行政承辦人員與處室主管」）。
   - 功能分 3～4 小段，每段用完整句子描述實際使用情境，不堆砌名詞清單。
   - 網址全部移到後台專欄（Homepage URL / Support URL / Privacy Policy URL），正文結尾只寫「完整教學影片與說明請參閱上方首頁與支援連結」。
3. **執行自動防呆驗證**：
   ```bash
   python scripts/preflight_check.py --ext-dir ./extension --listing ./docs/store/listing.md
   ```
   確認零 `YELLOW_ARGON_*` 失敗。
4. **同步升版並合併送審**：先傳新版草稿（不加 `--publish`）→ 到後台 `/edit/listing` 貼上新版乾淨說明並儲存草稿 → 核對 `/edit/distribution` 瀏覽權限 → 按「提交審查」。

---

## 三、其他常見退件原因快速對照表

| 退件狀況 | 常見原因 | 快速修正方式 |
|---|---|---|
| **權限過度要求（Broad Host Permissions）** | 其實只用當下分頁或少數網站，卻在 `host_permissions` 寫了 `<all_urls>` | 改用 `activeTab` 或 `optional_host_permissions`，並把未用到的權限從 `manifest.json` 移除 |
| **隱私權政策不一致或失效** | 隱私權網址回 404、需要登入才看得到，或程式會傳資料到第三方但政策寫「完全不傳資料」 | 確認隱私頁公開可匿名瀏覽（HTTP 200），且逐項對齊真實網路請求 |
| **無法驗證核心功能** | 外掛需要金鑰或登入封閉系統，但送審表單沒寫測試說明 | 在後台填清楚審核員測試步驟（無金鑰可看哪些畫面、若有線上示範頁或影片附連結） |
| **視覺素材不符規範** | 截圖尺寸不是 `1280×800`／`640×400`、含透明底、或畫面露出真實個資 | 套用 `assets/templates/store-screenshot-frame.html` 輸出 24 位元無透明底 PNG，畫面改用 100% 虛構資料 |
| **違反單一用途（Single Purpose）** | 說明把無關功能全塞一起，讓審核員看不出核心焦點 | 收斂商店說明與單一用途敘述，聚焦於單一明確工作流程 |
