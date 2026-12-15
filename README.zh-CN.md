# Night City Mod Manager

**面向 Apple Silicon Mac 的 Cyberpunk 2077 Mod 管理器。** 安装前可预览文件改动，安装后可通过记录回退。支持转换部分 Mod 为原生 Steam Mac 安装包，也能管理 CrossOver 瓶内 Windows 版的 Mod。

[**下载 Apple Silicon 版**](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/download/v3.0.0-rc.1/NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip) · [发布说明和校验文件](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.1) · [English](README.md) · [文件导览](#文件导览)

**3.0.0-rc.1 · 公开测试版 · macOS 26 或更高版本。** 兼容性因 Mod 和游戏版本而异。

**本地源码版 3.0.0-rc.3** · 上方下载链接仍指向公开版本。本地版扫描时会检查大文件内容，写入前会再次核对预览中的文件。若文件已变化，请重新预览。操作中断后，请在「安装记录 → 未完成」中核对文件，选择「恢复备份」。也可以通过包名、文件路径或日期搜索记录。每次提交 AI 任务前都需确认，远程模型服务须使用 HTTPS。

![中文界面示例，显示两个选中的 Mod、安装顺序以及一项待备份覆盖的文件](docs/preview-zh.png)

## 第一次使用

1. 解压 `NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip`，将 **Night City Mod Manager.app** 移到「应用程序」。运行 `shasum -a 256 NightCity-Mod-Manager-3.0.0-rc.1-arm64.zip`，与 `SHA256SUMS` 中同名文件的摘要逐字核对。此候选版采用临时签名，尚未经过 Apple 公证。
2. 在顶栏选择**简体中文**或 **English**，再选择游戏版本。自动检测没有找到唯一安装位置时，点击「选择游戏目录」。原生模式面向 Steam Mac 版。
3. 将 ZIP 拖入列表，或选择来源文件夹后点「扫描来源」。普通包放 `mods/`，前置包放 `前置mods/` 或 `frameworks/`，也可以单独添加 ZIP。
4. 勾选 Mod，点击「预览安装」。核对依赖、安装顺序、新增和覆盖文件。「只看覆盖」用于筛选清单，确认安装会应用整个计划。先退出游戏再安装。
5. 登录 Steam 后使用「启动游戏」。在「安装记录」里可以逐笔回退或从新到旧全部回退。展开「查看文件」可查看每个文件的游戏内相对路径，以及新增、替换、移除或还原状态。文件若在安装后被外部修改，回退会停止并指出具体路径。保留游戏目录中的 `.cp2077-mod-installer/`，其中有事务日志和原文件备份。

## 从零安装第一个 Mod

**Apple Silicon 上的 Steam Mac 2.5.0**：先退出游戏，选择原生版，点「游戏版本」下的「首次配置 Mac 前置」。软件会检查游戏程序 UUID 和两个上游发行包的 SHA-256，在副本上完成上游配置，再将签名后的游戏程序和前置一并写入并记录备份。这套加载方式连普通资源包也需要 ArchiveXL。完成后选中 Mod，预览并安装。回退时先撤销 Mod，再撤销前置配置。

**中国大陆用户**：使用「首次配置 Mac 前置」在线下载时，网络需要能访问 GitHub 及其 Releases 附件下载服务。如果能打开 GitHub 首页但下载失败，请先确认两个发行 ZIP 均能下载，或使用下面的离线方式。

离线使用时，把两个上游 ZIP 保持原文件名，放入来源目录下的 `native-setup/`。已校验的下载也会缓存在 `~/Library/Application Support/Night City Mod Manager/native-setup/`，供下次使用。[redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32) · [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0)

前置文件存在差异时，先核对列出的路径，再决定是否「接管并替换」。旧文件可以从安装记录中恢复。游戏更新后，请先查看「游戏检查」和「更新状态」，核对游戏 UUID、地址库以及前置作者的适配说明。若维护者为新构建提供了离线清单和两份 ZIP，确认来源后，才选择「信任本地清单并运行其安装脚本」。[游戏更新指南（英文）](docs/UPDATE_GUIDE.md)

**CrossOver**：纯资源 Mod 可直接选择 ZIP 并预览。有前置的 Mod，请把作者列出的 Windows 前置 ZIP 放入来源目录的 `frameworks/`，再预览所选 Mod。缺少前置会阻止安装；补齐后可按预览顺序一次安装。

## 各模式的功能

| 操作 | Steam Mac 原生版 | CrossOver |
|---|---|---|
| 扫描、依赖核对、预览、安装与回退 | 支持 | 支持 |
| 启动入口 | Mac 版 RED4ext 启动器 | 对应瓶内的 Windows 游戏程序 |
| 游戏检查 | 游戏版本、可执行文件 UUID、装载器兼容性和前置文件 | 游戏程序版本和前置文件 |
| 安装包兼容检查 | 拦截 Windows 插件 | 拦截原生 dylib 和仅供 Mac 使用的资源包 |

安装记录只列出由本管理器执行的操作；Mac 前置状态会单独显示，由其他工具或手动安装的前置会标注为「已安装但未在管理器中记录」，不会看起来像缺失。游戏检查、更新状态和安装预览只读。同一游戏目录下的安装记录与备份由各版管理器共享。本地版扫描时会核对所有文件的大小和 CRC 校验值。「文件有差异」表示部分文件缺失或与 ZIP 内容不同，无法据此判断哪个版本更新。全程可在本地完成，无需服务账号。

## 本地版常用操作

- 在「管理」菜单批量勾选筛选结果或清空选择。按 ⌘O 添加 ZIP，按 ⌘R 重新扫描。右键点击一个包，可单独预览、查找安装记录或在 Finder 中显示。
- 如果多个包写入相同路径，预览会列出冲突的文件和相关安装包。取消选择其中一个包后会重新预览。预览期间不会覆盖文件。
- 按 ⌘, 打开「管理器设置」，可查看空间占用、清理已验证的前置下载缓存，或选择稳定版和测试版更新通道。点击「检查应用更新」才会查询 GitHub，应用不会自动安装更新。
- 截图前可隐藏常用本机路径，文件名和输入框仍然可见。诊断摘要可以预览并保存到本地，不会自动上传。

## 转换 Mod

在原生模式中，进入「Mac 移植」，点击「选择 Mod ZIP」，先检查兼容性，再转换为 Mac 安装包。将生成的 ZIP 加入列表，预览文件清单后安装。资源和脚本通常无须编译。管理器能整理散装 archive 文件、迁移支持的 REDmod 资源，并通过 CMake 和 Apple 命令行工具编译匹配的原生移植项目。

遇到 Windows 插件时，可以登记作者发布的配套 Mac ZIP、导入可信移植项目，或在高级选项中选择其他工具包。内置的 NightCityCheck 演示如何接入装载器。缺少插件实现、依赖 Windows 安装脚本，或包含无法迁移的运行文件时，转换会停止；高级选项可以导出带标记的开发材料。安装记录只列出管理器执行过的操作，展开记录即可查看相关文件。

## 实验性 AI 移植

可选择本机 LM Studio、DeepSeek 或自定义兼容服务。有 C++ 源码时，可以先生成并审阅修改，再编译验证。只有随包的 REDscript 接口声明时，可以尝试生成新项目。接口描述了如何调用插件；重现具体行为仍可能需要作者源码和进入游戏测试。只有 DLL 时，可寻找对应的 Mac 发行包或源码项目。

请求会将所选项目材料和编译反馈直接发给所选模型服务。API Key 不保存在偏好设置中，传输时使用私有临时目录中的请求头文件，请求结束后清理。云端费用和数据保留期限以服务商条款为准。[移植指南（英文）](docs/PORTING.md) · [数据与第三方组件说明（英文）](licenses/NOTICE.md)

## 从源码构建

在 Apple Silicon Mac 上安装 macOS 26 SDK，并使用位于 `/opt/homebrew` 的 Homebrew。普通用户可直接使用应用 ZIP，内含 Python 运行时。

```sh
brew install python@3.14 xz zstd cmake
bash app/build.sh
TEST_APP="$PWD/dist/Night City Mod Manager.app" python3 -B -m unittest discover -s tests -v
```

命令行使用示例为 `python3 installer/cp2077_mods.py --profile native doctor`。环境变量 `NIGHTCITY_LANG=zh` 或 `en` 可选择输出语言。[发布与校验（英文）](docs/RELEASE.md) · [MIT 许可](LICENSE)

## 文件导览

| 路径 | 用途 |
| --- | --- |
| [docs/](docs/) | 发布校验、游戏更新和 Mac 移植指南 |
| [CHANGELOG.md](CHANGELOG.md) | 各版本的更新记录 |
| [LICENSE](LICENSE) 和 [licenses/](licenses/) | 项目的 MIT 许可证及随附组件的许可说明 |
| [app/](app/) | macOS 界面、应用资源和构建脚本 |
| [installer/](installer/) | Mod 的预览、安装、回退和转换逻辑 |
| [port-kit/](port-kit/) | RED4ext SDK 头文件和 Mac 插件示例 |
| [tests/](tests/) | 安装、移植和界面语言的自动化检查 |
| [scripts/](scripts/) 和 [.github/](.github/) | 打包与校验脚本、GitHub 工作流和问题反馈模板 |

本项目在开发过程中使用了 AI 辅助。
