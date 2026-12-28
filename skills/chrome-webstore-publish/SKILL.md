---
name: chrome-webstore-publish
description: 引導開發者與教師從零將 Chrome 擴充功能安全上架至 Chrome 線上應用程式商店並順利通過 Google 審核的完整實戰工作流，涵蓋開發者帳號準備、Manifest V3 最小權限與基線鎖定、送審前自動化體檢、自然白話商店文案與隱私權政策撰寫、安全正斜線 ZIP 打包、不公開試跑轉公開兩段送審、Chrome Web Store API v2 自動更新、以及 Blue Argon 與 Yellow Argon 真實退件救援。當使用者要上架 Chrome 擴充功能、準備送審資料、排查退件通知、打包商店 ZIP、設定自動發布腳本或避免升級停用外掛時使用。
---

# Chrome 線上應用程式商店：從零上架與過審避雷工作流

這套技能協助 AI Agent 帶領老師、行政人員與獨立開發者，一步步把 Chrome 擴充功能（Manifest V3）送進 Chrome 線上應用程式商店並快速通過 Google 審核。

## 執行總原則

1. **先跟開發者對齊現況與規劃，拿到共識再動手**：不要一收到請求就直接改檔或亂猜設定。先自行讀取外掛資料夾的 `manifest.json` 與程式碼掌握事實，再針對關鍵決策與開發者對齊（目前處於哪個階段、外掛屬於哪一類、是否已用個人 Gmail 註冊開發者帳號、隱私權頁託管位置、首次是否先採「不公開 Unlisted」試跑、以及有無真實校名或個資須去識別化）。對齊後先列出 5～8 行清楚的執行計畫，經開發者確認才開始修改程式、撰寫文案或打包。
2. **先體檢再打包，先驗證再送審**：送審前一律先執行 `scripts/preflight_check.py`，所有阻擋性 `FAIL` 清零才能打包。
3. **嚴守最小權限與個資防線**：不寫死 API Key、不硬編碼發布者 UUID、截圖只用虛構資料、改版不隨意新增權限（避免升級時 Chrome 自動停用使用者外掛）。
4. **憑證永遠放專案外**：OAuth 憑證與服務帳戶金鑰放在 `~/.config/chrome-webstore/`，絕不放進專案目錄、不提交到 Git、不印在終端機或聊天室。
5. **按需載入參考手冊**：對齊使用者目前處於哪個階段後，只讀取該階段需要的 `references/*.md` 與 `assets/` 範本，避免把全部文件一次塞進上下文。

---

## 判斷使用者所在階段與前置對齊

動手前先讀外掛的 `manifest.json`（能自己查的事實不要反問），接著向開發者確認尚未定案的決策（帳號現況、公開或不公開試跑、隱私頁網址、去識別化邊界），整理成簡短計畫取得同意後，再對應到以下六大階段執行：

| 階段 | 情境判斷 | 先讀哪份手冊 | 要跑哪支工具／範本 |
|---|---|---|---|
| **階段 0：準備與帳號** | 還沒註冊開發者帳號、還沒準備圖片或 API 憑證 | [01-account-and-prep.md](references/01-account-and-prep.md) | `assets/templates/store-screenshot-frame.html` |
| **階段 1：程式與權限體檢** | 外掛寫好了，準備首次上架或改版送審 | [02-manifest-and-permissions.md](references/02-manifest-and-permissions.md) | `scripts/preflight_check.py`、`assets/templates/store-baseline.json`、`assets/templates/native-update-snippet.js` |
| **階段 2：文案與隱私頁** | 需要撰寫商店說明、單一用途、權限理由、隱私權政策 | [03-store-listing-and-privacy.md](references/03-store-listing-and-privacy.md) 與 [06-case-patterns.md](references/06-case-patterns.md) | `assets/templates/store-listing.md`、`assets/templates/privacy-policy.html`、`assets/examples/*.md` |
| **階段 3：首次打包與上架** | 第一次打包 ZIP、到後台上傳並選擇先不公開試跑 | [04-devconsole-and-visibility.md](references/04-devconsole-and-visibility.md) | `scripts/cws_release.py --dry-run` |
| **階段 4：後續升版與自動送審** | 已上架外掛要改版、換版號、API v2 上傳、不公開轉公開 | [04-devconsole-and-visibility.md](references/04-devconsole-and-visibility.md) | `scripts/cws_release.py` |
| **階段 5：過審驗證與退件救援** | 查商店是否已上線、收到 `Blue Argon`／`Yellow Argon` 拒絕通知 | [05-rejection-rescue.md](references/05-rejection-rescue.md) | `scripts/check_store_status.py` |

---

## 六階段標準作業流程

### 階段 0：從無到有準備（首次上架必做）

1. 引導使用者以**個人 Gmail 帳號**註冊 Chrome Web Store Developer Dashboard（一次性 5 美元註冊費、驗證聯絡信箱並開啟兩步驟驗證）。不要用學校或組織帳號管理，避免受網域政策限制。
2. 備妥必備視覺素材（**24 位元 PNG 或 JPEG，無透明底，不可含任何真實個資**）：
   - 商店圖示：`128×128`
   - 商店截圖：`1280×800` 或 `640×400`（建議 3～5 張，可用 `assets/templates/store-screenshot-frame.html` 包上中文標題框）
   - 小宣傳圖：`440×280`
3. 確認有一個公開可讀取的**隱私權政策網址**（例如 GitHub Pages 的 `privacy-policy.html`）。
4. 細節見 [references/01-account-and-prep.md](references/01-account-and-prep.md)。

### 階段 1：送審前自動化體檢（不可跳過）

在擴充功能專案執行送審前體檢：

```bash
python <skill_dir>/scripts/preflight_check.py --ext-dir ./extension --listing ./docs/store/listing.md --baseline ./release/store-baseline.json
```

檢查重點（細節見 [references/02-manifest-and-permissions.md](references/02-manifest-and-permissions.md)）：
- **Manifest V3 規範與字數**：`name` ≤ 75 字元、`short_name` ≤ 12 字元、`description` ≤ 132 字元、具備 `icons["128"]`、不可包含 `update_url`。
- **Yellow Argon 防呆**：`name` 不可用 `｜`、`|` 或多重頓號／斜線堆疊功能；商店長說明不可出現 4 項以上連續斜線或 5 項以上連續頓號列舉。
- **Blue Argon 防呆**：無遠端 `<script src="http...">`、無 `eval` / `new Function`、所有將網路字串放進 DOM 的程式碼均改用 `document.createElement` + `textContent` + `replaceChildren`。
- **權限基線鎖定**：首次上架確認權限清單後執行 `--init-baseline` 建立 `store-baseline.json`。日後改版只要多出一條權限或網域就會攔截，避免升級時使用者外掛被 Chrome 自動停用。
- **未封裝 `key` 陷阱**：不要為了固定 ID 事後在已安裝的未封裝外掛 `manifest.json` 加上 `key`，否則使用者重開 Chrome 會整個消失。
- **原生免開發人員模式一鍵更新**：建議在設定頁內建 `chrome.runtime.onUpdateAvailable` + `requestUpdateCheck()` + `reload()`（見 `assets/templates/native-update-snippet.js`），不增權限、不踩 Blue Argon。

### 階段 2：撰寫商店文案、隱私權政策與權限理由

1. 先判斷外掛屬於哪一類（見 [references/06-case-patterns.md](references/06-case-patterns.md)）：
   - **AI 自備金鑰工具型**：參考 `assets/examples/ai-byok-tool.md`
   - **側邊欄伴讀互動型**：參考 `assets/examples/sidepanel-companion.md`
   - **網頁自動化／行政輔助型**：參考 `assets/examples/web-automation-helper.md`
2. 套用 `assets/templates/store-listing.md` 產出草稿，遵守三原則：
   - 商店長說明控制在 **600～950 字自然段落**，對象用自然統稱（例如「各級學校教師與行政人員」），不堆疊斜線／頓號職稱清單。
   - 官網、支援頁、隱私權政策全部填進後台專屬網址欄，**正文不堆一整排網址**；詳細 FAQ 與多語教學放獨立官網（例如 GitHub Pages）。
   - 逐條對照 `manifest.json` 的每個 `permissions` 與 `host_permissions` 寫出具體理由，沒用到的權限直接刪掉。
3. 套用 `assets/templates/privacy-policy.html` 產出公開隱私權頁，**內文不要寫死小版號**（避免每次修小 Bug 都要重改政策頁）。
4. 完整檢查清單見 [references/03-store-listing-and-privacy.md](references/03-store-listing-and-privacy.md)。

### 階段 3：安全打包與首次上架（建議先不公開試跑）

1. 先用 `--dry-run` 試跑打包並驗證 ZIP 結構（強制 POSIX 正斜線、根目錄必須有 `manifest.json`、自動排除 `.md`/`.env`/`.git`/`node_modules`）：

```bash
python <skill_dir>/scripts/cws_release.py --ext-dir ./extension --out-dir ./release/dist --name my-extension --dry-run
```

> 切勿在 Windows 使用 `Compress-Archive` 打包商店 ZIP，它會寫入反斜線路徑導致商店或部分系統解析異常。

2. 首次上架必須先在 Chrome 開發人員資訊主頁手動建立項目並上傳這份 ZIP，填妥「商店資訊」「隱私權做法」「發行」三個分頁。
3. **強烈建議首次先選「不公開（Unlisted）」**：只有拿到商店網址的人可安裝，先讓小範圍夥伴實測 1～2 週。確認穩定後，再到「發行」分頁切回「公開（Public）」並完成兩段確認彈窗送審。
4. 後台操作避雷（待審鎖定、取消審查 vs 取消發布、狀態頁慢半拍）見 [references/04-devconsole-and-visibility.md](references/04-devconsole-and-visibility.md)。

### 階段 4：後續改版自動化（Chrome Web Store API v2）

一次性把 OAuth 憑證（`credentials.json`）或服務帳戶金鑰（`service-account.json`）與發布者編號放進 `~/.config/chrome-webstore/`（設定步驟見 [references/01-account-and-prep.md](references/01-account-and-prep.md)），即可跨平台一鍵升版與送審：

```bash
# 1) 只改套件程式：自動升版 + 打包 + 上傳 + 送審
python <skill_dir>/scripts/cws_release.py --ext-dir ./extension --bump patch --item-id <ITEM_ID> --publish

# 2) 套件與商店說明文字要一起改：先只傳草稿（不加 --publish）→ 後台改說明存稿 → 後台按一次提交審查
python <skill_dir>/scripts/cws_release.py --ext-dir ./extension --bump minor --item-id <ITEM_ID>

# 3) 上一版還在待審查、但新版已含所有修正：自動撤審並改送新版
python <skill_dir>/scripts/cws_release.py --ext-dir ./extension --keep-version --item-id <ITEM_ID> --cancel-pending --publish

# 4) 草稿已上傳完成、只差送審
python <skill_dir>/scripts/cws_release.py --publish-only --item-id <ITEM_ID>
```

> 若專案同時維護「手動安裝備用 ZIP」（給無法連商店的環境），切記商店版 ZIP 根目錄直接放 `manifest.json`，而備用版則包一層資料夾；兩份產物務必分開管理。

### 階段 5：過審驗證與退件救援

1. **快速查核是否正式上線**（免開受限瀏覽器、比通知信快）：

```bash
python <skill_dir>/scripts/check_store_status.py --item-id <ITEM_ID>
```

當輸出顯示新版號且更新日期為最新日期，即代表已上線。使用者端 Chrome 會自動背景更新；若要當下立刻更新，開啟 `chrome://extensions` 打開開發人員模式按「更新」，或點外掛內建的一鍵更新鈕。

2. **若收到「拒絕通知」**：
   - 先到後台 `/edit/status` 或開發者 Gmail 讀完整**違規參照 ID**與**被點名片段**，絕不憑猜測亂改。
   - `Blue Argon`（遠端代管程式碼）或 `Yellow Argon`（關鍵字堆疊）請直接照 [references/05-rejection-rescue.md](references/05-rejection-rescue.md) 修正並補上防呆測試，被退件的版本**不用先取消審查**，直接升版上傳即可重送。
   - 若 GitHub Secret scanning 警告 `OpenVSX Access Token Public leak`，先核對是不是把 Chrome 商店發布者 UUID 寫進公開腳本造成誤報（修法見 [references/01-account-and-prep.md](references/01-account-and-prep.md)）。
