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
