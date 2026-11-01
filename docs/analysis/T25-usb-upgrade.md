# T25: U 盘手动升级仪表（完整流程）

> 依据：用户在车机上实测「升级」页有单独的**仪表升级**选项；
> 代码复核自 `/tmp/jadx_fota`（SGMWFota.apk 反编译）
> **状态：入口、目录结构、文件要求、进度划分均已核实；仪表端安装阶段不可见。**

## 结论

| 问题 | 结论 |
|---|---|
| U 盘结构 | **`U盘根/update/`**，里面放 `update_config.txt` + `upgradeFile` 指定的包（仪表是 `instrument.zip`） |
| 入口 | `ChooseUpdateWayPage` 的 **`meterUpgrade` 按钮** → `parseManifest(usbPath+"/update/", "ICsystem")` |
| `md5.txt` 是否必须 | **仪表升级不需要**（只在 soc/system 路径校验，`OfflineVerifyChain` 对 ICsystem 直接放行） |
| `instrument_versions.txt` 是否必须 | **不需要**（全 APK 无代码引用） |
| 同版本能否重刷 | **能**（`getVersion("ICsystem")` 返回 `"ecuName:unknown"`，比较恒不相等；仪表路径更没有任何版本比较） |
| 传输中断 | 支持**断点续传**（响应带已收偏移；安装标志存 SQLite） |
| 安装阶段（80% 后）中断 | 仪表侧行为不可见 `[推测]` |

## 1. U 盘路径与文件要求（代码证据）

**挂载点**：`com/framework/base/receiver/UsbReceiver.java:106-122`
—— 用 `StorageManager.getVolumeList()` 枚举，筛「state == mounted、路径不含
`emulated`/`sdcard`」，取第一个作为 `usbPath`（如 `/storage/XXXX-XXXX`）。
所以目录必须是 **U 盘根目录下的 `update/`**，不是任意子目录。

**目录与文件名**：

```java
// Constant.java
FILE_MANIFEST      = "/update_config.txt";   // :30
FOLDER_OTA_UNZIP   = "/update/";             // :147
FOLDER_COPY_USB    = "/data/usbfile/";       // :146
APP_SAVE_UPGRADE_FILES = "/otadata/";        // :155
```

**包里必须有什么**：

| 文件 | 是否必需 | 证据 |
|---|---|---|
| `update_config.txt` | **必需** | `parseManifest()` 只读这个；缺失/不可解析 → `refreshUi("scanFail")`（`ChooseUpdateWayPage.java:107-112`） |
| `upgradeFile`（`instrument.zip`） | **必需** | `new File(str + next.upgradeFile).exists()` 不通过就跳过该 ECU（`ChooseUpdateWayPage.java:371/379`） |
| `md5.txt` | 仪表**不需要** | `OfflineVerifyChain.java:45`：`installConfig != "soc" && != INSTALL_CONFIG_SYSTEM` → 直接 `postLifeCycleComplete()` 返回；md5 只在 soc/system 分支校验（`:47-55`） |
| `instrument_versions.txt` | **不需要** | 全 APK 无字符串/代码引用（grep 0 命中） |

> 注意：`md5.txt` 在**整车包**里仍然有意义（soc 的 `soc_vr_update.md5` / mcu 的 `X.bin.md5`），
> 只是**仪表这条路径不读它**。

## 2. 检测与触发条件

`UsbUpdateTips.java`：

```java
// :366  自动检测的三个条件
if (this.usbConnected && this.canCheckUpdate && !isAvmOpen) {
    ...
    // :381  还要：/update/ 存在、不在升级页顶层、没有正在跑的任务
    if (!getTargetFile(path + "/update/") || ChooseUpdateWayPage.isTop ||
        FotaManager.getInstance().isTaskRunning()) return;
    // :387
    parseManifest(path + "/update/", "", consumer);
}
```

- `usbConnected`：`UsbReceiver` 收到挂载广播后置 true（`UsbReceiver.java:85`）。
- `canCheckUpdate`：**App 启动 12 秒后**由定时器置 true（`App.java:289-307`），
  即插盘后最多等约 12 秒才自动检查。
- `isAvmOpen`：全景影像打开时不弹窗。
- **没有 P 档/车速限制**（代码里找不到相关判断）。

自动检测失败或不弹窗时，仍可**手动**进「升级」页，点「仪表升级」按钮。

## 3. UI 入口定位

`ChooseUpdateWayPage.onCreate()` 里三个按钮（`ChooseUpdateWayPage.java:90-126`）：

| 控件 | 监听器 | 行为 |
|---|---|---|
| `systemUpgrade` | `.4` | 在线升级（`systemUpdateScan()`） |
| `displayUpgrade` | `.5` | `parseManifest(usbPath+"/update/", **"display"**)` |
| **`meterUpgrade`** | `.6` | `parseManifest(usbPath+"/update/", **"ICsystem"**)` ← **用户说的"单独仪表升级"** |

`parseManifest(str, flag)` 里用 flag 过滤 `update_config.txt` 的 `ecus`：
**纯仪表包**（配置里只有 `ICsystem`）点哪个按钮都能过；**整车包**（soc+mcu）
只有点"系统升级"才会被选中。这就是 UI 上区分两类包的方式。

## 4. 完整操作流程（用户视角）

| 步 | 操作 | 证据 |
|---|---|---|
| 1 | U 盘根目录建 `update/`，放入 `update_config.txt` + `instrument.zip` | `UsbReceiver.java:106`（根目录）+ `Constant.java:147` |
| 2 | 插入车机 USB | 挂载广播 → `usbConnected=true`（`UsbReceiver.java:85`） |
| 3 | 等待约 12 s，弹窗提示发现升级包；或手动进「升级」页 | `App.java:289` + `UsbUpdateTips.java:366` |
| 4 | 选择「**仪表升级**」 | `ChooseUpdateWayPage.java:118` |
| 5 | 解析配置 → 零件号校验（`checkPartNumber`，见 T16） | `UsbUpdateTips.java:462` |
| 6 | TCP 连接仪表 `192.168.2.100:10003`，0–80% 传输 | T24；`MeterHandler.java:277-286` |
| 7 | 80–100%：仪表自行安装（车机侧是 240 s 假进度条） | `MeterOp.java:75-80`（`FakeTimer(80,100,240000)`） |
| 8 | 成功 → 仪表重启；失败 → 弹错误码 | `MeterOp.onSuccess/onFail` |
| 9 | 验证：仪表版本号或 UI 外观 | `[推测]`（未见校验代码） |

**阶段划分**：`MeterHandler.transferFiles` 的进度是
`j/fileLength * 0.8`（`METER_USB` 模式），`MeterOp.onProgress(100)` 在安装开始时触发；
`onProgress(i==80)` 启动假进度条。所以 **0–80% = 传输，80–100% = 安装** 是代码事实。

## 5. 中断 / 失败 / 重试

### 传输阶段（0–80%）

- TCP 断开：`connect()` 最多重连 3 次（`MeterHandler.java:88-100`），超过则
  `onFail("socket connect fail", 7111)`。
- **断点续传**：重连后 `113/1` 请求写文件，仪表返回「已收偏移」，
  车机从该偏移继续（`MeterHandler.java:137-146`）。
  偏移字段 = 响应 `list[size-2]`。
- **安装标志持久化**：`Recorder.flagMeterInstalling` → `MCache` → `DBCache`（SQLite），
  掉电重启后 `getMeterInstalling()` 为真时直接进安装阶段（`MeterHandler.java:66-72`）。

> 代码疑点（T24 已记录）：`transferFiles` 收到偏移后**没有 `skip(offset)`**，
> 数据仍从文件头读。实际影响取决于仪表是否信任该字段 `[未确定]`。

### 安装阶段（80–100%）

仪表侧行为完全不可见，`[推测]`：仪表重启后如果 `MeterInstalling` 仍为真，
车机会再次发 `116/1/0` 询问安装结果（`requestInstall` 的
`Recorder.getMeterInstalling()` 分支），所以大概率能感知最终结果。

### 重试次数

- 车机侧**没有仪表失败计数上限**：`Constant` 里只有
  `CACHEKEY_MCU_FAIL_COUNT` / `CACHEKEY_DISPLAY_FAIL_COUNT`，没有 meter 的；
  `Recorder.upgradeCount()` 只被 soc 使用。
- 结论：**失败后可以反复重试**，不受次数限制（至少客户端侧如此）。

## 6. 同版本重刷的可行性

```java
// UsbUpdateTips.java:146
String version = VehicleUtils.getVersion(next.ecuName);   // "ICsystem" → "ecuName:unknown"
if (Objects.equals(next.targetVersion, version)) {        // 恒不相等
    versionInfoBean.setSameVersion(true);                 // 永远不会执行
}
```

`VehicleUtils.getVersion` 只实现 `mcu` / `soc` / `ag35`，`ICsystem` 走 default
返回 `"ecuName:unknown"`。

- 因此 **U 盘路径不会因为"版本相同"而拒绝**；
- `MeterHandler`/`MeterOp` 里也**没有任何 version 比较或 rollback 逻辑**（T24 已证）。
- 结论：**同版本、甚至更低版本都可以重刷**（客户端侧）。仪表端是否自行校验 `[未确定]`。

> 这修正了 T24 里"客户端不比较版本"的表述——更准确的说法是：**有比较代码，
> 但对 ICsystem 恒不生效**。

## 7. 与远程 OTA 的区别

| 路径 | 入口 | 模式 | 进度折算 |
|---|---|---|---|
| **U 盘手动** | `ChooseUpdateWayPage` → `MeterOp` | `METER_USB` | ×0.8 |
| 远程 OTA | `MeterAgent`（Carota） | `METER_OTA` | ×0.99 |

两者最终都调用同一个 `MeterHandler` → 同一套 TCP 协议（T24）。

## 未确定

1. **U 盘文件系统要求**：代码只用 `StorageManager` 挂载，未发现 FAT32/exFAT 限制；
   实际以车机挂载为准 `[推测]`。
2. **仪表端安装阶段的行为**（是否校验 MD5、是否允许降级、断电后如何恢复）——
   代码不可见。
3. 传输偏移疑点的实际影响（见 §5）。
4. 实车端到端未验证。

## 附：113/2 传输帧的完整结构（代码实测）

```java
// MeterHandler.transferFiles()
byte[] bArr = new byte[1024000];        // 每包 1,024,000 字节（不是 1 MiB）

payload = byteMergerAll(
    stringTobytesfixZero(fileName),     // 文件名，定长补 0
    intToBytesLittle((int) file.length()),  // 文件总长   u32 LE
    intToBytesLittle(read),                 // 本包长度   u32 LE
    intToBytesLittle((int) offset),         // 当前偏移   u32 LE
    subBytes(bArr, 0, read)                 // 数据本体
);
frame = Head + [113, 2, payload.length 各 u32LE] + payload + Tail;
```

即完整帧：
```
FF 5A FF A5 | 71 00 00 00 | 02 00 00 00 | <len u32LE> | <文件名> | <总长 u32LE>
            | <本包长 u32LE> | <偏移 u32LE> | <数据> | FF A5 FF 5A
```
（113 = 0x71）

**偏移字段的存在**证明了断点续传：仪表按 offset 定位写入。
