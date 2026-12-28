# Chrome 線上應用程式商店從零上架開源 Skill 設計規格

- 日期：2026-12-28
- 專案名稱：`chrome-webstore-publish-skill`
- Skill 名稱：`chrome-webstore-publish`
- 授權：MIT
- 目標對象：全國教師、學校行政組長與教育科技開發者，透過 Claude Code、Codex、Antigravity（Gemini）、Cursor 等 AI Agent 跟著標準化流程將 Chrome 擴充功能順利通過 Google 審核並上線

## 一、核心目標與範圍

整合三個已成功通過 Chrome 線上應用程式商店審核並持續更新的教學與行政外掛實戰經驗（AI 金鑰出題型、側邊欄互動型、學校網頁自動化型），全部完成去識別化後，做成：

1. **三家通用 Skill 本體**（`skills/chrome-webstore-publish/`）：
   - `SKILL.md`：YAML Frontmatter 僅含 `name` 與 `description`（單行、≤ 1024 字元、不含尖括號），正文為 6 階段標準化工作流與漸進式載入索引
   - `scripts/`：3 支跨平台純 Python 3.9+ 自動化小工具（零外部相依）
   - `references/`：6 份按階段拆分的避雷手冊
   - `assets/templates/`：可直接套用的隱私權政策 HTML、合規商店說明範本、權限基線 JSON、原生一鍵更新片段、1280×800 截圖框與 440×280 宣傳小圖 HTML 範本
   - `assets/examples/`：3 類過審外掛的脫敏完整範例
2. **Windows 雙擊啟動器**（`launchers/run-preflight.bat`，純 ASCII）：讓不熟終端機的老師也能直接拖曳或指定外掛資料夾跑自動體檢
3. **驗證封裝檔**（`dist/chrome-webstore-publish.skill`）：供支援 `.skill` 匯入的工具一鍵安裝
4. **GitHub Pages 一頁式介紹官網**（`docs/index.html`、`docs/llms.txt`）：淺色優先 RWD、圖解安裝教學、一鍵複製給 AI Agent 的啟動咒語、互動式上架前檢查清單、常見退件紅線對照表、完整頁尾
5. **自動化測試與去識別化守門**（`tests/test_all.py` + GitHub Actions CI）

## 二、3 支跨平台 Python 自動化腳本規格（相容 Python 3.9+，零第三方套件）

### 1. `scripts/preflight_check.py`（送審前 8 大自動體檢）
- 輸入：`--ext-dir <擴充功能資料夾>`、`--listing <商店說明檔（選填）>`、`--baseline <權限基線 JSON（選填）>`、`--init-baseline`（產生／更新權限基線）、`--json`（輸出結構化報告）
- 檢查項目：
  1. **Manifest V3 基礎與字數上限**：`manifest_version === 3`、`version` 符合 Chrome 格式（1～4 段 0～65535 整數）、`name` ≤ 75、`short_name` ≤ 12、`description` ≤ 132、存在 128×128 圖示、不含 `update_url`、警告不可為未封裝版本誤加 `key`
  2. **引用檔案完整度**：檢查 `icons`、`action.default_icon`、`background.service_worker`、`options_page` / `options_ui.page`、`side_panel.default_path`、`content_scripts` 的 `js` / `css` 是否實際存在
  3. **Yellow Argon 防呆（關鍵字堆疊）**：
     - `manifest.name` 不含 `｜`、`|`、頓號或斜線連續列舉
     - 若提供商店說明檔，檢查不含 4 項以上連續斜線列舉（`A／B／C／D`）與 5 項以上連續頓號列舉（`A、B、C、D、E`），以及正文不堆疊 4 條以上網址、建議長度 300～1500 字提醒
  4. **Blue Argon 防呆（遠端代管程式碼風險）**：
     - 掃描 `.js` / `.mjs` 是否含遠端 `<script src="http...">`、`eval(`、`new Function(`
     - 偵測常見「網路資料直接拼 `innerHTML` / `insertAdjacentHTML`」高風險模式（給明確檔名與行號警示）
  5. **權限基線鎖定把關**：比對 `permissions`、`optional_permissions`、`host_permissions`、`optional_host_permissions` 與 `content_scripts.matches` 的主機；若有比 `store-baseline.json` 新增的權限直接回報錯誤（提醒升級時 Chrome 會自動停用使用者外掛要求重新同意）
  6. **機密、金鑰與發布者 UUID 掃描**：掃描 Google API Key (`AIzaSy...`)、私鑰 PEM (`BEGIN PRIVATE KEY`)、疑似發布者 UUID（在公開專案腳本中硬編碼）、`.env` / `credentials.json` / `service-account.json` 殘留在外掛目錄
  7. **雜物檔案檢查**：偵測 `.git`、`node_modules`、`__pycache__`、`.DS_Store`、`Thumbs.db`、測試檔與備份檔
  8. **退出碼契約**：0 = 全過（可有提示 WARN）；1 = 有阻擋性 FAIL 項目必須修正

### 2. `scripts/cws_release.py`（跨平台升版、正斜線安全打包與 Chrome Web Store API v2 送審）
- 輸入：`--ext-dir`、`--out-dir`、`--name`（壓縮檔前綴）、`--bump patch|minor`、`--set-version X.Y.Z`、`--changelog`（選填 `CHANGELOG.json` 同步）、`--notes`、`--dry-run`、`--no-upload`、`--publish`、`--defer`（`STAGED_PUBLISH`）、`--publish-only`、`--cancel-pending`、`--item-id`、`--publisher-id`、`--config-dir`（預設 `~/.config/chrome-webstore`）
- 核心設計：
  1. **保留原始換行（LF/CRLF）且用 `\g<1>` 正則更新版本號**：徹底避開 Windows `write_text` 破壞換行與 Python `\1` 接數字群組誤判
  2. **純 Python 正斜線安全 ZIP 打包**：強制 POSIX `/` 路徑（避開 Windows `Compress-Archive` 反斜線地雷）、排除 `.git`/`node_modules`/`.md`/`.pem`/隱藏檔、打完立即重讀驗證根目錄有 `manifest.json`、版本號一致、無 `update_url`、無反斜線
  3. **API v2 雙憑證支援**：支援 `credentials.json`（OAuth Refresh Token）與 `service-account.json`（透過本機 `node` 內建 `crypto` 簽署 RS256 JWT，不需安裝任何 Python/npm 套件）；絕不在終端機印出權杖或私鑰
  4. **完整 API v2 狀態處理**：輪詢 `IN_PROGRESS` / `UPLOAD_IN_PROGRESS`，同時承認 `SUCCEEDED` / `SUCCESS` / `UPLOAD_SUCCESS`；支援 `:cancelSubmission` 撤回前次待審、`:publish` 送審、遇到 HTTP 400 給白話診斷提示（多半是已在待審查中）

### 3. `scripts/check_store_status.py`（公開商店頁版本與更新日期查詢）
- 輸入：`--item-id <32碼商店ID>`、`--url <完整商店網址>`、`--json`
- 功能：用標準庫 `urllib.request` 抓取 `https://chromewebstore.google.com/detail/<id>?hl=zh-TW`（附桌面 User-Agent 與合理逾時），解析目前正式上架版本號、更新日期與頁面標題，避開內建瀏覽器無法直接開 Chrome 商店頁的限制

## 三、去識別化與開源安全紅線

整個 Repo 必須通過自動化掃描驗證零外洩：
- 零真實個人電子郵件（一律使用 `your-email@example.com` 或佔位符）
- 零真實 Chrome Web Store 發布者 UUID
- 零本機開發路徑（不可含使用者磁碟代號與帳號路徑）
- 零真實學校後台網址、真實公文文號與真實教職員或學生姓名
- 零誤植校名，專案署名統一為「桃園市龍潭區石門國民小學・阿凱老師」（頁尾連至 `https://cagoooo.github.io/Akai/`）

## 四、驗收標準

1. `tests/test_all.py` 全數通過（覆蓋 3 支腳本正反案例、Red/Green 攔截驗證、去識別化全域掃描、Frontmatter 規範檢查）
2. `skill-creator` 的 `quick-validate.ts` 與 `package-skill.ts` 驗證通過並產出 `dist/chrome-webstore-publish.skill`
3. 本機三家 AI 工具全域技能區（`.gemini/config/skills/`、`.claude/skills/`、`.agents/skills/`）同步完成
4. 推上 GitHub 公開 Repo `cagoooo/chrome-webstore-publish-skill`，GitHub Actions 綠燈，實際檢查公開 GitHub Pages 官網可正常開啟並驗證頁尾連結與互動功能
