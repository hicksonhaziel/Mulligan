// A thermal print of the same machine. The illustration samples the
// poster already on the page. Never draw the terminal onto this canvas.
const ink = "#1c1d19";
const stock = "#fffdf3";

// A responsive image reports density-adjusted dimensions. Scale the
// entire frame into the plate and let the canvas clip its margins.
export function drawPoster(out, photo) {
  if (!out || !photo.complete || !photo.naturalWidth) return false;
  const w = out.canvas.width / .655;
  const h = w * photo.naturalHeight / photo.naturalWidth;
  out.fillStyle = "white";
  out.fillRect(0, 0, out.canvas.width, out.canvas.height);
  out.drawImage(photo, -w * .176, -h * .18, w, h);
  return true;
}

function halftone(ctx, photo, x, y, width) {
  const plate = document.createElement("canvas");
  const cols = 144, rows = 133;
  plate.width = cols;
  plate.height = rows;
  const out = plate.getContext("2d");
  if (!drawPoster(out, photo)) return false;
  const data = out.getImageData(0, 0, cols, rows).data;
  const step = width / cols;
  ctx.beginPath();
  for (let i = 0; i < cols * rows; i++) {
    const k = 4 * i;
    const value = (data[k] + data[k + 1] + data[k + 2]) / (3 * 255);
    if (value > .975) continue;
    const radius = step * (1 - value) ** .65 * .86;
    const dx = x + i % cols * step, dy = y + Math.floor(i / cols) * step;
    ctx.moveTo(dx + radius, dy);
    ctx.arc(dx, dy, radius, 0, 2 * Math.PI);
  }
  ctx.fill();
  ctx.save();
  ctx.translate(x + width * .496, y + width * .375);
  ctx.transform(1, .13, -.018, 1, 0, 0);
  ctx.scale(width * .015, width * .015);
  ctx.fillStyle = stock;
  ctx.fill(new Path2D("M-5-5h2v4h-2zM3-5h2v4H3zM-6 1h1v2h-1zM-5 3h2v1h-2zM-3 4h6v1h-6zM3 3h2v1H3zM5 1h1v2H5z"));
  ctx.restore();
  return true;
}

export function printSlip(receipt, photo) {
  const paper = document.createElement("canvas");
  paper.width = 1080;
  paper.height = 1350;
  const ctx = paper.getContext("2d");
  if (!ctx) return;
  function label(text, x, y, size, mono = false, align = "center", max = 800) {
    ctx.font = mono ? `${size}px Commit, monospace` : `700 ${size}px Familjen, sans-serif`;
    ctx.textAlign = align;
    ctx.fillText(text, x, y, max);
  }
  function rule(y) {
    ctx.strokeStyle = ink;
    ctx.lineWidth = 2;
    ctx.setLineDash([10, 10]);
    ctx.beginPath();
    ctx.moveTo(146, y);
    ctx.lineTo(934, y);
    ctx.stroke();
  }
  ctx.fillStyle = "#ffbd0a";
  ctx.fillRect(0, 0, paper.width, paper.height);
  ctx.translate(540, 675);
  ctx.rotate(-.038);
  ctx.translate(-540, -675);
  ctx.fillStyle = stock;
  ctx.beginPath();
  for (let i = 0; i <= 45; i++) {
    ctx.lineTo(90 + 20 * i, 78);
    if (i < 45) ctx.lineTo(100 + 20 * i, 67);
  }
  for (let i = 45; i >= 0; i--) {
    ctx.lineTo(90 + 20 * i, 1272);
    if (i > 0) ctx.lineTo(80 + 20 * i, 1283);
  }
  ctx.closePath();
  ctx.shadowOffsetY = 20;
  ctx.shadowBlur = 32;
  ctx.shadowColor = "#3019004a";
  ctx.fill();
  ctx.shadowColor = "transparent";

  ctx.fillStyle = ink;
  ctx.fill(new Path2D("M140 177l42 -31v62zM188 177l42 -31v62z"));
  label("Mulligan", 249, 199, 66, false, "left", 345);
  label("REWIND RECEIPT", 934, 190, 29, true, "right", 300);
  rule(245);
  label(receipt.issue, 540, 312, 32, true);
  if (halftone(ctx, photo, 133, 365, 377)) {
    label(receipt.incident, 539, 449, 49, false, "left", 390);
    label("Linux answered in", 539, 512, 34, true, "left", 390);
    label(receipt.answer, 539, 635, 100, false, "left", 390);
  } else {
    label(receipt.incident, 540, 443, 55);
    label("Linux answered in", 540, 516, 36, true);
    label(receipt.answer, 540, 651, 114);
  }
  rule(755);
  label("Rewind order", 146, 820, 37, true, "left");
  label(receipt.order, 934, 820, 37, true, "right", 390);
  label("Pages released", 146, 878, 37, true, "left");
  label(receipt.pages, 934, 878, 37, true, "right", 390);
  rule(924);

  ctx.save();
  ctx.translate(540, 1045);
  ctx.rotate(-.071);
  ctx.strokeStyle = ctx.fillStyle = receipt.same === "Same boot" ? "#216441" : "#ae281e";
  ctx.lineWidth = 6;
  ctx.setLineDash([]);
  ctx.strokeRect(-199, -49, 398, 98);
  label(receipt.same.toUpperCase(), 0, 19, 55, true, "center", 356);
  ctx.restore();
  label("mulligan.boxd.sh", 540, 1202, 40, true);
  return paper;
}

// Share a fixed set of receipt fields. Leave the preview address, terminal,
// file names and boot IDs out of both the caption and the PNG.
export function caption({ issue, incident, answer, same }) {
  const boot = same === "Same boot" ? " on the same boot." : `. ${same}.`;
  return `Mulligan · ${issue}\n${incident}. Linux answered in ${answer}${boot}\n` +
    "Timed at the server. Break this computer. https://mulligan.boxd.sh/";
}

export function shareable(receipt, image, browser = navigator) {
  try {
    if (!browser.share || !browser.canShare) return null;
    const files = [new File([image], "mulligan-receipt.png", { type: "image/png" })];
    const data = { files, text: caption(receipt) };
    return browser.canShare({ files }) && browser.canShare(data) ? data : null;
  } catch {
    return null;
  }
}
