# 仪表盘 OTA 流程与版本矛盾

> 本文只记录**实际观测到的事实与矛盾**。任务书明确要求"不要修正"版本号矛盾——
> 这些矛盾本身就是 OTA 流程的真实缺陷，原样留档。
> 原始包只读，证据全部来自 `/Users/sakura/个人文件/车机项目/{仪表盘,仪表盘V1.09,仪表盘3.0.14ota版本}/update/`。

## 1. 包结构

每个 `update/` 目录固定 4 个文件：

| 文件 | 作用 | 观测 |
|---|---|---|
| `instrument.zip` | 负载（仅含 `update.bin` + `mcuapp.bin`） | 见 §2 |
| `instrument_versions.txt` | 版本声明 | 纯文本，无换行；`仪表盘V1.09` 那份带 GBK 注释 |
| `md5.txt` | 32 位大写十六进制，无文件名、无换行 | 只覆盖 `instrument.zip` |
| `update_config.txt` | 升级编排 JSON | ECU 名、目标版本、超时 |

`instrument.zip` 内只有两个成员，没有目录层级：

```
mcuapp.bin    209–210 KB   Cortex-M 向量表
update.bin    20 MB / 44 MB  UPDF 容器（含主固件 + BANI + ROMA）
```

## 2. 包内容指纹

| 目录 | zip md5（实算） | md5.txt | 一致 | update.bin md5 | 大小 | mcuapp.bin md5 | 大小 |
|---|---|---|---:|---|---:|---|---:|
| `仪表盘/` | `f008d91176c0d31c7e7971fceb8a7e3c` | `F008D911...` | ✅ | `ad67fe652fb02d19abc415de5fff6871` | 20 228 032 | `5d2486ce3af895a7448bb4d41e14ba1e` | 210 128 |
| `仪表盘V1.09/` | `323d9991a3ed8441dcc3e1fd661134be` | `323D9991...` | ✅ | `e28d6ef60b00ce197b3d2d80475fc028` | 44 717 504 | `61cab8209110ae94ca468459950f3373` | 209 792 |
| `仪表盘3.0.14ota版本/` | `b0adef7e60732e9a2644aa96e8ac91ca` | `62bc9c04...` | ❌ | `ad67fe652fb02d19abc415de5fff6871` | 20 228 032 | `5d2486ce3af895a7448bb4d41e14ba1e` | 210 128 |

**关键事实：**

1. `仪表盘/` 与 `仪表盘3.0.14ota版本/` 的 `update.bin`、`mcuapp.bin` **逐字节相同**
   （两个 md5 均一致），即负载是同一份构建，只有外层声明不同。
2. `仪表盘3.0.14ota版本/` 的 zip md5 与 `md5.txt` **不匹配**——这个包在校验层面就是坏的。
3. `仪表盘V1.09/` 的负载与另外两个完全不同（44 MB vs 20 MB），资源数 846 vs 558。

## 3. 三个包的三套版本号

| 目录名（人给的） | `instrument_versions.txt` | `update_config.txt` 的 `targetVersion` | 负载实际特征 |
|---|---|---|---|
| `仪表盘` | `SW:V1.09` | `V1.09` | 20 MB，ROMA 558 文件，Montserrat 字体 |
| `仪表盘V1.09` | `SW:V1.06` + GBK 注释 `# 每次需注意修改` | `V1.06` | 44 MB，ROMA 846 文件，Poppins 字体，新 ADAS 图标 |
| `仪表盘3.0.14ota版本` | `SW:V3.0.14` | `V3.0.14` | 与 `仪表盘` 完全相同 |

**矛盾清单（原样记录，不修正）：**

- **目录名 vs 目录内声明**：`仪表盘/`（隐含 V1.06）声明 V1.09；
  `仪表盘V1.09/` 声明 V1.06。两个目录的名字与内部版本声明**正好互换**。
- **声明 vs 负载**：声明 `V1.06` 的 `仪表盘V1.09/` 反而包含资源更多、
  带 `ADAS_CityDriving*` / `ADAS_OneLaneDTLCSts*` / Poppins 字体的新构建；
  声明 `V1.09` 的 `仪表盘/` 包含旧的 558 资源构建。
- **3.0.14 虚标**：`V3.0.14` 声明对应的负载与声明 `V1.09` 的包逐字节相同，
  即"3.0.14"没有任何实际内容差异，只是改了文本。
- **文件名注释**：`仪表盘V1.09/instrument_versions.txt` 带 GBK 注释
  `# 每次需注意修改`（"need to modify carefully each time"），
  说明出包流程存在**人工改版本号**的步骤，且没有自动化校验。
- **md5 只覆盖 zip**：`md5.txt` 不校验 `instrument_versions.txt` /
  `update_config.txt` / `md5.txt` 自身，改版本号不会被发现。

### 3.1 客观背景：这是两个硬件变体（矛盾本身不改，只记录成因）

负载侧的硬证据（`docs/MCU.md` §1、`docs/UPDF-FORMAT.md` §2）：

| 目录 | UPDF `hw_string` | mcuapp 机型串 | 对应硬件 |
|---|---|---|---|
| `仪表盘/` | `HV10410S` | `F410S 8.8 INCH EV` / `PHEV` | F410S |
| `仪表盘V1.09/` | `HV10411S` | `F411S 8.8 INCH EV` / `PHEV` | F411S |
| `仪表盘3.0.14ota版本/` | `HV10410S` | `F410S …` | F410S |

即：`仪表盘/` 与 `仪表盘3.0.14ota版本/` 是同一份 F410S 负载（逐字节相同），
`仪表盘V1.09/` 是 F411S 负载。**三套版本号互相矛盾是现象，根因不在版本号
本身，而在两套包服务不同硬件却共用了一套"V1.0x"文本体系。**
按任务书要求，矛盾原样保留，此处仅补充成因，不做"修正"。

推论（`[推测]`）：出包方很可能按"硬件变体"各自维护版本，而
`instrument_versions.txt` / `update_config.txt` 是后来手工套上去的
（旁证：GBK 注释 `# 每次需注意修改`）。

## 4. `update_config.txt` 实现不一致

三份 JSON 的字段并不统一：

| 字段 | `仪表盘` | `仪表盘V1.09` | `仪表盘3.0.14ota版本` |
|---|---|---|---|
| `ecuName` | `ICSystem` | **`ICsystem`** | `ICSystem` |
| `targetVersion` | `V1.09` | `V1.06` | `V3.0.14` |
| `timeNeeded` | `timeNeeded` | **`TimeNeeded`** | `timeNeeded` |
| `partNumber` | `["*","0000"]` | **`["","0000"]`** | `["*","0000"]` |
| `sourceVersion` | `*` | `*` | `*` |
| `index` / `retry` | 1 / 1 | 1 / 1 | 1 / 1 |
| `erorContinue` | `false` | `false` | `false` |
| `rollbackFile` | `""` | `""` | `""` |

**结论（T15 反编译 SGMWFota.apk 后更新，2026-11-01）**：

- **`ICSystem` vs `ICsystem`：两者都能工作。** `InstallChain.java:50` 用
  `equalsIgnoreCase("ICsystem")` 比较并在分发前规范化，大小写不敏感。
- **`TimeNeeded` vs `timeNeeded`：两者都能工作。** 解析器是 **fastjson 1.2.61**，
  其 `smartMatch` 用 `fnv1a_64_lower()` 对键名与字段名做小写哈希（还忽略 `_`/`-`），
  所以大小写差异不影响绑定。
- **写错字段名不会报错**：默认开 `Feature.IgnoreNotMatch`，未知键静默忽略、取默认值。
- **`erorContinue`** 确实是拼写错误（应为 `errorContinue`），三份都写错了；
  该键一直被静默忽略，值为 `false` 时与默认值相同，所以从未暴露。
  **自制包应写 `errorContinue`**。
- **`["*","0000"]` vs `["","0000"]` 才是三份包唯一有功能意义的差异（T16 已用检查器验证）**：
  `UsbUpdateTips.checkPartNumber()` 的放行条件是「有 display ECU」或「首项为 `*`」，
  否则要求 `persist.PartNum` 精确命中列表。`仪表盘V1.09` 首项为空，
  会退化成要求 `persist.PartNum == "0000"` → 大概率不匹配 → 弹"零件号不匹配"、
  整包不进入升级。`scripts/build_instrument.py --check-config` 现已把它报为**错误**。
  仍待 `adb shell getprop persist.PartNum` 做最终确认（若实车值恰为 `0000` 则不成立）。
- `timeNeeded` 均为 `"15"`（字符串，数字字段也能接受字符串），且**只用于"预计用时"显示**，
  不是硬超时（`ChooseUpdateWayPage.java:371/379` 只是做累加）。
- 详见 `docs/analysis/T15-update-config.md`。

## 5. OTA 流程还原

```
update_config.txt
  └─ ecus[0] = ICSystem
       ├─ 版本门限: sourceVersion="*"（任意） → targetVersion
       ├─ 文件: instrument.zip
       ├─ 预计用时: timeNeeded=15（分钟，仅显示，不是硬超时）
       ├─ 重试: retry=1
       └─ 失败继续: errorContinue=false（原包误写成 erorContinue，被静默忽略）
md5.txt ── 仅校验 instrument.zip
instrument.zip
  ├─ update.bin  ── UPDF v3 容器（主 MCU 固件 + BANI + ROMA 仪表资源）
  └─ mcuapp.bin  ── Cortex-M 应用，独立升级
```

`instrument_versions.txt` 的 `SW:x.y.z` 是**给整机/诊断显示的版本串**，
与负载内容没有强制绑定；`update_config.txt` 的 `targetVersion` 才是升级决策依据。
两者在三份包里都一致（见 §3），但与目录名、与负载内容不一致。

## 6. 对二次开发的直接影响

- 自制的 `instrument.zip` 必须让 `md5.txt` 匹配，否则按现有流程会被拒。
- 若沿用 `update_config.txt`，`targetVersion` 必须**大于**车端当前版本，
  否则命中固件里的日志串 `"The upgrade file version is same, don't update."`
  （在 `update.bin` 0x40000 块内出现两次）。
- `TimeNeeded` 大小写问题意味着：自制包应写成车端实际解析的键名。
  当前证据只能确认三份包写法不一致，**车端认哪一个尚未验证** → UNKNOWNS。
- `rollbackFile` 为空，说明这套 OTA **没有回滚镜像**；刷坏只能重刷。

## 7. 整车包（TICE）OTA：另一条独立通道

> 来源：`/Users/sakura/个人文件/车机项目/TICE_F410S_LV1灵眸智驾(选装)_410S00610BC0140305_26155655-26190884_博泰.zip`
> 详细结构见 `docs/PARTITIONS.md`，manifest 见 `docs/ANDROID-MANIFEST.md`。

```
update_config.txt
  ├─ ecuName "soc"  targetVersion "410S00610BC0140305"
  │    upgradeFile soc_vr_update.zip   timeNeeded 15
  │    └─ soc_update.zip → payload.bin（CrAU v2，full，13 分区）
  │         update_engine 按 extents 写入 lk/boot/dtbo/…/vendor/system
  └─ ecuName "mcu"  targetVersion "410S00610BA0140031"
       upgradeFile TICEmcu_F410S_202508061-20250806.bin（实为 ZIP）
       └─ fsl_app.s19（Motorola S-record，S32K 类 Cortex-M）
            UART/CAN 引导下载，地址 0x8000–0x3FFFF
```

与仪表包对比：

| 项 | 整车包 | 仪表包 |
|---|---|---|
| 升级对象 | 主 SoC（MT8666P / Android 9）+ 整车 MCU（CAN/NM/电源） | 仪表 IC（AMT630HV100 + 显示模组 MCU） |
| ECU 名 | `soc` / `mcu` | `ICSystem`（另一份写成 `ICsystem`） |
| 版本标识 | **零件号**（`410S0…`） | `V1.0x` / `V3.0.14` 文本 |
| 负载格式 | A/B payload（`CrAU`）+ S19 | UPDF v3 容器 |
| 校验 | `soc_vr_update.md5`、`fsl_app.md5`（**均实测一致**） | `md5.txt`（3.0.14 那份**不一致**） |
| 回滚 | `rollbackFile` 空 | `rollbackFile` 空 |

**两条通道互不包含**：整车包不含仪表固件；仪表包也不含 `soc`/`mcu`。
车上要同时升级两者，必须分别推送两个 `update/` 目录。

### 7.1 版本标识方式不同导致的核对困难

- 整车包用**零件号**做 `targetVersion`，与 manifest 文件名 `V4.03.05.xml` 无关联，
  也与 `instrument_versions.txt` 的 `SW:V1.09` 无关联。
- 仪表包用**软件版本文本**，且三份包互相矛盾（§3）。
- 因此"当前车上是什么版本"必须分别从 `soc`（Android 构建号/
  `410S00610BC0140305`）与仪表（`instrument_versions.txt` 的 `SW:`）读取，
  不存在统一的版本号。`[推测]` 这是两套供应商体系（PATEO 整车 / 仪表厂）
  各自出包、各自编号造成的。

### 7.2 payload 的枚举差异

本包 `payload.bin` 的 `InstallOperation.Type=8` 实测是 **xz 压缩**，
而 AOSP 枚举里 8 是 `DISCARD`。按 AOSP 硬解会把所有压缩数据当"丢弃"，
重建出全零镜像。详见 `docs/PARTITIONS.md` §5。

### 7.3 车上实际执行 OTA 的软件（P3 补充）

镜像内同时存在三套 OTA 相关组件，职责并不完全重叠：

| 组件 | 包名 / 二进制 | 证据 | 职责 |
|---|---|---|---|
| `SGMWFota` | `com.sgmw.lingos.fota` | DEX 字符串/类名 `SocMcuAgent`、`McuHandler`、`DisplayAgent`、`DisplayOp`、`AutoIviAgent`、`Instrument screen installation`、`The meter is at the upgrade node`、`Waiting Meter getSoftwareVersion` | 整车包入口：soc / mcu / display / autoivi / **instrument** |
| `SGMWCarota` | `com.carota.sgmw` | DEX `AgentService`、protobuf 类 | SOTA（应用/软件包） |
| `update_engine` | `/system/bin/update_engine` | `update_engine.rc`（`late_start`）、`payload.bin` | A/B 分区写入（`soc` 包的最终执行者） |

**与 §7 的衔接（不改动 §3 的版本号记录）**：

- `update_config.txt` 的 `soc` → `soc_vr_update.zip` → `payload.bin`：
  分发由 `SGMWFota` 的 `SocMcuAgent` 负责，落地由 `update_engine` 完成。
- `mcu` → `TICEmcu_*.bin`：`McuHandler` 写
  `persist.pateo.mcu_update.path` 并置 `vendor.update_mcu.start=1`，
  由 `update_mcu.sh` + `upgrade_mcu` 经 `/dev/ttyS1` 刷写；
  结果通过 `vendor.update_mcu.completed` 回传。
- `display`：`DisplayAgent` 置 `vendor.update.display=1`，
  `update_lcd.sh` 调 `upgrade_lcd`。
- `instrument`：`SGMWFota` 有对应字符串，但**仪表不在 Android 分区内**，
  物理链路未确认 → `docs/UNKNOWNS.md` U-16。

> 因此 §7 的"两条独立通道"在**分发层**由同一个 `SGMWFota` 统一入口处理，
> 在**执行层**仍然是两套完全不同的机制（A/B payload vs. 仪表 UPDF 升级）。
> 三者如何互相编排、失败如何通知，仍未解 → U-17。

