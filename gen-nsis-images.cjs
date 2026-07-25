// 用 index.html 里的真实场景素材合成 NSIS 安装包的品牌图（海岛八音盒）。
// Tauri 的 NSIS 打包支持三处品牌位：
//   - installerIcon : 安装程序图标（.ico，已由 `tauri icon` 生成 icons/icon.ico）
//   - headerImage   : 安装向导各页右上角的横幅图，尺寸固定 150x57（BMP）
//   - sidebarImage  : 欢迎页 / 完成页左侧竖幅图，尺寸固定 164x314（BMP）
// 背景用与 app 一致的满屏天空/海面渐变（取自 index.html body 背景），其上
// 直接复用 app 的装饰素材：cloud.svg / seagull.svg / island-large.svg /
// sailboat-sea.svg，保证安装向导与运行时画面视觉一致。NSIS 只接受 BMP，
// 而 sharp 不能直接输出 BMP，因此先栅格化并合成，再手写 24 位 BMP 字节。
// 用法：node gen-nsis-images.cjs

const sharp = require("sharp");
const fs = require("fs");
const path = require("path");

const ASSET_DIR = path.join(__dirname, "src", "assets", "images");
const ICON_DIR = path.join(__dirname, "src-tauri", "icons");

// 兜底背景色（渐变已满幅不透明填充，仅作 flatten 安全垫）
const BG = { r: 0xa6, g: 0xd9, b: 0xec };

// 将 sharp 的原始 RGB 像素（自上而下、每像素 3 字节）编码为 24 位 BMP。
function encodeBmp24(rgb, width, height) {
  const rowSize = Math.ceil((width * 3) / 4) * 4; // 每行按 4 字节对齐
  const pixelBytes = rowSize * height;
  const fileSize = 54 + pixelBytes;
  const buf = Buffer.alloc(fileSize);

  // BITMAPFILEHEADER (14 字节)
  buf.write("BM", 0, "ascii");
  buf.writeUInt32LE(fileSize, 2);
  buf.writeUInt32LE(0, 6);
  buf.writeUInt32LE(54, 10); // 像素数据偏移

  // BITMAPINFOHEADER (40 字节)
  buf.writeUInt32LE(40, 14);
  buf.writeInt32LE(width, 18);
  buf.writeInt32LE(height, 22);
  buf.writeUInt16LE(1, 26); // planes
  buf.writeUInt16LE(24, 28); // bpp
  buf.writeUInt32LE(0, 30); // 无压缩
  buf.writeUInt32LE(pixelBytes, 34);
  buf.writeInt32LE(2835, 38); // 72 DPI
  buf.writeInt32LE(2835, 42);
  buf.writeUInt32LE(0, 46);
  buf.writeUInt32LE(0, 50);

  // 像素数据：BMP 自下而上、BGR
  for (let y = 0; y < height; y++) {
    const srcRow = (height - 1 - y) * width * 3;
    let dst = 54 + y * rowSize;
    for (let x = 0; x < width; x++) {
      const s = srcRow + x * 3;
      buf[dst++] = rgb[s + 2]; // B
      buf[dst++] = rgb[s + 1]; // G
      buf[dst++] = rgb[s];     // R
    }
  }
  return buf;
}

// app 的天空/海面渐变（保留 app 蓝色段，去除底部青绿色调，避免方形画幅发绿），竖向铺满。
const SKY_STOPS = [
  [0, "#7ec8e3"], [0.36, "#a6d9ec"], [0.47, "#cdeaf4"], [0.51, "#a4d5ea"],
  [0.64, "#82c1e0"], [0.72, "#5aa8ce"], [0.82, "#4f9fca"], [0.92, "#4494c5"], [1, "#3a8ec0"],
];

// 生成背景 SVG：app 渐变 + 若干条柔浪花（弱化的白色描边，呼应海面波纹）。
function bgSvg(w, h, foam) {
  const stops = SKY_STOPS.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join("");
  return Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">` +
      `<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">${stops}</linearGradient></defs>` +
      `<rect width="${w}" height="${h}" fill="url(#g)"/>${foam || ""}</svg>`
  );
}

// 按目标宽度高密度栅格化一个素材 SVG（保持原始比例），返回 PNG buffer。
async function raster(file, width) {
  return sharp(path.join(ASSET_DIR, file), { density: 384 })
    .resize({ width })
    .png()
    .toBuffer();
}

// 将背景与若干素材合成到目标画布并写出 BMP。layers 按 z 序从后到前。
async function writeScene(outName, width, height, foam, layers) {
  const composites = [];
  for (const l of layers) {
    const buf = await raster(l.file, l.width);
    composites.push({ input: buf, left: Math.round(l.left), top: Math.round(l.top) });
  }
  const { data, info } = await sharp(bgSvg(width, height, foam))
    .composite(composites)
    .flatten({ background: BG })
    .removeAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true });

  const bmp = encodeBmp24(data, info.width, info.height);
  const out = path.join(ICON_DIR, outName);
  fs.writeFileSync(out, bmp);
  console.log("NSIS image written:", out, `${info.width}x${info.height}`);
}

(async () => {
  // 竖幅侧栏 164x314：云 + 海鸥在天空，远景岛带坐落海平线，帆船居中为主
  const sidebarFoam =
    `<g fill="none" stroke="#ffffff" stroke-linecap="round">` +
    `<path d="M8 214 Q60 208 112 214 Q140 217 158 214" stroke-width="1.6" opacity="0.4"/>` +
    `<path d="M0 256 Q54 250 108 256 Q140 259 164 256" stroke-width="1.5" opacity="0.32"/>` +
    `<path d="M0 292 Q58 286 116 292 Q142 295 164 292" stroke-width="1.3" opacity="0.28"/></g>`;
  await writeScene("nsis-sidebar.bmp", 164, 314, sidebarFoam, [
    { file: "cloud.svg", width: 74, left: 12, top: 34 },
    { file: "cloud.svg", width: 46, left: 100, top: 116 },
    { file: "seagull.svg", width: 50, left: 20, top: 78 },
    { file: "seagull.svg", width: 34, left: 96, top: 66 },
    { file: "island-large.svg", width: 164, left: 0, top: 158 },
    { file: "sailboat-sea.svg", width: 36, left: 64, top: 221 },
  ]);

  // 顶部横幅 150x57：左上留白（避让 NSIS 标题文字），主体靠中/右
  const headerFoam =
    `<path d="M4 48 Q40 45 76 48 Q112 51 146 48" fill="none" stroke="#ffffff" ` +
    `stroke-width="1" stroke-linecap="round" opacity="0.4"/>`;
  await writeScene("nsis-header.bmp", 150, 57, headerFoam, [
    { file: "cloud.svg", width: 40, left: 104, top: 5 },
    { file: "seagull.svg", width: 28, left: 15, top: 7 },
    { file: "island-large.svg", width: 150, left: 0, top: 14 },
    { file: "sailboat-sea.svg", width: 24, left: 63, top: 30 },
  ]);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
