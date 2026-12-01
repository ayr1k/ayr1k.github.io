# Windows 安装器复验 / Windows installer acceptance

Yuki 的 Windows 安装中，运行中的 AMBER.exe 位于 %LOCALAPPDATA%\Programs\AMBER。只读检查得到以下结果。两个卸载项的 InstallLocation 都为空。

| DisplayName | DisplayIcon（用户目录已省略） | resources/app/package.json → name |
|---|---|---|
| AMBER 1.8.0-rc.1 | %LOCALAPPDATA%\Programs\AMBER\uninstallerIcon.ico | amber-launcher |
| AmberE 1.2.0 | %LOCALAPPDATA%\Programs\AmberE\uninstallerIcon.ico | ambere-launcher |

旧的 DisplayName 匹配先于路径与包身份检查。它接受正式版的数字版本，拒绝 AMBER 的 -rc.1。两个受测包均使用解包的 resources/app，构建配置为 asar:false；resources/default_app.asar 属于 Electron。修复保留了发行版 EXE 和 package.json 身份检查。无启动器参数时列出所有验证通过的版本；带 --edition 时只能安装到指定版本。无法验证时显示该版本和重新检测入口。

The old name filter rejected the prerelease suffix before inspecting AMBER's actual installation. Both manifests were present and identified the correct editions. The fix preserves executable and package identity checks. Direct setup lists verified launchers; setup opened by a launcher is restricted to that edition. RC settings offer the local, pinned EXE and explain stable download availability. Only the sandbox runner performs installs and removals.

| Windows 环境 / Scenario | 观察到的结果 / Observed outcome |
|---|---|
| Yuki 双版电脑，只打开安装器 | 参数 amber 仅显示 AMBER，参数 ambere 仅显示 AmberE，独立打开显示两版。三个窗口均为 476 × 289。 |
| 临时 Windows，仅安装 AMBER 或仅安装 AmberE | 两版各从实际设置页通过 Windows 打开文件对话框选取同一个已校验 EXE，完成安装并成功生成一次性配对码。 |
| 临时 Windows，双 RC 共存 | 分别从两版发起安装，每次只出现发起版；另一版的安装标记保留。两个启动器均装在带空格的自定义目录。 |
| GitHub 正式 AMBER 1.7.12 与 AmberE RC 共存 | 下载正式 NSIS 并校验发布资产 SHA-256，独立打开 Link 能识别两版；随后原地升级 AMBER 到本轮 RC。 |
| 缺少指定版，或 EXE 在但包元数据属于另一版 | 明确诊断、退出码 2，未提供其他版安装按钮。 |
| 候选页面与校验 | 仅有本地选择入口。误选包时展示用户可读的错误；本轮和旧版 Link EXE 同为 161770512 字节，旧包实测未通过 SHA-256 校验。 |

All four RC settings paths (two single-edition and two coexistence cases) exercised the OS file dialog, actual installer and creation of a pairing code. No phone was used in this matrix. The installed-files and negative controls ran on disposable GitHub-hosted Windows. See the [native run](https://github.com/ayr1k/amberLink/actions/runs/46766015600/job/143066787062), [screenshots and logs](https://github.com/ayr1k/amberLink/actions/runs/46766015600/artifacts/15550847515) and [stable installer tests](https://github.com/ayr1k/amberLink/actions/runs/46761913325/job/143053473725).
