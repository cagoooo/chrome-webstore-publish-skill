# 🧩 Chrome 線上應用程式商店從零上架避雷 Skill（MIT 開源）

> **讓全國老師、行政組長與開發者，直接請自己的 AI Agent 照著實戰過審工作流走一遍，把專屬 Chrome 擴充功能安全送上商店！**

🌐 **中文介紹官網與互動檢查清單**：<https://cagoooo.github.io/chrome-webstore-publish-skill/>  
📦 **一鍵匯入封裝檔**：[`dist/chrome-webstore-publish.skill`](dist/chrome-webstore-publish.skill)

這套開源 Skill 整理自三款已正式上架 Chrome 線上應用程式商店的教育與行政外掛實戰經驗，已全面完成去識別化與機密清查，並把最常踩到的雷全部做成**跨平台純 Python 3 自動化小工具**（Windows / macOS / Linux 通用、零第三方套件相依）。

---

## ✨ 這套 Skill 幫你解決什麼痛點？

1. **從零到過審不迷路**：開發者帳號準備（個人 Gmail 避開學校網域限制）、素材尺寸規範、公開隱私權政策頁、單一用途與逐條權限理由、審核員測試步驟一次備齊。
2. **送審前自動攔截兩大真實退件**：
   - **`Blue Argon`（遠端代管程式碼）**：掃描遠端 `<script>`、`eval()` 與動態 `innerHTML` 風險行號，附完整安全 DOM 改法。
   - **`Yellow Argon`（關鍵字堆疊）**：自動檢查 `manifest.name` 分隔線堆疊，以及商店長說明 4 項以上連續斜線／5 項以上連續頓號列舉。
3. **保護已經安裝外掛的老師**：內建 `store-baseline.json` 權限基線鎖定，改版只要不小心多出一條權限或網域就立刻擋下，避免升級時 Chrome 自動停用老師的外掛。
4. **避開 Windows 打包與後台操作陷阱**：
   - 純 Python 寫入全 POSIX 正斜線 ZIP（徹底避開 Windows `Compress-Archive` 反斜線雷）。
   - 支援 Chrome Web Store API v2 自動上傳草稿、狀態輪詢（`IN_PROGRESS` / `SUCCEEDED`）、撤回舊待審（`--cancel-pending`，避免手殘誤按「取消發布」把正式版下架）。
   - 清楚拆解「先不公開（Unlisted）試跑 → 切公開（Public）兩段確認送審」與「套件＋說明文字一起改只審一次」的標準步驟。

---

## 🚀 快速安裝到你的 AI Agent

Skill 本體位於乾淨獨立的 [`skills/chrome-webstore-publish/`](skills/chrome-webstore-publish/)，`SKILL.md` Frontmatter 嚴守只有 `name` 與 `description` 兩欄，相容各大 AI 工具：

### Antigravity（Gemini）
```powershell
git clone https://github.com/cagoooo/chrome-webstore-publish-skill.git
Copy-Item -Recurse -Force ".\chrome-webstore-publish-skill\skills\chrome-webstore-publish" "$env:USERPROFILE\.gemini\config\skills\chrome-webstore-publish"
```

### Claude Code
```bash
git clone https://github.com/cagoooo/chrome-webstore-publish-skill.git
mkdir -p ~/.claude/skills
cp -r chrome-webstore-publish-skill/skills/chrome-webstore-publish ~/.claude/skills/
```

### Codex
```bash
git clone https://github.com/cagoooo/chrome-webstore-publish-skill.git
mkdir -p ~/.agents/skills
cp -r chrome-webstore-publish-skill/skills/chrome-webstore-publish ~/.agents/skills/
```

### Windows 老師免開終端機體檢
下載本 Repo 後，直接雙擊 [`launchers/run-preflight.bat`](launchers/run-preflight.bat)，把你的擴充功能資料夾拖曳進視窗按 Enter 即可看到繁體中文送審前體檢報告！

---

## 🧰 內含三支跨平台純 Python 3.9+ 工具（零外部套件）

| 腳本 | 功能 | 常用指令 |
|---|---|---|
| [`preflight_check.py`](skills/chrome-webstore-publish/scripts/preflight_check.py) | 送審前 8 大自動體檢（MV3、字數上限、Blue/Yellow Argon、權限基線、金鑰與敏感檔） | `python skills/chrome-webstore-publish/scripts/preflight_check.py --ext-dir ./extension --listing ./docs/store/listing.md --baseline ./release/store-baseline.json` |
| [`cws_release.py`](skills/chrome-webstore-publish/scripts/cws_release.py) | 安全升版（保留原換行）、POSIX 正斜線 ZIP 打包、Chrome Web Store API v2 上傳／送審／撤審 | `python skills/chrome-webstore-publish/scripts/cws_release.py --ext-dir ./extension --bump patch --item-id <ITEM_ID> --publish` |
| [`check_store_status.py`](skills/chrome-webstore-publish/scripts/check_store_status.py) | 免開商店網頁，直接查目前公開已發布版本與更新日期 | `python skills/chrome-webstore-publish/scripts/check_store_status.py --item-id <ITEM_ID>` |

> 憑證安全提醒：OAuth 憑證（`credentials.json`）、服務帳戶金鑰（`service-account.json`）與發布者編號（`publisher_id.txt`）請一律放在專案外的 `~/.config/chrome-webstore/`，絕不提交至 Git。

---

## 📂 目錄結構

```text
chrome-webstore-publish-skill/
├── skills/chrome-webstore-publish/      # 標準化 Skill 本體（三家 AI 工具通用）
│   ├── SKILL.md                         # 6 階段主工作流
│   ├── scripts/                         # 3 支跨平台 Python 自動化工具
│   ├── references/                      # 6 份按階段拆分的避雷手冊
│   └── assets/
│       ├── templates/                   # 隱私權頁、商店文案、權限基線、原生一鍵更新、截圖框產生器
│       └── examples/                    # 三類過審外掛的脫敏實戰範例
├── launchers/run-preflight.bat          # Windows 雙擊體檢啟動器（純 ASCII）
├── dist/chrome-webstore-publish.skill   # 驗證通過的一鍵匯入封裝檔
├── docs/                                # GitHub Pages 一頁式介紹官網與設計規格
└── tests/                               # 單元測試與去識別化全域守門測試
```

---

## 🏆 實戰經驗來源（已正式過審上架之公開作品）

本技能的流程與避雷經驗整合自以下三種不同類型的過審作品（所有範例皆已徹底去識別化）：

1. **AI 自備金鑰出題工具型**：[PIRLS 閱讀題組小幫手（pirls-questioncraft）](https://github.com/cagoooo/pirls-questioncraft)
2. **側邊欄伴讀互動型**：[剛好學 課堂互動助手（Akailao）](https://cagoooo.github.io/Akailao/extension.html)
3. **學校行政網頁自動化型**：[台灣學校公文自動填入小幫手（tw-school-gongwen-autofill）](https://github.com/cagoooo/tw-school-gongwen-autofill)

---

## 🧪 執行自動化測試

```bash
python tests/test_all.py
```

測試涵蓋三支 Python 腳本的紅綠驗證、Skill Frontmatter 規範驗證，以及全 Repo 零個資／零金鑰／零發布者 UUID／零本機路徑的自動守門掃描。

---

## 📄 授權條款

本專案採 [MIT License](LICENSE) 開源，歡迎全國教師社群、各縣市輔導團與開發者自由複製、改裝、應用於研習課程或發 PR 一起補充更多避雷經驗！

---

Made with ❤️ by [阿凱老師](https://cagoooo.github.io/Akai/)（桃園市龍潭區石門國民小學）
