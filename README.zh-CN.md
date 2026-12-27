# Night City Mod Manager

在 Apple Silicon Mac 上管理《赛博朋克 2077》Mod。安装前可查看将要写入的文件，安装后可按记录回退。支持 Steam Mac 原生版和 CrossOver 容器内的 Windows 版，也可以把部分 Windows Mod 转为原生 Mac 安装包。

[**下载 Apple Silicon 版**](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/download/v3.0.0-rc.7/NightCity-Mod-Manager-3.0.0-rc.7-arm64.zip) · [发布说明及校验值](https://github.com/chenxi101217/NightCity-Mod-Manager/releases/tag/v3.0.0-rc.7) · [English](README.md) · [更新记录](CHANGELOG.md)

> **3.0.0-rc.7 · 构建 55 · 公开预发布版 · macOS 26 或更高版本**
>
> 此版本仍在测试中，部分功能可能无法正常工作。兼容性取决于游戏版本和具体 Mod。

![RC.7 · Mac 移植与 AI 的四种任务，当前选择转换 Mod ZIP](docs/preview-zh.png)

## 第一次安装 Mod

解压前可运行 `shasum -a 256 NightCity-Mod-Manager-3.0.0-rc.7-arm64.zip`，将结果与 `SHA256SUMS` 中对应文件的值核对。解压后打开 **Night City Mod Manager Preview.app**。窗口标题为 **Night City Mod Manager**。此构建使用临时签名，未经 Apple 公证。

1. **首次引导**。先退出游戏。选择语言、外观和游戏版本，核对自动检测的目录或手动选择，然后检查前置并指定 Mod 来源目录。可跳过引导，稍后从「帮助与反馈 → 重新打开首次引导」返回。引导不会安装任何内容。首次安装前请看[全新游戏配置说明](#全新游戏如何配置前置)。
2. **添加 ZIP**。把 ZIP 拖入「文件库」，或点「添加 ZIP…」（⌘O）。批量管理时，可在「设置 → Mod 来源与依赖补充」选择来源文件夹，把 Mod 压缩包放进其中的 `mods/`，再点「扫描来源」（⌘R）。 手动导入的 ZIP 按游戏模式分别记忆。移动文件后点「重新定位…」，右键移除仅清除列表记录。
3. **预览安装**。勾选 Mod，点窗口底部的「预览安装」（⇧⌘P）。在「文件库」列表下方的「安装预览」中核对缺少的前置、安装顺序、冲突和覆盖文件。「只看覆盖」仅过滤显示内容，确认安装时仍会执行整个计划。修改选择或解决冲突后，请重新预览。
4. **安装和启动**。保持游戏关闭，点「安装…」并确认。Steam 用户请先登录 Steam，再点「启动游戏」。
5. **查看和回退**。打开「操作记录」，点「查看文件」核对路径。可单独「回退…」或用「全部回退…」从最新记录开始撤销。遇到中断记录可选「恢复备份…」。如果文件在安装后被改过，请先核对差异。请保留游戏目录下的 `.cp2077-mod-installer/` 及其中的备份。 全部回退会先核对整批备份和文件变化。若记录损坏，请保留备份并恢复原始记录。

## 全新游戏如何配置前置

**Steam Mac 原生版**的内置配置针对受支持的 Steam Mac 2.5.0 游戏程序 UUID。使用这套加载器时，即使只安装 archive 资源也需要 ArchiveXL。打开「状态检查 → Mac 前置管理 → 配置 Mac 前置」。这一步会修改游戏文件。管理器会校验游戏程序和两个前置包，备份原文件，在副本上配置并重新签名游戏程序，安装 redscript、RED4ext 和随附的 ArchiveXL、TweakXL、Codeware。若提示「接管并替换」，先核对列出的路径。要撤销前置配置，请先回退依赖它的 Mod。

**中国大陆用户**使用「首次配置 Mac 前置」在线下载时，网络需要能正常访问 GitHub 和 GitHub Releases 附件下载服务。如果能打开 GitHub 首页但下载失败，可将下面两个原始 ZIP 放到所选来源文件夹的 `native-setup/` 子目录，再点同一个配置按钮。请保留原文件名，无需解压。 缓存可写时，重启后重试可继续下载。管理器会在使用前校验完整文件。

- [redscript-v0.5.32-macos.zip](https://github.com/jac3km4/redscript/releases/tag/v0.5.32)
- [RED4ext-macOS-arm64-0.3.0.zip](https://github.com/codeman101/RED4ext-macos/releases/tag/v0.3.0)

**CrossOver** 用户可以直接预览纯资源 Mod。有依赖时，把作者要求的 Windows 前置 ZIP 放在来源文件夹下的 `frameworks/` 或 `前置mods/`，再预览并核对安装顺序。Mac 前置配置和原生 DLL 导出仅适用于原生版。

## 选择移植方式

打开「Mac 移植与 AI」（⌘3）。需要生成原生 Mac 插件时，先在「设置」切换到「Steam Mac 原生版」。转换完成后仍需手动确认安装。

| 你手里的文件 | 选择哪个入口 | 接下来会发生什么 |
| --- | --- | --- |
| 完整 Mod ZIP，可能同时含 DLL、脚本和资源 | 转换 Mod ZIP → 选择 Mod ZIP 并转换… | 保留完整 ZIP，管理器会检查结构并查找配套 Mac 插件。转换成功并通过扫描后，结果会加入文件库并打开安装预览。符合条件的纯 archive 包可直接用原 ZIP 预览。 |
| 单个 DLL，或只含这一个 DLL 的 ZIP | 单个 DLL → 导出单个 DLL… | 优先复用已匹配的移植版本，或尝试已支持的行为类型。已有可信的同版 Mac 插件时，用「登记 DLL 与 Mac 包…」建立配对。 |
| C++ 源码 | AI 源码移植 → 选择源码目录… | 可选择[示例目录](examples/PortLite/)，使用本机离线模型并点「在本机生成差异」。仅预览源码无需游戏或原始 ZIP。核对差异后再导出补丁。 |
| 想先了解 ZIP 或 DLL | 检查与验证 | 选择 Mod ZIP 后点「查看文件与接口」。「单个 DLL 快速查看」用于分析，「本地行为验证」在临时宿主中运行，不会生成可安装包。 |

公开版工具包包含 SDK 和 NightCityCheck 示例，第三方玩法插件的移植项目需另行提供。如果缺少原生插件，可点「选择配套 Mac ZIP 并重试…」，选择作者发布的对应版本。外部移植项目可能执行 CMake 脚本，信任并编译前请先审阅源码。展开「更多工具与导出设置」可修改输出位置、选择工具包或导入项目。手动导出的未完成移植材料无法安装。

**实验性 AI 移植**仅在完整 ZIP 满足条件时提供，例如有 1 至 4 个未匹配的 RED4ext 插件，且能解析所需的 REDscript 原生接口声明。只有 DLL 时无法使用这一入口。选择外部模型并确认后，脚本、源码或编译反馈可能发送到所选服务。本机离线模型的适用范围更小。Input Loader 0.2.3 的 XML 移植已有宿主测试和 Windows 记录对照，18 个场景中有两项已知差异，游戏内效果仍未验证。编译成功无法保证玩法一致。

本机按 ZIP 内容保存新导出包的验证范围。文件改名后提示仍可显示。旧版本导出的包和外部包可能没有记录，不能据此判断兼容性。

[移植指南](docs/PORTING.md) · [离线模型](docs/LOCAL_AI.md) · [行为验证](evaluation/README.md) · [数据使用说明](licenses/NOTICE.md)

## 常用功能在哪里

按 ⌘1 至 ⌘8 可以依次切换侧边栏页面。前三页是「概览」「文件库」「Mac 移植与 AI」。概览显示当前状态和最近操作，安装预览在文件库内。「文件有差异」只说明内容不同或文件缺失，无法据此判断哪个版本更新。

- **状态检查**。游戏更新后，依次点「检查游戏」和「刷新更新状态」。详见[游戏更新指南](docs/UPDATE_GUIDE.md)。
- **操作记录**。可以按文件、日期或事务编号搜索。其他工具安装的前置可能已被检测到，但没有本管理器的回退记录。
- **存储管理**。查看备份用量，单独清理已校验的下载缓存。为兼容旧版，数据目录仍是 `~/Library/Application Support/Night City Mod Manager AI/`。
- **帮助与反馈**。查看快捷键、核对诊断摘要或前往 GitHub 反馈。分享截图前请检查文件名和输入框。
- **设置**。调整外观、语言、目录、通知、隐私和应用更新偏好。

## 源码与命令行

构建前请查看[构建条件和发布检查](docs/RELEASE.md)。两种构建都需要指定版本的 RED4ext 检查工具和地址数据库。[Swift 应用](app/)调用 [Python 安装器](installer/)。独立命令行使用 Python 3.10 以上版本和标准库，设置 `NIGHTCITY_LANG=zh` 可使用中文。请将 `Example.zip` 替换为实际文件路径。

```sh
python3 installer/cp2077_mods.py --help
python3 installer/cp2077_mods.py --profile native port classify "Example.zip"
python3 installer/cp2077_mods.py --profile native port analyze "Example.zip"
```

[测试](tests/) · [打包脚本](scripts/) · [移植工具包](port-kit/) · [发布检查清单](docs/RELEASE.md)

本项目是独立社区工具，与 CD PROJEKT RED 无隶属关系。管理器原创代码采用 [MIT 许可](LICENSE)，其他组件适用[各自的许可条款](licenses/NOTICE.md)。

本项目在开发过程中使用了 AI 辅助。
