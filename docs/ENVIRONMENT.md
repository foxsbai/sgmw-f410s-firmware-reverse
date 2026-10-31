# 环境记录 (P0)

生成时间：2026-10-31

## 主机

| 项 | 值 |
|---|---|
| 操作系统 | macOS 15.8.1 (Darwin 24.6.0) |
| 架构 | x86_64 (Intel Mac) |
| 磁盘余量 | 326GB |

## 运行时

| 工具 | 状态 | 版本/路径 |
|---|---|---|
| python3 | 有 | 3.9.6 (/usr/bin/python3) |
| pip3 | 有 | /usr/bin/pip3 |
| java | 有 | /usr/bin/java |
| git | 有 | /usr/bin/git |
| unzip | 有 | /usr/bin/unzip |
| file / xxd / strings | 有 | /usr/bin/* |

## 已安装

| 工具 | 方式 | 结果 |
|---|---|---|
| lz4 (python) | `python3 -m pip install --user lz4` | 4.4.5 ✅ |
| protobuf (python) | `python3 -m pip install --user protobuf` | 6.33.6 ✅ |
| 7zz (7-Zip) | `mise use -g 7zip` | 26.05 ✅ 路径 `~/.local/share/mise/shims/7zz` |

> 注意：`7zz` 不在非交互 shell 默认 PATH 上，脚本中一律使用绝对路径
> `/Users/sakura/.local/share/mise/shims/7zz`。
> 7-Zip 26.05 支持 ext2/ext3/ext4 只读解析（`Ext` 格式），P3 可用。

## 未安装（记录在案，不阻塞）

| 工具 | 说明 |
|---|---|
| binwalk | 用 python 脚本 + `file`/`xxd` 替代 |
| simg2img | 稀疏镜像若出现，用 python 自行解析 sparse 头（标准格式，易解） |
| apktool / jadx | 需要时再尝试 `pip install androguard` 或 mise 安装；不进 P0 阻塞项 |
| FUSE / 内核扩展 | 按约束不装，不挂载镜像 |

## 验收

- `car-reverse/` 下 5 个目录：`scripts docs extracted logs` + `.git` 数据/工作树 ✅
- `.gitignore` 已排除 `extracted/ logs/ *.zip *.bin *.img` ✅
- `docs/ENVIRONMENT.md` 存在 ✅

## 环境限制（影响后续阶段的风险）

1. **no sudo**：无法安装 FUSE、ext4fuse；ext4 解析只能用 7zz 或纯 python 实现（只读遍历可行）。
2. **python 3.9**：部分新库（如需 3.10+ 语法）不可用；本仓库脚本保持 3.9 兼容。
3. Intel Mac 无硬件加速的 Android 模拟器需求，本任务不需要。
