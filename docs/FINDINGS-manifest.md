# Android Manifest 分析（监督者独立验证）

> 来源：`update/V4.03.05.xml`（217,861 字节），Codewhale 独立解析。
> 这份文件是整车包里的 build manifest，等同于 `repo init` 用的 `.repo/manifests/*.xml`。

## 1. 平台结论（已确证）

```
remote:  8666p-mtk-debug (fetch=.)
         e260          (fetch=../e260-system)
default: remote=8666p-mtk-debug  revision=mce_8666p_common_dev_tag  sync-j=4
```

- 平台代码名 **spm8666p1**，对应 **MediaTek MT8666P**（MT6771 的车规衍生型号）。
- 证据：manifest 里出现 `device/mediateksample/spm8666p1_64`、`spm8666p1_64_car`、`spm8666p2_64_mce`、`vendor/mediatek/libs/spm8666p1_64_car`，以及 `hardware/spmfw/mt6771`。
- 注意：**全文没有 "mt8666" 字样**，一律写作 `spm8666p1` / `spm8666p2`。搜索时别用 mt8666。

## 2. 定制方（回答"这是谁做的"）

```
vendor/sgmw                SGMW 车厂公共层
vendor/sgmw-apps           SGMW 应用层
vendor/sgmw-vendor-apps    SGMW 预置第三方应用
vendor/sgmw/common/packages/services/CarPolicyService   车厂策略服务 ★
vendor/sgmw/common/packages/services/CarStateService    车厂状态服务 ★
vendor/sgmw/common/hardware/{libhardware,broadcastradio}
vendor/sgmw/common/{system,proprietary,device}
vendor/pateo               博泰（PATEO）—— 本包的 Tier1 供应商
vendor/xauto               Xauto
device/mediateksample/spm8666p1_64_car   平台车机适配层
```

其中 `CarPolicyService` / `CarStateService` 是最值得优先读的两个模块 —— 车厂的业务规则和车辆状态分发都在这里，二次开发绕不开。

## 3. 规模统计

- **project 总数 1095**，全部锁定到具体 **SHA**（无 branch/tag 漫游，可精确复现）。
- 按 path 首段：`vendor` 386、`external` 329、`packages` 91、空路径 59、`hardware` 56、`prebuilts` 48、`frameworks` 35、`system` 29、`device` 12、`build` 4、`kernel-4.4` 1。
- 按第二段 top：`vendor/mediatek` 372、`packages/apps` 66、`external/python` 39、`hardware/qcom` 27、`vendor/sgmw` 10。
- `hardware/qcom`（27）与 `hardware/intel`（14）是 AOSP 通用目录的残留，**不代表本机有高通/Intel 硬件**，别误判。

## 4. copyfile 覆盖（定制痕迹，共 7 条）

```
device/mediatek/common: addon/vendor/mediatek/proprietary/srcAndroid.bp -> vendor/mediatek/proprietary/Android.bp
device/mediatek/common: addon/vendor/mediatek/srcAndroid.mk             -> vendor/mediatek/Android.mk
vendor/mediatek/proprietary/geniezone/trusty/device/arm/mediatek:
    build/Makefile -> vendor/mediatek/proprietary/geniezone/Makefile
    build/Android.mk -> vendor/mediatek/proprietary/geniezone/Android.mk
build/make: core/root.mk -> Makefile
trusty/external/lk: makefile -> trusty/makefile
: lk_inc.mk -> trusty/lk_inc.mk
```

`build/make: core/root.mk -> Makefile` 这条说明顶层 Makefile 被替换过，**编译行为与 AOSP 原生不同**，将来真要重编译时这是第一个要看的地方。

`remove-project`：**0 条**（没有剔除任何 AOSP 项目，只是覆盖）。

## 5. 值得优先扒的 packages/apps（66 个）

manifest 里有大量 MTK 和车厂预置应用，重点候选：
- `vendor/mediatek/proprietary/packages/apps/{EngineerMode,MTKLogger,MTKThermalManager,TripleScreen,CarBTDemo,CarcorderDemo,AVMAdjustDemo}` — 工程模式、日志、环视/行车记录
- `vendor/sgmw/common/packages/apps/prebuilt` — 车厂预置 app 集合
- `packages/apps` 下 66 项是 AOSP 原生（Launcher3、Settings、SystemUI 等）

## 6. 给 P2 的建议

1. 先 `scripts/parse_manifest.py` → 输出 CSV（path, name, revision, upstream, groups），**保留全 1095 条**，别只挑定制项。
2. `docs/ANDROID-MANIFEST.md` 里务必写清：1095 个 project 全部按 SHA 锁定，因此**只要拿到 MTK 的 private remote 就能精确重建这套 BSP** —— 这是二次开发的天花板所在。
3. 单独一节列出 17 个 SGMW/PATEO/Xauto 定制项，并标注 `CarPolicyService` / `CarStateService` 为高优先级阅读目标。
4. 别把 `hardware/qcom`、`hardware/intel`、`device/fsl/imx8m` 当成实际硬件 —— 写清"仅为 manifest 残留/兼容目录"。
