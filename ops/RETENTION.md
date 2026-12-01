# 旧 Release 镜像维护 / Release mirror retention

候选首次预演在临时目录使用合成 Release 和本地 GitHub 测试对端。运行 python -m unittest discover -s ops/tests -p test_retention.py -v 即可重现。测试时间向前推进 86400 秒，目录移动、原始字节读取、SHA-256、磁盘文件删除和恢复均真实执行。

每次定时执行可直接用 status 查看 components.cleanup。outcome 为 no_candidates 时表示没有到期的可处理项，退出码为 0；blocked 且 code 为 INSUFFICIENT_DISK_SPACE 时退出码为 1。status、run_complete 日志及同一 plan 均带有空间不足原因。space 列出当时卷上可用字节、配置预留、恢复副本大小、最低所需可用空间及缺口。扩大同步卷或释放其他经核实可回收的空间，保留 2 GiB 预留；下次定时器自动重试。已隔离文件届满时仍需重新验证恢复来源，再释放磁盘。

Read components.cleanup in normal status or the run_complete event. no_candidates exits 0. A recovery-space block exits 1; check space.additional_bytes and make space on the same sync volume while preserving the configured reserve. The next timer retries automatically. The PR job retention-disk exercises both states on a bounded ext4 filesystem with the 2 GiB reserve in force.

运行入口为 python ops/amber_sync.py --config CONFIG COMMAND。run 与所有操作命令共享 private/run.lock。定时同步成功后写 private/plans/ID.json 与 JSON 日志。默认 preview。首次上线前先检查 status，再运行 cleanup-preview，逐项核对 candidates、actions、skip、备份/上游恢复演练，以及当前与回滚站点版本。已有管理员审批策略后仅运行一次 cleanup-enable，后续由现有定时器执行。cleanup-disable 立即停用后续隔离和释放，保留待恢复文件。
    
仅管理 public/mirror/{产品}/{版本} 与 private/quarantine 中有同步记录、完整资产身份和校验匹配的版本。每产品最新五个已验证版本、站点与回滚引用、当次及上次公开索引引用、手工恢复版本受到保护。待处理同步、网站状态缺失、路径或上游异常会留下 skip。每轮至多处理两个版本。隔离成功时写入时间，满 24 小时后再次读取引用、下载并校验原始文件，再释放隔离文件。若发布源已经失效，保留隔离副本。

恢复命令：cleanup-restore AMBER 1.2.3（同样支持 AmberE、AmberLink）。从隔离区恢复，或从已验证的原始资产还原。已恢复版本加入保护列表。服务中断后检查 status 和计划 JSON，重新 run 继续已有事务；异常文件交由维护者核对。历史 /downloads/、站点构建、Pages 回滚目录和 GitHub Release 独立于回收目录。

From a clean checkout run the temporary-directory tests above. On the server use status and cleanup-preview first. After policy approval, cleanup-enable opts the existing timer in once. cleanup-disable pauses future actions. A batch covers at most two versions. Each isolated version waits at least 24 hours, then references and recovery bytes are verified again. Use cleanup-restore PRODUCT VERSION to restore and pin a version. Review private/plans and structured logs after an interruption.
