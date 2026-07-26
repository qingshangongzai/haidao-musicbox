// 生成 macOS dmg 安装窗口的背景图（航向你的海岛主题）。
// 布局对应 make-dmg.cjs 中的 Finder 窗口参数：660x400 窗口，
// app 图标位于 (180,190)，Applications 位于 (480,190)，图标 128px。
// 主视觉复用 title-logo.png 书法字，装饰复用 app 内的云/海鸥/岛/帆船素材，
// 背景为与 NSIS 品牌图一致的天空/海面渐变（浅色段，保证图标与文字可读）。
// 输出 1x(660x400) 与 2x(1320x800) PNG，再用 tiffutil 合成 Retina tiff。
// 用法：node gen-dmg-background.cjs <输出tiff路径>
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");
const sharp = require("sharp");

const ASSET_DIR = path.join(__dirname, "src", "assets", "images");
const FONT_PATH = path.join(__dirname, "src", "assets", "fonts", "Yozai-Light.ttf");

// 与 gen-nsis-images.cjs 同源的天空渐变，顶部从白色起渐：
// Finder 标题栏无法改色（浅色模式为白），背景顶部融入白色后
// 标题栏与画面无缝衔接，形成天光→海面的沉浸式过渡
const SKY_STOPS = [
  [0, "#ffffff"], [0.12, "#eef8fc"], [0.3, "#cde9f4"], [0.45, "#d6eef7"],
  [0.58, "#c2e4f1"], [0.78, "#a6d9ec"], [1, "#8ecbe4"],
];

function bgSvg(w, h) {
  const stops = SKY_STOPS.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join("");
  // 海平线放在图标下方，浪纹避开图标与标签区域
  return Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 660 400">` +
      `<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">${stops}</linearGradient></defs>` +
      `<rect width="660" height="400" fill="url(#g)"/>` +
      `<g fill="none" stroke="#ffffff" stroke-linecap="round">` +
      `<path d="M20 330 Q120 324 220 330 Q320 336 420 330 Q520 324 640 330" stroke-width="2" opacity="0.5"/>` +
      `<path d="M0 358 Q110 352 220 358 Q330 364 440 358 Q550 352 660 358" stroke-width="1.8" opacity="0.38"/>` +
      `<path d="M40 384 Q150 378 260 384 Q370 390 480 384 Q570 379 660 384" stroke-width="1.5" opacity="0.3"/>` +
      `</g>` +
      // 拖拽指引：两图标之间的箭头 + 提示文字（330 为窗口水平中心，190 为图标中心线）
      `<g opacity="0.85">` +
      `<path d="M268 190 H384 M384 190 l-14 -9 M384 190 l-14 9" fill="none" stroke="#3f7fa6" ` +
      `stroke-width="3" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="7 8"/>` +
      `</g>` +
      `</svg>`
  );
}

// 用 Swift/CoreText 把提示文字渲染成透明底 PNG：sharp 在 macOS 上的
// 文字渲染不读 fontconfig 项目字体目录，而 CoreText 可以进程级注册
// 项目内置的 Yozai 悠哉字体（SIL OFL 1.1，见 THIRD-PARTY-LICENSES 第 7 节），
// 与 app 界面字体统一，且避免栅格化分发系统字体的授权灰色地带。
function renderHintText(fontSize, outPng) {
  const swiftCode = `
import AppKit
let env = ProcessInfo.processInfo.environment
let fontURL = URL(fileURLWithPath: env["HINT_FONT_PATH"]!)
CTFontManagerRegisterFontsForURL(fontURL as CFURL, .process, nil)
let size = CGFloat(Double(env["HINT_FONT_SIZE"]!)!)
guard let font = NSFont(name: "Yozai-Light", size: size) ?? NSFont(name: "Yozai Light", size: size) else { exit(2) }
let color = NSColor(calibratedRed: 0x48/255.0, green: 0x70/255.0, blue: 0x8c/255.0, alpha: 1)
let str = NSAttributedString(string: env["HINT_TEXT"]!, attributes: [.font: font, .foregroundColor: color])
let bounds = str.boundingRect(with: .zero, options: [.usesLineFragmentOrigin])
let w = Int(ceil(bounds.width)) + 8, h = Int(ceil(bounds.height)) + 8
guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h,
  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
  colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { exit(3) }
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
str.draw(at: NSPoint(x: 4, y: 4))
NSGraphicsContext.restoreGraphicsState()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: env["HINT_OUT"]!))
`;
  const r = spawnSync("swift", ["-e", swiftCode], {
    env: {
      ...process.env,
      HINT_FONT_PATH: FONT_PATH,
      HINT_FONT_SIZE: String(fontSize),
      HINT_TEXT: "拖拽到 Applications 安装",
      HINT_OUT: outPng,
    },
    stdio: "inherit",
  });
  if (r.status !== 0) throw new Error("提示文字渲染失败（swift 退出码 " + r.status + "）");
}

// 按目标宽度高密度栅格化素材（同 gen-nsis-images.cjs 的 raster）
async function raster(file, width) {
  return sharp(path.join(ASSET_DIR, file), { density: 384 })
    .resize({ width })
    .png()
    .toBuffer();
}

async function rasterPng(file, width) {
  return sharp(path.join(ASSET_DIR, file)).resize({ width }).png().toBuffer();
}

// 生成一档倍率的完整背景 PNG（布局按 1x 坐标 * scale）
async function renderScale(scale, outPath) {
  const w = 660 * scale;
  const h = 400 * scale;
  // 提示文字：Yozai 字体透明底 PNG，中心对齐 (330, 222)
  const hintPng = outPath.replace(/\.png$/, "") + ".hint.png";
  renderHintText(16 * scale, hintPng);
  try {
    const hintMeta = await sharp(hintPng).metadata();
    const layers = [
    // 主视觉书法字：顶部居中（透明底 PNG，缩小以避开两侧图标区）
    { buf: await rasterPng("title-logo.png", Math.round(180 * scale)), left: 240, top: 6 },
    // 天空装饰：左上云 + 海鸥，右上小云（下移至蓝色段，避免白云消失在白色顶部）
    { buf: await raster("cloud.svg", Math.round(64 * scale)), left: 46, top: 68 },
    { buf: await raster("seagull.svg", Math.round(40 * scale)), left: 124, top: 104 },
    { buf: await raster("cloud.svg", Math.round(48 * scale)), left: 556, top: 82 },
    // 海面点缀：左下远景岛 + 右下帆船（都在海平线下方、图标区之外）
    { buf: await raster("island-large.svg", Math.round(118 * scale)), left: 10, top: 306 },
    { buf: await raster("sailboat-sea.svg", Math.round(42 * scale)), left: 566, top: 322 },
    ];
    const composites = layers.map((l) => ({
      input: l.buf,
      left: Math.round(l.left * scale),
      top: Math.round(l.top * scale),
    }));
    composites.push({
      input: hintPng,
      left: Math.round(330 * scale - hintMeta.width / 2),
      top: Math.round(222 * scale - hintMeta.height / 2),
    });
    await sharp(bgSvg(w, h)).composite(composites).png().toFile(outPath);
  } finally {
    fs.rmSync(hintPng, { force: true });
  }
}

(async () => {
  const outTiff = process.argv[2];
  if (!outTiff) {
    console.error("用法: node gen-dmg-background.cjs <输出tiff路径>");
    process.exit(1);
  }
  fs.mkdirSync(path.dirname(outTiff), { recursive: true });
  const png1x = outTiff.replace(/\.tiff?$/, "") + ".png";
  const png2x = outTiff.replace(/\.tiff?$/, "") + "@2x.png";
  await renderScale(1, png1x);
  await renderScale(2, png2x);

  // 合成多分辨率 tiff：Finder 会按屏幕 DPI 自动选择 1x/2x
  const r = spawnSync("tiffutil", ["-cathidpicheck", png1x, png2x, "-out", outTiff], {
    stdio: "inherit",
  });
  if (r.status !== 0) {
    console.error("gen-dmg-background: tiffutil 合成失败");
    process.exit(1);
  }
  // 中间 PNG 已合进 tiff，清理避免输出目录残留
  fs.rmSync(png1x, { force: true });
  fs.rmSync(png2x, { force: true });
  console.log("dmg background written:", outTiff);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
