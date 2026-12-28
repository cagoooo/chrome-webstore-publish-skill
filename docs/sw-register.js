/**
 * 純靜態網站 Service Worker 註冊＋版本閘門＋RWD 立體浮動更新通知列
 * 特色：
 *  - 本機開發環境自動解除本專案 SW，避免快取干擾
 *  - 版本閘門（提交時間前綴比對），防 CDN 殘留舊版與同版重 build 假更新循環
 *  - 四重防護：刷新靜默期、ACK 記憶、同頁去重、點擊當下查 reg.waiting 統一走 applyUpdate
 *  - 首次安裝不自動重整頁面（HAD_CONTROLLER 保護）
 *  - 網址帶 ?swdemo=1 可直接預覽通知卡片樣式
 */
(function () {
  'use strict';

  var SCOPE_HINT = '/chrome-webstore-publish-skill/';
  var ACK_KEY = 'cws_skill_sw_ack_ver';
  var DISMISS_KEY = 'cws_skill_sw_dismiss_ver';
  var RELOAD_LOCK_KEY = 'cws_skill_sw_reloaded';

  var metaEl = document.querySelector('meta[name="build-version"]');
  var PAGE_VERSION = metaEl ? String(metaEl.getAttribute('content') || '').trim() : '';
  var IS_STAMPED = Boolean(PAGE_VERSION) && PAGE_VERSION.indexOf('__') !== 0;

  var params = new URLSearchParams(location.search);
  var DEMO_MODE = params.get('swdemo') === '1';
  var JUST_REFRESHED = params.has('__sw_refresh');
  var SILENCE_UNTIL = JUST_REFRESHED ? Date.now() + 15000 : 0;

  var IS_LOCALHOST =
    location.hostname === 'localhost' ||
    location.hostname === '127.0.0.1' ||
    location.hostname === '[::1]';

  function stampPrefix(v) {
    return String(v || '').replace(/-[0-9a-f]{7,}$/i, '');
  }

  /** 版本比對閘門：僅當候選版本確實比目前頁面版本更新時才回傳 true */
  function isNewerVersion(candidate, base) {
    if (!candidate || !base) return false;
    if (candidate.indexOf('__') === 0 || base.indexOf('__') === 0) return false;
    if (candidate === base) return false;
    var a = stampPrefix(candidate);
    var b = stampPrefix(base);
    if (a !== b) return a > b;
    // 同一分鐘不同 commit hash 才算更新
    return true;
  }

  // 導出供單元測試與除錯檢查
  window.__cwsSwVersionGate = {
    isNewerVersion: isNewerVersion,
    pageVersion: PAGE_VERSION,
  };

  function inSilence() {
    return Date.now() < SILENCE_UNTIL;
  }

  var SW_REG = null;
  var UPDATING = false;
  var ANNOUNCED_VER = '';
  var LATEST_VER = '';
  var HAD_CONTROLLER = Boolean(navigator.serviceWorker && navigator.serviceWorker.controller);

  function injectStyles() {
    if (document.getElementById('cws-sw-bar-style')) return;
    var st = document.createElement('style');
    st.id = 'cws-sw-bar-style';
    st.textContent = [
      '#sw-update-bar{position:fixed;right:24px;bottom:24px;z-index:9999;width:min(460px,calc(100vw - 28px));',
      'background:var(--paper,#fffdf8);color:var(--ink,#1e2a24);border:2px solid var(--brand,#1f513b);',
      'border-radius:18px;padding:16px 18px;box-shadow:0 6px 0 var(--brand,#1f513b),0 20px 40px rgba(16,38,28,.28);',
      'display:grid;grid-template-columns:auto 1fr;gap:12px 14px;align-items:center;',
      'font-family:"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif;animation:cwsSwIn .26s ease-out;}',
      '@keyframes cwsSwIn{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}',
      '@media (prefers-reduced-motion:reduce){#sw-update-bar{animation:none}}',
      '#sw-update-bar .sw-ico{width:46px;height:46px;border-radius:12px;background:var(--brand-light,#e7f2ec);',
      'color:var(--brand,#1f513b);display:grid;place-items:center;font-size:24px;flex:none;}',
      '#sw-update-bar .sw-title{font-size:1.06rem;font-weight:800;line-height:1.3;margin:0;}',
      '#sw-update-bar .sw-sub{font-size:0.9rem;color:var(--muted,#526058);line-height:1.45;margin:3px 0 0;}',
      '#sw-update-bar .sw-actions{grid-column:1 / -1;display:flex;gap:10px;justify-content:flex-end;align-items:center;flex-wrap:wrap;}',
      '#sw-go{border:0;border-radius:12px;background:var(--accent,#c8552d);color:#fff;font:inherit;font-size:0.96rem;',
      'font-weight:800;padding:10px 18px;min-height:44px;cursor:pointer;box-shadow:0 3px 0 rgba(0,0,0,.18);}',
      '#sw-go:hover{filter:brightness(1.06);}',
      '#sw-go:focus-visible,#sw-x:focus-visible{outline:3px solid var(--brand,#1f513b);outline-offset:2px;}',
      '#sw-x{border:1.5px solid var(--line,#dcd4c3);border-radius:12px;background:transparent;color:var(--ink,#1e2a24);',
      'font:inherit;font-size:0.94rem;font-weight:700;padding:10px 14px;min-height:44px;cursor:pointer;}',
      '@media (max-width:600px){',
      '#sw-update-bar{left:12px;right:12px;bottom:max(12px,env(safe-area-inset-bottom));width:auto;padding:14px 15px;}',
      '#sw-update-bar .sw-actions{display:grid;grid-template-columns:1fr auto;}',
      '#sw-go{width:100%;min-height:48px;}',
      '#sw-x{min-width:72px;min-height:48px;}',
      '}',
    ].join('');
    document.head.appendChild(st);
  }

  function applyUpdate() {
    if (UPDATING) return;
    UPDATING = true;
    var targetVer = LATEST_VER || ANNOUNCED_VER;
    if (targetVer) {
      try {
        sessionStorage.setItem(ACK_KEY, targetVer);
      } catch (e) { /* ignore */ }
    }
    var bar = document.getElementById('sw-update-bar');
    if (bar) bar.remove();

    if (DEMO_MODE) {
      UPDATING = false;
      return;
    }

    // 鐵則 G：在點擊當下讀取最新 SW_REG.waiting 送出 SKIP_WAITING
    if (SW_REG && SW_REG.waiting) {
      try {
        SW_REG.waiting.postMessage({ type: 'SKIP_WAITING' });
      } catch (e) { /* ignore */ }
      // 行動裝置給足 8 秒等待接管，仍未觸發 controllerchange 才以帶版本參數方式安全換頁
      setTimeout(function () {
        var u = new URL(location.href);
        if (targetVer) u.searchParams.set('__sw_refresh', targetVer);
        location.replace(u.toString());
      }, 8000);
    } else {
      var u2 = new URL(location.href);
      if (targetVer) u2.searchParams.set('__sw_refresh', targetVer);
      location.replace(u2.toString());
    }
  }

  function showUpdateBar(version, notes) {
    if (document.getElementById('sw-update-bar')) return;
    if (!DEMO_MODE) {
      if (inSilence()) return;
      if (version) {
        if (ANNOUNCED_VER === version) return;
        try {
          if (sessionStorage.getItem(ACK_KEY) === version) return;
          if (sessionStorage.getItem(DISMISS_KEY) === version) return;
        } catch (e) { /* ignore */ }
        if (IS_STAMPED && !isNewerVersion(version, PAGE_VERSION)) return;
        ANNOUNCED_VER = version;
        LATEST_VER = version;
      }
    }

    injectStyles();
    var bar = document.createElement('div');
    bar.id = 'sw-update-bar';
    bar.setAttribute('role', 'status');
    bar.setAttribute('aria-live', 'polite');

    var ico = document.createElement('div');
    ico.className = 'sw-ico';
    ico.setAttribute('aria-hidden', 'true');
    ico.textContent = '✨';

    var textBox = document.createElement('div');
    var title = document.createElement('p');
    title.className = 'sw-title';
    title.textContent = '網站有新版本可用！';

    var sub = document.createElement('p');
    sub.className = 'sw-sub';
    var shortTag = version ? '（' + stampPrefix(version) + '）' : '';
    sub.textContent =
      (notes && typeof notes === 'string'
        ? notes
        : '點一下重新整理，就能載入最新的上架避雷手冊與檢查工具') + shortTag;
    textBox.appendChild(title);
    textBox.appendChild(sub);

    var actions = document.createElement('div');
    actions.className = 'sw-actions';

    var goBtn = document.createElement('button');
    goBtn.id = 'sw-go';
    goBtn.type = 'button';
    goBtn.textContent = '🔄 立即更新';
    goBtn.addEventListener('click', applyUpdate);

    var closeBtn = document.createElement('button');
    closeBtn.id = 'sw-x';
    closeBtn.type = 'button';
    closeBtn.textContent = '稍後';
    closeBtn.addEventListener('click', function () {
      if (version) {
        try {
          sessionStorage.setItem(DISMISS_KEY, version);
        } catch (e) { /* ignore */ }
      }
      bar.remove();
    });

    actions.appendChild(goBtn);
    actions.appendChild(closeBtn);
    bar.appendChild(ico);
    bar.appendChild(textBox);
    bar.appendChild(actions);
    document.body.appendChild(bar);
  }

  if (DEMO_MODE) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', function () {
        showUpdateBar('2026.12.28-1100-demo123', '預覽模式：新版避雷手冊與大字體介面已就緒');
      });
    } else {
      showUpdateBar('2026.12.28-1100-demo123', '預覽模式：新版避雷手冊與大字體介面已就緒');
    }
    return;
  }

  if (!('serviceWorker' in navigator)) return;

  // 本機開發環境或未蓋章開發版：主動解除本專案範圍的殘留 SW
  if (IS_LOCALHOST || !IS_STAMPED) {
    navigator.serviceWorker
      .getRegistrations()
      .then(function (regs) {
        regs.forEach(function (r) {
          if (IS_LOCALHOST || r.scope.indexOf(SCOPE_HINT) !== -1) {
            r.unregister().catch(function () {});
          }
        });
      })
      .catch(function () {});
    return;
  }

  function queryWorkerVersion(worker) {
    return new Promise(function (resolve) {
      if (!worker) {
        resolve(null);
        return;
      }
      try {
        var ch = new MessageChannel();
        var timer = setTimeout(function () {
          resolve(null);
        }, 1500);
        ch.port1.onmessage = function (ev) {
          clearTimeout(timer);
          resolve(ev.data && typeof ev.data.version === 'string' ? ev.data.version : null);
        };
        worker.postMessage({ type: 'GET_VERSION' }, [ch.port2]);
      } catch (e) {
        resolve(null);
      }
    });
  }

  function inspectWaitingWorker(worker, notes) {
    if (!worker || !navigator.serviceWorker.controller) return;
    queryWorkerVersion(worker).then(function (waitingVer) {
      // 若舊 SW 未回報版本採 fail-open；若有回報則必過版本閘門
      if (waitingVer && !isNewerVersion(waitingVer, PAGE_VERSION)) {
        return;
      }
      showUpdateBar(waitingVer || LATEST_VER, notes);
    });
  }

  navigator.serviceWorker
    .register('./sw.js', { updateViaCache: 'none' })
    .then(function (reg) {
      SW_REG = reg;
      if (reg.waiting && navigator.serviceWorker.controller) {
        inspectWaitingWorker(reg.waiting);
      }
      reg.addEventListener('updatefound', function () {
        var nw = reg.installing;
        if (!nw) return;
        nw.addEventListener('statechange', function () {
          if (nw.state === 'installed' && navigator.serviceWorker.controller) {
            inspectWaitingWorker(nw);
          }
        });
      });
      setInterval(function () {
        reg.update().catch(function () {});
      }, 5 * 60 * 1000);
    })
    .catch(function () {});

  navigator.serviceWorker.addEventListener('controllerchange', function () {
    // 鐵則 J：首次安裝透過 clients.claim() 接管頁面時不可重整
    if (!HAD_CONTROLLER) {
      HAD_CONTROLLER = true;
      return;
    }
    try {
      if (sessionStorage.getItem(RELOAD_LOCK_KEY)) return;
      sessionStorage.setItem(RELOAD_LOCK_KEY, '1');
      setTimeout(function () {
        try {
          sessionStorage.removeItem(RELOAD_LOCK_KEY);
        } catch (e) { /* ignore */ }
      }, 4000);
    } catch (e) { /* ignore */ }
    location.reload();
  });

  // 輔助輪詢 version.json：僅在確為更新版本時主動請 SW 抓更新，待 waiting 就緒或顯示提示
  function checkVersionFile() {
    if (inSilence()) return;
    fetch('./version.json?t=' + Date.now(), { cache: 'no-store' })
      .then(function (res) {
        return res.ok ? res.json() : null;
      })
      .then(function (data) {
        if (!data || typeof data.version !== 'string') return;
        if (!isNewerVersion(data.version, PAGE_VERSION)) return;
        LATEST_VER = data.version;
        if (SW_REG) {
          SW_REG.update()
            .then(function () {
              if (SW_REG.waiting) {
                inspectWaitingWorker(SW_REG.waiting, data.notes);
              } else {
                showUpdateBar(data.version, data.notes);
              }
            })
            .catch(function () {
              showUpdateBar(data.version, data.notes);
            });
        } else {
          showUpdateBar(data.version, data.notes);
        }
      })
      .catch(function () {});
  }

  ['focus', 'online', 'pageshow'].forEach(function (evName) {
    window.addEventListener(evName, checkVersionFile);
  });
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') checkVersionFile();
  });
  setTimeout(checkVersionFile, 8000);
  setInterval(checkVersionFile, 3 * 60 * 1000);
})();
