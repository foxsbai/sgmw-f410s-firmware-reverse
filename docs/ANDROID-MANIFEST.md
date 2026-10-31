# Android 源码 Manifest（V4.03.05.xml）分析

> 来源：`extracted/tice/update/V4.03.05.xml`
> 原始包：`TICE_F410S_LV1灵眸智驾(选装)_410S00610BC0140305_26155655-26190884_博泰.zip!update/V4.03.05.xml`
> 大小 217 861 字节，md5 `1c73c5737af80f3f036d8e759b10ae30`
> 工具：`scripts/parse_manifest.py`，全量 CSV 见 `docs/manifest-projects.csv`，
> 原始统计 `logs/P2-manifest.log`、`logs/P2-manifest.json`

## 1. 结论

- 这是标准 `repo` 的 **manifest**（等同 `.repo/manifests/*.xml`），不是构建脚本。
- 平台代号 **spm8666p1 / spm8666p2**，即 **MediaTek MT8666P** 车规平台。
- 共 **1095 个 project，全部锁定到 40 位 SHA**，另声明 7 条 `copyfile`、
  **0 条** `remove-project`。
- 车厂层是 **SGMW（上汽通用五菱）**，Tier1 是 **PATEO（博泰）**，
  另有 **Xauto** 一个项目。
- 设备指纹（payload metadata）：
  `alps/full_spm8666p2_64_mce/spm8666p2_64_mce:9/PQ2A.190405.003/36:userdebug/test-keys`
  → **Android 9（Pie），userdebug，test-keys**。

## 2. remote 与 default

| remote | fetch | 备注 |
|---|---|---|
| `8666p-mtk-debug` | `.` | 默认 remote |
| `e260` | `../e260-system` | 声明了但**没有任何 project 使用** |

`default`：`remote=8666p-mtk-debug revision=mce_8666p_common_dev_tag sync-j=4`。

注意：default 虽然给了 tag 名 `mce_8666p_common_dev_tag`，但 **1095 个 project
的 `revision` 属性全部是具体 SHA**（形如 `1a18756e9c00ff8620384f9e…`），
不是 branch/tag 漫游。这意味着**这套 BSP 是可以精确复现的**——前提是拿到
`8666p-mtk-debug` 对应的私有服务器。本任务禁止联网，故无法实际验证拉取。

## 3. 规模与分布

project 总数 **1095**。按 `path` 首段：

| 首段 | 数量 |
|---|---:|
| vendor | 386 |
| external | 329 |
| packages | 91 |
| （空 path，默认取 name） | 59 |
| hardware | 56 |
| prebuilts | 48 |
| frameworks | 35 |
| system | 29 |
| test | 15 |
| tools | 13 |
| device | 12 |
| build | 4 |
| developers | 3 |
| 其它（各 1） | 15 |

按前两段 Top：

| 路径前缀 | 数量 |
|---|---:|
| vendor/mediatek | 372 |
| packages/apps | 66 |
| external/python | 39 |
| hardware/qcom | 27 |
| frameworks/opt | 19 |
| prebuilts/gcc | 16 |
| hardware/intel | 14 |
| packages/providers | 12 |
| vendor/sgmw | 10 |
| test/vts-testcase | 8 |
| device/mediatek | 7 |

> **残留目录警告**：`hardware/qcom`(27)、`hardware/intel`(14)、
> `device/fsl/imx8m/sepolicy` 只是 AOSP/MTK 合并树里的兼容或空壳目录，
> **不代表本机有高通/Intel/NXP i.MX 硬件**。真正的平台是 MT8666P。

59 个空 path 的项目（如 `device/generic/*`、`trusty/*`、`toolchain/*`）
按 repo 规则等同 `path = name`，属于 AOSP 全量树的一部分，未裁剪。

## 4. 定制层（SGMW / PATEO / Xauto / 车机适配）

| 路径 | 归属 | 作用（按名称/上下文推断） |
|---|---|---|
| `vendor/sgmw/common/packages/services/CarPolicyService` | SGMW | **车厂策略服务** ★ |
| `vendor/sgmw/common/packages/services/CarStateService` | SGMW | **车辆状态服务** ★ |
| `vendor/sgmw/common/packages/apps/prebuilt` | SGMW | 预装应用集合 |
| `vendor/sgmw/common/hardware/libhardware` | SGMW | HAL |
| `vendor/sgmw/common/hardware/libhardware/broadcastradio` | SGMW | 收音机 HAL |
| `vendor/sgmw/common/hardware/interfaces/broadcastradio` | SGMW | 收音机 HIDL 接口 |
| `vendor/sgmw/common/device` | SGMW | 设备配置 |
| `vendor/sgmw/common/system` | SGMW | system 层覆盖 |
| `vendor/sgmw/common/proprietary` | SGMW | 闭源库 |
| `vendor/sgmw/common/prebuilts_legacy` | SGMW | 历史预编译 |
| `vendor/sgmw-apps` | SGMW | 应用层 |
| `vendor/sgmw-vendor-apps` | SGMW | 预置第三方应用 |
| `vendor/pateo` | PATEO（博泰，Tier1） | Tier1 定制层 |
| `vendor/xauto` | Xauto | 第三方定制 |
| `device/mediateksample/spm8666p1_64_car` | MTK+车机 | 平台车机适配层 |

`groups` 里带 `sgmw` 的 project 有 2 个（即上面带 ★ 的两个服务很可能就在其中）。

**为什么先读 CarPolicyService / CarStateService**：车厂业务规则（哪些功能在什么
车况下可用）和车辆状态分发（CAN → Android 属性/广播）都在这两层。
HMI 二次开发绕不开它们；改仪表以外的行为应优先从这两个仓库下手。

## 5. copyfile 覆盖（7 条，均为定制痕迹）

| src | dest |
|---|---|
| `device/mediatek/common: addon/vendor/mediatek/proprietary/srcAndroid.bp` | `vendor/mediatek/proprietary/Android.bp` |
| `device/mediatek/common: addon/vendor/mediatek/srcAndroid.mk` | `vendor/mediatek/Android.mk` |
| `vendor/mediatek/proprietary/geniezone/trusty/device/arm/mediatek: build/Makefile` | `vendor/mediatek/proprietary/geniezone/Makefile` |
| `…: build/Android.mk` | `vendor/mediatek/proprietary/geniezone/Android.mk` |
| `build/make: core/root.mk` | `Makefile` |
| `trusty/external/lk: makefile` | `trusty/makefile` |
| `trusty/external/lk: lk_inc.mk` | `trusty/lk_inc.mk` |

`build/make: core/root.mk -> Makefile` 说明**顶层 Makefile 被替换**；
将来真要重编译，这是第一个要核对的地方（AOSP 原生行为不适用）。

`remove-project` 为 0：没有剔除 AOSP 项目，只做覆盖。

## 6. packages/apps（66 个，AOSP 车载 + 原生）

Android 9 的 `packages/apps` 全量，含 `Car/*`（Launcher、Settings、Media、
Dialer、Hvac、SystemUpdater 等）、`Launcher3`、`Settings`、`SystemUI` 等。
这些是**平台自带**，不是车厂 App；车厂 App 在 `vendor/sgmw/common/packages/apps/prebuilt`
与 `vendor/sgmw-apps`。实际安装清单与版本见 P3 的 `docs/APPS.md`（从
`system.img` / `vendor.img` 直接读）。

## 7. 与仪表包的关系（重要）

整车包（TICE）与仪表包（instrument.zip）是**两条独立的升级通道**：

| 项 | 整车包 | 仪表包 |
|---|---|---|
| ECU 名 | `soc` + `mcu` | `ICSystem`（`ICsystem`） |
| 目标版本 | `410S00610BC0140305` / `410S00610BA0140031` | `V1.09` / `V1.06` / `V3.0.14` |
| 负载 | `soc_vr_update.zip`（A/B payload）+ `TICEmcu_*.bin`（S19） | `instrument.zip`（UPDF） |
| 平台 | MT8666P + Android 9 | AMT630HV100 + FreeRTOS/AWTK |

本 manifest 只描述 **soc 侧 Android 系统**，与仪表盘的 AWTK 固件无关。
`update_config.txt` 里 `mcu` 的目标版本 `410S00610BA0140031` 与
`fsl_app.s19` 里明文串 `410S00610BA0140031` 完全一致（见 `docs/PARTITIONS.md` §5）。

## 8. 可复现性天花板

1095 个项目全部钉 SHA，且 `fetch=.` 指向厂商内部 manifest 服务器。
**只要拿到 `8666p-mtk-debug` 私有裸仓库，就能逐字节重建这套 BSP**；
拿不到就只能逆向现成镜像（P3 的路线）。这是二次开发的**硬边界**。
