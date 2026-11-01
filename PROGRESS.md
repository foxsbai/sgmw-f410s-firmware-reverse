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
     → 改属性不能换肤【后记：U-01/U-03 已于 P9 解出（CRC-32/MPEG-2），
       换皮路线已通；此处"受阻塞"的表述作废】
  5. 新增 U-19（0x53F 仪表侧入口）、U-20（struct+0x68 写入方）
上下文实测【后记：此结论已更正】: 观测到的 136K 压缩线并非模型窗口，
      而是 settings.json 里的 CLAUDE_CODE_MAX_CONTEXT_TOKENS=200000 与
      CLAUDE_CODE_AUTO_COMPACT_WINDOW=170000 配置所限（170000×0.8=136000）。
      P11 已改为 MAX_CONTEXT_TOKENS=1000000、AUTO_COMPACT_WINDOW=700000，
      实测 189K 不再触发压缩。
下一步: 解 mcuapp.bin 字符串混淆 / 反编译 MeterHandler 定位仪表包链路。


## [P8] 2026-11-01 00:15  status=done（mcuapp.bin 性质判定）
产物: docs/analysis/T7-mcuapp-decrypt.md、T7-supplement.md、T8-mcuapp-decompress.md
      + scripts/t7_*、t8_* 共 11 个脚本 + logs/T7-*、T8-*
结论:
  1. 【更正 T3】mcuapp 的字符串并非混淆——有效字符串全是明文
     （型号串、App Start Wakeup、GDC Startup Error、IO IS LOCK）。
     strings 抓到的 -]%]^E 一类只是代码/数据字节被当串读。
  2. 代码区既非压缩也非加密：
     - H1（一阶条件熵）= 4.49，同厂商明文 Thumb 代码 4.48，随机数据 7.74
       → 压缩/加密不可能保留这种局部可预测性
     - v1_09 的 0xD80 段与 v1_06 的 0x2E104 段逐字节相同（偏移差 0x2D384）
       → 直接排除任何位置相关密钥
  3. 累计排除 12 类方法（单字节 XOR/ADD 各 256 种、周期 2–64 位置相关、
     逐字节双射、位置置换、跨字节位移、半字旋转、半字加常数 65536 全举、
     字节/半字差分、gzip/zlib/lz4/zstd、ARM/大端）。
  4. 新线索（T7-supplement）：0x307D8 有第二份完整向量表
     （SP/Reset 与开头一致、异常向量改指 RAM），坐实 0x1A5A8 是代码入口。
  5. 剩余假说：内容相关的带状态重映射，或该文件本就不是代码段。
影响: 无。不改变任何关于"能否换肤"的判断（该结论由资源侧独立证明）。
      只影响 U-19（CAN 0x53F 仪表侧入口）这个链路细节。


## [P9] 2026-11-01 00:44  status=done ★关键突破（U-01 / U-03 已解）
产物: docs/analysis/T9-checksum.md、scripts/updf_checksum.py、t9_*.py
结论: **UPDF 头 +0x0C 与 ROMA 头 +0x0C 是同一个算法：CRC-32/MPEG-2**
  - poly 0x04C11DB7（非反射 / MSB-first）、init 0xFFFFFFFF、xorout 0
  - 查表法 256×u32，表基址 = 固件 vaddr 0x2023D818（从明文 ARM 反汇编定位）
  - 校验域：UPDF = 整个 update.bin；ROMA = 整个 ROMA 块；各自 +0x0C 置零
  - **嵌套关系**：改 ROMA 内字节必须「先修 ROMA 头 → 再修 UPDF 头」，反了必失配
验证: v1_06 UPDF 0x4B987670 / ROMA 0xE240ABFD，v1_09 UPDF 0x09D1B4BD /
      ROMA 0x9E722851，v3_0_14 与 v1_06 同值 —— 六个值全 PASS。
      端到端实测：改 ROMA 内一字节 → 双头 MISMATCH → --fix → 双头 PASS
      且改动保留。
意义: **仪表换图的路在算法层面打通**。ARCHITECTURE 可行性矩阵第 4/5 环
      从「当前不可行」改为「可行」。


## [P10] 2026-11-01 00:50  status=done（车机主题包性质更正）
产物: docs/analysis/T10-rro-theme.md、T10-overlay-map.csv、scripts/t10_scan.py
结论:
  1. 【更正此前假设】vendor/theme/{day,night} **不是 RRO 叠加包**。
     逐包读 AndroidManifest：无 <overlay> 元素、无 targetPackage，
     且每个包都有 classes.dex（7.9–8.1 MB）与完整 resources.arsc（1.2 MB）。
  2. 实为**同一应用的日/夜两套完整构建**，并排安装整套切换。
     换肤深度 = 整套应用替换（图片、布局、颜色、代码均可不同）。
  3. 【更正数量】是 **13 对**，不是 15 对。
  4. 镜像里唯一真正的 RRO 是 vendor/overlay/SysuiDarkTheme/（16 KB，
     目标 com.android.systemui）。
  5. 三个应用（MediaMusic / MessageBox / UserCenter）日夜版**包名相同**，
     无法并存，切换是「换包」。
  6. 代价：自制主题需平台签名 + 系统分区写入；RRO 路径不成立。
影响: 车机侧换肤不是零成本路径。日/夜切换链路与平台私钥可得性仍未验证。


## [P11] 2026-11-01 01:30  status=done ★U-05 关闭
产物: docs/analysis/T11-awtk-version.md（Claude 六路并行 Workflow）
      docs/analysis/T11b-upstream-verify.md（Codewhale 上游比对）
分工: T11 本地指纹提取（2599 个断言点 / 1133 条模板 / 118 个函数签名）
      由 Claude 执行；上游 tag 比对由 Codewhale 完成。
结论:
  1. AWTK 上游**用分支而非 tag** 标记版本（refs/heads/1.7、1.7.1、1.8），
     没有可比对的 patch tag。
  2. 三分支关键点完全一致：UI_DATA_MAGIC 0x11221212、
     line_parser_init 8 参、build_asset_dir_one_theme 6 参、
     函数签名匹配率 106–107/108。
  3. **决定性证据**：上游 widget_desc_t = char type[32] + rect_t(4×int32)
     = 48 字节，与 T1 逆向的「char[32] + u32×4」逐字节吻合；
     读取流程与 ui_loader_default.c 完全一致。
  4. 结论：**1.7–1.8 区间，格式层面无差异，精确 patch 号无需确定**。
     权威参考：src/base/ui_builder.h、src/ui_loader/ui_loader_default.c、
     ui_binary_writer.c、ui_xml_writer.c。
  5. 上游**无现成 bin2xml 命令行工具**，能力在库函数 ui_xml_writer 里；
     但格式极简，自写序列化器可行，不必编译 AWTK 工具链。
附: 上下文限制已从 200K/170K 改为 1M/700K（settings.json），
    重启会话后实测 189K 不再触发压缩。

## 待办的下一步
1. 【高价值】用 AWTK 源码写 bin↔XML 往返工具，做「原样往返字节一致」测试
   —— 这是打通「改 UI 布局」的最后一环
2. U-02 BANI +0x24 校验（仅改开机/升级图时需要）
3. 实车刷写验证（算法已通，但未实际刷过）


## [P12] 2026-11-01 01:55  status=done ★U-02 已解（三处校验全通）
产物: docs/analysis/T12-bani-checksum.md、scripts/t12_verify.py
      scripts/updf_checksum.py（新增 --bani / --all / --fix --all）
结论: **BANI 块 +0x24 与 UPDF/ROMA 是同一个 CRC-32/MPEG-2**
  - 校验域 = 整个 BANI 块（长度取 BANI 头 +0x20），+0x24 自身置零
  - v1_06 0x3D7726A0 / v1_09 0x84DC4C69 / v3_0_14 0x3D7726A0，全部 PASS
  - 修复顺序：**BANI → ROMA → UPDF**（由内到外逐层包裹）
BANI 结构（实测）:
  +0x0C 帧数(90/81)  +0x10 宽1280  +0x14 高480  +0x18 30[推测=帧率]
  +0x20 块大小  +0x24 CRC  +0x30 首帧跨度（与帧间 u32 同种字段）
  每帧完整 JPEG，SOI 前 8 字节处存「到下一帧的距离」
端到端验证（Codewhale 独立实测）:
  改 BANI 首帧一字节 → UPDF/BANI 双 MISMATCH（ROMA 不变，正确）
  → --fix --all（BANI→ROMA→UPDF）→ 三处全 OK，改动保留
意义: **改开机/升级动画图的最后一个阻塞解除**。
      ARCHITECTURE 可行性矩阵已无 🔴 项。

## 待办的下一步
1. 【高价值】用 AWTK 源码写 bin↔XML 往返工具（打通"改 UI 布局"）
2. 实车刷写验证（三处校验算法全通，但未实际刷过）
3. U-15 MCU 刷写协议、U-16 仪表包链路（各自独立，不阻塞主路线）


## [P13] 2026-11-01 02:00  status=done ★改 UI 布局打通（最后一个格式未知点清零）
产物: docs/analysis/T13-bin-roundtrip.md
      scripts/awtk_bin2bin.py（解析/回写/编辑/XML 互转）
      scripts/t13_style_roundtrip.py（样式表往返）
结论: **UI bin 读写已完全打通，10/10 文件 byte-identical**
  - 格式精确定义：magic(4) + widget*，widget = type[32] + 4×int32 + 属性对 + 0x00 + 子表 + 0x00
  - 三个此前靠猜的细节被往返测试逼出来：
    1. **顶层列表没有结束符**（多了 1 字节会在文件尾失配）
    2. 子列表空表也占 1 字节 0x00
    3. type 槽固定 32 字节，>31 字节报错不截断
  - M1 原样往返 10/10（v1_06 4 个 + v1_09 2 个 + v3_0_14 4 个）
  - M2 编辑后重写通过：改布局只影响目标节点，其余 13 个不动
    （Codewhale 独立验证：改 children[2] 从 (490,140,300,200)→(100,100,800,300)，
      总节点 14 变化 1 个 ✅）
  - M3 XML 导出→导入→byte-identical
  - 样式表 3/3 byte-identical（magic 0xFAFBFCFD，与 UI 格式不同）
意义: **仪表二次开发的三条路全部在格式层面清零**
  1. 换 PNG       → T9 校验已解
  2. 换开机动画   → T12 BANI 已解
  3. 改 UI 布局   → T13 往返已通
  剩余：实车刷写验证（无设备）、AWTK 官方 XML 语法对齐（可选）

## 待办的下一步
1. 实车刷写验证（所有格式/校验均已通，只差真机）
2. AWTK 官方 XML 语法对齐（若要与上游工具互通，当前 XML 是自建格式）
3. U-15 MCU 刷写协议、U-16 仪表包物理链路（独立课题，不阻塞主路线）


## [P14] 2026-11-01 02:25  status=done ★ROMA 重打包 + 端到端流水线（链路闭合）
产物: docs/analysis/T14-repack.md
      scripts/roma_repack.py（重打包/替换/修 CRC）
      scripts/build_instrument.py（端到端流水线）
      scripts/t14_e2e.py（场景 A/B/C）
结论: **M1 原样重建 byte-identical 3/3，M2 流水线可用，M3 场景 A/B/C 全 PASS**
  - 【纠正 P9 的规格】对齐是 **64 字节**，不是 32
    （P9 时只观察到 offset 都是 32 的倍数，64 对齐也满足，当时无法区分；
      T14 用「两种规则各自重算看哪个 100% 命中」区分：align64 845/845，align32 只 416/845）
  - ROMA 布局：16B 头 + n×72B 条目（path[64]+off+size）+ 数据区
            数据起点 = align64(16+72n)，每文件起点 = 前一起点 + align64(size)
            间隙与块尾全部 0xFF 填充
  - M3 场景 A（同大小替换）：845 个文件不变，三处 CRC OK
  - M3 场景 B（变大小替换）：ROMA -64 字节（64 对齐取整），
    UPDF 条目表的 ROMA size 与 total_size 同步更新，三处 CRC OK
  - M3 场景 C（改 UI 布局）：解包后布局值正确
Codewhale 独立端到端复核:
  解包 → 改 0/0/2 布局 (0,0,100,100)→(111,222,333,444) → repack
  → 三处 CRC 全 OK → 再解包：386 节点中恰好 1 个变化，845/846 文件 byte-identical
意义: **仪表二次开发全链路闭合**（除实车验证）
  换 PNG / 换开机动画 / 改 UI 布局 —— 三条路都能产出内部自洽的可刷包

## 待办的下一步
1. 实车刷写验证（唯一剩余，需设备）
2. AWTK 官方 XML 语法对齐（可选，当前 XML 是自建格式）
3. U-09 update_config 字段名（车端只认 `ICsystem`/`timeNeeded`，影响自制包被接受）
4. U-15 MCU 刷写协议、U-16 仪表包物理链路（独立课题）


## [P15] 2026-11-01 02:45  status=done ★U-09 定论（推翻原假设）
产物: docs/analysis/T15-update-config.md、scripts/build_instrument.py（新增 --check-config）
结论: **字段名大小写都能工作，原假设不成立**
  - `ecuName`：车端用 `equalsIgnoreCase("ICsystem")`（InstallChain.java:50）
    → `ICSystem` 也能工作
  - 超时键：解析器是 **fastjson 1.2.61**（不是 Gson），字段匹配走小写哈希
    → `TimeNeeded` 也能工作
  - 写错字段名：**静默忽略**（IgnoreNotMatch 默认开），不报错不拒绝
  - 三份包在 JSON 解析层面**都能正常工作**
  - 三份都有历史拼写错误 `erorContinue`（应为 `errorContinue`）；
    因值同为 false，暂无影响，但将来想改 true 会静默失效
新发现: `仪表盘V1.09` 的 `partNumber` 是 `["","0000"]`，另两份是 `["*","0000"]`
  → 见 P16


## [P16] 2026-11-01 02:52  status=done ★V1.09 不生效的真因找到
产物: scripts/build_instrument.py（补 partNumber 校验）、docs/OTA-FLOW.md、UNKNOWNS
结论: **真正的差异在 partNumber，不是字段名大小写**
  - 车端 `UsbUpdateTips.checkPartNumber()`（Codewhale 独立反编译验证）：
    1. 任一 ecu 名为 "display" → 直接放行
    2. `partNumber[0] == "*"` → 放行
    3. 否则要求 `persist.PartNum` 精确等于列表某一项
  - `仪表盘/` 与 `3.0.14`：`["*","0000"]` → 首项 `*` → **放行**
  - `仪表盘V1.09/`：`["","0000"]` → 首项空 → 退化为要求 PartNum=="0000" → **大概率不匹配**
  - `--check-config` 已能检出该问题（实测三份包：V1.09 报 `[错误]`，另两份仅建议）
意义: 如果 V1.09 在现场不生效，最可能是零件号校验没过，而非 JSON 字段问题。

## 待办（剩余）
1. **实车刷写验证**（唯一剩余，需设备）
2. AWTK 官方 XML 语法对齐（可选）
3. U-15 MCU 刷写协议、U-16 仪表包物理链路（独立课题）
4. U-04 的 +0x18 语义（低价值）


## [P17] 2026-11-01 03:10  status=done（操作手册 + 修正过时命令）
产物: docs/WORKFLOW.md（新建，269 行）、README.md（修正复现段）
结论:
  - 按「我想做什么」组织：换图标 / 改布局 / 换开机动画 / 完整出包 四个场景
  - 每条命令都在 /tmp 实跑验证，跑不通的不写
  - 含「验证清单」（三处 CRC → 配置校验 → 解包比对）
  - 含「失败怎么办」表（magic 不符 / CRC MISMATCH / 解析消耗不等 等）
  - 修正 README 的过时命令：`roma_extract.py -o` → `--extract`
Codewhale 独立验收（完整出包全流程）:
  一条命令产出 out/update/{instrument.zip, md5.txt,
    update_config.txt, instrument_versions.txt}
  - 自检 6 项全 OK（三处 CRC / total_size / zip 内容 / md5）
  - 独立核对 md5：实际 vs md5.txt 完全一致
  - 独立解 zip 重验：三处 CRC 全 OK
  - 生成的 update_config.txt 修正了原包两个坑：
    ecuName="ICsystem"（规范）、errorContinue（纠正 erorContinue 拼写）、
    partNumber=["*","0000"]（避免 V1.09 的零件号陷阱）
意义: **从"能解析"到"能产出可发包"完整闭环，且有使用文档。**

## [P18] 2026-11-01  status=done
任务: T18 全局一致性审计 + 知识串联 + 缺口分析
产物:
  docs/AUDIT.md           23 条关键事实台账 + 16 处修正清单 + 编号一致性
  docs/SYSTEM-DATAFLOW.md 三条因果链 + 系统全景图 + T/P 对应表
  docs/GAPS.md            A/B/C 三类缺口 + Top 5 优先级
  scripts/t18_audit.py    机械审计脚本（grep 全库）
修正的过时表述（均已保留更正说明）:
  - 主题包"RRO"表述 9 处（FILESYSTEM/APPS/ARCHITECTURE/T6）
  - ROMA 对齐 32→64（UPDF-FORMAT）
  - 三处校验"未解"→已解（UPDF-FORMAT/ARCHITECTURE/INDEX）
  - AWTK 1.5.x 候选标为作废（AWTK-UI/UNKNOWNS U-05）
  - mcuapp "编码或加密"→T8 判定既非压缩也非加密（MCU.md）
审计结果: U-xx 无悬空引用；汇总表状态与章节标题 0 冲突；1 处待裁决
  （仪表盘V1.09 是否被 partNumber 拦下，需实车 getprop）。
意义: **文档从"按任务堆叠"变为"可按系统阅读"，且旧结论不再误导。**

## [P19] 2026-11-01  status=done
任务: T19 修正入口地址错误 + 单点事实审计
发现:
  - docs/SYSTEM-DATAFLOW.md:148 写"入口 0x20258400"是错的（该处是 .rodata 字符串）
  - 真值: 基址 0x20000000，复位入口 0x20245D0C（块内 0x245D0C）
  - 反汇编确认 0x20245D0C 是 ARM 启动序列（msr cpsr → 设栈 → 切模式）
修正:
  - SYSTEM-DATAFLOW.md 入口地址 + 增加"vaddr = 0x20000000 + 块内偏移"换算说明
  - UNKNOWNS.md U-10 由 🟡 改为 ✅（含证据与错误来源复盘）
  - AUDIT.md 新增 §7「单点事实审计」（540 个常量 / 262 个单点 / 逐条核验 18 个架构值）
  - scripts/t18_audit.py 增加 single_fact_audit()：提取十六进制常量并与脚本/日志交叉比对
意义: **审计方法补齐了"单点事实"这一盲区**——多点一致性检查抓不到只出现一次的错误。

## [P20] 2026-11-01  status=done
任务: T20 修正 GAPS 与 UNKNOWNS 状态不同步 + 把检查加进流程
发现（流程缺陷）:
  - T19 已解 U-10，但 GAPS.md 的 A4 仍列在"待做"表格里
  - A9 的成本"0.5 天（需 GitHub）"已过时——GitHub 经代理可用，且 1.7/1.7.1/1.8
    三分支 UI 格式无差异，优先级应下调
  - 根本原因: 没有任何机制检查 GAPS / SYSTEM-DATAFLOW 是否随 UNKNOWNS 变化而失效
修正:
  - GAPS.md: A4 划掉并移入新的「A 类已完成」小节；A5 标注 U-20 已是 🟢；
    A9 改为 1 小时 + 低-中优先级；"不建议现在做"与 §E 索引同步移除 U-10
  - scripts/sync_and_check.sh 新增第 7 项「跨文档状态同步」：
    扫描 GAPS 的 A/B/C 待做行与 SYSTEM-DATAFLOW 的"未解 U-xx"表述，
    若对应 U 在 UNKNOWNS 已标 ✅ 则提醒（不计入失败）
验证:
  - 正例: 修完后 0 条提醒
  - 反例: 临时注入一行 "| A99 | U-10 ..." → 准确报出 GAPS.md:13；还原后恢复 0 条
意义: **串联类文档（GAPS/DATAFLOW）从此会被自动检查是否与 UNKNOWNS 脱节。**

## [P21] 2026-11-01  status=done
任务: T21 日夜主题切换调用链（T10 最后一个悬空点）
结论: **切换不是 RRO、不是 pm enable/disable、不是重装，而是厂商换肤框架 com.qg.skin**
  - 写方: SGMWSetting 的 DisplayManagerImpl.changeUiMode()（DisplayManagerImpl.java:1096-1116）
    写 Settings.Global["com_qg_skin_custom_path"] = /vendor/theme/night 或 /vendor/theme/day
    同时 updateConfiguration(uiMode=32/16)、写 SWMG_SETTINGS_UI_MODE 与 persist.sgmw.settings.ui_mode、
    syncMeterThemeMode(1 夜 / 2 日) 同步仪表
  - 读方: 13 个内嵌 com.qg.skin 的应用，各自 SkinManager 注册 ContentObserver
  - 加载: AssetManager.newInstance() + 反射 addAssetPath(主题APK) + new Resources(...)
    **从不安装**，也不校验签名；资源按 条目名+类型+主题包名 查找（getIdentifier）
  - /vendor/theme 下是散装 APK，不是安装目录；init/rc 里 0 命中
  - 3 对同名包（Music/MessageBox/UserCenter）不冲突：它们从不安装
自制主题结论:
  - 不需要平台签名；只需能写 /vendor/theme/{day,night}
  - 文件名不能改（各应用 init 里硬编码）、资源条目名要与宿主一致
  - 新增第三套主题不行（init 只认 day/night 两个名字，写方只写两个值）
产出: docs/analysis/T21-theme-switch.md、scripts/t21_scan_dex.py
同步: GAPS A1/B7 标完成；SYSTEM-DATAFLOW 链 2 由"推测"改为已验证；T10 §3.2 推断作废

## [P22] 2026-11-01  status=done
任务: T22 mcuapp.bin 的 front/back 子镜像结构（GAPS A2）
结论: **mcuapp.bin 是自带 front+back 的完整容器，不是半个镜像**
  - 布局: front[0x000:0x200] (512B 向量表+2 指针) + 头部[0x200:0x210] + back[0x210:EOF]
  - 头部: {backfilesize, backfilecrc, frontfilesize=0x208, frontfilecrc}
  - 校验: **zlib 同款 CRC-32**（poly 0x04C11DB7 反射, init FF, xorout FF），
    与 T9 的 MPEG-2 不是同一个算法
  - 验证: v1_06 / v1_09 front 520B 与 back 209600/209264B 全部 PASS
  - 定位方法: 日志字符串 -> 字面量池 -> LDR -> 函数 0x2006A180；
    调用者 0x2006A548 是 USB 升级入口，读 /usb/mcuapp.bin
U-06: 不受影响（back 占 99.8%，就是 T8 分析过的字节）
U-07: **已解 -> 非截断**。文件 CRC 自洽说明完整；Reset 是 flash 绝对地址，
  基址 0x10000 时两版全部向量落回文件内 [推测]
产出: docs/analysis/T22-mcuapp-frontback.md、logs/T22-dis-mcufileinfo.txt
同步: UNKNOWNS U-06/U-07、MCU.md §2、GAPS A2、INDEX

## [P23] 2026-11-01  status=done
任务: T23 SoC 侧 UART 协议（推进 U-15 / U-16）
结论: **仪表显示 MCU 的 UART 帧格式已静态解出**
  - 帧: 55 | 81 D6 | len(=1+payload) | cmd | payload | CRC16/MODBUS(lo,hi)
  - CRC 校验范围从 0x81 起 len+4 字节；已用固件双表反推并验证（"123456789"->0x374B，
    即标准 0x4B37 的字节交换）
  - 数据分块 128 字节；载荷 [0x02,块号,data*128]；
    段信息 [0x01,序号,块数(BE16),总长(BE32)]
  - 函数: 组帧 0x2006DED4、UART 写 0x2006D724、CRC 0x2006CC58、
    接收分发 0x2006E078（cmd 0..5）、数据块 0x2006E01C、段信息 0x2006DFC8
  - 另有 55 80 C5 头的一套帧（0x2006E6D0，日志 tell the mcu to start the upgrade）
未确定: 波特率（块内无 115200/921600 常量）、两套帧头关系、front/back 段序号映射、ACK/重传
影响: U-15（仪表侧）从"协议未观测"推进到"帧格式已知，仅差参数与抓包确认"；
  U-16 物理链路仍需实车抓包
产出: docs/analysis/T23-uart-protocol.md、logs/T23-dis-*.txt、scripts/t23_xref.py
同步: UNKNOWNS U-15/U-16、MCU.md §4.5、SYSTEM-DATAFLOW 链1、GAPS B3/B5、INDEX

## [P24] 2026-11-01  status=done
任务: T24 仪表升级协议（补齐 U-16）
结论: **仪表升级走点对点以太网 TCP，不是 CAN/UART**
  - 车机 bind 192.168.2.99:10003 -> connect 192.168.2.100:10003（硬编码）
  - 帧: FF 5A FF A5 | u32LE cmd | u32LE sub | u32LE len | payload | FF A5 FF 5A
  - 命令: 112 版本 / 113 文件（1 写请求, 2 数据, 3 结束, 4 检验）/ 115 安装条件 / 116 安装
  - 分块: 1 MB 缓冲；载荷 name[128] + fileLen(u32) + chunkLen(u32) + offset(u32) + data
  - 校验: 文件级 MD5（无帧级 CRC）
  - 断点续传: 113/1 响应倒数第二个 u32 = 已收偏移；安装标志存 SQLite，掉电可续
  - 版本策略: 客户端不做版本比较、不回滚
未确定: 车机侧网卡、仪表端行为、响应 list[2]/[4] 语义、
  transferFiles 未 skip(offset) 的实际影响（读代码所得，非推测）
产出: docs/analysis/T24-instrument-protocol.md
同步: UNKNOWNS U-16（已解）、SYSTEM-DATAFLOW 链1、ARCHITECTURE、
  GAPS B3、INDEX

## [P25] 2026-11-01  status=done
任务: T25 U 盘手动升级路径（用户实证 + 代码核实）
结论:
  - U 盘结构 = U盘根/update/ + update_config.txt + upgradeFile(instrument.zip)
  - 入口 = ChooseUpdateWayPage 的 meterUpgrade 按钮 -> parseManifest(..., "ICsystem")
    （ChooseUpdateWayPage.java:118-124）
  - 仪表路径不读 md5.txt（OfflineVerifyChain.java:45 直接放行）、不读 instrument_versions.txt
  - 同版本可重刷（getVersion("ICsystem")="ecuName:unknown"，比较恒不相等）
  - 进度 0-80% TCP 传输（METER_USB ×0.8），80-100% 仪表自装（240s 假进度条）
  - 传输中断可续传；车机侧无仪表失败次数上限
产出: docs/analysis/T25-usb-upgrade.md
同步: T24 补正、UNKNOWNS U-16、SYSTEM-DATAFLOW 链1 ③、WORKFLOW 新增第5节、INDEX

## [P26] 2026-11-01  status=done
任务: T26 项目收尾（README 更新 + 文档分级 + 交接导读）
修正的入口层过时结论:
  - 车机主题"需平台签名" -> 不需要（T21：com.qg.skin + addAssetPath，不安装不验签）
  - 阶段 P0–P17 -> P0–P25
  - 未解清单：补 U-16 已解（T24），并列出 U-07/U-10/U-21/U-22/U-23 已解
  - 补写「仪表升级实际路径」（U盘/update -> UI 按钮 -> TCP 协议 -> 0-80%/80-100%）
新增/改写:
  - README：核心结论按"硬件 -> 能做什么 -> 怎么刷 -> 关键数据 -> 不能做什么"重排
    并新增「快速上手」；目录导航补 HANDOVER/SYSTEM-DATAFLOW/GAPS/AUDIT
  - docs/INDEX.md：顶部新增「文档分级」（★必读 / ◆参考 / ◆参考大文件 / ○研究记录 / △归档）
  - docs/HANDOVER.md：30 秒版本、能力边界、关键事实速查卡（15 项）、
    阅读顺序、继续方向（本地/实车/死路）、11 条"踩过的坑"
校验: sync_and_check.sh --check-only 全过（含第 7 项跨文档同步 0 提醒）

## 项目状态总结（静态分析阶段完成）
已完成: P0–P26
已解未解: U-01/02/03/05/09/21/22 全解；剩 U-04(部分)/U-06/U-07/U-08/U-10/U-14~U-20
剩余全部需要实车: 刷写验证、CAN/UART 抓包、动态调试
下一步建议: 见 docs/GAPS.md §D（Top 5：getprop PartNum → 实车刷写 → 抓 OTA → 主题切换链 → front/back）


## [P27] 2026-11-01  status=done（基线冻结）
动作: 本仓库设为 GitHub **archived**（只读），并打 tag `baseline-998ab50`
理由: 逆向结论已交叉验证完毕，后续二次开发转到 sgmw-f410s-mod，
      避免试错改动污染已验证的结论
解冻条件: 仅当发现会导致误刷的重大错误，先在 car-mod 记录证据再解除
