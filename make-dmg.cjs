// Mac 构建后处理：生成 dmg 并给 dmg 文件附加 Finder 图标。
// 不使用 Tauri 内置的 dmg 打包（其调用 bundle_dmg.sh 时会把临时读写镜像
// rw.*.dmg 生成在源目录 bundle/macos/ 内，导致"自我打包"膨胀，
// 报"设备上无剩余空间"）。本脚本自行调用 create-dmg/bundle_dmg.sh，
// 保证临时文件落在输出目录，并在打包前清理残留挂载与临时镜像。
// 非 macOS 平台静默跳过，不影响 Windows 构建。
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

if (process.platform !== 'darwin') process.exit(0);

const root = __dirname;
const conf = JSON.parse(fs.readFileSync(path.join(root, 'src-tauri', 'tauri.conf.json'), 'utf8'));
const productName = conf.productName;
const version = conf.version;
// 架构标签与全平台安装包命名对齐（Win: x64-setup / Android: ARM）
const arch = process.arch === 'arm64' ? 'ARM' : 'x64';

const bundleDir = path.join(root, 'src-tauri', 'target', 'release', 'bundle');
const macosDir = path.join(bundleDir, 'macos');
const dmgDir = path.join(bundleDir, 'dmg');
const appPath = path.join(macosDir, `${productName}.app`);
const icns = path.join(root, 'src-tauri', 'icons', 'icon.icns');
const dmgPath = path.join(dmgDir, `${productName}_${version}_${arch}.dmg`);

if (!fs.existsSync(appPath)) {
  console.error(`make-dmg: 未找到 ${appPath}，请先完成 tauri build`);
  process.exit(1);
}

// 1. 清理上次失败可能留下的残留：同名卷 + 本项目的 dmg.* 临时卷 + rw.*.dmg 临时镜像
// dmg.* 是所有 create-dmg 系安装器的临时卷命名格式，不能按名字一刀切：
// 通过 hdiutil info 的 image-path 判断镜像源是否在本项目 target 内，
// 避免误弹用户正在使用的其他安装器临时卷。
try {
  const info = spawnSync('hdiutil', ['info'], { encoding: 'utf8' }).stdout || '';
  let imagePath = '';
  for (const line of info.split('\n')) {
    const m = line.match(/^image-path\s*:\s*(.+)$/);
    if (m) { imagePath = m[1].trim(); continue; }
    const v = line.match(/(\/Volumes\/.+)$/);
    if (!v) continue;
    const mount = v[1].trim();
    const name = path.basename(mount);
    const isOurName = name === productName || name.startsWith(`${productName} `);
    const isOurTemp = name.startsWith('dmg.') && imagePath.startsWith(path.join(root, 'src-tauri', 'target'));
    if (isOurName || isOurTemp) {
      spawnSync('hdiutil', ['detach', mount, '-force'], { stdio: 'ignore' });
    }
  }
} catch {}
for (const dir of [macosDir, dmgDir]) {
  if (!fs.existsSync(dir)) continue;
  for (const f of fs.readdirSync(dir)) {
    if (/^rw\.\d+\./.test(f) && f.endsWith('.dmg')) fs.rmSync(path.join(dir, f));
  }
}
fs.mkdirSync(dmgDir, { recursive: true });
if (fs.existsSync(dmgPath)) fs.rmSync(dmgPath);

// 2. 生成安装窗口背景图（海岛主题，Retina tiff）
const bgTiff = path.join(dmgDir, 'dmg-background.tiff');
const bg = spawnSync('node', [path.join(root, 'gen-dmg-background.cjs'), bgTiff], { stdio: 'inherit' });
if (bg.status !== 0) {
  console.error('make-dmg: 背景图生成失败');
  process.exit(1);
}

// 3. 生成 dmg（cwd 设为输出目录，rw 临时镜像不会污染源目录）
const r = spawnSync(
  path.join(root, 'create-dmg', 'bundle_dmg.sh'),
  [
    '--volname', productName,
    '--volicon', icns,
    '--background', bgTiff,
    '--icon', `${productName}.app`, '180', '190',
    '--app-drop-link', '480', '190',
    '--window-size', '660', '400',
    '--hide-extension', `${productName}.app`,
    dmgPath,
    macosDir,
  ],
  { cwd: dmgDir, stdio: 'inherit' }
);
if (r.status !== 0) {
  console.error('make-dmg: dmg 打包失败');
  process.exit(1);
}

// 4. 给 dmg 文件本身附加 Finder 图标（--volicon 只影响挂载后的卷）
// 路径通过环境变量传入，避免在 Swift 源码里做字符串转义
const swiftCode = `
import AppKit
let env = ProcessInfo.processInfo.environment
guard let icnsPath = env["DMG_ICON_ICNS"], let dmgPath = env["DMG_ICON_TARGET"],
      let image = NSImage(contentsOfFile: icnsPath) else { exit(1) }
exit(NSWorkspace.shared.setIcon(image, forFile: dmgPath) ? 0 : 1)
`;
const s = spawnSync('swift', ['-e', swiftCode], {
  env: { ...process.env, DMG_ICON_ICNS: icns, DMG_ICON_TARGET: dmgPath },
  stdio: 'inherit',
});
if (s.status !== 0) {
  // 图标仅是锦上添花，dmg 本体已生成可用（如无 Xcode/swift 环境），不阻断构建
  console.warn('make-dmg: 警告：dmg 文件图标附加失败，不影响 dmg 可用性');
}

console.log(`make-dmg: 完成 -> ${path.relative(root, dmgPath)}`);
