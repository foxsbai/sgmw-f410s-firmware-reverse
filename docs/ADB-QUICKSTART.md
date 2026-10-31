# 到了车边照着做（速查）

> 完整规划见 `ADB-COLLECTION-PLAN.md`。本页只写你接线后要敲的命令。
> 所有设备命令必须经 `scripts/adb_ro.sh`，不要裸 `adb shell`。

## 0. 连上之前

车机上打开 Wi-Fi ADB（你已知道在哪开）。开完车机会执行
`setprop service.adb.tcp.port 5557` + `restart adbd`，**连接会短暂中断一次**，等 5 秒。

车机 IP 从车机 UI 的网络页看，或者在这里扫：

```bash
seq 1 254 | xargs -P 64 -I{} sh -c \
  'nc -z -G 1 192.168.9.{} 5557 2>/dev/null && echo "OPEN 192.168.9.{}"' | head
```

（把 `192.168.9` 换成车机所在网段。本机当前是 `192.168.9.107`。）

## 1. 连上

```bash
cd ~/个人文件/车机项目/car-reverse
S=~/.codewhale/scripts/car/adb_ro.sh

$S connect <车机IP>:5557
$S devices            # 应看到 <ip>:5557  device
```

首次连接若提示未授权，车机会弹窗，**在车机上点允许**。

## 2. 先确认只读边界生效

```bash
$S shell "getprop ro.build.type"        # 应输出 userdebug
$S shell "id"                            # 看当前 shell 权限
$S shell "getprop service.adb.tcp.port"  # 应输出 5557
```

## 3. 跑采集（分两步，先小后大）

先只跑最高价值的三组，确认整条链通：

```bash
bash scripts/collect_adb.sh --execute --areas A,B,F
```

看 `collected/<时间戳>/` 下是否出文件、`index.tsv` 里的退出码是否全 0。
**这一步跑通了再跑全量**：

```bash
bash scripts/collect_adb.sh --execute
```

脚本默认 dry-run，不加 `--execute` 只打印命令，不会碰设备。

## 4. 跑完之后

```bash
ls collected/*/                    # 确认各组目录
head -5 collected/*/index.tsv      # 退出码
cat collected/*/MANIFEST.md        # 清单
```

把 `collected/` 里最有价值的几项告诉我：
- `F-ota/` —— OTA 链路，直接回答 U-09/U-16/U-17
- `D-vehicle/` —— VHAL property 列表，二次开发的基础
- `A-identity/` —— 确认 userdebug/test-keys 的实际效力

## 出问题就停

- `devices` 看不到设备 → 别自己改属性，告诉我
- 任何命令返回 `REFUSED` → 那是只读策略拦的，**不要绕过**
- 车机变卡、断连、重启迹象 → 立即停

## 边界（做不到的）

- 只能到 Android 侧，**到不了仪表（AMT630HV100/FreeRTOS），也到不了整车 MCU（S32K）**
- 拿不到仪表升级的真实串口日志 —— 要物理接调试口
- 拿不到 CAN 帧语义 —— 要 DBC 文件
