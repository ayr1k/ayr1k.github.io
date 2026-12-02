# AMBER 1.8.0 发布操作手册 / Release runbook

范围：本手册及新增入口只构建和验证，均不上传 Release、不打标签、不部署、不改可见性。正式发布仍需 Yuki 指定版本、验收 PR 与明确发行许可；官网合并和首次清理启用分别受审批约束。

## 日常最短路径 / Short path

1. 收到版本和验收 PR 后，记录三仓获批固定提交。干净检出为 launcher、link、site；核对合并树与验收树差异。若版本变化，先准备版本提交再验收，禁止重命名 RC 充当正式包。
2. Link 运行 `.github/workflows/release-verify.yml`，source_sha 必须等于所选工作流提交。先用 verification 模式；正式环境配置完毕后用 stable 模式。两者都只交 Actions artifact。
3. launcher 运行 `.github/workflows/release-verify.yml`，同样固定 source_sha。public_channel=false 验证本地通道。正式公开包须使用受保护 amber-release-build 环境内获批的 HTTPS 后端地址和审批编号，构建全部平台及源码归档。CurseForge 服务凭据留在获批后端，构建不接收客户端 API Key。
4. 下载产物，在独立 release-lock.json 填入三仓 SHA、版本、mode、预期公开 Android 证书 SHA-256、已有验收证据和未测事实。不得从待验证 APK 自动取指纹作为信任来源。
5. 在 site 执行：
   `python release/tools/verify_release.py create --lock ../release-lock.json --checkouts .. --launcher-assets LAUNCHER_ASSETS --link-assets LINK_ASSETS --manifest ../release-manifest.json`
   复验把 create 改为 verify。需要 Python 3.11+、git、apksigner、apkanalyzer。稳定模式必须有双版所有平台、public 通道、来源、源码、签名及完整兼容信息；缺件即失败。已有同版本清单内容不同则停止，不覆盖。
6. 交付不可变清单摘要、实际日志、双语说明及明确未测项，等待正式发行许可。真机仅记录 Yuki 明确报告的事实，不推断设备、游戏版本或迁移覆盖范围。

## 已实现入口 / Implemented entry points

- launcher: `pnpm release:verify-build --source-sha SHA`，默认全部平台、本地通道；`--windows-only` 只用于开发验证，不满足正式总清单。通过 `--public` 使用受保护的公开通道构建配置。直接用 node 时传 `--pnpm ABSOLUTE_PNPM_CJS`。验证空工作树，运行回归、构建、发行检查和冒烟，输出 build-inventory.json、源码归档、校验值及现有来源 sidecar。所有打包器均 publish:never。
- Link: release.json 是版本、versionCode、ID 和兼容信息源；Windows csproj 的版本由来源检查及 PE 实测交叉核对。工作流构建游戏适配器、.NET 8 Windows EXE 和 Android release APK。
- `python tools/stable_release.py windows-record --source-sha SHA --exe EXE --assets DIR`：在 Windows 测量 EXE 版本、Authenticode 状态与摘要。NotSigned 会如实记录，不能声称已签名。
- `python tools/stable_release.py create|verify --source-sha SHA --assets DIR --mode stable --certificate-sha256 EXPECTED_PUBLIC_FINGERPRINT`：验证来源、Windows 记录、APK 实际签名、非 debuggable、ID、版本及字节，生成/复验 compatibility.json 和 SHA256SUMS.txt。保留兼容 schema 1 并新增来源/身份信息。
- `tools/verification_signing.py`：只生成两天有效的临时测试证书，ID 为 io.github.ayr1k.amberlink.validation，包名包含 Verification，清单 channel=verification；临时 keystore 退出时删除。它不能通过 stable 校验。
- site: `release/tools/verify_release.py` 验证三仓锁定提交、全部启动器产物和 Link 清单。旧 `release/1.8.0/verify.py` 仍专门验证历史 RC，不冒充正式验证器。

## 维护者唯一技术配置 / Maintainer-only signing setup

维护者在 GitHub 配置受保护的 amberlink-production environment：要求审阅批准、限制受信任分支、禁止管理员绕过；计划不支持这些保护时不得用普通环境代替。给专用隔离 Linux runner 标签 amberlink-signing，安装 Git/Python/Java/Android SDK 35，ANDROID_HOME 有效；不得让不受信任 PR 在此 runner 执行。

长期 keystore 由维护者安全放置在专用 runner，工具只将路径交给 apksigner，不读取、输出或上传密钥字节。环境变量：
runner group 只允许 `ayr1k/amberLink/.github/workflows/release-verify.yml@refs/heads/main`。如果当前账号无法实施工作流级别的 runner group 限制或环境审批，保持签名机断开，再由维护者另行批准隔离签名路径。

- vars: AMBERLINK_PROTECTED_SIGNING=approved、AMBERLINK_KEYSTORE_PATH、AMBERLINK_KEY_ALIAS、AMBERLINK_CERT_SHA256（预期公开证书指纹）。
- protected secrets: AMBERLINK_STORE_PASSWORD、AMBERLINK_KEY_PASSWORD。密码通过 apksigner 的 env: 引用，不作为命令行值或日志输出。
- 正式 ID io.github.ayr1k.amberlink；预览 ID .preview；验证 ID .validation。正式版与预览并存，重新配对；Android 不会自动迁移不同包名私有数据，保留预览直至核对完成。

准备分支的代码仍需正常审阅/批准后进入受信任 CI。环境配置与代码批准不是正式发行许可。当前任务不要求提供任何明文生产凭据。

## 历史审计 / Disclosure audit

Link 的 docs/PUBLIC-DISCLOSURE.md 和 tools/audit_history.py 给出完整可达历史获取、ref 对照、脱敏扫描、二进制和第三方权利检查。记录 PR/issue/附件/Actions/Release/wiki/LFS 的独立范围。模式无命中不等于完整审计通过；没有 LICENSE 或缺失来源授权要在公开前处置，不擅自替作者选择许可。仓库公开仍需 Yuki 单独确认。

## 获批后的顺序 / After release approval

AmberLink 1.8.0 使用私有仓库现有的正式 Release。用获批的服务器只读凭据验证既有四项资产，再经官网镜像验匿名下载、摘要、Android 签名与兼容。Windows EXE 的 Authenticode 状态为 `NotSigned`，以已验收 SHA-256 校验。Link 完整可下载后才发布 AMBER 与 AmberE 全平台正式包、源码和双语说明。
随后取得官网单独上线许可，合并官网并核对实际合并树，使用仓库原有部署机制；分别检查 Pages、正式域名、镜像 APK/EXE/摘要和手机扫码路径。镜像未就绪时保留可信 GitHub 原源并报告。
最后按 ops/RETENTION.md 做首次生产 status 和 cleanup-preview，核对每产品最近五个已验证正式版、线上/回滚/索引/同步保护、24 小时隔离和可验证恢复源。Yuki 一次确认后 cleanup-enable；之后规则内无需逐次审批。

官网 Pages 和生产同步 timer 都跟踪 main。历史 RC 验收固定在 `3f9af645802582fca070a6cae9dec2fb4a8bdea0`，集成候选在当前树另跑构建和镜像验证。正式聚合校验的 `--checkouts` 指向最终获批的准确三仓版本。

## 重试与恢复 / Recovery

记录每阶段来源和摘要；中断后先查目标实际状态，再重试。相同版本相同摘要视为已完成，不同摘要立即停止；不覆盖、不强推。
发布前失败仅影响隔离目录。启动器回退用前一经验证版本及配置备份，可用 --no-plugins 安全启动；Android 受 versionCode 降级限制，保留预览和数据，不通过卸载强行迁移。
官网使用 current/previous 回滚机制，并核对跟踪 main 的 timer，避免自动重新部署故障版本。镜像用 cleanup-disable 暂停，cleanup-restore PRODUCT VERSION 恢复并保护；保留 2 GiB 预留，不足则安全阻塞并待下次重试。不得删除 GitHub 原始 Release、历史下载、构建物或回滚目录。

English: Use immutable reviewed commits and verify-only workflows. Verification APKs have a separate ID and disposable certificate. Stable signing requires the maintainer-controlled protected environment and dedicated runner; no production key is requested in chat. The aggregate verifier binds source, assets, compatibility and measured APK identity. Publication, website cutover and first cleanup enablement retain their separate approvals. Inspect destination state before retry; conflicting same-version bytes stop the operation.

### AmberLink 独立公开下载

客户端和官网共用公开的 /mirror/v1/index.json。AmberLink 对应版本必须同时列出 EXE、APK 和带独立摘要的 compatibility.json。签名后先在私有仓库准备只含已授权发行资产的稳定 Release。确认每项摘要后，由维护者在受控同步服务上单独批准此发行方式，再启用 mirror_private_amberlink，并在 mirror_private_amberlink_versions 逐项列出获准版本（例如 ["1.8.0"]）。保留仍在发行的获准版本。保持旧源码历史私有。

镜像服务支持通过 systemd 的 LoadCredential 加载名为 amberlink-mirror-github 的凭据。权限只需对 ayr1k/amberLink 的只读 Contents，并应与公开发布权限分开管理。凭据始终由维护者保管。同步器只向该仓库的 GitHub Releases API 提交该凭据，跨域下载不会转发它。不要把凭据放进配置 JSON、命令行、Git 或日志。保持默认关闭直到明确批准。若私有 Release 含有额外文件，应先核对镜像的资产白名单，确保没有未批准的附件。

### 暂存凭据预检 / Staging credential preflight

在有已批准 `LoadCredential` 引用的受控暂存 systemd 账户中，从经审核的候选代码目录执行。`/etc/amber-sync/staging.json` 只在暂存中为 `mirror_private_amberlink_versions` 明确允许 `1.8.0`，并设 `mirror_private_amberlink` 为 `true`。既有服务器的凭据来源路径由账号持有人在其受控环境核对。正式 Release 下载资产 pin 如下。

| 资产 | SHA-256 |
| --- | --- |
| `AmberLink-1.8.0-Setup-x64.exe` | `0e6dc561c4fb7aa8171ca43f02efa7fa47be3e3fd0c9c7dbce7ea74576ab7c11` |
| `AmberLink-1.8.0-Android.apk` | `7d32cfe11ad51fdb61dcc24ba9d64788bbcbca5a7a80893d80fbebaf2b82d8a2` |
| `compatibility.json` | `904b440dbf2436f0a7dbfa4394ff5a3a038df121f15db3bbaafbb7d30f062754` |
| `SHA256SUMS.txt` | `fffedbeca2de5742923dd52fe55c91da5991d4629d6e8fe6c4cda6d7233f4e55` |

APK 的已验收正式签名证书 SHA-256 为 `e1c22baec5ac92ede9ffece146b9a0f3b4ffbe333e757613cf9724fd92934293`，应用 ID 为 `io.github.ayr1k.amberlink`，`versionCode` 为 8。镜像继承现有资产字节及签名。

```sh
/usr/bin/python3 -B ops/amber_sync.py --config /etc/amber-sync/staging.json verify-private-link 1.8.0 904b440dbf2436f0a7dbfa4394ff5a3a038df121f15db3bbaafbb7d30f062754
```

预检只读 GitHub Release，核对指定版本的四个发行文件并下载到私有临时目录验证。成功事件为 `private_link_verified`。预检不会启动网站构建、切换镜像指针或启用清理。若托管环境缺少凭据引用，只有维护者可在暂存服务中绑定。

Run the preflight with the staging service account and approved systemd credential binding. Use the SHA-256 of the accepted compatibility manifest from the handoff. A successful run verifies the four Release assets in private temporary storage and leaves website and mirror state untouched.

上线时先验证官网索引、compatibility.json、签名 APK 和 EXE 均可匿名读取并匹配 SHA-256，再开放依赖方入口。发生异常时停止切换，保留已验证的镜像记录。此次验收不启用镜像清理。

使用 [首次清理预演](RETENTION.md#首次清理预演--first-cleanup-preview) 对同期镜像状态快照检查，不直接对生产运行目录调用会初始化和恢复状态的命令。
