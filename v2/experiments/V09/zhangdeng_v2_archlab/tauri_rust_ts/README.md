# Tauri 2 + Rust + TypeScript：独立技术样机

四页面合成数据演示，功能与Qt/WinUI源项目一致。`#[tauri::command] fixture`仅返回编译进二进制的静态JSON，**没有文件扫描/重命名/启动真实程序能力**。界面状态只保存在前端内存中。

在Windows 11安装Rust工具链、Visual Studio C++ Build Tools、Node/npm，确认WebView2和Tauri前置环境后：

```powershell
cd tauri_rust_ts
npm install
npm run tauri dev
```

`npm run build`是Vite的网页构建验证，不等于Tauri原生窗口已运行；必须使用`npm run tauri dev`或Rust编译验证。

当前Debian执行环境有Node 22和全局TypeScript，但没有Rust/Cargo，也没有当前项目的npm依赖，因此只对前端TypeScript进行语法转译检查，**没有声称Tauri程序已经编译或启动**。

正式部署需审查Tauri capabilities、sidecar授权、WebView2依赖、离线安装包和进程隔离。这里没有启用shell插件，也没有授予业务文件访问能力。
