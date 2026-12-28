/**
 * 免開 Chrome「開發人員模式」的原生一鍵更新範本
 * 特色：100% 使用 Chrome 原生 API、零新增權限、不連外部網址、絕不踩 Blue Argon 退件
 */

/* ========== 1. 放在 background.js（Service Worker） ========== */

// 當 Chrome 在背景下載好商店新版時，記下待套用的版本號
chrome.runtime.onUpdateAvailable.addListener((details) => {
  if (details && details.version) {
    chrome.storage.local.set({ pendingUpdateVer: String(details.version) });
  }
});

// 每次安裝或升級完成後，清掉舊的待更新旗標
chrome.runtime.onInstalled.addListener(() => {
  chrome.storage.local.remove('pendingUpdateVer');
});

// 處理設定頁發來的「檢查更新」與「立即套用更新」請求
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || typeof msg.type !== 'string') return;

  if (msg.type === 'EXT_CHECK_UPDATE') {
    if (typeof chrome.runtime.requestUpdateCheck !== 'function') {
      sendResponse({ status: 'unsupported' });
      return;
    }
    chrome.runtime.requestUpdateCheck((status, details) => {
      if (chrome.runtime.lastError) {
        sendResponse({ status: 'error', message: chrome.runtime.lastError.message });
        return;
      }
      if (status === 'update_available' && details && details.version) {
        chrome.storage.local.set({ pendingUpdateVer: String(details.version) });
        sendResponse({ status: 'update_available', version: String(details.version) });
        return;
      }
      sendResponse({ status }); // 'no_update' 或 'throttled'
    });
    return true; // 非同步回傳
  }

  if (msg.type === 'EXT_APPLY_UPDATE') {
    chrome.storage.local.remove('pendingUpdateVer', () => {
      chrome.runtime.reload();
    });
    sendResponse({ ok: true });
  }
});

/* ========== 2. 放在 options.js（設定頁） ========== */

/**
 * 綁定設定頁的「檢查更新」按鈕與「立即套用更新」橫幅
 * HTML 需要三個元素：#btn-check-update、#update-banner、#btn-apply-update
 */
export async function initNativeUpdateControls() {
  const checkBtn = document.getElementById('btn-check-update');
  const banner = document.getElementById('update-banner');
  const bannerText = document.getElementById('update-banner-text');
  const applyBtn = document.getElementById('btn-apply-update');

  const currentVer = chrome.runtime.getManifest().version;

  function showPendingBanner(newVer) {
    if (!banner || !bannerText) return;
    bannerText.textContent = `發現新版本 v${newVer}（目前為 v${currentVer}），點擊按鈕即可立即更新。`;
    banner.hidden = false;
  }

  // 載入設定頁時先檢查背景是否已經下載好新版
  const stored = await chrome.storage.local.get('pendingUpdateVer');
  if (stored.pendingUpdateVer && stored.pendingUpdateVer !== currentVer) {
    showPendingBanner(stored.pendingUpdateVer);
  }

  if (checkBtn) {
    checkBtn.addEventListener('click', async () => {
      checkBtn.disabled = true;
      const orig = checkBtn.textContent;
      checkBtn.textContent = '檢查中…';
      try {
        const res = await chrome.runtime.sendMessage({ type: 'EXT_CHECK_UPDATE' });
        if (res && res.status === 'update_available' && res.version) {
          showPendingBanner(res.version);
        } else if (res && res.status === 'throttled') {
          alert('剛剛才檢查過更新，請稍候幾分鐘再試。');
        } else {
          alert(`目前已是最新版本（v${currentVer}）。`);
        }
      } finally {
        checkBtn.disabled = false;
        checkBtn.textContent = orig;
      }
    });
  }

  if (applyBtn) {
    applyBtn.addEventListener('click', () => {
      chrome.runtime.sendMessage({ type: 'EXT_APPLY_UPDATE' });
    });
  }
}
