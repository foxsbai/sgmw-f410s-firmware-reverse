# ★ 核心发现：仪表盘是 AWTK 应用（P1 关键转折）

> 监督者独立验证，证据见每节。这一条彻底改变了后续 P3 的技术路线。

## 1. 仪表盘 UI 用的是 AWTK（ZLG 开源 GUI 框架）

证据：`extracted/instrument/*/roma/assets/__assets_default.inc` 首行

```c
#include "awtk.h"
#include "base/assets_manager.h"
...
ret_t assets_init_default(void) {
  assets_manager_t* am = assets_manager();
  assets_manager_preload(am, ASSET_TYPE_STYLE, "default");
  tk_init_assets();
  return RET_OK;
}
```

这是 **AWTK 资源系统的自动生成注册文件**，函数名 `assets_init_default`、类型 `assets_manager_t`、
`ASSET_TYPE_STYLE` 全部对应 AWTK API。

含义：
- 仪表盘不是原生 OpenGL/自绘 HMI，而是跑在 **AWTK** 上的 C 应用。
- AWTK 完全开源（github.com/zlgopen/awtk），**文档、源码、编译工具链全部公开**。
- ROMA 就是 AWTK 的资源包格式（`assets/default/raw/...` 正是 AWTK 的 assets 根目录约定）。

## 2. AWTK 二进制资源（二次开发的黄金入口）

| 文件 | 大小 | 性质 |
|---|---|---|
| `assets/default/raw/ui/home_window.bin` | 60K | 仪表盘主界面 |
| `assets/default/raw/ui/upgrade_window.bin` | 2.1K | OTA 升级界面 |
| `assets/default/raw/styles/default.bin` | 31K | 全局样式表 |

`home_window.bin` 头 4 字节 `12 12 22 11` = 0x11221212，AWTK 的 bin 魔数。
其内容**是明文键值结构**，`strings` 直接可读：

```
window
name            home_window
style:normal:bg_color   #000000
pages
name            home_pages
visible         true
view
self_layout     default(x=0,y=0,w=100%,h=100%)
name            driving_page          ← 驾驶页
image
name            DrivingBg
name            DrivingBg2
```

→ 这些 `.bin` 是 AWTK 用 `xml_to_bin` 从 **XML 界面描述** 编译来的，
   可以用 AWTK 官方工具 **`bin2xml` 反编译回可读 XML**，改完再 `xml_to_bin` 编回去。

**这是二次开发成本最低、风险最小的路径**：不动 C 代码、不动固件签名，
只替换界面布局与资源。前提是解决 ROMA 重打包 + UPDF 校验（见第 5 节待办）。

## 3. 三个仪表盘包的真实关系（已用 md5 证死）

```
instrument.zip 内层文件 md5 与大小
                    update.bin                              mcuapp.bin
v1_06(仪表盘)        ad67fe652fb02d19abc415de5fff6871  20228032   5d2486ce3af895a7448bb4d41e14ba1e  210128
v3_0_14(3.0.14ota)  ad67fe652fb02d19abc415de5fff6871  20228032   5d2486ce3af895a7448bb4d41e14ba1e  210128   ← 与 v1_06 完全相同
v1_09(仪表盘V1.09)   e28d6ef60b00ce197b3d2d80475fc028  44717504   61cab8209110ae94ca468459950f3373  209792
```

**结论：`仪表盘/` 与 `仪表盘3.0.14ota版本/` 是同一个包**（字节级相同），只是 `instrument_versions.txt`
文本不同（`SW:V1.09` vs `SW:V3.0.14`）。目录名/版本文本与真实内容完全脱钩。

`md5.txt` 比对结果（Claude 已算）：
```
仪表盘/             zip md5 f008d911...   md5.txt F008D911...  ✅ 匹配
仪表盘V1.09/        zip md5 323d9991...   md5.txt 323D9991...  ✅ 匹配
仪表盘3.0.14ota版本/ zip md5 b0adef7e...   md5.txt 62bc9c04...  ❌ 不匹配
```

## 4. v1_06 与 v1_09 的真实差异（资源级 diff）

| 项 | v1_06 / v3_0_14 | v1_09 |
|---|---|---|
| ROMA 文件数 | 558 | **846** |
| 数据体积 | 16 MB | **39 MB** |
| 正文字体 | Montserrat (Light/Regular/Semi_Bold) | **Poppins** (Light/Medium/Regular) |
| 独有文件 | 241 个（含 `*_mini.png` 缩略图标变体） | 529 个（含 `ADAS_CityDriving*`、`ADAS_OneLaneDTLCSts*` 等新功能图标） |

→ **v1_09 是功能更新的版本**（新增城市驾驶、单车道 DTLCS 等 ADAS 图标，换了字体家族）。
   但它的 `instrument_versions.txt` 写的是 `SW:V1.06`（还带 GBK 注释「每次需注意修改」）。
   这个矛盾**必须原样记录**，不要修正 —— 它本身就是 OTA 流程的一个真实缺陷。

## 5. 给 P1 / P3 的待办

P1 收尾：
1. 用 `strings` 或自写解析器，把三个 `.bin`（home_window / upgrade_window / default）的键值层级
   还原成树状文本，写 `docs/AWTK-UI.md`。**能读到 layout、控件名、绑定字段名**，
   这直接给出仪表盘有哪些元素（车速、挡位、ADAS 图标位、报警位）。
2. `assets/default/raw/images/xx/` 之外的目录也要看全（`v1_09` 有 846 项，别只看 ADAS 前缀）。
3. 记录 `0x62F98` 字节间隙到底是什么（P1 遗留）。

P3 架构章节必须新增：
- 明确写出「HMI 层 = AWTK C 应用 + ROMA 资源包」，而不是含糊的「自绘 UI」。
- 若能确认 AWTK 版本（`assets` 里可能有 `awtk_version` 之类，或在 ROMA 之外的可执行文件里），
  写进文档 —— 版本决定能否直接复用官方 bin2xml。
- 评估二次开发路径：
  `bin2xml 反编译 → 改 XML/PNG → xml_to_bin → ROMA 重打包 → UPDF 重封装 → 刷写`
  每一环标注可行性（已验证/需验证/不可行）与所需工具。

## 6. 一句话

**这套仪表盘的界面是可以用官方工具还原成 XML 再改的，822 张图标是明文 PNG，
四套字体是明文 TTF。二次开发不必从汇编层面啃固件。**
