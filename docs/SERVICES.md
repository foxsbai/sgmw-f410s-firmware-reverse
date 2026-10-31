# init 服务、属性与开机自启

> 对象：`/system/etc/init/**/*.rc`、`/vendor/etc/init/**/*.rc`、`/init.rc`、
> `/vendor/etc/init/hw/init.mt6771.rc`。
> 方法：`7zz` 只读提取 rc 文本后用脚本按 `service` / `on` 块逐条解析。
> 原始输出：`logs/P3-services.log`（全量 service/on 摘要）、
> `logs/P3-extract-*-rc.log`（提取记录）。
>
> 说明：只记录**静态定义**。是否真的启动、启动顺序的精确时间，
> 需要实车 `logcat` / `dmesg` 才能确认；本文件不把"定义"当成"运行事实"。

## 1. 启动链

Android 9 的 init 读取顺序（`/init.rc` 前 12 行）：

```
/init.rc
├── import /init.environ.rc
├── import /init.usb.rc
├── import /init.${ro.hardware}.rc
├── import /vendor/etc/init/hw/init.${ro.hardware}.rc
├── import /init.usb.configfs.rc
└── import /init.${ro.zygote}.rc
```

- 本机 `ro.hardware` 由 bootloader/cmdline 决定；镜像中对应的是
  `/vendor/etc/init/hw/init.mt6771.rc`（同时存在 `init.mt8666.rc`，
  但 `ro.board.platform=mt6771`，故实际走 mt6771）→ `[推测，证据充分]`。
- `init.mt6771.rc` 继续 import：`init.connectivity.rc`、`init.mt6771.usb.rc`、
  `init.project.rc`、`init.aee.rc`、`init.volte.rc`、`init.mal.rc`、
  `init.sensor_1_0.rc`、`init.ago.rc`、`init.modem.rc`（最后）。
- 此外，Android 9 init 会**自动加载** `/vendor/etc/init/*.rc` 与
  `/system/etc/init/*.rc`，因此 PATEO/SGMW 的
  `init.pateo.rc`、`init.sgmw.vehicle.*.rc` 无需显式 import 即生效。

### 1.1 一个缺失的 import

`init.mt6771.rc` 第 7 行：

```
import /FWUpgradeInit.rc
```

但在 `system.img` 与 `vendor.img` 的根目录都**没有** `FWUpgradeInit.rc`
（`grep` 两镜像列表均为空）。影响：该文件定义的升级相关服务/触发器
在本包中不存在。可能来源：

1. 该文件由 OTA/工厂工具在首次启动时生成；
2. 它在 `boot.img` 的 ramdisk 根（本次未遍历 ramdisk）；
3. 该机型配置残留，实际无关。

→ 记入 `docs/UNKNOWNS.md` U-18，不阻塞主流程。

## 2. PATEO 定制服务（`/vendor/etc/init/init.pateo.rc`）

| 服务 | 可执行文件 | class / user | 启动方式 | 作用 |
|---|---|---|---|---|
| `update_mcu` | `/system/bin/sh /system/bin/update_mcu.sh` | core / —（`seclabel shell`） | **disabled + oneshot**；`vendor.update_mcu.start=1` | 解包并刷写整车 MCU（S19） |
| `update_lcd` | `/system/bin/sh /system/bin/update_lcd.sh` | core / —（`seclabel shell`） | disabled + oneshot；`vendor.update.display=1` | 调 `upgrade_lcd` 刷中控 LCD |
| `remote_cmd_svr` | `/vendor/bin/remote_cmd_run.sh` | main / root | disabled；`vendor.log.remote_cmd_enable=1` | 远程命令通道（诊断/运维） |
| `hw_info_gen_svr` | `/vendor/bin/hw_dev_info_gen.sh` | main / root | disabled；`vendor.log.hw_info_gen_enable=1` | 生成硬件信息 |
| `add_route` | `/system/bin/add_route.sh` | main / root | disabled；`sys.usbnet.ucu=usb0/usb1` | USB 网卡路由 |
| `fix_service` | `/system/bin/fix.sh` | main / root | **自动启动**（class main，无 `disabled`） | 启动修复 `[推测]` |
| `cis_dump_data_service` | `/system/bin/cis_dump_data_to_log.sh` | main / root | **自动启动**（class main，无 `disabled`） | 导出 MCU/CAN 调试数据 |
| `leak_check` | `/system/etc/leak_check.sh` | main / root | disabled（未找到触发） | 内存泄漏检查 |
| `mac_obtain` | `/system/bin/mac_obtain` | hal / root | **自动启动**（class hal，oneshot） | 获取 MAC |
| `vrdata_config` | `/vendor/bin/vrdata_config.sh` | — / root | oneshot；`on boot` 末尾 `start vrdata_config` | 配置 `/vrdata` |
| `display_detect` | `/vendor/bin/display_detect` | main / root | **自动启动**（class main） | 显示检测 |

`init.pateo.rc` 的 `on boot` 还做了大量设备节点权限：

```
/dev/cis_can_mpu、/dev/cis_mcu_mpu、/dev/cis_dump_data、/dev/cis_factory_mpu、
/dev/cis_rpc_node、/dev/sigdet0、/sys/class/leds/sgmw_led/*、
/sys/class/misc/cis_mcu_mpu/{hw_version,vehicle_pdsn,vehicle_vin,vehicle_cfg}、
/sys/kernel/sgmw/tp_enable、/dev/block/by-name/{nvram_user,nvram_sys}
```

这组节点是理解 CAN/MCU 访问路径的直接证据（见 `docs/ARCHITECTURE.md` §5.1）。

## 3. SGMW 车机服务（`/vendor/etc/init/init.sgmw.vehicle.*.rc`）

| 服务 | 可执行文件 | class / user | 启动方式 | 作用 |
|---|---|---|---|---|
| `svadbdebug` | `/vendor/bin/svadbdebug` | main / system（group shell system root） | disabled；`persist.sv.adb_debug=1` **或** `=0` 都 start | ADB 调试开关 |
| `svadbbootdebug` | `/vendor/bin/svadbbootdebug` | main / system | disabled；`sys.boot_completed=1` | 开机 ADB 检查 |
| `svlogscollect` | `/vendor/bin/svlogscollect 1` | main / root | disabled；`sys.iov.sv.logs.collect=1` | 日志收集（本地） |
| `svlogscollectusb` | 同上 `1` | main / root | disabled；`sys.iov.sv.logs.collect.usb=1` | 日志收集（USB） |
| `svlogscollectsdcard` | 同上 `2` | main / root | disabled；`sys.iov.sv.logs.collect.sdcard=1` | 日志收集（SD） |
| `svtopmonitor` | `/vendor/bin/svtopmonitor` | main / root | disabled；`sys.boot_completed=1` | 资源监控 |
| `svlogsizemonitor` | `/vendor/bin/svlogsizemonitor` | main / root | disabled；`sys.boot_completed=1` | 日志大小监控 |
| `svkernelcollect` | `/vendor/bin/svkernelcollect` | main / root | **被注释**（`#start`） | 内核日志收集（未启用） |
| `svmtknetlogadb` | `/vendor/bin/svmtknetlogadb` | main / root | disabled；`sys.boot_completed=1` | MTK 网络日志 |
| `svgpsepoback` | `/vendor/bin/svgpsepoback` | main / root | disabled（未找到触发） | GPS/EPO 备份 `[推测]` |
| `svmtkprefsclean` | `/vendor/bin/svmtkprefsclean` | main / root | disabled；`sys.iov.sv.ota.completed=1` | OTA 完成后清 MTK 持久化参数 |
| `svotherlogclean` | `/vendor/bin/svotherlogclean` | main / root | disabled；`sys.iov.sv.other.log.clean=1` | 清理其他日志 |

**注意一个疑似缺陷**：

```
on property:persist.sv.adb_debug=1
    start svadbdebug
on property:persist.sv.adb_debug=0
    start svadbdebug
```

两个分支都启动同一服务，`=0` 时并不会停止/禁用 ADB 调试。可能是复制粘贴错误，
或 `svadbdebug` 自己读属性决定行为 `[推测]`。

## 4. AVM 服务（`/system/etc/init/avm_service.rc`）

| 服务 | 可执行文件 | class / user | 触发 | 作用 |
|---|---|---|---|---|
| `avm_cp` | `/system/bin/avm_cp.sh` | main / root | `vendor.tsh.avm_cp.start=1` | AVM 标定/拷贝 |
| `vcapserver` | `/system/bin/vcapserver.sh` | main / root | `vendor.ts.avmstart=1` | 视频采集服务 |
| `tsavmserver` | `/system/bin/tsavmservice.sh` | main / root | 同上 | 天双 AVM 服务 |

`on post-fs-data` 创建 `/data/avm`（0770 root:root）。
三个服务都是 `disabled + oneshot`，由属性触发。

## 5. 其他与车辆/显示相关的服务

| 服务 | 文件 | 关键点 |
|---|---|---|
| `vendor.vehicle-hal-2.0` | `vendor/etc/init/android.hardware.automotive.vehicle@2.0-service.rc` | `class hal`、`user root`；PATEO 的 `SGMW_Vehicle` |
| `vendor.audiocontrol-hal-1.0` | `...audiocontrol@1.0-service.rc` | `class hal`、`user audioserver` |
| `evs_manager` / `evs` | `android.automotive.evs.manager@1.0.rc`、`evs@1.0-service.rc` | 环视/倒车影像 |
| `blank_screen` | `system/etc/init/blank_screen.rc` | `user system`、`oneshot`、`shutdown critical`；用于息屏 |
| `pateo_rear_cam` / `_avm` / `_apa` | `system/etc/init/rear_camera.rc` | `pateo.rear_camera.start=0/1/2/3` |
| `dls_reverse` | `system/etc/init/reverse.rc` | `late_start`、root；倒车轨迹 `[推测]` |
| `sn` | `system/etc/init/sn.rc` | `late_start`、`oneshot`；写 USB iSerial |
| `gocsdk_bluetooth` | `system/etc/init/init.gocsdk.rc` | `post-fs-data` 建 `/data/goc` 并 `start`；`LD_LIBRARY_PATH=/system/lib:/vendor/lib:/vendor/lib/hw` |
| `update_engine` | `system/etc/init/update_engine.rc` | `late_start`、root；`ro.boot.slot_suffix=*` |
| `update_verifier` | `system/etc/init/update_verifier.rc` | 校验 A/B 槽 |

## 6. 属性表（与升级/车辆强相关）

| 属性 | 谁设置 | 谁消费 | 含义 |
|---|---|---|---|
| `vendor.update_mcu.start` | FOTA / 手动 `setprop` | `init.pateo.rc` → `update_mcu` | 置 1 触发 MCU 刷写 |
| `vendor.update_mcu.completed` | `update_mcu.sh` | FOTA（`McuHandler` 监听） | `prop_null` / `prop_invalid` / `pkg_null` / `app_null` / `md5_null` / `md5_error` / `update_fail` / `1` |
| `persist.pateo.mcu_update.path` | FOTA | `update_mcu.sh`（`MCU_UPDATE_PKG`） | MCU 升级包路径（zip，内含 `fsl_app.s19`） |
| `vendor.update.display` | FOTA（`setprop vendor.update.display 1`） | `init.pateo.rc` → `update_lcd` | 触发 LCD 刷写 |
| `sys.sgmw.update.display.path` | FOTA `DisplayAgent` | FOTA 自身 / 显示服务 `[推测]` | 显示屏固件路径（`/display_update.bin`） |
| `sys.sgmw.update.display.process` | FOTA | FOTA | 显示升级进度 |
| `sys.iov.sv.ota.completed` | OTA 完成方 | `init.sgmw.vehicle.others.rc` | 触发 `svmtkprefsclean` |
| `sys.iov.sv.logs.collect[.usb\|.sdcard]` | 诊断/运维 | 日志服务 | 日志收集开关 |
| `persist.sv.adb_debug` | 诊断/运维 | `svadbdebug` | ADB 调试（见 §3 缺陷） |
| `sys.wifiadb.enable` / `persist.sys.debug.wifiadb.enable` | 设置/调试 | `svwifiadb` 触发器 | ADB over Wi-Fi，端口 **5557** |
| `vendor.tsh.avm_cp.start` | 车辆/AVM | `avm_cp` | AVM 标定启动 |
| `vendor.ts.avmstart` | 车辆/AVM | `vcapserver`、`tsavmserver` | AVM 主服务启动 |
| `pateo.rear_camera.start` | 车辆 | `pateo_rear_cam*` | 倒车影像模式（0–3） |
| `vendor.log.remote_cmd_enable` | 诊断 | `remote_cmd_svr` | 远程命令 |
| `vendor.log.hw_info_gen_enable` | 诊断 | `hw_info_gen_svr` | 硬件信息生成 |
| `persist.hal.provider` | 系统 | HAL 选择 | 固定为 `pateo` |
| `ro.vendor.hardware` | 系统 | 平台识别 | 固定为 `pateo` |
| `ro.vehicle.code` | 系统 | 车辆配置 | `410S0061` |
| `ro.software.code` | 系统 | 版本显示 | `V4.03.05` |
| `persist.vendor.sgmw.mcu.software.version` | MCU/车辆 | 版本显示 | MCU 软件版本 |
| `persist.vendor.sgmw.mpu.version` | 系统 | 版本显示 | MPU 版本 |
| `persist.vendor.sgmw.hardware.version` | 系统 | 版本显示 | 硬件版本 |
| `persist.vendor.sgmw.ivi.screen.type` | 系统 | 屏幕配置 | IVI 屏幕类型 |
| `persist.vendor.sgmw.ecu.production.component.number` | 系统 | 零件号 | ECU 生产件号 |
| `sys.sgmw.navigation_state` | 导航应用 | 车辆/仪表 | 导航状态 |

> 这些属性字符串来自 `init.pateo.rc`、`init.sgmw.*.rc`、`update_mcu.sh`
> 以及 `SGMWFota.apk` / `CarStateService.apk` 的 DEX 字符串。
> 未列全 MTK/AOSP 标准属性。

## 7. 开机自启与阶段

按 Android init 的 class 阶段（`/init.rc`）：

```
early-init → init → fs → post-fs → post-fs-data → boot
  → class_start early_hal → hal → pre_core → core → main → late_start
  → (boot_completed)
```

| 阶段 | 关键动作（本机） |
|---|---|
| `post-fs-data` | 创建 `/data/avm`、`/data/goc`；启动 `gocsdk_bluetooth`；`sn.rc` 设 USB 序列号 |
| `boot` | `init.pateo.rc` 设设备节点权限；`start vrdata_config`；`init.pateo.rc` 末尾 `otg_control.sh 0` |
| `hal` | `vendor.vehicle-hal-2.0`、audiocontrol、EVS、音频/相机/传感器等 HAL |
| `core/main` | `surfaceflinger`、`servicemanager`、`zygote`、`netd`、`logd` 等 |
| `late_start` | `update_engine`、`sn`、`dls_reverse`、`gocsdk_bluetooth`（class 定义）等 |
| `sys.boot_completed=1` | `svadbbootdebug`、`svtopmonitor`、`svlogsizemonitor`、`svmtknetlogadb`；USB RPS 调优；`persist.vendor.force_adb=1` 时 `otg_control.sh 1` |
| OTA 完成 | `sys.iov.sv.ota.completed=1` → `svmtkprefsclean` |

## 8. 观察与风险

1. **`/FWUpgradeInit.rc` 缺失**（§1.1）→ U-18。
2. **`update_display.rc` 整段被注释**：真正生效的是 `init.pateo.rc` 的
   `vendor.update.display=1 → update_lcd`；不要按被注释的文件排查。
3. **`svadbdebug` 的 0/1 双分支都 start**（§3），`=0` 实际不会关闭调试，
   存在被误用的风险。
4. **`svkernelcollect` 被注释**，内核日志收集默认不跑。
5. **ADB over Wi-Fi 端口 5557** 是硬编码；`sys.wifiadb.enable` 或
   `persist.sys.debug.wifiadb.enable` 为 true 即开。
6. `update_mcu.sh` 用 `logwrapper upgrade_mcu -p -a <s19>` 刷 MCU，
   刷完 `setprop vendor.update_mcu.completed 1` 并要求重启；失败只置
   `update_fail`，**没有回滚**（与 `docs/OTA-FLOW.md` 的 `rollbackFile=""` 一致）。
7. `update_lcd.sh` 只做 `upgrade_lcd &`，不比较版本、不校验 md5；
   版本/完整性判断在上游 FOTA（`SGMWFota`）完成 `[推测]`。

## 9. 未解

- `FWUpgradeInit.rc` 的真实内容（U-18）。
- `leak_check`、`svgpsepoback` 的触发条件（`disabled` 且未在 rc 中找到
  对应 `on property:` 块；可能由外部 `start` 或属性动态触发）。
- 属性与具体 CAN 信号 ID 的映射（vehicle HAL 的 property ID 表未展开）。
- `svadbdebug` 在 `=0` 时的真实行为（需运行期验证）。
