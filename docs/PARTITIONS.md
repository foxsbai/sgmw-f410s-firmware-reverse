# 整车包结构、A/B payload 分区与 MCU 固件

> 来源（只读）：
> `/Users/sakura/个人文件/车机项目/TICE_F410S_LV1灵眸智驾(选装)_410S00610BC0140305_26155655-26190884_博泰.zip`
> 解出物：`extracted/tice/`
> 工具：`scripts/parse_payload.py`、`scripts/extract_payload.py`、`scripts/parse_s19.py`
> 原始输出：`logs/P2-zip-members.log`、`logs/P2-payload.log`、
> `logs/P2-payload-extract.log`、`logs/P2-s19.log`

## 1. 包链

```
TICE_F410S_LV1…博泰.zip                2 620 272 789 B  md5 9a51fe79be8ab1b66a5063d6c553b52d
└─ update/
   ├─ update_config.txt                  645 B   ecu: soc + mcu
   ├─ V4.03.05.xml                   217 861 B   repo manifest（见 ANDROID-MANIFEST.md）
   ├─ soc_vr_update.md5                   52 B   248f7c17…0bf5   ✅ 与实际 zip 一致
   ├─ TICEmcu_F410S_202508061-20250806.bin  199 469 B  实为 ZIP（见 §5）
   ├─ TICEmcu_F410S_202508061-20250806.bin.md5  33 B  de6cd582…6225  ✅ 一致
   └─ soc_vr_update.zip            2 620 012 399 B
      └─ soc_update.zip            2 620 011 900 B
         └─ payload.bin            2 620 000 836 B   A/B OTA payload
```

两层 zip 都是 store 模式（压缩率≈0），解出后大小几乎不变。

## 2. payload.bin 头部（AOSP `CrAU`）

| 偏移 | 值 | 含义 |
|---|---|---|
| 0x00 | `43 72 41 55` (`CrAU`) | 魔数 |
| 0x04 | `2`（u64 BE） | payload major_version |
| 0x0C | 171 377（u64 BE） | DeltaArchiveManifest 长度 |
| 0x14 | 264（u32 BE） | metadata 签名长度 |
| 0x18 | — | manifest 起点，数据区从 `0x29E91`（171 665）开始 |

manifest 解析结果：`block_size=4096`，`minor_version=0`（**full payload**，
不是差分），`max_timestamp=2524636800`，**13 个分区**。
合计 3013 个操作、数据 2 498.5 MB，**恰好占满数据区 100%**（无尾随数据）。

## 3. 分区表

| 分区 | 新大小 | 操作数 | 数据量 | 压缩类型分布 |
|---|---:|---:|---:|---|
| `md1img` | 8 192 | 1 | 1.6 KB | xz×1 |
| `spmfw` | 53 248 | 1 | 7.0 KB | xz×1 |
| `scp` | 667 648 | 1 | 149.3 KB | xz×1 |
| `sspm` | 516 096 | 1 | 477.2 KB | xz×1 |
| `cam_vpu1` | 1 658 880 | 1 | 130.6 KB | xz×1 |
| `cam_vpu2` | 10 846 208 | 6 | 2.2 MB | xz×6 |
| `cam_vpu3` | 143 360 | 1 | 14.9 KB | xz×1 |
| `dtbo` | 57 344 | 1 | 8.4 KB | xz×1 |
| `tee` | 151 552 | 1 | 46.5 KB | xz×1 |
| `lk` | 618 496 | 1 | 230.6 KB | xz×1 |
| `boot` | 20 381 696 | 10 | 16.6 MB | xz×10 |
| `vendor` | 897 581 056 (856 MB) | 428 | 247.6 MB | xz×346、bz2×79、raw×3 |
| `system` | 5 368 709 120 (5 GiB) | 2 560 | 2 231.0 MB | xz×1962、bz2×403、raw×195 |

合计**新镜像约 6.1 GiB**；payload 内只有约 2.5 GB 压缩数据。

各分区含义（按 MTK 平台惯例，**名称与大小来自 manifest，功能标注为 `[推测]`**）：

| 分区 | 内容 `[推测]` |
|---|---|
| `lk` | Little Kernel 引导器（`lk` 字符串在镜像头） |
| `boot` | Linux 内核 + ramdisk（`ANDROID!`，见 §4） |
| `dtbo` | 设备树 overlay（magic `0xd7b7ab1e`） |
| `md1img` | 调制解调器固件（MTK `md1rom`） |
| `spmfw` | SPM（系统电源管理）固件 |
| `scp` | 传感器协处理器固件（TinySys） |
| `sspm` | 安全 SPM 固件（TinySys） |
| `cam_vpu1/2/3` | 相机 VPU 固件 |
| `tee` | TrustZone/TEE（可信执行环境） |
| `vendor` | 厂商分区（ext4，主要是 MTK/SGMW 的 HAL/库/App） |
| `system` | Android 系统分区（ext4，5 GiB） |

未包含：`userdata`、`recovery`、`cache`、`misc` 等——A/B 全量 OTA 只更新
系统侧分区，用户数据不动；没有独立 recovery（Android 9 A/B 用 boot 内 recovery）。

## 4. 校验与镜像重建

`scripts/extract_payload.py` 按 manifest 逐操作写回镜像（REPLACE 原始 / bz2 / xz），
写完后对整个分区做 SHA-256，与 `new_partition_info.hash` 比对：

```
13/13 分区 SHA-256 全部一致 ✅
```

日志：`logs/P2-payload-extract.log`，摘要 `logs/P2-payload-extract.json`。

**这同时验证了三件事**：
1. 分区重建算法正确（包括 extents 分布）；
2. 本包的操作类型编号是可信的；
3. payload 没有截断/损坏。

`boot.img` 头（`ANDROID!`，header_version=1，page_size=2048）：

| 字段 | 值 |
|---|---|
| kernel_size | 12 036 276 |
| kernel_addr | `0x40080000` |
| ramdisk_size | 8 283 695 |
| ramdisk_addr | `0x55000000` |
| tags_addr | `0x54000000` |
| cmdline | `bootopt=64S3,32N2,64N2 buildvariant=userdebug veritykeyid=id:cf904478…` |

其余 MTK 镜像共用魔数 `0x58881688`（小端字节 `88 16 88 58`），
后跟 4 字节大小与 12 字节名称（`lk` / `md1rom` / `spmfw` / `tinysys-scp` /
`tinysys-sspm` / `cam_vpu1` / `attf` 等）。

## 5. 操作类型枚举与 AOSP 的差异（必须记住）

AOSP `update_metadata.proto` 里 `InstallOperation.Type`：
`REPLACE=0, REPLACE_BZ=1, …, REPLACE_XZ=6, ZERO=7, DISCARD=8`。

本包实测：

| 值 | 实测含义 | 证据 |
|---|---|---|
| 0 | 原始数据 | 首字节无任何压缩魔数，长度=extents×4096 |
| 1 | bzip2 | 首字节 `42 5A 68`（`BZh`），解压长度 = extents×4096 |
| 8 | **xz** | 首字节 `FD 37 7A 58 5A`（xz 魔数），解压长度 = extents×4096 |

即**本包的 type=8 是 REPLACE_XZ，而不是 DISCARD**。若按 AOSP 枚举硬套，
会把全部压缩数据误判为"丢弃块"，重建出的镜像全零。
`[推测]` 原因：MTK/PATEO 的打包器用了自有版本的 proto 或改过枚举。

另外：`data_sha256_hash`（字段 8）对**压缩后**数据块校验，实测全部匹配；
`dst_length`（字段 7）本包未填（为 0），不能作为解压长度依据，应以
`dst_extents × block_size` 为准。

## 6. `update_config.txt`（整车包）

```json
"ecuName": "soc"  targetVersion "410S00610BC0140305"  upgradeFile "soc_vr_update.zip"      timeNeeded "15"
"ecuName": "mcu"  targetVersion "410S00610BA0140031"  upgradeFile "TICEmcu_F410S_…bin"     timeNeeded "5"
"partNumber": ["*","0000"]
```

- 与仪表包不同，这里 `timeNeeded` 拼写正常（小写 t），`ecuName` 为 `soc`/`mcu`。
- `targetVersion` 是**零件号**，不是 `V4.03.05` 这种软件版本号。
  文件名 `V4.03.05.xml` 与 targetVersion 之间没有直接映射 `[推测]`：
  前者是 manifest 版本，后者是 ECU 零件号。

## 7. MCU 固件 `TICEmcu_F410S_…bin`

外层虽是 `.bin`，`file` 识别为 **ZIP**（deflate）：

```
fsl_app.s19        654 914 B   Motorola S-record
fsl_app.md5             33 B   c9154928288ed17fb23e9ed1c543eaea ✅ 与 s19 一致
Manifest_SYS.xml       584 B
```

`Manifest_SYS.xml`：

| 字段 | 值 |
|---|---|
| type | `mcu` |
| project / platform | `spm8666p1_64` |
| vendor | `PATEO` |
| version / systemVersionName | `F410S_202508061` |
| systemVersionCode | `250806000000` |
| isfull | 1 |

S19 解析（`scripts/parse_s19.py`）：14 328 行，**校验和全部通过（0 失败）**。

| 项 | 值 |
|---|---|
| 数据区段 | `0x00008000–0x0003FF43`（229 188 B）+ `0x0003FFF8–0x0003FFFF`（8 B） |
| 间隙 | `0x3FF44–0x3FFF7`（180 B） |
| 记录类型 | S1×2048（0x8000–0xFFFF）、S2×12278（0x10000–0x3FFFF） |
| 起始地址（S8） | `0x0003FF2D` |
| 闪存容量 `[推测]` | 256 KB（0x0–0x3FFFF），应用位于 0x8000 之上，低 32 KB 留给 bootloader |

向量表（0x8000 起，小端）：

| 偏移 | 值 | 含义 |
|---|---|---|
| +0x00 | `0x20007000` | 初始 SP（RAM 基址 0x20000000） |
| +0x04 | `0x0003FD4D` | 复位入口（Thumb） |

**这是 NXP/Freescale S32K 类 Cortex-M**：S19 头为 `142_8M_APP.s19`、
工具链输出 `fsl_app`，向量表/地址布局符合。

明文串（`logs/P2-mcu-strings.log`）证明其职责：

```
SGMWV1.0.0 / SGMWV2.0.0
410S00610BA0140031        <- 与 update_config 的 mcu targetVersion 完全一致
F410S_202508061
[CAN]----CAN_Drv_Start / CAN NM / nm sleep / CanNm_NetworkRequest
RTC ALARM WAKEUP!
AP_timeout_reboot / AP_sleep_fail_reboot
--------- F410S MCE MTKV0.5 init finish ... ---------
wlappemq-bdpros.pateo.com.cn    <- 博泰的服务器域名
```

结论：**这块 MCU 负责整车的 CAN 网络管理（CanNm）、休眠/唤醒、AP（Android）
电源与看门狗复位**，与仪表盘的 `mcuapp.bin`（显示模组 MCU，负责 GDC/背光）
是**两个不同的 MCU**。

## 8. 产物清单

```
extracted/tice/update/            外层 update/ 原样
extracted/tice/socvr/             soc_vr_update.zip → soc_update.zip + vrdata/ReadMe.md
extracted/tice/payload/           payload.bin + META-INF/metadata + care_map + compatibility.zip
extracted/tice/images/            13 个重建镜像（sha256 全部通过）
extracted/tice/mcu/               fsl_app.s19 / fsl_app.bin / Manifest_SYS.xml / md5
```

`extracted/` 已被 `.gitignore` 排除，不进仓库。
