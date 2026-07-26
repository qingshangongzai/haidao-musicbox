// Android 构建后处理：把 Gradle 固定命名的 APK 复制为与
// Mac（海岛八音盒_0.1.0_ARM.dmg）/ Win（海岛八音盒_0.1.0_x64-setup.exe）
// 对齐的发布名：海岛八音盒_<version>_ARM.apk。
// 复制而非改名：保留原文件，避免影响 adb install 等基于原路径的调试流程。
const fs = require('fs');
const path = require('path');

const root = __dirname;
const conf = JSON.parse(fs.readFileSync(path.join(root, 'src-tauri', 'tauri.conf.json'), 'utf8'));
const productName = conf.productName;
const version = conf.version;

const apkDir = path.join(
  root, 'src-tauri', 'gen', 'android', 'app', 'build', 'outputs', 'apk', 'universal', 'release'
);
// 目前仅构建 aarch64 单架构（tauri android build --apk --target aarch64）
const srcApk = path.join(apkDir, 'app-universal-release.apk');
const outApk = path.join(apkDir, `${productName}_${version}_ARM.apk`);

if (!fs.existsSync(srcApk)) {
  console.error(`make-apk: 未找到 ${srcApk}，请先完成 tauri android build（需已配置签名）`);
  process.exit(1);
}
fs.copyFileSync(srcApk, outApk);
console.log(`make-apk: 完成 -> ${path.relative(root, outApk)}`);
