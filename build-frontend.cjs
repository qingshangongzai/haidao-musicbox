// 构建时前端组装脚本（海岛八音盒）
// 将根目录的 index.html 压缩、并拷贝运行时资产到 dist/，供 Tauri 打包。
// 与模板自带的 minify.cjs 不同：本项目的前端源码位于项目根目录（index.html
// + src/assets + src/data），需要把运行时资产一并收集，且排除仅开发期使用
// 的大文件（原曲伴奏 / 人声 mp3）。

const { minify } = require("html-minifier-terser");
const fs = require("fs");
const path = require("path");

const ROOT = __dirname;
const OUT = path.join(ROOT, "dist");

// 仅开发期使用、不随包发布的资产（basic-pitch 转录素材等）
const EXCLUDE = new Set([
  "backing.mp3", // 原曲伴奏：仅作转录素材
  "vocal.mp3",   // 人声轨：仅作对齐用
]);

function copyDir(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (EXCLUDE.has(entry.name)) {
      console.log("  skip (dev-only):", entry.name);
      continue;
    }
    // 采样 WAV 已通过 include_bytes! 编译进 Rust 二进制，运行时由
    // load_samples 交付，无需再随前端发布，避免安装包重复约 2MB。
    if (entry.isFile() && entry.name.toLowerCase().endsWith(".wav")) {
      console.log("  skip (embedded in binary):", entry.name);
      continue;
    }
    const s = path.join(src, entry.name);
    const d = path.join(dest, entry.name);
    if (entry.isDirectory()) copyDir(s, d);
    else fs.copyFileSync(s, d);
  }
}

(async () => {
  // 清空并重建输出目录
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });

  // 1. 压缩 index.html
  const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
  const min = await minify(html, {
    collapseWhitespace: true,
    removeComments: true,
    minifyCSS: true,
    minifyJS: true,
  });
  fs.writeFileSync(path.join(OUT, "index.html"), min);
  console.log("Minified index.html:", html.length, "->", min.length);

  // 2. 拷贝运行时资产（采样 WAV / SVG / 字体 / JSON 数据），排除开发用 mp3
  copyDir(path.join(ROOT, "src", "assets"), path.join(OUT, "src", "assets"));
  copyDir(path.join(ROOT, "src", "data"), path.join(OUT, "src", "data"));

  // 3. 拷贝许可证文本到 dist 根（与 index.html 同级），供“关于”页子窗口
  //    运行时以相对路径 fetch 展示（根目录 LICENSE / THIRD-PARTY-LICENSES）
  for (const name of ["LICENSE", "THIRD-PARTY-LICENSES"]) {
    const src = path.join(ROOT, name);
    if (fs.existsSync(src)) {
      fs.copyFileSync(src, path.join(OUT, name));
      console.log("  copied license:", name);
    } else {
      console.warn("  missing license file:", name);
    }
  }

  console.log("Frontend assembled at:", OUT);
})();
