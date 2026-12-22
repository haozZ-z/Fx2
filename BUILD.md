# Windows x64 构建说明

仓库包含 WPF 界面、星尾素材、候选词读取器和推理代码。大型权重与运行库随 Release 分发。

1. 在 Windows 10/11 x64 上下载 v1.1.0 的 Fx2-1.1.0-Windows-x64.zip，解压到单独的目录。
2. 从解压的 Fx2 目录复制 runtime 和 engine 到源码根目录，保留目录结构。使用匹配的 llama.cpp 构建 a1798caa4 和 hy.fx，避免二进制接口不匹配。
3. 在 PowerShell 中执行 `./build.ps1`，生成 Fx2.exe 后双击运行。编译脚本使用 .NET Framework 4.x 自带的 C# 编译器。

正式版压缩包 SHA-256 为 `d382e60ea0faa96262106bbfe5df4f8c53b75f32c4d418c9c507159d045987e3`。

本地设置保存在 settings.txt。apps.txt 是应用范围模板，请勿提交自己的应用清单。
