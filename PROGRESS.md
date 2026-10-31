# 进度

## [P0] 2026-10-31 16:55  status=done
产物: docs/ENVIRONMENT.md, .gitignore, scripts/ docs/ extracted/ logs/
结论: macOS 15.8.1 x86_64, Python 3.9.6。已装 lz4 4.4.5 + protobuf 6.33.6 (pip --user)，
      7zz 26.05 已通过 mise 安装，绝对路径 ~/.local/share/mise/shims/7zz。
      binwalk/simg2img/apktool/jadx 未装，均有 python 替代方案，不阻塞。
下一步: P1 仪表盘包解析。

## [P1] 2026-10-31 17:40  status=done
产物:
  scripts/parse_updf.py, roma_extract.py, diff_roma.py,
         awtk_bin2tree.py, awtk_style2tree.py, classify_roma.py
  docs/UPDF-FORMAT.md, docs/MCU.md, docs/OTA-FLOW.md, docs/RESOURCE-DIFF.md,
  docs/RESOURCE-INVENTORY.md, docs/AWTK-UI.md, docs/UNKNOWNS.md
  extracted/instrument/{v1_06,v1_09,v3_0_14}/（update.bin、mcuapp.bin、roma/、
        主固件块、BANI 块）
结论:
  1. update.bin = UPDF v3：头 0x24 + 2 条条目（BANI@0x3C0000、ROMA@0x4C0000）
     + 未登记主固件块@0x40000（size 在头 0x20）。原"0x62F98 间隙"已解：
     0x3C–0x40000 是 0xFF 填充，0x40000 起是 FreeRTOS+AWTK 主程序。
  2. 决定性发现：不是新旧版本，是 F410S(HV10410S) / F411S(HV10411S)
     两个硬件变体。v3_0_14 与 v1_06 负载逐字节相同。
  3. ROMA 为平铺文件系统，558→846 文件；新增 1% 电量条 ×303 是体积主因；
     Montserrat→Poppins。
  4. AWTK UI/样式二进制格式已完整解开（.bin 精确吃满），但版本号无字符串，
     候选 1.5.x–1.8.x；mcuapp 代码区无法反汇编（厂商编码，待解）。
  5. UPDF/BANI/ROMA 三处校验算法未解，已排除 crc32/adler32/各类和与异或。
下一步: P2 整车包（TICE_*.zip → soc_vr_update.zip、V4.03.05.xml manifest、
        TICEmcu_*.bin），按 docs/FINDINGS-manifest.md 推进。

## [P2] 2026-10-31 17:59  status=done
产物:
  scripts/parse_manifest.py, parse_payload.py, extract_payload.py, parse_s19.py
  docs/ANDROID-MANIFEST.md, docs/PARTITIONS.md, docs/manifest-projects.csv
  extracted/tice/{update,socvr,payload,images,mcu}/
结论:
  1. 包链 4 层：TICE zip → soc_vr_update.zip → soc_update.zip → payload.bin(CrAU v2)。
     soc_vr_update.md5、fsl_app.md5 实测一致。
  2. payload 为 full OTA，13 分区、3013 个操作；全部 13 个镜像重建后
     SHA-256 与 manifest 100% 吻合（system 5GiB、vendor 856MB 等）。
  3. 实测操作类型与 AOSP 不同：type=8 是 xz（AOSP 为 DISCARD），已记录。
  4. manifest：1095 个 project 全 SHA 锁定；平台 spm8666p1/p2（MT8666P），
     SGMW 12 项 + PATEO 1 项 + Xauto 1 项 + 车机适配层 1 项；
     copyfile 7 条、remove-project 0 条。
  5. TICEmcu_*.bin 实为 ZIP，内含 fsl_app.s19（S32K 类 Cortex-M，
     app 0x8000–0x3FFFF，SP=0x20007000，entry=0x3FF2D），职责为 CAN NM/
     休眠唤醒/AP 电源，与仪表 mcuapp 是两个 MCU。
  6. 设备指纹：alps/full_spm8666p2_64_mce/...:9/PQ2A.190405.003/36:userdebug/test-keys。
下一步: P3 对 system/vendor ext4 做只读遍历，产出 ARCHITECTURE/FILESYSTEM/
        APPS/SERVICES 文档（HMI 层必须写明「AWTK C 应用 + ROMA 资源包」，
        并给出二次开发可行性矩阵）。

## [P3] 2026-10-31 18:40  status=done
产物:
  scripts/apk_info.py（二进制 AndroidManifest 包名/版本解析）
  docs/ARCHITECTURE.md, FILESYSTEM.md, APPS.md, SERVICES.md
  logs/P3-system-list.log, P3-vendor-list.log, P3-fs-summary.log,
       P3-fs-detail.log, P3-fs-stats.log, P3-services.log, P3-apks.csv,
       P3-apk-info.log, P3-extract-*.log
结论:
  1. 车机 = MT8666P/MT6771 + Android 9（PQ2A.190405.003/36, userdebug）
     + A/B；整车 MCU 为 S32K 类（fsl_app.s19）；仪表为独立 AMT630HV100
     + FreeRTOS。两条升级链互不包含。
  2. HMI 分两个世界：车机 = Android 应用 + /vendor/theme RRO 叠加包；
     仪表 = AWTK C 应用 + ROMA 资源包。二次开发链路逐环判定：
     bin2xml 需验证 / PNG 已验证 / xml_to_bin 需验证 / ROMA 重打包不可行
     （U-03）/ UPDF 重封装不可行（U-01）/ 刷写需验证。
  3. 文件系统：system.img 5 GiB（3786 文件，4.39 GiB 逻辑量），
     vendor.img 856 MiB（1553 文件）；94 个 APK（67 系统 + 27 主题），
     /vendor/theme/{day,night} 各 13 个 RRO 包，3.28 GiB priv-app。
  4. 服务：init 链 init.rc → init.mt6771.rc；PATEO update_mcu/update_lcd
     由属性触发；SGMW sv* 日志/监控服务；AVM 由属性触发；
     `import /FWUpgradeInit.rc` 但两镜像均无该文件（U-18）。
  5. 升级链补齐：SGMWFota 同时具备 soc/mcu/display/autoivi/instrument
     分发能力，mcu 经 persist.pateo.mcu_update.path + vendor.update_mcu.start
     → update_mcu.sh → upgrade_mcu → /dev/ttyS1（U-15 传输层已解，
     协议未解）；显示经 vendor.update.display → update_lcd.sh。
     SGMWCarota 为 SOTA，update_engine 执行 A/B payload（U-17）。
  6. UNKNOWNS 更新：U-15 补充已查明项，新增 U-16（仪表物理链路）、
     U-17（三套 OTA 边界）、U-18（缺失 rc）。
下一步: P4 README.md + docs/INDEX.md，最终 commit。

## [P4] 2026-10-31 18:50  status=done
产物:
  README.md（一句话说明 + 核心结论 + 目录导航 + 复现命令 + 免责声明）
  docs/INDEX.md（文档地图 + 一句话摘要 + 可信度 + 阅读顺序）
阶段总产物:
  scripts/: parse_updf.py, roma_extract.py, diff_roma.py, awtk_bin2tree.py,
            awtk_style2tree.py, classify_roma.py, parse_manifest.py,
            parse_payload.py, extract_payload.py, parse_s19.py, apk_info.py
  docs/: ENVIRONMENT.md, UPDF-FORMAT.md, MCU.md, OTA-FLOW.md,
         RESOURCE-DIFF.md, RESOURCE-INVENTORY.md, AWTK-UI.md,
         ANDROID-MANIFEST.md, PARTITIONS.md, ARCHITECTURE.md,
         FILESYSTEM.md, APPS.md, SERVICES.md, UNKNOWNS.md,
         INDEX.md, manifest-projects.csv,
         FINDINGS-roma.md, FINDINGS-awtk.md, FINDINGS-manifest.md
  extracted/: instrument/{v1_06,v1_09,v3_0_14}/、tice/{update,socvr,payload,
              images,mcu}/、tice/fs/（本地，gitignore）
  logs/: P0–P4 各阶段命令原始输出（本地，gitignore）
结论: 四阶段完成。项目已可交付：架构、分区、升级链、仪表资源格式均已还原；
      🔴 未解项集中在 UPDF/BANI/ROMA 三处校验（U-01/U-02/U-03），
      是仪表重打包的硬阻塞；车机侧主题换肤无此阻塞。
状态: done

## [P5] 2026-10-31 20:20  status=done（仅规划，未连接设备）
产物:
  docs/ADB-COLLECTION-PLAN.md（A–J 十组只读采集矩阵、连接路径分叉、
    输出/元信息/只读证明规范、回填矩阵、ADB 边界）
  scripts/collect_adb.sh（采集骨架：默认 dry-run、--execute 才连设备、
    所有设备命令经 ~/.codewhale/scripts/car/adb_ro.sh、
    第二道门 validate_cmd/validate_remote、--self-test）
  更新: README.md、docs/INDEX.md、.gitignore（collected/ 已有）
关键结论:
  1. 5557 只能由 `setprop sys.wifiadb.enable true`（或
     `persist.sys.debug.wifiadb.enable true`）触发；
     `settings put` 写 Settings Provider，不会触发 rc。
     该操作由用户决定/执行，采集方不自行改。
  2. 包装器缺口：`pull` 不校验源路径；`service call`、`cmd set-*`、
     `pm clear`、`wm size WxH` 等可通过首词白名单；`screencap` 不在白名单；
     复合命令不拆分。脚本的第二道门补上了这些拒绝。
  3. ADB 到不了仪表（AMT630HV100/FreeRTOS）与 MCU 内部；
     U-16 只能拿到车机侧痕迹，U-18 只能确认当前挂载根是否存在。
  4. 未连接任何设备；`scripts/collect_adb.sh --self-test` 通过
     （37 拒绝 + 27 放行），无参数 dry-run 通过。
下一步: 用户拍板连接路径（USB / Wi-Fi 已开 / 用户授权一次 setprop），
        然后按 §8 执行采集；采集后再回填 docs 并提交。
状态: done（规划）

## [P6] 2026-10-31 22:00  status=done（只读采集，未 push）
产物（collected/ 已 gitignore，不入库）:
  collected/20261031-2142/  ← 权威完整 A–J 运行（140 条索引，含 1 条定向读取）
  00-meta/{devices,host,getprop-before/after/diff,ps-before/after/diff,
           df-before/after/diff,readonly-proof,ro-serialno}
  A–J 十组原始输出、index.tsv、MANIFEST.md、checksums.sha256
  F-ota/F22-update-engine-history.txt（采集后定向读取 update_engine 历史日志）
  更新: docs/UNKNOWNS.md（U-09/U-16/U-17/U-18）、docs/ARCHITECTURE.md、
        README.md、docs/INDEX.md
结论:
  1. 设备 10.178.144.128:5557（TCP），硬件序列号 AEFMF664DS58618125；
     userdebug/test-keys，adb 直接 root；采集全程经 adb_ro.sh，
     无 rc=2 拒绝、无写操作；getprop 前后 diff 为 0 行。
  2. 命令 140 条：成功 128、无匹配 5、失败 0、跳过 6；
     5 条 rc=1 均为文件不存在（/system/bin/su、/sbin/su、/dev/ttyC0、
     /cache/recovery/mcu.log、/FWUpgradeInit.rc），不是权限/命令缺失。
  3. U-09：SGMWFota.apk 的 dex 只有 ICsystem（0 处 ICSystem），
     JSON 键为 timeNeeded（小写 t）。三份 update_config 没有任何一份
     同时匹配两个名字 → “V1.09 包不生效”的假设得到加强，但仍未反编译
     解析路径，记 [推测]。
  4. U-16：FOTA 确有 MeterAgent/MeterScreen/MeterOp/MeterHandler、
     METER_OTA/METER_USB/METER_* 常量；VHAL 有 INSTRUMENT_THEME/
     SCREEN_BACKLIGHT/SCREEN_BACKLIGHT_SYNC 三个仪表属性。但 APK 无任何
     /dev 节点字符串 → 固件包物理链路仍未观测到，更像经 CarDataManager/
     特权服务转发 [推测]。
  5. U-17：update_engine 6 份历史日志（09-19 → 10-27）只有 daemon 启动，
     无 payload 应用；FOTA.apk 内嵌 com.carota.agent.* 并定义
     OTA_UPGRADE_START/END 广播；外部 com.carota.sgmw 开机由
     OtaRebootReceiver 拉起。分层更清楚，统一编排者仍无运行日志证据。
  6. U-18：运行时根目录确认没有 /FWUpgradeInit.rc（H02/H03 rc=1），
     与静态镜像一致；仍不能排除只在 boot.img ramdisk。
  7. /otadata 总 2,559,636 KB；data_fota/unzip 为空；唯一大文件
     0af45a1c827e653b00cdf46f15f225d9 = 2,621,040,094 字节，
     gzip 头、原文件名 update.tar（2026-04-07 17:58）。
  8. APK 全量约 3.7 GB（priv-app 3.0G + app 309M + theme 331M + data/app 66M），
     超过 3 GB 阈值，按指示未拉取（E08 skipped）。
  9. 露营模式备注：logcat 全缓冲区最后一条 10-31 12:25（早于采集约 9 小时），
     F20c/F21 只有缓冲区头，/cache/recovery 为空；只说明当前无 OTA 活动，
     不作为“能力不存在”的证据。
  10. 部分运行目录 20261031-2133（序列号校验中止）、2135（A/B/F + C/D/G，
      index 被 preflight 覆盖）、2140（E/H/I/J）保留备查，不作为权威索引。
下一步: 用户决定是否拉取 APK（3.7 GB）；若要继续 U-16/U-17，
        需反编译 MeterHandler/MeterOp 或抓一次真实升级的完整 logcat。
状态: done（采集）


## [P7] 2026-10-31 23:45  status=done（T1–T6 静态分析）
产物: docs/analysis/{TASKS,T1-vhal-set-path,T2-writers,T3-instrument-side,
      T4-enum,T5-persistence,T6-conclusion}.md + logs/
分工: T1/T3 由 VS Code 里的 Claude 执行；T2 由 Codewhale 反编译
      （避免占用 Claude 上下文）；T4/T5/T6 由 Codewhale 汇总。
核心结论:
  1. INSTRUMENT_THEME(0x21405139) → CAN 0x53F bit15 3bit，仅 1=夜间/2=日间
  2. 全链路无值域校验，只有 & 0x7 掩码截断，非法值不崩溃
  3. 不持久化：状态存 Settings.Global，ACC 变化重下发 → 可逆
  4. 仪表只有一套 ROMA 皮肤（assets/default/），日夜靠换图片变体
     → 改属性不能换肤，换肤仍受 U-01/U-03 阻塞
  5. 新增 U-19（0x53F 仪表侧入口）、U-20（struct+0x68 写入方）
上下文实测: 窗口约 136K（非 1M），自动压缩点 128–137K，
      手动 /compact 从 134K 降到 45K，建议 70%(95K) 主动收尾。
下一步: 解 mcuapp.bin 字符串混淆 / 反编译 MeterHandler 定位仪表包链路。
