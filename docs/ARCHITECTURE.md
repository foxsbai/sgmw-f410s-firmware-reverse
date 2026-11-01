# 车机系统架构

> 证据来源：`extracted/tice/images/{system,vendor}.img` 的只读遍历
> （`logs/P3-system-list.log`、`logs/P3-vendor-list.log`）；`build.prop`；
> `vendor/etc/init/*.rc`；`vendor/bin/hw/android.hardware.automotive.vehicle@2.0-service`
> 的字符串；`SGMWFota.apk` / `SGMWCarota.apk` 的 DEX 字符串；
> 以及 P1 的 `docs/UPDF-FORMAT.md`、`docs/MCU.md`、`docs/AWTK-UI.md`。
>
> 标注规则：**已验证** = 有命令输出/文件内容直接支撑；`[推测]` = 有间接证据但未证实。
> 未解项统一见 `docs/UNKNOWNS.md`。

## 1. 一句话总览

这套车机由**两个相互独立的计算单元**组成：

1. **车机（IVI / 中控）**：MediaTek MT8666P（MT6771 车规衍生）上的 Android 9，
   A/B 分区，通过一颗 **S32K 类整车 MCU** 接 CAN、管理休眠唤醒与 AP 电源；
2. **仪表（IC / Cluster）**：AMT630HV100 上的 FreeRTOS，
   **HMI 是「AWTK C 应用 + ROMA 资源包」**，用独立的 UPDF v3 容器升级。

两条升级链互不包含（详见 `docs/OTA-FLOW.md` §7、`docs/PARTITIONS.md`）。

## 2. 硬件组成

| 部件 | 型号/平台 | 证据 | 可信度 |
|---|---|---|---|
| 车机主 SoC | MediaTek **MT8666P**（MT6771 车规衍生，平台代码 `spm8666p1_64`） | `ro.board.platform=mt6771`、`ro.product.board=spm8666p1_64`、`ro.mediatek.platform=MT6771`（`vendor/build.prop`）；manifest 中 `spm8666p1/p2`（`docs/ANDROID-MANIFEST.md`） | 已验证 |
| 车机 MCU | NXP/Freescale **S32K 类 Cortex-M**，256 KB Flash | `fsl_app.s19` 向量表：SP=`0x20007000`、复位=`0x0003FD4D`、app `0x8000–0x3FFFF`；`docs/PARTITIONS.md` §7 | 已验证 |
| 仪表主控 | **AMT630HV100**（ARM，FreeRTOS） | `update.bin` 0x40000 块内构建路径 `...BSP_AMT630HV100_emmc_HS...amt630hv100-freertos...`；`docs/UPDF-FORMAT.md` §4 | 已验证 |
| 仪表显示模组 MCU | Cortex-M 类，F410S / F411S 两变体 | `mcuapp.bin` 明文身份串 `F410S 8.8 INCH EV/PHEV`、`F411S ...`；`docs/MCU.md` §1 | 已验证 |
| 中控显示屏时序固件 | 独立 `lcd_update.bin` + `upgrade_lcd` | `/vendor/firmware/lcd_update.bin`（172 337 B）、`/system/bin/upgrade_lcd`（608 304 B）、`update_lcd.sh` | 已验证存在；硬件形态 `[推测]` |
| 仪表屏 | 1280×480 | `home_pages` 尺寸、BANI 头 `0x500`×`0x1E0`；`docs/AWTK-UI.md`、`docs/UPDF-FORMAT.md` §5 | 已验证 |

车机侧基础软件：Android **9**（`PQ2A.190405.003/36`，`userdebug`、`test-keys`），
`ro.build.ab_update=true`，内核为 `kernel-4.4`（manifest 项目名）。

## 3. 分层

```
┌─────────────────────────────────────────────────────────────┐
│ 车机（MT8666P / Android 9 / A/B）                            │
│                                                             │
│  HMI（Android 应用层）                                       │
│    SGMWLauncher、Setting、Hvac、VehicleSetting、媒体、语音…   │
│    + /vendor/theme/{day,night} 13+13 个日/夜主题应用(非 RRO)  │
│                         │                                    │
│  Android Framework       │  CarService（com.android.car）      │
│                         ▼                                    │
│  HAL（HIDL）  vehicle@2.0-service（PATEO, SGMW_Vehicle）      │
│               audiocontrol@1.0 / EVS / boot@1.0 / …          │
│                         │                                    │
│  原生服务      update_engine、avm_cp/vcapserver/tsavmserver、  │
│               gocsdk、blank_screen、display_detect、…         │
│                         │                                    │
│  Linux 4.4 内核  /dev/cis_can_mpu、/dev/cis_mcu_mpu、         │
│                  /dev/ttyS1、/dev/spidev32764.0、sgmw_led     │
│                         │                                    │
│  Bootloader   lk（MTK）→ boot.img（kernel + ramdisk）          │
└─────────────────────────┼───────────────────────────────────┘
                          │ CAN / UART
                ┌─────────▼─────────┐
                │ 整车 MCU（S32K）   │  CAN NM、休眠唤醒、AP 电源、
                │ fsl_app.s19       │  看门狗复位
                └─────────┬─────────┘
                          │ CAN
                ┌─────────▼─────────────────────────────────┐
                │ 仪表（AMT630HV100 / FreeRTOS）              │
                │  HMI = AWTK C 应用 + ROMA 资源包            │
                │  mcuapp.bin → 显示模组 MCU（GDC/背光）      │
                │  独立升级：update.bin（UPDF v3）            │
                └───────────────────────────────────────────┘
```

### 3.1 车机侧分层证据

| 层 | 内容 | 证据 |
|---|---|---|
| Bootloader | MTK `lk` 分区（magic `0x58881688`，名称 `lk`） | `docs/PARTITIONS.md` §4 |
| Kernel | `boot.img`（`ANDROID!`，header_version=1，kernel 12 036 276 B） | 同上 |
| Android | `system` / `vendor` ext4；`ro.build.version.release=9` | `system/build.prop` |
| Framework | `com.android.car`（CarService） | `/system/priv-app/CarService/CarService.apk` |
| HAL | `vendor.vehicle-hal-2.0`、`audiocontrol`、`EVS` 等 | `/vendor/etc/init/*.rc` |
| 应用 | 94 个 APK（67 系统应用 + 27 主题叠加包） | `docs/APPS.md` |

## 4. HMI 的两个不同世界（重要）

### 4.1 仪表 HMI = AWTK C 应用 + ROMA 资源包（**必须按此理解**）

- 仪表主程序在 `update.bin` 的 **0x40000 主固件块**里，是**明文 ARM 代码 +
  FreeRTOS + AWTK**，不是 Android APK，也不在这两个 ext4 镜像里。
- UI 资源以 **ROMA 容器**（平铺文件系统）存放：UI `.bin`、样式 `.bin`、
  PNG/WAV/TTF。`home_window.bin` 386 个控件、1280×480；
  `styles/default.bin` 187 条样式；822 PNG / 16 WAV / 4 TTF（v1_09）。
- **没有 XML/声明式绑定**：`.bin` 内只有静态属性；车辆信号与控件的对应由
  C 代码按**控件名**（`*_data` / `*_unit` / `*_text`）完成。
- 证据：`docs/AWTK-UI.md`、`docs/UPDF-FORMAT.md` §4、`docs/RESOURCE-INVENTORY.md`。

### 4.2 车机 HMI = Android 应用 + 主题叠加包

- 主界面 `com.sgmw.lingos.launcher`（SGMWLauncher，versionName
  `20251208-1905-9e72530`），配套 Setting/Hvac/VehicleSetting/媒体/语音等
  十几个 `com.sgmw.lingos.*` 应用。
- 日/夜间主题是**日夜两套完整的应用构建**，放在 `/vendor/theme/day|night/`。
  > **T10 更正**：早期记为"RRO 叠加包"是错误的。实测每个 APK 的清单里**没有
  > `<overlay>`/`targetPackage`**，且各含 `classes.dex`（7.9–8.1 MB）与完整
  > `resources.arsc`（RRO 按定义无代码）。详见 `docs/analysis/T10-rro-theme.md`。
- 10 对包名不同（可并存、靠启停切换），3 对包名相同（Music/MessageBox/UserCenter，只能换装）。
- 镜像里唯一的真 RRO 是 `/vendor/overlay/SysuiDarkTheme/`（只管 systemui 深色）。
- 证据：`docs/APPS.md`、`docs/analysis/T10-rro-theme.md`、`/vendor/theme` 列表。

> 两者不是同一套 UI 技术栈。改仪表界面不会影响 Android 应用；
> 改 Android 主题不会影响仪表 AWTK 界面。

## 5. 关键进程与"谁调谁"

### 5.1 车辆信号链（CAN）

```
CAN 总线
  ↕
整车 MCU（S32K，CAN NM / 唤醒 / 电源）
  ↕  /dev/cis_can_mpu、/dev/cis_mcu_mpu（字符设备）
内核驱动
  ↕  libxrpc.so / libRpcData.so / libelectricdiagnostic.so
android.hardware.automotive.vehicle@2.0-service（PATEO 实现，HIDL）
  ↕  CarService（com.android.car）
  ↕
CarStateService / SGMWHvac / SGMWVehicleSetting / SGMWLauncher / …
```

证据：

- `init.pateo.rc` 对 `/dev/cis_can_mpu`、`/dev/cis_mcu_mpu`、
  `/dev/cis_dump_data`、`/dev/cis_factory_mpu`、`/dev/cis_rpc_node`
  做 `chown system:system` + `chmod 0777`。
- vehicle HAL 二进制内包含 `SGMWPRmtCanLinkService_*`（E260S_PLUS/E410S/EQ100/
  F510C/F510S/F710C 多车型）、`MsgDecode from vehicle canid`、
  `VEHICLE_CAN_DATA_REQUEST`、`CANDIAG`，并链接
  `libxrpc.so`、`libRpcData.so`、`libelectricdiagnostic.so`。
- HAL 的 rc：`service vendor.vehicle-hal-2.0 ... class hal user root`。

> 多车型类名说明：这套 Android 软件是**平台化**的，同一镜像可配多个车型；
> 当前包通过 `ro.vehicle.code=410S0061`、`ro.vendor.jenkins_target_device=F410S`
> 指到 F410S。

### 5.2 电源 / 开机动画

- `CarStateService`（`com.sgmw.carstate.service`）与 MCU 交互：
  `sendShutdownToMCU`、`sendPowerStateToMCU`、`replySocPowerModeStatus`、
  `CAN_SIGNAL_LOST_STATE`、`getBootState/isBootAnimationRunning`，
  并控制 `sgmw_bootanim` 服务。证据：该 APK 的 DEX 字符串。
- `bootanim` 服务：`/system/bin/bootanimation`，`class core animation`。

### 5.3 AVM（360 环视）

- `avm_service.rc`：
  - `vendor.tsh.avm_cp.start=1` → `avm_cp`
  - `vendor.ts.avmstart=1` → `vcapserver` + `tsavmserver`
  - `post-fs-data` 创建 `/data/avm`
- 标定数据：`/system/avm/{0_tianshuang,1_tianshuang,cali_data}`，
  覆盖 E261S / F410S / F510C / F510S / F710C 多车型。
- 应用侧：`com.dji.autoivi`（SGMWAuto）。

### 5.4 语音

- `com.aispeech.lyra.daemon`（SGMWLyraDaemon，784 MB，含语音模型）
  + `com.sgmw.voice_engine`（SGMWLyraView）。

### 5.5 车机侧 MCU / LCD 升级

```
SGMWFota（com.sgmw.lingos.fota）
  ├─ MCU：写 persist.pateo.mcu_update.path → 触发 vendor.update_mcu.start=1
  │        → update_mcu.sh → logwrapper upgrade_mcu -p -a fsl_app.s19
  │        → /dev/ttyS1（UART）→ MCU bootloader
  └─ LCD：setprop vendor.update.display 1
           → update_lcd.sh → /system/bin/upgrade_lcd → lcd_update.bin
```

证据：

- `update_mcu.sh` 全文（`/system/bin/update_mcu.sh`）与
  `upgrade_mcu` 二进制字符串（`/dev/ttyS1`、`mcu_upgrade_request/sync/start/finish`、
  `/cache/recovery/mcu.log`）。
- `SGMWFota.apk` DEX 字符串：`persist.pateo.mcu_update.path`、
  `setprop vendor.update.display 1`、`sys.sgmw.update.display.path`、
  `/display_update.bin`、`/otadata/data_fota/unzip/{soc,mcu,socmcu,autoivi}/`。
- `update_lcd.sh` 全文；`update_display.rc` 已整段注释，真正生效的是
  `init.pateo.rc` 的 `on property:vendor.update.display=1 → start update_lcd`。

### 5.6 OTA（两条独立通道）

| 通道 | 对象 | 入口 | 执行者 | 证据 |
|---|---|---|---|---|
| 整车 | SoC + 整车 MCU | `TICE_*.zip` 的 `update_config.txt`（`soc`/`mcu`） | `SGMWFota` → `update_engine` / `update_mcu.sh` | `docs/PARTITIONS.md`、`docs/OTA-FLOW.md` §7 |
| 仪表 | IC（AMT630HV100 + 显示 MCU） | 仪表 `update/` 目录（`ICSystem`） | `SGMWFota` 的 `MeterAgent`/`MeterHandler`（物理链路未确认） | `docs/OTA-FLOW.md` §1–§5；adb 采集 F13/F14 |

补充证据：`SGMWFota.apk` 同时包含 `SocMcuAgent`（soc/mcu）、
`AutoIviAgent`（`com.dji.autoivi`）、`DisplayAgent`/`DisplayOp`（显示屏）、
`MeterAgent`/`MeterScreen`/`MeterOp`/`MeterHandler`（仪表），以及
`Instrument screen installation`、`The meter is at the upgrade node`、
`Waiting Meter getSoftwareVersion`、`containMeterEcu`、
`METER_OTA`/`METER_USB`/`METER_*` 等字符串。说明**同一个 FOTA 客户端**
具备"车机 + MCU + 屏 + 仪表"的分发能力。

车机侧另有一条可观测的仪表通道：VHAL 属性表里有
`INSTRUMENT_THEME(0x21405139)`、`INSTRUMENT_SCREEN_BACKLIGHT(0x21405035)`、
`INSTRUMENT_SCREEN_BACKLIGHT_SYNC(0x2140e307)`（`dumpsys car_service`）。
这只能证明**主题/背光**走 VHAL，不能证明固件包也走这条通道。

### 4.4 仪表主题/背光链路（T1–T3 已完全还原）

三个仪表控制属性都打包进**同一条 CAN 报文 0x53F（10 字节）**：

| 属性 | 位域 | 写入方 |
|---|---|---|
| `INSTRUMENT_THEME` | bit 15, 3 bit | PATEO settingservice，ACC 状态/时区变化触发 |
| `INSTRUMENT_SCREEN_BACKLIGHT` | bit 23, 4 bit | 同上（值 = 亮度档 + 1） |
| `INSTRUMENT_SCREEN_BACKLIGHT_SYNC` | bit 39, 1 bit | 同上（值 = 原值 − 1） |

完整链路（每一环都有代码证据，详见 `docs/analysis/T1`~`T3`）：

```
ACC 状态变化 (VHAL 561008706) / 时区变化
  → DisplayManagerImpl.syncThemeMode()
  → Settings.Global["SETTINGS_UI_THEME_MODE"] (0自动/1日/2夜)
  → changeUiMode(isNight)
  → syncMeterThemeMode(isNight ? 1 : 2)
  → CarServiceManager.setMeterTheme(i)
  → CarPropertyCombineManager: 报文 1343(0x53F), CanUtil.setValueFromTail(buf,15,3,v)
  → VHAL: 读 hal.setroperty.0x53f_buff 拼整帧 → RpcLib_Notify2(ctx, 0xfff, buf, 10, 5000ms)
  → PATEO RPC → CAN 0x53F → 整车主控 → 仪表
```

**关键结论**：

1. **只有两个有效值**：`1 = 夜间（暗色）`，`2 = 日间（亮色）`；
   仪表侧只做 `byte[+0x68] & 0x3f == 1` 一个比较，其余值等价于 2。
2. **全链路无值域校验**，只有 3 bit 掩码截断（`value & 7`），不会因非法值崩溃。
3. **不持久化**：VHAL 不保存，Android 侧存 `Settings.Global`；
   下次 ACC 变化会重新下发 → **改属性可逆，ACC 循环即恢复**。
4. **不是换肤接口**：ROMA 只有一套 `assets/default/` 与一份 `styles/default.bin`，
   固件里不存在第二套主题名。日夜切换是**运行时替换图片变体**
   （`DrivingBg1/2`、`ChargingBg1/2`、`PWR_Bg1/2` 等成对资源），不是加载另一套皮肤。

> **对二次开发的直接影响**：想换整套仪表皮肤，改 VHAL 属性行不通，
> 仍然必须走 ROMA 重打包。校验算法（U-01/U-03）已在 T9 解出、
> 重打包工具在 T14 打通，**该阻塞已解除**；剩下的是实车验证。
> 改这个属性只能验证"车机→仪表"这一段通道是否通。

仪表包的具体物理链路仍未直接观测到：APK 里没有任何 `/dev/` 节点字符串，
也没有直接操作串口/USB 的字符串；`METER_USB` 更可能指离线升级介质。
→ 走 `CarDataManager`/整车数据通道或某个特权服务转发的可能性更高，
仍记 `docs/UNKNOWNS.md` U-16 `[推测]`。

## 6. 对外接口

| 接口 | 用途 | 证据 | 可信度 |
|---|---|---|---|
| CAN（经整车 MCU） | 车辆信号、诊断、电源 | `/dev/cis_can_mpu`；HAL 的 `MsgDecode ... canid`、`CANDIAG` | 已验证 |
| UART `/dev/ttyS1` | 车机 → 整车 MCU 刷写 | `upgrade_mcu` 字符串 | 已验证 |
| UART `/dev/ttyC0` | 调制解调器（rild） | `vendor.rild.libargs=-d /dev/ttyC0` | 已验证 |
| SPI `/dev/spidev32764.0` | MCU/RPC 相关（具体用途未定） | vehicle HAL 字符串 | 存在已验证；用途 `[推测]` |
| 车灯/背光 sysfs | 背光、按键灯、除霜灯 | `init.pateo.rc` 的 `/sys/class/leds/sgmw_led/*` | 已验证 |
| OTA-A/B | `payload.bin`（`CrAU` v2，13 分区） | `docs/PARTITIONS.md` | 已验证 |
| OTA-UPDF | 仪表 `update.bin` | `docs/UPDF-FORMAT.md` | 已验证 |
| OTA-S19 | 整车 MCU `fsl_app.s19` | `docs/PARTITIONS.md` §7 | 已验证 |
| OTA-LCD | `lcd_update.bin` + `upgrade_lcd` | 文件与脚本 | 存在已验证；协议未知 |
| ADB over Wi-Fi | `service.adb.tcp.port 5557` | `init.sgmw.vehicle.svwifiadb.rc` | 已验证 |

## 7. 仪表 HMI 二次开发路径可行性

目标链路：

```
bin2xml 反编译 → 改 XML/PNG → xml_to_bin → ROMA 重打包 → UPDF 重封装 → 刷写
```

| # | 环节 | 判定 | 依据 / 阻塞点 |
|---|---|---|---|
| 1 | `bin2xml` 反编译 | **可行（已实测）** | AWTK 版本锁定 **1.7–1.8 区间**（U-05 已解），`widget_desc_t` = 48 字节、读取流程均与上游源码逐字节吻合。上游**没有现成 bin2xml 命令行工具**，能力在库函数 `ui_xml_writer` 里；自写解析器已完成：`scripts/awtk_bin2bin.py`，10/10 个 UI `.bin` 解析消耗恰好等于文件长度（T13）。 |
| 2 | 改 XML/PNG | **可行（已实测）** | ROMA 内 822 个 PNG 是**标准 PNG**，可直接替换/重绘；XML 由 `awtk_bin2bin.py --to-xml` 导出，且导出→导入→**byte-identical**（T13）。 |
| 3 | `xml_to_bin` | **可行（已实测）** | 自写序列化器 `scripts/awtk_bin2bin.py`：10/10 UI `.bin` 与 3/3 `styles/default.bin` **原样往返 byte-identical**，编辑后重写可被重新解析（T13）。另有两条易错点：顶层列表**无**结束符；XML 属性值换行须写成 `&#10;`。 |
| 4 | ROMA 重打包 | **可行（已实测）** | `scripts/roma_repack.py` 原样重建 **3/3 byte-identical**（845/845 条吻合）；**对齐是 64 B 不是 32 B**（用 32 会在约一半条目上偏 32 字节）；端到端流水线 `build_instrument.py` 场景 A/B/C 全 PASS（T14）。布局：16 B 头 + 72 B 条目 + 数据区 = align64(0x10+72n)；头部 +0x0C 校验 = **CRC-32/MPEG-2**（poly `0x04C11DB7`、init `0xFFFFFFFF`、xorout 0，校验域为整个 ROMA 块、自身 4 字节置零），`scripts/updf_checksum.py --fix` 已实测可重算。改动前需先修 ROMA 头。 |
| 5 | UPDF 重封装 | **可行（算法已解）** | 布局已验证（头 0x24、条目表、主固件块@0x40000、BANI@0x3C0000、ROMA@0x4C0000）；头 +0x0C 校验同为 **CRC-32/MPEG-2**，校验域为整文件（含填充/BANI/ROMA）、自身置零。**必须最后修**：先修 ROMA 头再修 UPDF 头，顺序反了必失配。 |
| 6 | 刷写 | **需验证** | 车端流程已还原（`md5.txt` 覆盖 `instrument.zip`、`targetVersion` 必须大于当前版本、`timeNeeded`、无回滚）。校验阻塞已解除（第 4/5 环），**现在已能产出内部自洽的可刷包**；BANI 校验（U-02）也已解（T12）；UI 布局写回已打通（T13）。只剩实车端到端验证。 |

**最小可行路线（已验证打通）**（不依赖官方 AWTK 工具）：

只替换 **同尺寸 PNG**（不改 UI 树、不改条目偏移），绕开 `bin2xml`/`xml_to_bin` 全链路：

```
替换 PNG → 重算 ROMA 头校验 → 重算 UPDF 头校验 → 重打 instrument.zip → 生成 md5.txt
```

T9 已实测：改 ROMA 内一字节 → 两个头部 MISMATCH → `--fix` 按序重算 → 双校验 PASS
且改动保留。**这条路线现在只剩 BANI 校验（U-02，只在改开机/升级图时才需要）
和实车刷写验证。**

**换整套皮肤仍不可行**：ROMA 内只有 `assets/default/` 一套主题与一份样式表
（T3 已证），改 PNG 是"换皮相"，不是"换皮肤骨架"。要加第二套主题必须改
UI `.bin` 树（第 1–3 环，AWTK 版本仍是变量 U-05）。

**车机侧二次开发**（对照）：普通 APK 可替换/重签，但 `system/priv-app`
应用受系统签名与 `ro.build.tags=test-keys` 约束；主题层是 `/vendor/theme/{day,night}`
下的**完整应用**（T10 更正：不是 RRO），要自制同样需要平台签名并写入系统分区，
并不比改主 APK 更轻。

## 8. 可信度与未解

| 结论 | 可信度 | 备注 |
|---|---|---|
| 车机 = MT8666P/MT6771 + Android 9 + A/B | 已验证 | build.prop + manifest |
| 整车 MCU = S32K 类，负责 CAN NM/电源/唤醒 | 已验证（职责串）/ `[推测]`（型号族） | `docs/PARTITIONS.md` §7 |
| 仪表 = AMT630HV100 + FreeRTOS + AWTK + ROMA | 已验证 | 构建路径、UI/资源格式 |
| 仪表 HMI 是「AWTK C 应用 + ROMA 资源包」 | 已验证 | 本节 §4.1 |
| CAN 链路 = MCU → cis_can_mpu → libxrpc → VHAL → CarService | 已验证（各段）/ `[推测]`（完整串联） | 设备节点、库依赖、HAL 字符串 |
| SGMWFota 同时管 soc/mcu/display/autoivi/instrument | 已验证 | DEX 类名 `MeterAgent`/`MeterHandler`、`METER_*` 常量 |
| 仪表主题/背光走 VHAL | 已验证 | `INSTRUMENT_THEME`/`INSTRUMENT_SCREEN_BACKLIGHT*` 属性 |
| 仪表包如何到达仪表 | **已验证** | T24：TCP `192.168.2.99:10003 → 192.168.2.100:10003`，帧 `FF5AFFA5|cmd|sub|len|payload|FFA5FF5A`（U-16 已解） |
| 仪表主题 = CAN 0x53F bit15 3bit，仅日夜二值 | 已验证 | T1 反汇编 + T2 反编译交叉印证 |
| 仪表主题改属性可逆（不持久化） | 已验证 | T1/T2：状态存 Settings.Global，ACC 变化重下发 |
| 仪表只有一套 ROMA 皮肤，日夜靠换图片变体 | 已验证 | T3：assets 仅 default/，固件无第二主题名 |
| UPDF + ROMA 头校验 = CRC-32/MPEG-2 | **已验证** | T9：4/4 实测值 PASS，`--fix` 往返实测通过 |
| BANI 块 +0x24 校验 | **已验证** | T12：同 CRC-32/MPEG-2，3/3 PASS（U-02 已解） |
