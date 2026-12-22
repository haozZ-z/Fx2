# Fx2 1.0 · 星尾伴读

[下载 Windows 版](../../releases/latest) · [构建说明](BUILD.md)

<img src="Fx2-Peach.png" width="43%" alt="桃雾主题"> <img src="Fx2-Noir.png" width="43%" alt="墨黑主题">

适用于 Windows 10/11 x64、微软拼音和 .NET Framework 4.8。请退出旧版 TwinGloss，完整解压到一个固定、可写的目录，再双击 Fx2.exe。不要只复制 exe。首次正常启动会尝试创建带星尾图标的桌面快捷方式。若系统禁止创建，可右键 Fx2.exe，选择「发送到 → 桌面快捷方式」。

## 开始使用

1. 初次加载需等待数秒。看到「伴读中」后，在聊天框或浏览器里用微软拼音打 nihao，停在候选框即可。译文按编号逐个出现。已开启旧版自启的用户，请先在旧版关闭。
2. 直接选择俄语、英语、德语、法语或日语。每日一句会随语言切换。点小狐狸或按 F2 查看隐藏句子。示例句为人工编写，输入法候选词由本地模型翻译。
3. 六个色点切换主题。系统关闭界面动画时直接切换。开机自启动默认关闭，启用后会在当前用户登录 Windows 时收起到托盘。移动文件夹前先关闭自启。
4. 右上角 × 或 Esc 收起，托盘左键打开，右键暂停或退出。暂停停止读取并清空译文缓存，已加载的模型保持待命。点「退出」释放模型内存。
5. 应用范围默认全局。可在「应用范围」添加排除项，例如 !wechat.exe。某些应用、自绘控件、提升权限的窗口和远程桌面不提供可访问的候选框。系统标记的密码输入和常见密码管理器默认排除，敏感场景可手动暂停。

## 本地运行

模型通过 llama.cpp 的 C 接口在本机推理。优先 Vulkan，加载失败时尝试 CPU。无首启下载，不开放网络端口，不调用在线翻译，不记录候选历史。settings.txt 只存语言、主题和伴读开关，apps.txt 存应用范围。译文是单个候选词的短释义，多义词需结合语境判断。首次启用可能触发显卡编译缓存。磁盘体积不等于运行时内存或显存占用。

模型来自用户本地 TwinGloss-0.6.0-HyMT2 包的 Hy-MT2-1.8B-2bit-requant-Q4_K_M.gguf。原包将腾讯 2Bit 权重转为 Q4_K_M。Fx2 仅重排并无损压缩张量，启动按需解压到内存，没有再次降低精度。hy.fx 是专用封装，不能直接替换成其他 GGUF。删除旧的英俄离线词典后，模型不可用时不会显示翻译。

## 许可

- 模型来源为 [Tencent Hy-MT2-1.8B-2Bit-GGUF](https://huggingface.co/tencent/Hy-MT2-1.8B-2Bit-GGUF)，Apache 2.0 见 engine/Apache-2.0.txt。派生处理见上文。
- llama.cpp a1798caa4 见 engine/llama-LICENSE.txt，OpenMP 见 engine/LICENSE-LLVM-OpenMP。
- CPython 3.15 与随附组件见 runtime/LICENSE.txt，comtypes 见 runtime/comtypes/LICENSE.txt。
- 承袭的 TwinGloss 源码见 LICENSE。星尾为本版生成的原创卡通形象。
