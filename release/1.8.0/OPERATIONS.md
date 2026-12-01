# AMBER 1.8.0 RC 交接 / Candidate handoff

**任务会话交候选。Yuki 验收后决定是否合并。AMBER开发4 记录三仓最终合并 SHA，从合并源码重新构建，经批准后执行正式发布。** 合并可能改变版本、签名、文件字节和 SHA-256。候选记录供对照，正式记录必须重新生成。

1. 在干净目录用 GitHub CLI 登录有权读取三个仓库的维护者账号。分别检出 candidate.json 中三个 Draft PR 的 head，目录名用 launcher、link、site。Python 3.11+ 执行 python site/release/1.8.0/verify.py --checkouts . --output resolved-candidate.json。website 的 sourceSha 锁定被测试的代码，candidateSha 同时包含交接记录；验证器只允许两者相差本版本交接文件。
2. 在清单指定 Actions run 使用 gh run download RUN --repo OWNER/REPO --name ARTIFACT --dir packages/任意独立子目录 下载每份构建物。安装包对应的 name 为 ZIP 内文件名。使用 python site/release/1.8.0/verify.py --assets packages --signatures 校验文件长度、散列和 APK 签名/应用 ID。签名核对需要 Android SDK 的 apksigner 和 apkanalyzer 在 PATH。Android-APK 构建物中的 android-debug.apk 为 CI 预览签名，清单单独记录本地覆盖预览包的 SHA-256 与原预览证书。候选链接需要仓库访问权；Actions artifact 由 GitHub 限期保存。过期时从相同提交重建，记录新的构建记录和散列。
3. Windows 在测试账户分开安装 AMBER / AmberE，分别打开设置 → AmberLink。候选阶段可选择已下载的 Link EXE，启动器校验固定 SHA-256 后运行，并预选当前发行版。卸载仅影响选中的发行版。Android 下载码打开网站，配对码在应用内使用。稳定下载路径须在正式 Link Release 发布后另验。
4. **Yuki 安卓真机**：先保留现有预览应用，核对签名，使用签名一致的包覆盖安装；签名不匹配时切勿卸载有数据的预览版来强行覆盖。检查电脑别名、按键方案和上次配对能否保留。给相机授权并扫一次性配对码，关闭桌面设置，手机断网再连，检查自动回连。用本机游戏和房主房间分别发送 /time set day、/time set night，核对游戏世界和返回状态。双指缩放、拖动、恢复跟随，切换系统大字体并轮换页面。提供 Android/机型、MC/加载器版本和问题截图。
5. SDK 作者材料位于启动器仓库及安装包内的 desktop/plugin-kit（源码在 prototype 下）。用 examples/community-catalog 验证下载与任务中心，examples/anvil-order 验证独立导航工具，examples/offline-atlas 与 generate-atlas.mjs 验证 64 MiB 离线包。打开 AUTHOR.md、sdk.d.ts 和 manifest.schema.json，或在设置中复制开发提示词。
6. 批准正式发布后 AMBER开发4 先验证独立 Link EXE、正式签名 APK、兼容清单及 SHA 可公开下载。确认 Android 身份和迁移说明后再发布带入口的 AMBER 与 AmberE。分别核对 github.io Pages、正式域名和镜像字节。恢复用上一版经验证的安装器或现有网站 rollback。镜像按 ops/RETENTION.md 预演、停用或恢复。正式版独立应用 ID 首次重新配对；保留预览应用直至核对其配置。

**磁盘告警。** 常规定时任务退出 1 时，运行 status，查看 components.cleanup.code 与 space.additional_bytes。INSUFFICIENT_DISK_SPACE 表示当前同步卷放不下经 SHA-256 校验的恢复副本和配置预留。扩容或腾出已确认可回收的其他空间，保持 reserve_bytes 不变，等待下次定时任务。no_candidates 为正常退出 0。证据见 PR 的 retention-disk-evidence。

**English.** Task chat delivers private candidates. Yuki accepts and authorizes merges. AMBER开发4 rebuilds from all approved merge SHAs and publishes only on authorization. Check out the three PR heads in launcher, link and site directories. Resolve candidate.json with the verifier, download the named Actions artifacts, then verify extracted bytes and the Android identity. Use a disposable Windows profile per edition and retain the matching preview signature for in-place Android upgrades. Phone hardware, real game command effects and production routes need separate acceptance. Verify the official Link files before releasing either launcher, then check Pages, domain and mirror independently. Use the previous known-good installers and website rollback or the documented mirror restore command when required.
