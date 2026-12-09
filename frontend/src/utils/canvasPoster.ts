import type { PosterOverlayConfig } from '../types';

export const POSTER_WIDTH = 1080;
export const POSTER_HEIGHT = 1528;

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Failed to load image: ${src}`));
    img.src = src;
  });
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

export async function renderPosterToCanvas(
  canvas: HTMLCanvasElement,
  imageUrl: string | null,
  config: PosterOverlayConfig,
): Promise<void> {
  canvas.width = POSTER_WIDTH;
  canvas.height = POSTER_HEIGHT;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  // Base background fallback
  const bgGrad = ctx.createLinearGradient(0, 0, 0, POSTER_HEIGHT);
  bgGrad.addColorStop(0, '#3e968f');
  bgGrad.addColorStop(1, '#205b60');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, POSTER_WIDTH, POSTER_HEIGHT);

  // Draw illustration preserving natural aspect ratio (cover crop)
  if (imageUrl) {
    try {
      const img = await loadImage(imageUrl);
      const nw = img.naturalWidth || POSTER_WIDTH;
      const nh = img.naturalHeight || POSTER_HEIGHT;
      const scale = Math.max(POSTER_WIDTH / nw, POSTER_HEIGHT / nh);
      const drawW = nw * scale;
      const drawH = nh * scale;
      const offsetX = (POSTER_WIDTH - drawW) / 2;
      const offsetY = (POSTER_HEIGHT - drawH) / 2;
      ctx.drawImage(img, offsetX, offsetY, drawW, drawH);
    } catch {
      // Keep gradient backdrop if image fails
    }
  }

  // Top & bottom contrast scrims so overlaid typography stays crisp
  const topScrim = ctx.createLinearGradient(0, 0, 0, POSTER_HEIGHT * 0.44);
  topScrim.addColorStop(0, 'rgba(18, 56, 62, 0.84)');
  topScrim.addColorStop(0.65, 'rgba(24, 74, 80, 0.36)');
  topScrim.addColorStop(1, 'rgba(24, 74, 80, 0)');
  ctx.fillStyle = topScrim;
  ctx.fillRect(0, 0, POSTER_WIDTH, POSTER_HEIGHT * 0.44);

  const botScrim = ctx.createLinearGradient(0, POSTER_HEIGHT * 0.72, 0, POSTER_HEIGHT);
  botScrim.addColorStop(0, 'rgba(15, 25, 30, 0)');
  botScrim.addColorStop(1, 'rgba(15, 25, 30, 0.76)');
  ctx.fillStyle = botScrim;
  ctx.fillRect(0, POSTER_HEIGHT * 0.72, POSTER_WIDTH, POSTER_HEIGHT * 0.28);

  const leftPad = 86;

  // 1. Pill tag
  if (config.tag.trim()) {
    ctx.font = '600 28px "Microsoft YaHei", "PingFang SC", sans-serif';
    const textW = ctx.measureText(config.tag).width;
    const pillW = textW + 52;
    const pillH = 52;
    drawRoundedRect(ctx, leftPad, 88, pillW, pillH, 26);
    ctx.fillStyle = 'rgba(255, 255, 255, 0.14)';
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.82)';
    ctx.stroke();

    ctx.fillStyle = '#ffffff';
    ctx.textBaseline = 'middle';
    ctx.fillText(config.tag, leftPad + 26, 88 + pillH / 2 + 1);
  }

  // 2. Main title (multi-line via "/")
  const lines = config.title
    .split('/')
    .map((s) => s.trim())
    .filter(Boolean);
  let yCursor = 178;
  ctx.textBaseline = 'top';
  ctx.font = '700 94px "Noto Serif SC", "Source Han Serif SC", "SimSun", "Microsoft YaHei", serif';
  ctx.shadowColor = 'rgba(0, 0, 0, 0.35)';
  ctx.shadowBlur = 12;
  ctx.shadowOffsetY = 4;
  ctx.fillStyle = '#ffffff';
  for (const line of lines) {
    ctx.fillText(line, leftPad, yCursor);
    yCursor += 116;
  }

  // 3. Subtitle
  if (config.subtitle.trim()) {
    ctx.shadowBlur = 6;
    ctx.font = '500 38px "Microsoft YaHei", "PingFang SC", sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.94)';
    ctx.fillText(config.subtitle, leftPad, yCursor + 12);
  }
  ctx.shadowColor = 'transparent';
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;

  // 4. Bottom CTA blue pill button
  if (config.button.trim()) {
    ctx.font = '700 32px "Microsoft YaHei", "PingFang SC", sans-serif';
    const btnTextW = ctx.measureText(config.button).width;
    const btnW = Math.max(280, btnTextW + 76);
    const btnH = 74;
    const btnY = POSTER_HEIGHT - 190;
    drawRoundedRect(ctx, leftPad, btnY, btnW, btnH, 37);
    ctx.fillStyle = '#1d4ed8';
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    ctx.textBaseline = 'middle';
    ctx.fillText(config.button, leftPad + (btnW - btnTextW) / 2, btnY + btnH / 2 + 1);
  }

  // 5. QR placeholder box
  if (config.showQr) {
    const qrSize = 138;
    const qrX = POSTER_WIDTH - leftPad - qrSize;
    const qrY = POSTER_HEIGHT - 210;
    drawRoundedRect(ctx, qrX, qrY, qrSize, qrSize, 8);
    ctx.fillStyle = '#ffffff';
    ctx.fill();

    ctx.save();
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = '#6b7280';
    ctx.lineWidth = 2;
    ctx.strokeRect(qrX + 10, qrY + 10, qrSize - 20, qrSize - 20);
    ctx.restore();

    ctx.fillStyle = '#374151';
    ctx.font = '600 22px "Microsoft YaHei", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('二维码', qrX + qrSize / 2, qrY + qrSize / 2);
    ctx.textAlign = 'left';
  }

  // 6. Footer brand
  if (config.footer.trim()) {
    ctx.font = '500 24px "JetBrains Mono", "Microsoft YaHei", sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.86)';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'bottom';
    ctx.fillText(config.footer, POSTER_WIDTH / 2, POSTER_HEIGHT - 30);
    ctx.textAlign = 'left';
  }

  // 7. Optional subtle watermark
  if (config.showWatermark) {
    ctx.font = '500 22px "JetBrains Mono", "Microsoft YaHei", sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.55)';
    ctx.textAlign = 'right';
    ctx.textBaseline = 'top';
    ctx.fillText('海报工坊 · AIGC 辅助生成', POSTER_WIDTH - 40, 36);
    ctx.textAlign = 'left';
  }
}

export function exportCanvasPng(canvas: HTMLCanvasElement, filename: string): Promise<void> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error('Canvas export failed'));
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      resolve();
    }, 'image/png');
  });
}
