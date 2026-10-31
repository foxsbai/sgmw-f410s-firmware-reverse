# 车机 / 仪表盘固件逆向：任务书

> 执行者：VS Code 里的 Claude Code。
> 监督者：Codewhale（只验收，不代做）。
> 本文件是唯一任务来源。**开始前先完整读一遍，再动手。**

## 0. 背景

用户手上有一套车机的 OTA 升级包，想解包、还原文件系统、梳理软硬件架构，
沉淀成一个 GitHub 仓库，作为后续二次开发的基础。

原始素材（**只读，禁止修改、移动、删除**）：

```
/Users/sakura/个人文件/车机项目/
├── TICE_F410S_LV1灵眸智驾(选装)_410S00610BC0140305_26155655-26190884_博泰.zip   2.4G  整车包
├── 仪表盘/update/                     V1.06 仪表盘包（instrument_versions.txt: SW:V1.09，config: V1.06）
├── 仪表盘V1.09/update/                V1.09 仪表盘包（instrument_versions.txt: SW:V1.06，config: V1.06）
└── 仪表盘3.0.14ota版本/update/        V3.0.14 仪表盘包
```

每个 `update/` 目录含：`instrument.zip`、`instrument_versions.txt`、`md5.txt`、`update_config.txt`。

工作目录（所有产物写这里，**不要写到 car-reverse/ 之外**）：

```
/Users/sakura/个人文件/车机项目/car-reverse/
├── PLAN.md            ← 本文件（不要改）
├── PROGRESS.md        ← 你每完成一步就更新它
├── BLOCKED.md         ← 卡住时写这里
├── scripts/           ← 你的解析脚本，要能重复运行
├── docs/              ← 架构文档，最终产物
├── extracted/         ← 解包产物（不进 git，可能几十 GB）
└── logs/              ← 命令输出留档
```

## 1. 硬性约束（违反即停）

1. 原始包只读。解压一律 `-d` 到 `extracted/` 下，禁止原地解压、禁止 `rm` 原始文件。
2. 不要 `sudo`，不要装内核扩展 / FUSE 驱动，不要 `systemctl`。
3. 不要访问 GitHub、不要 `git push`。推送由监督者做。
4. 所有大文件（>5MB）放 `extracted/`，`.gitignore` 必须排除。
5. 单步卡住超过 15 分钟没有新产出 → 写 `BLOCKED.md`（写清：想做什么、试过什么、报什么错、需要什么），然后停下等指令。**不要瞎试。**
6. 不要臆造。每条结论要么有命令输出支撑，要么标 `[推测]`。不确定就写进 `docs/UNKNOWNS.md`。

## 2. 每步结束时更新 PROGRESS.md

固定格式，追加即可：

```
## [P1] 2026-10-31 17:20  status=done|partial|blocked
产物: extracted/instrument/v1_09/...
结论: ...
下一步: ...
```

## 3. 已知情报（已由监督者验证，可直接采信，但请自行复核关键项）

- 整车包 `update/update_config.txt`：ECU 编排为 `soc`（410S00610BC0140305，`soc_vr_update.zip`，15min）+ `mcu`（410S00610BA0140031，`TICEmcu_*.bin`，5min）。`partNumber: ["*","0000"]`。
- 整车包 `update/V4.03.05.xml`：Android `repo` manifest（`.repo/manifest.xml` 同款）。可见 `remote` = `8666p-mtk-debug` / `e260-system`，`default revision = mce_8666p_common_dev_tag`，项目路径含 `device/mediateksample/spm8666p1_64_car`、`kernel-4.4`、`alps/vendor/mediatek/...`，group 含 `sgmw`。→ 强烈指向 **MTK MT8666P + Android + 上汽通用五菱(SGMW) 项目**。请统计全部 project 数量并按路径前缀分组。
- `instrument.zip` 内只有两个文件：`mcuapp.bin`（约 205KB）+ `update.bin`（20MB / 44MB）。
- `update.bin` 头 0x80 字节：
  ```
  0000: 55 50 44 46 03 00 00 00 c0 55 aa 02  "UPDF" ver=3  total=0x02AA55C0=44717504
  0010: bd b4 d1 09 48 56 31 30 34 31 31 53 30 ...
  0020: e7 c2 28 00 42 41 4e 49 00 00 3c 00
  002c: 68 d0 09 00 52 4f 4d 41 00 00 4c 00
  0038: c0 55 5e 02
  ```
  → 疑似条目表：`BANI` @ offset 0x003c0000 size 0x0009d068；`ROMA` @ offset 0x004c0000 size 0x025e55c0（0x4c0000+0x25e55c0 = 0x2aa55c0 = 文件大小，正好收尾）。
  → `HV10411S0` 疑为硬件/型号串；`0xe59ff030` 是合法 ARM 指令（`ldr pc, [pc, #0x30]`），说明块内含 ARM 代码。
- `mcuapp.bin` 头：`00 00 01 10 a8 a5 01 00` → 小端 SP=0x10010000, Reset=0x0001a5a8，典型 **ARM Cortex-M 向量表**。
- 本机工具现状：`unzip` `file` `xxd` `strings` `java` `python3` `git` 有；`7z` `simg2img` `binwalk` `apktool` `jadx` 都没有；python 无 `lz4` / `protobuf`。
- 磁盘余量 326GB，够用。

## 4. 阶段任务

### P0 环境就绪（目标 10 分钟）

1. `git init` 工作区，写 `.gitignore`：
   ```
   extracted/
   logs/
   *.zip
   *.bin
   *.img
   ```
2. 建目录 `scripts docs extracted logs`。
3. 装**最小必要**工具，优先无需 sudo 的方式：
   - `python3 -m pip install --user lz4 protobuf`（解 Android OTA payload 用）
   - `7z`：试 `~/.local/bin/mise use -g p7zip` 或下载 7-Zip 官方 mac 包；装不上就记录，后续用 python 处理
5. 写 `docs/ENVIRONMENT.md`：macOS 版本、python 版本、装了什么、哪些没装上。

**验收**：`ls car-reverse` 有 5 个目录 + `.gitignore`；`docs/ENVIRONMENT.md` 存在。

### P1 仪表盘包解析

1. 三个包分别解到 `extracted/instrument/{v1_06,v1_09,v3_0_14}/`，记录每个 `instrument.zip` 的 md5 与 `md5.txt` 是否一致（**这能解释版本号混乱**）。
2. 对比三个 `update.bin`：大小、UPDF 头字段、条目表。写 `scripts/parse_updf.py`：输入 `.bin`，输出 JSON（magic/version/total/每条 name/offset/size/校验）。
3. 输出 `docs/UPDF-FORMAT.md`：字段表 + 每个条目的偏移/大小 + 你如何验证（例如条目是否重叠、是否覆盖全文件、尾部是否有校验和）。
4. 把条目切开，`file` + `xxd` 识别每个块：文件系统？uImage？ELF？压缩流？
5. `mcuapp.bin`：确认架构（Cortex-M?）、向量表、字符串（`strings | head -50`），判断是裸机 MCU 固件还是 RTOS。写进 `docs/MCU.md`。
6. 仪表盘包里的 `update_config.txt` 三个版本差异（`ICSystem` vs `ICsystem`，`TimeNeeded` vs `timeNeeded`）—— 记录到 `docs/OTA-FLOW.md` 的"实现不一致"小节。

**验收**：`docs/UPDF-FORMAT.md`、`docs/MCU.md` 有实质内容；`scripts/parse_updf.py` 能对三个包跑通。

### P2 整车包解析

1. 只读解 `TICE_*.zip` 到 `extracted/tice/`（内含 2.6G 的 `soc_vr_update.zip`）。
2. 写 `scripts/parse_manifest.py`：解析 `V4.03.05.xml` → CSV（name/path/revision/upstream/groups）。产出 `docs/ANDROID-MANIFEST.md`：
   - project 总数、按 path 首段分组统计
   - 与 AOSP/MTK BSP 的对应关系（哪些是 MTK 平台、哪些是车厂定制 `sgmw`、哪些是 Tier1 定制）
   - 所有 `remove-project` / `copyfile` 覆盖项（这些是定制痕迹）
3. 解 `soc_vr_update.zip`，识别内容：
   - 若是 `payload.bin` → 用 python+protobuf 解 header，列出分区名/大小/操作类型，写 `docs/PARTITIONS.md`
   - 若是一组 `.img` / `super.img` / 稀疏镜像 → 记录每个文件、魔数、是否 sparse
4. 解析 `TICEmcu_*.bin`（199KB）与 `soc_vr_update.md5` 校验。

**验收**：`docs/ANDROID-MANIFEST.md`、`docs/PARTITIONS.md` 成型；`extracted/tice/` 下有真实解出物。

### P3 文件系统与架构还原

对能读的镜像（ext4 优先）做**只读**遍历。不要挂载。可用 python 解析 ext4，或 `7z l`（若装了 p7zip 且支持 ext）。
按能力取舍，产出以下文档，每份都要有"证据来源"（哪个分区/哪个文件）：

- `docs/ARCHITECTURE.md` —— 总览：硬件（MT8666P SoC + MCU + 仪表 IC）、分层（Bootloader/Kernel/Android/HMI App）、关键进程、对外接口（CAN、OTA）
- `docs/FILESYSTEM.md` —— 关键分区顶层结构 + 值得关注的目录（`/system/app`、`/vendor`、`/oem`、`/data`）
- `docs/APPS.md` —— APK 清单：路径、包名、versionName、是否系统应用；重点标出仪表/HMI/OTA 相关
- `docs/SERVICES.md` —— init.rc / .rc 服务、属性、开机自启
- `docs/OTA-FLOW.md` —— 完整升级链路：`update_config.txt` → ECU 分发 → `instrument.zip`/`soc_vr_update.zip` → 烧写/校验；含三个仪表包版本号的矛盾说明
- `docs/UNKNOWNS.md` —— 没解出来的：加密段、私有格式、缺失的 key

**验收**：`ARCHITECTURE.md` 能让一个没接触过这个项目的人看懂"这套车机由什么组成、谁调谁"。

### P4 收尾

1. `README.md`：一句话说明 + 目录导航 + 免责声明（仅用于研究/二次开发，固件版权归原厂）。
2. `docs/INDEX.md`：文档地图 + 每份文档的一句话摘要 + 可信度（已验证/推测）。
3. `git add -A && git commit -m "..."`（**不要 push**）。
4. 更新 `PROGRESS.md` 为 `status=done`，列出所有产物路径。

## 5. 记录要求

- 每条重要命令的输出重定向到 `logs/<阶段>-<命令>.log`。
- 文档里凡是引用固件内容，写明来源路径 + 偏移。
- 中文写文档，代码注释中文，变量名英文。

## 6. 开工

从 P0 开始，按顺序做。每完成一个阶段更新 `PROGRESS.md` 再进下一阶段。
如果某阶段能力不足（工具装不上、格式解不开），**跳过并在 UNKNOWNS.md 记一条**，继续后面的阶段，不要卡死。
