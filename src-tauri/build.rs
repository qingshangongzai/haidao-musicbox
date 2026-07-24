// Copyright (c) 2026 青山公仔
// 轻壳 (Tauri Shell) is licensed under Mulan PSL v2.
// You can use this software according to the terms and conditions of the Mulan PSL v2.
// You may obtain a copy of Mulan PSL v2 at:
//          http://license.coscl.org.cn/MulanPSL2
// THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
// EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT,
// MERCHANTABILITY OR FIT FOR A PARTICULAR PURPOSE.
// See the Mulan PSL v2 for more details.

fn main() {
    // tauri-build 默认不监听 icons/icon.ico 的内容变化，导致改了图标后
    // 增量构建不会重新嵌入 Windows 可执行文件图标。显式声明监听，确保
    // icon.ico 更新后强制重编图标资源。
    println!("cargo:rerun-if-changed=icons/icon.ico");
    tauri_build::build()
}
