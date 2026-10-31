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
