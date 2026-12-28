#!/usr/bin/env node
/**
 * 產生官網全套 Favicon、PWA Icons（含 maskable）與 LINE / Facebook 社群分享 OG 圖（1200×630 PNG）。
 *
 * 執行方式（需 @napi-rs/canvas，可透過 NODE_PATH 指定本機 node_modules）：
 *   node scripts/generate-web-assets.mjs
 *
 * 字型搜尋順序：環境變數 CWS_FONT_PATH → 系統常見繁體中文字型（Noto Sans TC / 微軟正黑體）。
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { createCanvas, GlobalFonts } = require('@napi-rs/canvas');

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DOCS_DIR = path.join(ROOT, 'docs');
const ASSETS_DIR = path.join(DOCS_DIR, 'assets');
fs.mkdirSync(ASSETS_DIR, { recursive: true });

const FONT_CANDIDATES = [
  process.env.CWS_FONT_PATH,
  path.join(process.env.WINDIR || 'C:\\Windows', 'Fonts', 'msjhbd.ttc'),
  '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
  '/usr/share/fonts/truetype/noto/NotoSansTC-Bold.ttf',
  path.join(process.env.WINDIR || 'C:\\Windows', 'Fonts', 'NotoSansTC-VF.ttf'),
].filter(Boolean);

const fontPath = FONT_CANDIDATES.find((p) => fs.existsSync(p));
if (!fontPath) {
  console.error('找不到可用的中文字型，請設定環境變數 CWS_FONT_PATH 指向 NotoSansTC-Bold.ttf 或 msjhbd.ttc');
  process.exit(1);
}
GlobalFonts.registerFromPath(fontPath, 'BrandTC');
console.log('使用字型：', path.basename(fontPath));

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function drawBrandMark(ctx, size, maskable = false) {
  const pad = maskable ? size * 0.14 : 0;
  const inner = size - pad * 2;
  const rad = maskable ? 0 : size * 0.22;

  // 背景（maskable 全滿底色，一般版圓角方塊）
  const bgGrad = ctx.createLinearGradient(0, 0, size, size);
  bgGrad.addColorStop(0, '#1f513b');
  bgGrad.addColorStop(1, '#143828');
  ctx.fillStyle = bgGrad;
  if (maskable) {
    ctx.fillRect(0, 0, size, size);
  } else {
    roundRect(ctx, 0, 0, size, size, rad);
    ctx.fill();
  }

  // 淡裝飾弧線
  ctx.save();
  ctx.translate(pad, pad);
  const cx = inner * 0.47;
  const cy = inner * 0.53;
  const r = inner * 0.28;

  ctx.strokeStyle = '#f6f2e8';
  ctx.lineWidth = Math.max(2, inner * 0.095);
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.arc(cx, cy, r, Math.PI * 0.25, Math.PI * 1.72);
  ctx.stroke();

  // 中心實心圓＋內點
  ctx.fillStyle = '#f6f2e8';
  ctx.beginPath();
  ctx.arc(cx, cy, inner * 0.115, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = '#1f513b';
  ctx.beginPath();
  ctx.arc(cx, cy, inner * 0.05, 0, Math.PI * 2);
  ctx.fill();

  // 右上「過審勾勾」赤陶橘徽章
  const bx = inner * 0.74;
  const by = inner * 0.27;
  const br = inner * 0.17;
  const accGrad = ctx.createLinearGradient(bx - br, by - br, bx + br, by + br);
  accGrad.addColorStop(0, '#e67d46');
  accGrad.addColorStop(1, '#c8552d');

  ctx.fillStyle = '#143828';
  ctx.beginPath();
  ctx.arc(bx, by, br + Math.max(1.5, inner * 0.032), 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = accGrad;
  ctx.beginPath();
  ctx.arc(bx, by, br, 0, Math.PI * 2);
  ctx.fill();

  // 白色勾勾
  ctx.strokeStyle = '#fffdf8';
  ctx.lineWidth = Math.max(1.8, inner * 0.048);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(bx - br * 0.42, by + br * 0.04);
  ctx.lineTo(bx - br * 0.08, by + br * 0.38);
  ctx.lineTo(bx + br * 0.46, by - br * 0.3);
  ctx.stroke();
  ctx.restore();
}

function renderIconPng(size, outPath, maskable = false) {
  const cv = createCanvas(size, size);
  const ctx = cv.getContext('2d');
  drawBrandMark(ctx, size, maskable);
  const buf = cv.toBuffer('image/png');
  fs.writeFileSync(outPath, buf);
  return buf;
}

/** 寫出標準多解析度 PNG-in-ICO 檔案（無須外部套件） */
function buildIco(entries) {
  const count = entries.length;
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0); // reserved
  header.writeUInt16LE(1, 2); // ICO type
  header.writeUInt16LE(count, 4);

  const dirEntries = [];
  let offset = 6 + count * 16;
  for (const { size, png } of entries) {
    const dir = Buffer.alloc(16);
    dir.writeUInt8(size >= 256 ? 0 : size, 0);
    dir.writeUInt8(size >= 256 ? 0 : size, 1);
    dir.writeUInt8(0, 2);
    dir.writeUInt8(0, 3);
    dir.writeUInt16LE(1, 4);  // color planes
    dir.writeUInt16LE(32, 6); // bpp
    dir.writeUInt32LE(png.length, 8);
    dir.writeUInt32LE(offset, 12);
    dirEntries.push(dir);
    offset += png.length;
  }
  return Buffer.concat([header, ...dirEntries, ...entries.map((e) => e.png)]);
}

function renderOgImage(outPath) {
  const W = 1200;
  const H = 630;
  const cv = createCanvas(W, H);
  const ctx = cv.getContext('2d');

  // 1) 暖紙＋深墨綠質感底層（完全不透明，符合 LINE/FB 規格）
  const bg = ctx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, '#1a4733');
  bg.addColorStop(0.62, '#163b2b');
  bg.addColorStop(1, '#263a2f');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);

  // 背景低對比裝飾光暈
  const glow = ctx.createRadialGradient(1040, 120, 20, 1040, 120, 380);
  glow.addColorStop(0, 'rgba(227, 121, 67, 0.28)');
  glow.addColorStop(1, 'rgba(227, 121, 67, 0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  // 2) 暖米白主卡片容器（留清楚外框，在 LINE 淺/深色聊天室都超醒目）
  const padX = 44;
  const padY = 38;
  const cardW = W - padX * 2;
  const cardH = H - padY * 2;
  ctx.save();
  ctx.shadowColor = 'rgba(0, 0, 0, 0.34)';
  ctx.shadowBlur = 32;
  ctx.shadowOffsetY = 14;
  ctx.fillStyle = '#fffdf8';
  roundRect(ctx, padX, padY, cardW, cardH, 28);
  ctx.fill();
  ctx.restore();

  // 頂部 8px 品牌漸層飾條
  ctx.save();
  roundRect(ctx, padX, padY, cardW, cardH, 28);
  ctx.clip();
  const topBar = ctx.createLinearGradient(padX, padY, padX + cardW, padY);
  topBar.addColorStop(0, '#1f513b');
  topBar.addColorStop(0.65, '#2b6f50');
  topBar.addColorStop(1, '#c8552d');
  ctx.fillStyle = topBar;
  ctx.fillRect(padX, padY, cardW, 10);
  ctx.restore();

  // 3) 左上角膠囊標籤（動態量寬，絕不超出膠囊）
  const lx = padX + 54;
  const eyebrowText = 'MIT 免費開源・Claude / Codex / Antigravity 通用';
  ctx.font = '700 22px BrandTC';
  const eyebrowW = Math.ceil(ctx.measureText(eyebrowText).width) + 44;
  ctx.fillStyle = '#e7f2ec';
  roundRect(ctx, lx, padY + 46, eyebrowW, 44, 22);
  ctx.fill();
  ctx.fillStyle = '#1f513b';
  ctx.fillText(eyebrowText, lx + 22, padY + 76);

  // 4) 主標題（大字高對比，LINE 縮圖一眼看清）
  ctx.fillStyle = '#1b2a22';
  ctx.font = '700 62px BrandTC';
  ctx.fillText('Chrome 商店上架避雷 Skill', lx, padY + 168);

  // 副標題（赤陶橘重點句）
  ctx.fillStyle = '#c8552d';
  ctx.font = '700 38px BrandTC';
  ctx.fillText('讓 AI Agent 帶老師與組長從零過審', lx, padY + 230);

  // 補充一行說明
  ctx.fillStyle = '#4c5c53';
  ctx.font = '400 25px BrandTC';
  ctx.fillText('整合三款正式過審教學與行政外掛實戰・100% 去識別化可立即套用', lx, padY + 282);

  // 5) 右側大型品牌圖示卡
  const iconSize = 196;
  const ix = padX + cardW - iconSize - 56;
  const iy = padY + 62;
  ctx.save();
  ctx.shadowColor = 'rgba(20, 56, 40, 0.25)';
  ctx.shadowBlur = 24;
  ctx.shadowOffsetY = 10;
  ctx.translate(ix, iy);
  drawBrandMark(ctx, iconSize, false);
  ctx.restore();

  // 6) 三張核心功能焦點膠囊卡（下方滿寬排列）
  const pills = [
    { tag: '送審前 8 大自動體檢', sub: '攔截 Blue / Yellow Argon 與金鑰外洩' },
    { tag: '權限基線鎖定防停用', sub: '改版不害老師外掛被 Chrome 停用' },
    { tag: '跨平台 API v2 發布', sub: '純 Python 正斜線打包・自動撤審送審' },
  ];
  const gap = 18;
  const pw = (cardW - 108 - gap * 2) / 3;
  const py = padY + 324;
  const ph = 114;

  pills.forEach((item, i) => {
    const px = lx + i * (pw + gap);
    ctx.fillStyle = '#f5f0e4';
    ctx.strokeStyle = '#dcd3c0';
    ctx.lineWidth = 2;
    roundRect(ctx, px, py, pw, ph, 16);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#1f513b';
    ctx.font = '700 24px BrandTC';
    ctx.fillText(item.tag, px + 20, py + 44);

    ctx.fillStyle = '#526058';
    ctx.font = '400 18px BrandTC';
    ctx.fillText(item.sub, px + 20, py + 82, pw - 36);
  });

  // 7) 底部署名列
  const footY = padY + cardH - 36;
  ctx.strokeStyle = '#e5dece';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(lx, footY - 34);
  ctx.lineTo(padX + cardW - 54, footY - 34);
  ctx.stroke();

  ctx.fillStyle = '#1f513b';
  ctx.font = '700 22px BrandTC';
  ctx.fillText('桃園市龍潭區石門國民小學・阿凱老師', lx, footY);

  ctx.fillStyle = '#64746b';
  ctx.font = '400 20px BrandTC';
  ctx.textAlign = 'right';
  ctx.fillText('cagoooo.github.io/chrome-webstore-publish-skill', padX + cardW - 54, footY);
  ctx.textAlign = 'left';

  const buf = cv.toBuffer('image/png');
  fs.writeFileSync(outPath, buf);
  return buf;
}

// 執行產製全套圖片
const png16 = renderIconPng(16, path.join(DOCS_DIR, 'favicon-16.png'));
const png32 = renderIconPng(32, path.join(DOCS_DIR, 'favicon-32.png'));
const png48 = renderIconPng(48, path.join(ASSETS_DIR, 'icon-48.png'));
renderIconPng(180, path.join(DOCS_DIR, 'apple-touch-icon.png'));
renderIconPng(192, path.join(ASSETS_DIR, 'icon-192.png'));
renderIconPng(512, path.join(ASSETS_DIR, 'icon-512.png'));
renderIconPng(192, path.join(ASSETS_DIR, 'icon-192-maskable.png'), true);
renderIconPng(512, path.join(ASSETS_DIR, 'icon-512-maskable.png'), true);

const icoBuf = buildIco([
  { size: 16, png: png16 },
  { size: 32, png: png32 },
  { size: 48, png: png48 },
]);
fs.writeFileSync(path.join(DOCS_DIR, 'favicon.ico'), icoBuf);

const ogBuf = renderOgImage(path.join(DOCS_DIR, 'og-preview.png'));
const ogHash = crypto.createHash('sha256').update(ogBuf).digest('hex').slice(0, 12);

console.log('✓ 已產出全套 Favicon、PWA Icons 與 OG 預覽圖');
console.log(`OG_PREVIEW_BYTES=${ogBuf.length}`);
console.log(`OG_PREVIEW_HASH=${ogHash}`);
