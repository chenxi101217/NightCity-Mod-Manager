# Port kits · 移植工具包

A kit contains `sdk/include/` plus one or more source projects under `ports/<name>/`. Choose a trusted kit in **Mac ports → Choose port kit**, or set `NIGHTCITY_PORT_KIT` for the CLI. Building runs the selected project's CMake scripts.

工具包包含 `sdk/include/` 和一个或多个 `ports/<名称>/` 项目。在「Mac 移植 → 选择移植工具包」选择可信目录，CLI 可用 `NIGHTCITY_PORT_KIT` 指定。编译会运行所选项目的 CMake 构建脚本。

| File / 文件 | Purpose / 用途 |
|---|---|
| `manifest.json` | Match the plugin folder name, version and output dylib / 匹配 ZIP 内插件目录、版本与输出文件名 |
| `reference/*.reds` | Baseline public native declarations, when applicable / 需要时提供原生接口对照清单 |
| `source/CMakeLists.txt` | Build an arm64 library using RED4EXT_SDK_DIR / 使用指定 SDK 生成 arm64 库 |

```sh
python3 installer/cp2077_mods.py port analyze Update.zip
python3 installer/cp2077_mods.py --profile native port build NightCityCheck
python3 installer/cp2077_mods.py --profile native port package Update.zip --output Converted
```

Analysis compares declarations. Packaging strips Windows binaries, moves plugin tweaks and tries a signed native build when a matching project exists. The installed RED4ext checker verifies the generated dylib. Review the report before installing a package. An unknown plugin or breaking interface change can produce a ZIP without its required library.

分析阶段比较接口声明。打包阶段清理 Windows 二进制、迁移 tweaks，并在有匹配源码时构建和签名原生库。生成的 dylib 会交由游戏已安装的 RED4ext 检查器核对。未知插件、接口变化或编译失败时，生成的 ZIP 可能缺少所需库，请检查报告。

NightCityCheck is a minimal loader-check example. See its [manifest](../port-kit/ports/nightcitycheck/manifest.json) and [source](../port-kit/ports/nightcitycheck/source/Check.cpp). It registers metadata and has no gameplay effect. / NightCityCheck 是装载器检查示例，注册基本信息，不修改游戏玩法。
