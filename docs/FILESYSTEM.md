# 文件系统结构

> 对象：`extracted/tice/images/system.img`（5 GiB）、`vendor.img`（856 MB），
> 均由 `payload.bin` 重建并通过 SHA-256 校验（见 `docs/PARTITIONS.md` §4）。
> 方法：**只读** `7zz l` 遍历，不挂载、不写镜像。
> 原始输出：`logs/P3-system-list.log`、`logs/P3-vendor-list.log`、
> `logs/P3-fs-summary.log`、`logs/P3-fs-detail.log`、`logs/P3-fs-stats.log`。
>
> 说明：`7zz` 对 ext4 的"Size"是文件逻辑大小；目录大小无意义，按 0 处理。
> 两个镜像末尾都有少量数据（`Tail Size`），不影响文件树。

## 1. 镜像元数据

| 项 | system | vendor |
|---|---|---|
| 分区新大小（manifest） | 5 368 709 120 B（5 GiB） | 897 581 056 B（856 MiB） |
| ext4 物理大小（7zz） | 5 284 937 728 B | 883 531 776 B |
| 尾部数据（7zz 警告） | 83 771 392 B | 14 049 280 B |
| 卷标 | `/` | `vendor` |
| 簇大小 | 4096 | 4096 |
| inode 大小 | 256 | 256 |
| 空闲空间（7zz） | 510 570 496 B（约 487 MiB） | 126 672 896 B（约 121 MiB） |
| 文件数 / 目录数 | 3 786 / 386 | 1 553 / 47 |
| 文件逻辑总大小 | 4 708 682 367 B（约 4.39 GiB） | 820 616 346 B（约 783 MiB） |

> `system.img` 的 `Physical Size` 比分区小，是 sparse/尾部对齐造成；
> 这不影响文件内容（整分区 SHA-256 已与 manifest 一致）。

## 2. `/`（system.img 根）

| 类型 | 名称 | 说明 |
|---|---|---|
| 目录 | `system/` | Android 系统根（见 §3） |
| 目录 | `vendor/` | 挂载点（内容在 vendor.img） |
| 目录 | `odm/` | 9 个空子目录/链接（`app`、`bin`、`etc`、`firmware`、`framework`、`lib`、`lib64`、`overlay`、`priv-app`），运行时由 `/vendor/odm` 合并 `[推测]` |
| 目录 | `product/` | 单条目，产品分区挂载点 |
| 目录 | `oem/` | **空**挂载点 |
| 目录 | `data/` | **空**挂载点（运行时为 userdata） |
| 目录 | `vrdata/`、`otadata/`、`mapdata/`、`postinstall/` | **空**挂载点（OTA/VR 数据，运行时填充） |
| 目录 | `acct/`、`config/`、`dev/`、`mnt/`、`proc/`、`sbin/`、`storage/`、`sys/` | 标准 Android 目录；`sbin` 有 4 个文件（`busybox`、`charger`、`ueventd`、`watchdogd`） |
| 文件 | `init`（2 079 264 B） | Android init |
| 文件 | `init.rc`（29 795 B） | 主启动脚本，`import /init.${ro.hardware}.rc`、`/vendor/etc/init/hw/init.${ro.hardware}.rc` |
| 文件 | `init.*.rc` | `usb`、`usb.configfs`、`zygote32`、`zygote64_32`、`environ`、`bootstat`、`car.rc`（仅一行注释） |
| 文件 | `ueventd.rc`、`default.prop`、`verity_key` | 标准 |
| 链接 | `bin`、`cache`、`charger`、`d`、`sdcard`、`svp` | 指向 `/system/*` 的兼容链接 |

## 3. `/system` 第二层

| 目录 | 文件数 | 逻辑大小 | 说明 |
|---|---:|---:|---|
| `priv-app/` | 139 | 3 271 640 621 B | 特权系统应用（47 个 APK + oat/lib） |
| `app/` | 58 | 324 675 102 B | 普通系统应用（20 个 APK + oat） |
| `lib64/` | 740 | 321 477 304 B | 64 位库 |
| `framework/` | 310 | 247 704 701 B | framework.jar/oat/vdex |
| `lib/` | 686 | 213 798 712 B | 32 位库 |
| `fonts/` | 255 | 134 489 340 B | 字体（含主题/多语言） |
| `media/` | 220 | 47 146 997 B | 铃声/通知音/开机动画 |
| `bin/` | 431 | 42 919 858 B | 可执行文件（含 `upgrade_mcu`、`upgrade_lcd`、`gocsdk`、`blank_screen`、`avm_*`、`update_*.sh`） |
| `avm/` | 196 | 28 955 051 B | 360 环视标定/资源（§4.1） |
| `usr/` | 127 | 26 140 247 B | 键盘/输入法/时区等资源 |
| `0_tianshuang/` | 8 | 14 746 170 B | AVM 厂商主标定（含 `global_image.bmp` 等） |
| `xbin/` | 28 | 9 106 392 B | 扩展工具 |
| `1_tianshuang/` | 152 | 7 329 263 B | AVM 算法参数/模型（`*.tsh`） |
| `objects/` | 13 | 6 877 549 B | 预编译对象（checkpolicy 等） |
| `etc/` | 364 | 5 947 757 B | 配置 + `etc/init`（67 个 rc） |
| `build.prop` | 1 | 3 698 B | 系统属性 |
| `cali_data/` | 23 | 2 069 B | 车型标定索引（§4.1） |

## 4. 值得关注的目录

### 4.1 `/system/avm`、`/system/{0,1}_tianshuang`、`/system/cali_data`

360 环视（AVM）的标定与算法数据，**按车型分目录**：

```
/system/avm/
├── 0_tianshuang/      cfg_physicalpara.txt、global_image.bmp、e261/ f410s/ f510s/ f710c/
├── 1_tianshuang/      adas_base.tsh、adas_bsds.tsh、adas_ldws.tsh、cfg_3dparams.txt、
│                      cfg_config.txt、cfg_f510c.txt、wheelflag.txt …
├── cali_data/         E261S/{MAIN,PHEV}/、F410S/、F510C/、F510S/、F710C/
└── objects/           算法对象
```

- `/system/0_tianshuang` 与 `/system/avm/0_tianshuang` 内容同名，是同一套
  标定在根目录的副本/兼容路径 `[推测]`。
- 车型覆盖 **E261S / F410S / F510C / F510S / F710C**，与 vehicle HAL 内的
  `SGMWPRmtCanLinkService_*` 类名一致，进一步证明平台化。
- 这些是**标定数据**，不是 HMI 皮肤；替换有安全风险。

### 4.2 `/system/priv-app`（HMI 与 OTA 的主战场）

APK 清单见 `docs/APPS.md`。这里只列结构与体积：

- 47 个 APK；其中 4 个超大：
  - `SGMWLyraDaemon.apk` **783 920 684 B**（语音引擎/模型）
  - `SGMWVehicleSetting.apk` 255 585 785 B
  - `SGMWAuto.apk` 232 948 635 B（AVM）
  - `SGMWMediaMusic.apk` 213 177 754 B
- 每个 APK 旁通常有 `oat/arm64/*.odex|*.vdex`，所以目录总大小大于 APK 之和。
- `CarService.apk`、`CarStateService.apk`、`SGMWFota.apk`、`SGMWCarota.apk`
  等见 `docs/APPS.md` 的重点表。

### 4.3 `/system/etc/init`

- 67 个 `.rc`，既有 AOSP/MTK 标准服务，也有 PATEO/SGMW 定制
  （`avm_service.rc`、`blank_screen.rc`、`init.gocsdk.rc`、`rear_camera.rc`、
  `reverse.rc`、`sn.rc`、`update_*`）。
- 详细服务表见 `docs/SERVICES.md`。
- 注意：`init.rc` 从 `/vendor/etc/init/hw/init.${ro.hardware}.rc` 引入厂商主 rc；
  本机对应 `init.mt6771.rc`。

### 4.4 `/vendor` 第二层

| 目录/文件 | 文件数 | 逻辑大小 | 说明 |
|---|---:|---:|---|
| `theme/` | 26 | 347 469 226 B | 日/夜主题应用，各 13 个 APK；**不是 RRO**（T10 更正，§4.5） |
| `lib64/` | 519 | 249 335 293 B | 64 位厂商库（含 `libGLES_mali.so` 44 MB） |
| `lib/` | 380 | 144 542 231 B | 32 位厂商库（含 `libopencv_world.so` 14 MB） |
| `res/` | 8 | 36 034 003 B | `instantcam/table.bin` 24.9 MB、开机 logo RGB、LCD 测试图 |
| `bin/` | 267 | 24 342 355 B | 厂商可执行文件（`sv*` 监控、`busybox`、HAL 以外的工具） |
| `firmware/` | 30 | 15 373 985 B | MCU/摄像头/Wi-Fi/触摸/屏幕固件（§4.6） |
| `etc/` | 302 | 3 448 369 B | `init/`（90 个 rc）、`seccomp_policy`、`audio_param`、`power*` |
| `overlay/` | 1 | 16 818 B | `SysuiDarkTheme` 叠加包 |
| `odm/etc/vintf/` | 4 | — | 4 套 VINTF manifest（`ss`/`dsds`/`tsts`/`qsqs`，双卡/测试配置） |
| `data/misc/ProjectConfig.mk` | 1 | 29 619 B | 构建期项目配置（MTK） |
| `build.prop` | 1 | 5 149 B | 厂商属性（`ro.vehicle.code=410S0061`、`ro.software.code=V4.03.05`） |
| `manifest.xml` | 1 | 7 305 B | VINTF manifest |
| `firmware/fsl_app.s19` | 1 | 511 786 B | 整车 MCU 固件（镜像内基线版本；TICE 包内为 654 914 B 的新版） |
| `firmware/lcd_update.bin` | 1 | 172 337 B | 中控 LCD 时序固件 |

`/vendor` 根还有 `nvdata`、`nvram_sys`、`nvram_user`、`nvcfg`、`protect_f`、
`protect_s`、`logdata`、`mapdata`、`mtkdata`、`otadata`、`vrdata`
等**小文件或挂载点**（18–22 B 的条目多为 symlink 目标串长度，指向
`/dev/block/by-name/*` `[推测]`，未展开验证）。

### 4.5 `/vendor/theme/{day,night}`

> **T10 更正**：早期写作"13 对 RRO 主题叠加包"是错的。实测每个 APK 都带
> `classes.dex` 与完整 `resources.arsc`、清单里没有 `<overlay>`，是**日夜两套完整应用**。

13 对日/夜主题应用，包名对应主应用：

| 主应用 | day 包名 | night 包名 |
|---|---|---|
| Launcher | `com.sgmw.lingos.launcher.day` | `com.sgmw.lingos.launcher.night` |
| Setting | `com.sgmw.lingos.setting.baojun.day` | `...night` |
| Hvac | `com.sgmw.lingos.hvac.baojun_theme_day` | `..._night` |
| VehicleSetting | `com.pateo.sgmw.vehiclesetting.baojun_theme_day` | `..._night` |
| MediaMusic | `com.sgmw.lingos.music`（日/夜同名） | 同 |
| MediaVideo | `com.sgmw.lingos.mediavideo.baojun_theme_day` | `..._night` |
| MessageBox | `com.sgmw.lingos.messagebox`（日/夜同名） | 同 |
| BTPhone | `com.sgmw.lingos.btcall.baojun.theme_day` | `...theme_night` |
| Weather | `com.sgmw.lingos.weather.baojun_theme_day` | `..._night` |
| UserCenter | `com.sgmw.lingos.usercenter`（日/夜同名） | 同 |
| SystemUIPlugin | `com.android.systemui.baojun.day` | `...night` |
| PersonalizedMap | `com.sgmw.psmap.theme.baojun.day` | `...night` |
| Fota | `com.sgmw.lingos.fota.baojun.theme_day` | `...theme_night` |

- 体积 2–42 MB/个，总 347 MB。说明"换肤"主要是**图片资源**，不是代码。
- 日/夜同名包（Music/MessageBox/UserCenter）可能是**同一包内含两套资源**，
  由运行期切换 `[推测]`。

### 4.6 `/vendor/firmware`

| 文件 | 大小 | 用途 |
|---|---:|---|
| `fsl_app.s19` | 511 786 | 整车 MCU 应用（S19）；车上基线，可被 OTA 包覆盖 |
| `lcd_update.bin` | 172 337 | 中控 LCD 固件，`upgrade_lcd` 使用 |
| `cam_vpu1/2/3.img` | — | 相机 VPU 固件（与 payload 分区同名） |
| `WIFI_RAM_CODE_6759`、`WMT_*` | — | Wi-Fi/蓝牙连接子系统 |
| `gt1151_default_firmware2.img` | — | 触摸屏（Goodix GT1151） |
| `ak7738`、`ROMv4_be_patch_*` | — | 音频 DSP |
| `MNL.bin` | — | GPS/定位 |

> `/vendor/firmware/fsl_app.s19` 与 TICE 包内 `fsl_app.s19` **大小不同**
> （511 786 vs 654 914），说明镜像内置的是旧基线，OTA 包携带新版；
> 这也是 `update_mcu.sh` 要先比较 `sw_version` 再刷的原因。

### 4.7 `/oem`、`/data`、`/vrdata`、`/otadata`

- 在 **system.img 中都是空目录**，是运行时挂载点：
  - `/data` → userdata；
  - `/oem` → 可能由厂商分区挂载（本包未包含该分区）`[推测]`；
  - `/vrdata` → 语音/VR 数据（`init.pateo.rc` 启动 `vrdata_config`，
    并给 `/vrdata/vrdata/product.zip` 改权限）；
  - `/otadata` → FOTA 工作目录（`SGMWFota` 字符串
    `/otadata/data_fota/unzip/...`、`update_mcu.sh` 的 `MCU_OTA_DIR=/otadata`）。
- 因此"镜像里没有用户数据"是正常的：A/B 全量 OTA 不碰 userdata。

## 5. 交叉验证

| 结论 | 证据 |
|---|---|
| system/vendor 镜像完整 | 重建后 SHA-256 与 payload manifest 13/13 一致（`docs/PARTITIONS.md` §4） |
| 文件树可信 | `7zz l` 对 ext4 只读解析，未挂载；同一镜像可重复列出 |
| 车型平台化 | AVM 目录 + vehicle HAL 类名 + `/vendor/odm/etc/vintf` 多配置 |
| 主题**不是** RRO（T10） | `/vendor/theme` 26 个独立 package APK，各含 dex/arsc，无 `<overlay>` |
| MCU 基线旧于 OTA | `firmware/fsl_app.s19` 511 786 B vs 包内 654 914 B |

## 6. 未解 / 注意

- `/odm` 的 9 个子目录在 system.img 中只有条目、无内容，运行时来源未验证
  （`/vendor/odm` 只有 VINTF manifest，不含 app/lib）→ `[推测]` 为空挂载/合并目录。
- `/vendor` 根的小文件（`nvdata` 等）是 symlink 还是占位文件，未逐一验证；
  不影响结构理解。
- 未展开 `/system/etc/selinux`、`/vendor/etc/selinux` 的策略细节
  （不在本次问题范围内）。
