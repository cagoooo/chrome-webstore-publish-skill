# 階段 0：開發者帳號、素材規格與 API v2 憑證準備

## 一、註冊 Chrome Web Store 開發者帳號

1. 前往 Chrome Web Store Developer Dashboard（`https://chrome.google.com/webstore/devconsole`）。
2. **建議使用個人 Gmail 帳號**，不要使用學校或公司 Google Workspace 帳號：
   - 學校管理員常對 Workspace 網域限制開發者功能、付款或 API 免費額度。
   - 若外掛引導使用者申請 Google AI Studio（Gemini）免費金鑰，同樣要提醒用個人 Gmail 申請，學校信箱通常沒有免費額度。
3. 繳交一次性 5 美元開發者註冊費（同一開發者帳號最多可發布 20 個項目）。
4. 到「帳戶（Account）」分頁填入聯絡信箱並完成驗證，同時為該 Google 帳號開啟**兩步驟驗證（2FA）**（未開 2FA 無法發布更新）。

---

## 二、送審必備 5 項素材與規格檢查

| 項目 | 建議規格與必避雷區 |
|---|---|
| **擴充功能圖示（Icon）** | `128×128` PNG（另附 `16`/`32`/`48` 給工具列），畫面清楚、留適度邊距，縮到 16px 仍可辨識 |
| **商店截圖（Screenshots）** | `1280×800` 或 `640×400`，**24 位元 PNG 或 JPEG（不可有透明底）**，建議 3～5 張展示核心操作流程 |
| **小宣傳圖（Small promo tile）** | `440×280`，**24 位元 PNG 或 JPEG（無透明底）**，放上大圖示、外掛名稱與一句核心用途 |
| **公開隱私權政策網址** | 必須是公開免登入即可讀取的網址（例如 GitHub Pages `privacy-policy.html`）；正文不要寫死小版號（如 `v1.0.3`），免得每次小升版都得重改 |
| **乾淨商店版 ZIP** | 根目錄直接是 `manifest.json`，全正斜線路徑，不含 `.git`、`node_modules`、測試檔、`.env`、說明 `.md` 或本機工具批次檔 |

### 截圖去識別化鐵律

- **絕不可直接擷取真實校務系統、公文系統、學生成績單或真實教師／學生姓名**。
- 建議做法：建立一套全虛構資料的示範畫面（例如「範例國小」「王小明」「1150000123」），或套用本技能附帶的 `assets/templates/store-screenshot-frame.html`，自動加上大字中文標題、副標與「畫面為示意（虛構資料）」標籤，輸出標準 `1280×800` 與 `440×280` 圖片。

---

## 三、設定 Chrome Web Store API v2 自動上傳憑證（選配但強烈推薦）

首次上架必須先在後台建立項目拿到 32 碼 **項目 ID（Item ID）**；從第 2 版開始，設定好 API v2 憑證即可用 `scripts/cws_release.py` 一鍵上傳與送審。

> **安全鐵律**：憑證檔一律放在專案外的 `~/.config/chrome-webstore/`，**嚴禁放進專案資料夾、嚴禁提交到 Git、嚴禁貼到對話視窗**。

### 取得發布者編號（Publisher ID）

在 Chrome 開發人員資訊主頁左側點「帳戶（Account）」或觀察後台網址 `.../devconsole/<發布者編號>/...`，那串 `8-4-4-4-12` 格式的 UUID 就是發布者編號。

- 請將它存進 `~/.config/chrome-webstore/publisher_id.txt`（只放一行 UUID），或放進環境變數 `CWS_PUBLISHER_ID`。
- **切勿把發布者編號寫死在公開 GitHub Repo 的腳本或文件裡！**

### 避雷：GitHub Secret Scanning 誤報「OpenVSX Access Token Public leak」

Chrome 商店的發布者編號是 `8-4-4-4-12` UUID，格式與 OpenVSX 權杖完全相同。若寫進公開專案，GitHub Secret scanning 常會誤報 `OpenVSX Access Token Public leak`：

1. **預防**：腳本改讀環境變數 `CWS_PUBLISHER_ID` 或專案外的 `publisher_id.txt`，完全不把 UUID 放進公開程式碼。
2. **已觸發時的查證與解除**：
   - 先核對被標記的字串是否確實就是 DevConsole 網址裡的發布者 UUID，而非 `client_secret`、`refresh_token` 或 `private_key`（發布者編號只是公開帳號識別碼，別人拿到沒有憑證也無法上傳）。
   - 確認為誤報後，在 GitHub Repo 的 `Security → Secret scanning` 將該警示關閉並選 **False positive**，同時把腳本改成從環境變數讀取。

### 憑證方案 A：OAuth 2.0 更新權杖（適合一般開發者）

1. 用同一個開發者 Google 帳號開啟 Google Cloud Console，建立或選擇專案，啟用 **Chrome Web Store API**。
2. 在「OAuth 同意畫面」選擇「外部」，填入應用程式名稱與聯絡信箱，並在「測試使用者」加入自己的開發者信箱。
3. 到「憑證」建立「OAuth 用戶端 ID」（類型選「網路應用程式」），授權重新導向 URI 加入 `https://developers.google.com/oauthplayground`。
4. 開啟 `https://developers.google.com/oauthplayground`，點右上角齒輪勾選「Use your own OAuth credentials」，填入剛取得的 Client ID 與 Client Secret。
5. 在 Scope 輸入 `https://www.googleapis.com/auth/chromewebstore` 按授權，登入開發者帳號後點「Exchange authorization code for tokens」取得 `refresh_token`。
6. 在 `~/.config/chrome-webstore/credentials.json` 建立檔案：

```json
{
  "publisher_id": "<你的發布者 UUID>",
  "client_id": "<你的 OAuth Client ID>",
  "client_secret": "<你的 OAuth Client Secret>",
  "refresh_token": "<你的 Refresh Token>"
}
```

### 憑證方案 B：服務帳戶（Service Account，適合長期穩定自動化）

1. 同樣在 Google Cloud Console 啟用 **Chrome Web Store API**，建立一個服務帳戶（不需額外附加 GCP 角色）。
2. 為該服務帳戶建立 JSON 金鑰，存到 `~/.config/chrome-webstore/service-account.json`（可在同資料夾另外建立 `publisher_id.txt` 記錄發布者 UUID）。
3. 回到 Chrome 開發人員資訊主頁 →「帳戶」→ 將該服務帳戶的電子郵件綁定為授權發布帳號（目前每個發布者帳號限綁定一個服務帳戶）。
4. 本技能的 `scripts/cws_release.py` 會自動偵測該檔案，透過本機 `node` 內建 `crypto` 簽署短效 RS256 JWT 換取權杖，零外部套件相依，也不會印出私鑰或權杖。
