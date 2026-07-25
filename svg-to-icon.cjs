// 将 SVG 应用图标栅格化为 Tauri 图标源图（src-tauri/icons/source.png）。
// Tauri 的 `tauri icon` 命令需要一张 PNG 源图（建议 1024×1024），本脚本把
// src/assets/images/logo.svg 高清晰度渲染为 1024×1024 透明背景 PNG。
// 用法：node svg-to-icon.cjs  然后运行  npx tauri icon src-tauri/icons/source.png

const sharp = require("sharp");
const path = require("path");

const SVG = path.join(__dirname, "src", "assets", "images", "logo.svg");
const OUT = path.join(__dirname, "src-tauri", "icons", "source.png");
const SIZE = 1024;

// density 提高栅格化分辨率，保证放大到 1024 依然锐利
sharp(SVG, { density: 384 })
  .resize(SIZE, SIZE, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } })
  .png()
  .toFile(OUT)
  .then((info) => console.log("Icon source written:", OUT, `${info.width}x${info.height}`))
  .catch((err) => { console.error(err); process.exit(1); });
