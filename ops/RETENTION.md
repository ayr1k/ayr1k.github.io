# 旧 Release 镜像维护 / Release mirror retention

候选首次预演在临时目录使用合成 Release 和本地 GitHub 测试对端。运行 python -m unittest discover -s ops/tests -p test_retention.py -v 即可重现。测试时间向前推进 86400 秒，目录移动、原始字节读取、SHA-256、磁盘文件删除和恢复均真实执行。

每次定时执行可直接用 status 查看 components.cleanup。outcome 为 no_candidates 时表示没有到期的可处理项，退出码为 0；blocked 且 code 为 INSUFFICIENT_DISK_SPACE 时退出码为 1。status、run_complete 日志及同一 plan 均带有空间不足原因。space 列出当时卷上可用字节、配置预留、恢复副本大小、最低所需可用空间及缺口。扩大同步卷或释放其他经核实可回收的空间，保留 2 GiB 预留；下次定时器自动重试。已隔离文件届满时仍需重新验证恢复来源，再释放磁盘。

Read components.cleanup in normal status or the run_complete event. no_candidates exits 0. A recovery-space block exits 1; check space.additional_bytes and make space on the same sync volume while preserving the configured reserve. The next timer retries automatically. The PR job retention-disk exercises both states on a bounded ext4 filesystem with the 2 GiB reserve in force.

运行入口为 python ops/amber_sync.py --config CONFIG COMMAND。run 与所有操作命令共享 private/run.lock。定时同步成功后写 private/plans/ID.json 与 JSON 日志。默认 preview。首次上线前先检查 status，再运行 cleanup-preview，逐项核对 candidates、actions、skip、备份/上游恢复演练，以及当前与回滚站点版本。已有管理员审批策略后仅运行一次 cleanup-enable，后续由现有定时器执行。cleanup-disable 立即停用后续隔离和释放，保留待恢复文件。
    
仅管理 public/mirror/{产品}/{版本} 与 private/quarantine 中有同步记录、完整资产身份和校验匹配的版本。每产品最新五个已验证版本、站点与回滚引用、当次及上次公开索引引用、手工恢复版本受到保护。待处理同步、网站状态缺失、路径或上游异常会留下 skip。每轮至多处理两个版本。隔离成功时写入时间，满 24 小时后再次读取引用、下载并校验原始文件，再释放隔离文件。若发布源已经失效，保留隔离副本。

恢复命令：cleanup-restore AMBER 1.2.3（同样支持 AmberE、AmberLink）。从隔离区恢复，或从已验证的原始资产还原。已恢复版本加入保护列表。服务中断后检查 status 和计划 JSON，重新 run 继续已有事务；异常文件交由维护者核对。历史 /downloads/、站点构建、Pages 回滚目录和 GitHub Release 独立于回收目录。

From a clean checkout run the temporary-directory tests above. On the server use status and cleanup-preview first. After policy approval, cleanup-enable opts the existing timer in once. cleanup-disable pauses future actions. A batch covers at most two versions. Each isolated version waits at least 24 hours, then references and recovery bytes are verified again. Use cleanup-restore PRODUCT VERSION to restore and pin a version. Review private/plans and structured logs after an interruption.

## 首次同步迁移 / First timer migration

旧两产品索引可由正常定时 run 直接迁移。留存未启用时，新索引保留旧索引中与已验证 ready 记录一致的 AMBER 和 AmberE 版本，并加入 AmberLink。后续轮次继续保留这些历史条目。旧索引格式异常、路径无效、摘要或大小与 ready 记录冲突时，run 在同步前停止。迁移前保存索引、同步状态和服务配置的同期备份。

启用 cleanup-enable 后，正常成功同步会按留存规则收窄索引。当轮仍保护收窄前的索引引用，下一轮才可能隔离已不在索引、站点、回滚或恢复保护中的版本。可在同期快照内验证启用后的两轮行为。停用清理会暂停后续隔离和释放，并保留当时仍发布的旧索引条目。已退出索引的版本通过现有恢复命令或同期备份处理。

The standard timer migrates a valid two-product index in place. While cleanup is disabled, it keeps historical AMBER and AmberE entries backed by matching verified ready records and adds AmberLink. After cleanup is enabled, the first index narrowing still protects the preceding index for that run. Later runs still protect live and rollback references, the latest five verified releases, and restored versions. Rehearse this transition in a point-in-time snapshot.

## 首次清理预演 / First cleanup preview

使用同一时点、独立可写的镜像快照。快照应包含 `private/state.json`、`private/status.json`、`private/staging`、`private/quarantine` 和 `public`，保留相对链接、当前与回滚版本目录及索引。将私有快照配置的 `root` 指向快照根目录，不共用生产镜像目录。验证快照内链接不会指向生产目录，且没有未完成的网站发布恢复记录。不要从不同轮次拼接状态或索引。

从通过审查的代码目录运行以下命令，`AMBER_RETENTION_SNAPSHOT_CONFIG` 指向上述私有快照配置。若快照含已获准的私有 AmberLink 版本，预演恢复来源时同样需要服务的只读 `LoadCredential` 引用。

```sh
: "${AMBER_RETENTION_SNAPSHOT_CONFIG:?set the reviewed snapshot config path}"
/usr/bin/python3 -B ops/amber_sync.py --config "$AMBER_RETENTION_SNAPSHOT_CONFIG" status
/usr/bin/python3 -B ops/amber_sync.py --config "$AMBER_RETENTION_SNAPSHOT_CONFIG" cleanup-preview
```

程序会写快照下的私有计划并用临时文件核验原始恢复来源。人工复核计划中的 `candidates`、`actions`、`skip`、`outcome`，确认候选只来自受管理镜像，动作都是 `verified-preview`。逐项核对每产品最近五个已验证正式版，线上与回滚页面、当轮同步前后索引、未完成同步、人工恢复保护，任何不一致都保留预演模式。若快照尚未包含 1.8.0 或上线后引用有变化，在实际首次启用前用更新的同期快照再验证。保留 2 GiB 预留空间、至少 24 小时隔离和到期后的上游字节再验证。

Use a point-in-time writable snapshot, separate from production. Both commands initialize and may recover website state. The preview writes a private report and verifies recovery bytes in temporary storage. Review the report against the live and rollback references, including the index before and after the last successful sync. Cleanup enablement is separate from preview.

## 网站构建暂存 / Website build staging

正常 run 在网站切换完成并保存状态后，从暂存中移除本次解出的源码工作目录和本次接收的静态副本。构建或切换失败时保留现场。续接已准备好的站点时也保留旧暂存，供独立复核。STAGING_REVIEW_REQUIRED 继续保护其余暂存。

盘点既有无标签目录时，在共享同步锁下取得同期的状态、当前与回滚指针、构建请求和结果摘要。等待相关 worker 退出后，用 lstat 只读遍历同卷 UUID 目录。保留有符号链接、跨卷、硬链接、额外挂载、未闭合事务或来源不明的项。目录年龄只用于排序。

- 旧网站工作目录可用 repository/ 裸仓库与 source/ 的 package.json、pnpm-lock.yaml 和下载清单初步识别。核对受信任的完成记录所绑定的提交和源码摘要。仅凭有源码子目录不能证明它已废弃。
- 已接收的静态副本可用 index.html 与完整文件清单识别。仅在全部路径、大小与 SHA-256 匹配某个已核验成功的构建收据，并且该提交已有独立、已验证的站点目录时，才把它列为可人工复核的重复副本。
- 带 _release.json、SHA256SUMS.mirror.txt 或 _amber-deployment.json 的目录，以及仍可能用于同步恢复、网站切换或回滚的目录，继续保留。无法把目录唯一绑定到已完成事务的，也继续保留。

符合白名单的旧站点副本经批准后，可逐项移到镜像卷上独立的私有网站暂存隔离目录。持排他同步锁重新核对目录设备号、inode、文件清单和当前引用。先写持久恢复记录，再同盘原子移动。恢复记录包含原路径、隔离路径、类型、提交、文件清单摘要、所依据的完成记录以及移动状态。恢复时复核摘要及引用，确认原路径空闲后同盘移回。此人工流程与正式发行包隔离区分开。

The normal timer reclaims only the source and accepted static copy from its own completed publication. Audit legacy staging under the sync lock. Verify completed ownership and exact contents before an approved, individually reversible move on the same volume.
