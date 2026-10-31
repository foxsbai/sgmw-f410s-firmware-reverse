# T11: AWTK 版本确认（U-05）

> 对象：`extracted/instrument/v1_09/update.bin` 主固件块
> 文件偏移 0x40000 起，长度 2,671,335 B（0x28C2E7），文件尾 0x2CC2E7。
> 地址换算：块内偏移 r ↔ vaddr `0x20000000+r` ↔ 文件 `0x40000+r`。
> 方法：本地静态分析（字符串 / 断言 / capstone 反汇编 / 资源格式）。
> **全程未联网，未访问 GitHub。** 上游 tag 比对由用户侧完成。
>
> 标注约定：**[实测]** = 可从镜像或产物直接复核；**[推测]** = 依赖离线版本知识、
> 日期假设或启发式回溯，必须由上游 tag 或往返测试确认。

---

## 结论（先写）

**主推：AWTK 1.8.x（置信度：中低）**
**可交付的明确区间：1.7.x – 1.8.x（置信度：中高）**
**备选：1.7.x（低-中）、2.0.x（低）**
**基本排除：≤ 1.6.x（中高）**
**patch 号（x.y.Z 的 Z）：本地不可判定**，只能由资源生成器输出或往返测试裁决。

关键背景（决定这份报告的性质）：

- [实测] 固件内**没有任何 AWTK 版本串/版本宏**：`TK_VERSION`、`AWTK_VERSION`、
  `awtk_version`、`awtk-<数字>` 全块 0 命中；`1.6.37` 是 libpng、`1.2.8` 是 zlib
  （见 `docs/analysis/logs/T11-buildinfo.txt` §6）。
  → **“精确版本号”不可能从字符串直接读出**，只能靠指纹与上游 tag 比对。
- [实测] 已从断言系统还原出 **2,599 个「函数@行号」断言点**（覆盖 2,196 个函数）、
  **1,133 条去重断言模板**、**118 个「(函数, 实参个数)」组合**、
  **43 条 AWTK 源码 `__FILE__` 路径**（另 2 条 nanovg 头）。
  这是一套**一经与上游 tag 比对即可唯一定版**的指纹；本地缺 tag 源码，所以
  “指纹已就绪，判定未完成”。
- [实测+推测] 指纹形态整体落在 **1.7/1.8 代**：8 参
  `assets_manager_build_asset_filename`、8 参 `line_parser_init(..., line_wrap, word_wrap)`、
  4 参 `widget_get_children_for_layout`、`theme_data` 体系
  （`theme_set_theme_data`、4 参且返回 `style_t*` 的 `theme_find_style`）、
  `native_window_*`、`event_source_manager_*`、`general_factory_*`、
  `mem_allocator_composite/lock`、`style_const/mutable`、`ui_loader_load_default`。
  “这些特性自 1.7/1.8 起”全部是 **[推测]**（离线知识，未对 tag 核实）。
- [推测] 主推 1.8.x 而非 1.7.x 的唯一支点是时序：**AWTK 1.8.0 的发布日 ≤ 2022-11-02**
  （BSP 快照名 `20221102_BSP_AMT630HV100_emmc_HS`）。这条假设可由用户侧一条
  tag 日期命令立即证实/证伪，是本报告**最该先做的一步**（见 §6 D0）。
  若 1.8.0 晚于该日期，则主推立即改为 **1.7.x 最新 tag**。

**工程红线：在「原样往返字节一致」通过之前，不得用任何版本的 `xml_to_bin`
重打包正式 ROMA 资源。** 用错版本不会报错，只会静默丢属性——这正是 U-05 的风险。

**首个验证对象（按 D0 结果二选一）：**
- 若 1.8.0 发布日期 ≤ 2022-11-02 → 先试 **1.8.0**；
- 否则先试 **1.7.x 最新 tag**。
任一条失败后依次尝试同 minor 的最新 patch、另一 minor、最后 2.0.x。

---

## 0. 证据强度分级

| 级别 | 证据 | 本地状态 | 能得出什么 |
|---|---|---|---|
| **A1** | 2,599 个 `__FUNCTION__@__LINE__` 断言点 | [实测] 已还原（`T11-assert-sites.txt`） | 与 tag 源码逐行比对，可**唯一定版**；本地无 tag，尚未判定 |
| **A2** | 118 个 `(函数, 实参个数)` 签名 | [实测] 已解析（`T11-api-signatures.txt`） | 参数个数变化是版本断点，可**唯一定版** |
| **A3** | 43 条 AWTK 源码路径 + 2 条 nanovg 路径 | [实测]（`T11-awtk-srcfiles.txt`） | 文件集合存在性；缺席是弱证据（gc-sections），存在是强证据 |
| **A4** | 版本敏感符号组合 | [实测] 存在性（`T11-version-checkpoints.txt` §3） | 可把区间压到 1.7/1.8 代，**不能单独定 minor** |
| **B1** | 8 参 asset filename / 8 参 line_parser / 4 参 children_for_layout / 5 参 tk_init / 4 参 theme_find_style | [实测] 签名；[推测] 版本归属 | 给出 **1.7.x–1.8.x 区间** |
| **B2** | 1.7/1.8 代模块集合（svg/bsvg、image_g2d、window_manager_default、mem_allocator_composite/lock、general_factory、native_window、event_source_manager、style_const） | [实测] 存在；[推测] 版本归属 | 排除 ≤1.6，支持 1.7+；不能区分 1.7/1.8/2.0 |
| **C1** | BSP 快照名 `20221102`、工程 `HMI_AWTK_SDK`、`VG_DRIVER_FREERTOS_10_4_3` | [实测] 字符串 | 只有**时序上界**：所编 AWTK 不可能晚于该快照日（前提：快照语义）[推测] |
| **C2** | 编译戳 `Aug  1 2025` / `09:08:09`（块 0x284c8c/0x284c98） | [实测] + 反汇编 | 应用 2025-08-01 重建；**不能**说明 AWTK 版本 |
| **C3** | libpng 1.6.37 / zlib 1.2.8 / FreeRTOS 10.4.3 / nanovg 血统 | [实测] | 纯背景，与 AWTK 版本无关 |
| **C4** | Android 侧、94 个 APK 均无 libawtk | [实测] | 证明版本只需在仪表盘固件里定一次 |

**重要结论：本地不存在“单条即可唯一定版”的硬证据。** 能唯一判定的是
A1–A3 这套指纹的**比对结果**；在用户拿 tag 比对之前，任何具体版本号都只能是 [推测]。
`1.8.x` 是当前证据下的最优猜测，不是实测结论。

另有一个必须记录的**方向冲突**：全局版本串扫描方向（buildinfo）据“快照日 2022-11-02
早于 1.8 发布窗口”投 1.7.x；源文件时间线、断言签名、资源格式、nanovg 四个方向
据特性面倾向 1.8.x。两者都不掌握 tag 发布日，因此这不是证据冲突，而是
**同一条未验证假设的两个方向**。D0 一条命令即可消解。

---

## 1. 候选版本、支持证据与反驳

### 1.1 候选总表

| 候选 | 置信度 | 支持证据 | 反驳 / 风险 |
|---|---|---|---|
| **1.8.x（主推）** | 中低 | [实测] 8 参 `assets_manager_build_asset_filename`、8 参 `line_parser_init(word_wrap)`、4 参 `theme_find_style` 返回 `style_t*`、`theme_set_theme_data`、`assets_manager_load_ex/ref_ex`、`style_const/mutable`、`tk_mem_init_stage2`、`ui_loader_load_default` 同时存在；[推测] 这组 API 更像 1.8 代重构；快照日 2022-11-02 可容纳 1.8.0 | 全部“1.8 引入”均为离线知识，未对 tag 核实；若 1.8.0 发布晚于 2022-11-02，则 BSP 只能含 1.7.x；`word_wrap`/`theme_data` 也可能在 1.7 已有 |
| **区间 1.7.x–1.8.x** | 中高 | [实测] 下限特征（fscript、asset_loader 抽象、tkc/、children_layouter_list_view、canvas_offline）+ 1.7/1.8 代重构特征同时成立；[推测] 1.5/1.6 无这组签名与模块 | 不能排除 2.0；区间内 minor 未定；厂商可能自行回移植 |
| **1.7.x（备选）** | 低-中 | [实测] BSP 快照名 20221102；[推测] 若 1.8 发布晚于该日，则 1.7.x 是时序上唯一选择；bsvg/vgcanvas_asset_manager/fscript 等可能在 1.7 已存在 | 8 参 `line_parser_init`（word_wrap）、`assets_manager_load_ex/ref_ex`、`style_const`、`tk_mem_init_stage2` 更像 1.8；若 1.8 发布早于快照日则不成立 |
| **2.0.x（备选）** | 低 | [实测] 固件已存在一组现代 API（theme_data、event_source_manager、general_factory、native_window、mem_allocator_composite/lock），[推测] 这些在 2.0 中必然延续；资源格式未排除 2.0 | 无任何 2.x 独有文件/API 证据；快照日 2022-11 大概率早于 2.0；若 2.0 改了 bin/资源格式，往返测试会直接失败 |
| **≤1.6.x** | 基本排除（中高） | 部分老文件（bitmap/canvas/widget/ui_loader_xml）1.0 就有 | [实测] `fscript.c`（1.6 引入 [推测]）、asset_loader 抽象、8 参签名、`theme_find_style` 4 参形态均不支持；**唯一退路**是厂商把高版本特性回移植进 1.6 树——无法本地排除 |

### 1.2 为什么主推写成“1.8.x + 区间”而不是单点

- 签名能区分 **代**（1.5/1.6 vs 1.7/1.8 vs 2.0），但不能单独区分 **minor**：
  1.7 与 1.8 的差异更多在内部重构与少量 API，必须靠逐行指纹。
- patch（1.8.0 vs 1.8.1 …）通常不改公开签名，**签名法对它无效**；
  只能用资源生成器输出（§6 D5）与往返测试（§6 D6）区分。
- 因此可交付的最强结论是：**“2022-11-02 当日或之前发布的最新 AWTK release，
  且 fingerprint 落在 1.7/1.8 代”**。D0 把“最新 release”变成具体 tag，D1–D4 再把它钉死。

### 1.3 一句话给决策者

> 现在能承诺的是：**不是 1.5/1.6，几乎可以肯定是 1.7.x 或 1.8.x**。
> 按 D0 选中候选 tag（1.8.0 或 1.7.x 最新）做原样往返；失败就换相邻 tag。
> 在往返一致之前，不要动正式资源。

---

## 2. 断言字符串清单（待比对）

### 2.1 机制（这决定了怎么读表）

[实测] 断言宏的展开形态（反汇编 0xa64f4–0xa650c）：

```
mov  r2, #250                 ; __LINE__
ldr  r1, =0x20281e10          ; "try_load_image"  ← __FUNCTION__，不是 __FILE__
ldr  r0, =0x2024b318          ; "%s:%d condition(...) failed!"
blx  0x4fdf8                  ; func_assert
```

因此：

- `%s:%d` 的 `%s` 是**断言所在函数**（外层函数），`%d` 是**该函数内的行号**；
- `condition(...)` 里出现的是**被调用函数**及其源级实参；
- 所以“函数@行号”用于定位**上游源码位置**，“实参个数”用于判定**被调 API 的签名**。
  两者要分开比对（例如 `try_load_image@250` 的断言，校验的是
  `assets_manager_build_asset_filename` 的 8 参形态）。
- [实测] 串表中另有 43 条 Windows 绝对源路径（`__FILE__` 形态），它们与
  断言宏的 `__FUNCTION__` 是**两套独立机制**；前者用于 D2 的文件存在性比对，
  后者用于 D3 的行号指纹。不要混用。

覆盖度：3,252 个 `func_assert` 调用中 2,599 个可还原（约 80%），其余为无行号或
宏变体；行号由启发式回溯得到，**个别可能因编译布局偏移，比对时以模板原文为准、
行号为辅**（[实测] 覆盖度；[推测] 个别行号）。

### 2.2 关键断言（每条可独立判定）

> 完整清单：`T11-api-signatures.txt`（118 个签名）、`T11-assert-sites.txt`
> （2,599 点）、`T11-assertions.txt`（1,422 条原文）、`T11-assert-uniq.txt`（1,133 条去重）。
> 下表只列版本区分度最高的条目。“所属函数@行号”= 断言宏所在函数；中列“实参”= 被调函数。

| # | 被调函数 | 实参 | 所属函数@行号 | 固件原文（condition 内） | 比对要点 |
|---|---|---|---|---|---|
| 1 | `assets_manager_build_asset_filename` | 8 | `try_load_image@250` | `assets_manager_build_asset_filename(am, path, MAX_PATH, theme, ratio, subpath, name, extname) == RET_OK` | 8 参；顺序 theme,ratio,subpath,name,extname |
| 2 | 同上 | 8 | `try_load_assets@306` | `assets_manager_build_asset_filename(am, path, MAX_PATH, theme, FALSE, subpath, name, extname) == RET_OK` | 同上，ratio 传 `FALSE` |
| 3 | `build_asset_filename_one_theme` | 8 | `build_asset_filename_default@169` | `build_asset_filename_one_theme(path, size, res_root, theme, ratio, subpath, name, extname) == RET_OK` | 8 参；证明不是 6 参旧形态 |
| 4 | `build_asset_dir_one_theme` | 6 | `build_asset_filename_one_theme@134` | `build_asset_dir_one_theme(path, size, res_root, theme, ratio, subpath) == RET_OK` | 6 参 |
| 5 | `am->custom_build_asset_dir`（函数指针） | 6 | `build_asset_filename_custom@153` | `am->custom_build_asset_dir(am->custom_build_asset_dir_ctx, path, size, theme, ratio, subpath) == RET_OK` | 回调签名 6 参、首参 ctx；另有 153–156 四条 tk_str_append |
| 6 | `line_parser_init` | 8 | `label_paint_text@88` | `line_parser_init(&p, c, widget->text.str, widget->text.size, c->font_size, r.w, label->line_wrap, label->word_wrap) == RET_OK` | **关键：第 7/8 参 line_wrap/word_wrap** |
| 7 | `line_parser_init` | 8 | `label_auto_adjust_size_impl@64` | `line_parser_init(&p, c, widget->text.str, widget->text.size, c->font_size, w, label->line_wrap, label->word_wrap) == RET_OK` | 同 8 参；宽度参数不同 |
| 8 | `line_parser_init` | 8 | `line_parser_init@75` | `parser != NULL && str != NULL && size > 0` | 函数自身断言行 |
| 9 | `line_parser_init` | 8 | `line_parser_init@76` | `font_size > 0` | 函数自身断言行 |
| 10 | `widget_get_children_for_layout` | 4 | `widget_get_children_for_layout@188` | `widget_get_children_for_layout(widget, &children_for_layout, layout->keep_disable, layout->keep_invisible) == RET_OK` | 4 参；后两参语义 |
| 11 | 同上 | 4 | `children_layouter_default_layout@260` | 同上（`layout->keep_disable, layout->keep_invisible`） | 4 参在默认 layouter 中复现 |
| 12 | 同上 | 4 | `children_layouter_list_view_*@421/477` | `widget_get_children_for_layout(widget, &children_for_layout, l->keep_disable, l->keep_invisible) == RET_OK` | 4 参在 list_view layouter 中复现 |
| 13 | `widget_get_window_theme` | 3 | `widget_is_style_exist@399` | `widget_get_window_theme(widget, &win_theme, &default_theme) == RET_OK` | 3 参：widget + 两个出参 |
| 14 | 同上 | 3 | `widget_get_const_style_data_for_state_impl@44` | 同上 | 复现 |
| 15 | `native_window_get_info` | 2 | `native_window_get_info@108/109` | `win != NULL && win->vt != NULL` / `win->vt->get_info != NULL && info != NULL`；调用形态 `native_window_get_info(wm->native_window, &ainfo)` | 2 参：native_window + info 出参 |
| 16 | `theme_set_theme_data` | 2 | `theme_set_theme_data@151/155` | `theme != NULL` / `data != NULL` | 2 参由反汇编确认（`(theme, data)`） |
| 17 | `theme_find_style` | 4 | `theme_find_style@114/121` | `theme != NULL` / `theme->data != NULL` | **4 参、返回 `style_t*`** 由反汇编确认（旧形态疑为 5 参出参 [推测]） |
| 18 | `event_source_manager_prepare` | 1 | `event_source_manager_prepare@46` | `manager != NULL && manager->dispatch != NULL` | 1 参 |
| 19 | `general_factory_register_table` | 2 | `general_factory_register_table@138` | `factory != NULL && table != NULL` | 2 参 |
| 20 | `mem_allocator_composite_init_va` | 1 | `mem_allocator_composite_init_va@195` | `composite != NULL` | 1 参（va 版本） |
| 21 | `tk_mem_init_stage2` | 0 | `tk_mem_init_stage2@113` | `s_allocator != NULL` | 0 参；两段式内存初始化 |
| 22 | `asset_info_get_formatted_name` | 1 | `asset_info_get_formatted_name@28` | `name != NULL` | 1 参 |
| 23 | `assets_manager_load_ex` | 1 | `assets_manager_load_ex@541` | `am != NULL && name != NULL` | 1 参 |
| 24 | `assets_manager_ref_ex` | 1 | `assets_manager_ref_ex@698` | `am != NULL && name != NULL` | 1 参 |
| 25 | `font_manager_set_assets_manager` | 2 | `font_manager_set_assets_manager@86` | `fm != NULL`；调用 `font_manager_set_assets_manager(font_manager(), assets_manager())` | 2 参 |
| 26 | `widget_exec_code` | 2 | `widget_exec_code@1867` | `obj != NULL && code != NULL` | 2 参；`widget_exec_code` 行号 1867 是强指纹 |
| 27 | `bsvg_init` | 3 | `bsvg_init@25/27` | `svg != NULL && data != NULL && size > BSVG_MIN_SIZE` / `svg->header->magic == BSVG_MAGIC` | 3 参；bsvg 子系统 |
| 28 | `gradient_init` | 1 | `gradient_init@29` | `gradient != NULL` | 1 参 |
| 29 | `ui_loader_load_default` | — | `ui_loader_load_default@33/34/35/36/43/46/48/50/56` | `loader != NULL && data != NULL && b != NULL`、`rbuffer_init(&rbuffer, data, size) != NULL`、`rbuffer_read_uint32(&rbuffer, &magic) == RET_OK`、**`magic == UI_DATA_MAGIC`**、`rbuffer_read_binary(&rbuffer, &desc, sizeof(desc)) == RET_OK`、`rbuffer_read_string(&rbuffer, &key/&value) == RET_OK`、`rbuffer_peek_uint8(&rbuffer, &widget_end_mark) == RET_OK` | 二进制 UI 加载器**不叫** `ui_loader_bin`；9 条断言密集出现是强指纹 |
| 30 | `widget_animator_init` | 5 | （模板 0x24c630） | `widget_animator_init(animator, widget, duration, delay, easing_get(easing)) == RET_OK` | 5 参；嵌套调用 `easing_get` |
| 31 | `widget_animator_create` | 2 | （模板 0x252594） | `widget_animator_create(widget, params) != NULL` | 2 参 |
| 32 | `tk_init` | 5 | （反汇编，无模板） | 序言 `movs r4-r7, r0-r3` + `ldr r2, [sp,#0x18]`；内部调 `system_info_init(app_type, app_name, app_root)` | 5 参：w,h,app_type,app_name,app_root |

补充（[实测]）：

- 非 `condition` 风格的 fscript 断言 16 条，如 `args->size == 1 not satisfied.`、
  `org != NULL && replace != NULL && replace_with != NULL not satisfied.`、
  `%s:%d %s -- assertion failed`（块 0x255184–0x27427c 一带）。
  → 证明 **FScript 表达式引擎被完整编译进固件**，其源码路径 `src/tkc/fscript.c` 也在串表中。
- `path_build` 是可变参函数，观察到 5/8/9 个实参（`path_build(path, MAX_PATH, fb->cwd, dir, NULL)`、
  `..., ASSETS_DIR, theme, RAW_DIR, subpath, NULL)`、`... subpath, ratio, NULL)`）。
  **实参个数本身不是版本判据**，判据是 theme/ratio/subpath 的相对顺序。

---

## 3. 特殊 API 存在性

### 3.1 实测存在（字符串 + 调用点 + 反汇编三重证据）

| API | 形状（实测） | 入口 vaddr | 说明 / 版本含义 |
|---|---|---|---|
| `theme_set_theme_data` | `(theme, data)` 2 参 | 0x2017b17c | theme_data 体系；先判 `theme` 再判 `data`，返回 `RET_BAD_PARAMS(0x10)` |
| `theme_find_style` | `(theme, widget_type, name, state)` 4 参，返回 `style_t*` | 0x2017af90 | **不是**旧的 5 参出参形态 [推测]；尾部返回 `[theme->data]+offset` 指针 |
| `widget_get_window_theme` | `(widget, &win_theme, &default_theme)` 3 参 | 0x2014f390 | 内部用属性名 `theme_obj` / `default_theme_obj`（0x2014f3b0/0x2014f3d4） |
| `assets_manager_build_asset_filename` | 8 参（4 寄存器 + 4 栈） | 0x200a6308 | `(am, path, size, theme, ratio, subpath, name, extname)`；被调函数 push 10 寄存器 + `sub sp,#0x18`，从 `[sp,#0x40..0x4c]` 读 4 栈参 |
| `assets_manager_set_theme` | `(am, theme)` 2 参 | 0x200a729c | 调用点传 `"default"` |
| `tk_init` | 5 参 | 0x2016654c | `(w,h,app_type,app_name,app_root)`；内部 `system_info_init(app_type, app_name, app_root)` |
| `theme_set` / `image_manager_set` / `locale_info_set` | 各 1 参（全局 setter） | 0x2017b208 / 0x200aa3f4 / 0x20107ae0 | 取代旧式 `*_set_theme` / `set_res_root` 命名 |
| `event_source_manager_prepare` / `_default_create` | 1 参 / 0 参 | — | event source 抽象层 |
| `general_factory_register_table` | 2 参 | — | 通用工厂 |
| `mem_allocator_composite_init_va` / `mem_allocator_lock_init` | 1 参 / — | — | 组合式内存分配器 + 锁 |
| `tk_mem_init_stage2` | 0 参 | — | 两段式内存初始化 |
| `style_const_create` / `style_mutable_create` | — | — | style_const / style_mutable 体系 |
| `native_window_create` / `native_window_get_info` | 2 参（get_info） | — | 原生窗口抽象 |
| `assets_manager_load_ex` / `ref_ex` | 各 1 参 | — | 带 ex 的资源 API |
| `asset_info_get_formatted_name` | 1 参 | — | 资源名格式化（对应 `[warn] asset name max length ...` 串） |
| `widget_exec_code` | 2 参 | — | 表达式执行入口 |
| `bsvg_init` / `svg_image_create` / `svg_image_load_bsvg` | 3 参（init） | — | 二进制 SVG 子系统 |
| `gradient_init` | 1 参 | — | 渐变 |
| `vgcanvas_asset_manager_create` | 0 参 | — | VGCanvas 资源管理 |
| `widget_get_children_for_layout` | 4 参 | — | layouter 子控件收集 |
| `ui_loader_load_default` / `ui_loader_load` / `ui_loader_load_xml` | — | 0x201c2bb8 / 0x201c117c / 0x201c3798 | 默认二进制 loader 内含 `magic == UI_DATA_MAGIC` |

### 3.2 实测“未链接”（只能算弱证据）

| 名字 | 命中 | 判定 |
|---|---|---|
| `ui_loader_bin` | 0 | **强证据**：本版本二进制 UI 入口叫 `ui_loader_load_default`，且由它校验 `UI_DATA_MAGIC`；旧版若叫 `ui_loader_bin` 则不符 |
| `widget_set_theme` | 0 | 弱：可能被 `--gc-sections` 回收，也可能被 `theme_set` 取代 |
| `assets_manager_set_res_root` | 0 | 弱，同上 |
| `image_manager_set_theme` | 0 | 弱，同上（有全局 `image_manager_set`） |
| `ui_loader_json` | 0 | 弱；`ui_loader_load_xml` 存在 |
| `tk_run` | 0 | 弱；`main_loop_run/init` 存在 |

> [实测] 构建使用 `-ffunction-sections/--gc-sections` 形态（未引用函数整体消失），
> 所以**“不存在”不能证明源码没有**；本报告中只有 `ui_loader_bin` 的缺席可作强判据，
> 因为它的职责已被一个带 magic 断言的具名函数承担。

### 3.3 版本含义（均 [推测]）

- `theme_find_style` 从“5 参出参 + ret_t”变为“4 参返回 `style_t*`”是**可判定断点**；
- `tk_init` 从 `(w,h)` 变为 `(w,h,app_type,app_name,app_root)` 是**可判定断点**；
- `assets_manager_build_asset_filename` 的 8 参形态是**可判定断点**；
- `ui_loader_load_default` 取代 `ui_loader_bin` 是**可判定断点**；
- 这些断点落在哪个 tag，就是版本答案。本地无法判读，必须由用户比对。

---

## 4. 资源格式特征

### 4.1 UI `.bin`（[实测]）

- 样本：10/10（v1_09 2 个 + v1_06/v3_0_14 各 4 个）magic = `0x11221212`。
- 头部：magic 之后**没有版本字段/长度字段**，直接是控件记录：
  `type[32]` + 4×s32 几何 + 属性 key/value（NUL 结尾）+ 单字节 `0x00` 子表终止，
  顶层到文件尾；解析消耗恰好等于文件长度。
- 控件类型只有 7 种：`window/view/image/image_animation/label/pages/progress_bar`。
- v1_06 与 v3_0_14 的 4 个 UI `.bin` md5 完全相同；v1_09 是另一代 UI
  （`home_window.bin` 61,106 B，控件 386 个；v1_06 为 `home` 304 个）。
- [实测] 固件内含与格式一一对应的 loader 断言：
  `magic == UI_DATA_MAGIC`、`rbuffer_read_binary(&rbuffer, &desc, sizeof(desc))`、
  `read_string(key/value)`、`peek_uint8(widget_end_mark)`。
  → `.bin` 由官方/定制 `ui_loader_load_default` 读取，格式可自写解析器完整还原。

### 4.2 `styles/default.bin`（[实测]）

- 三版字节相同，md5 `a1f8ec57d78b6ae0fcaddb4be10a46ac`。
- 16B 头 `{magic 0xFAFBFCFD, 0, record_count=188, data_offset=0x497C}`；
  0x10/0x30 为 32B 的 `state='normal'` / `style='default'`；
  0x50 起每条 100B（`type[32] + u32 off + state[32] + style[32]`），187 条至 0x495C；
  数据区 0x497C–0x7D9C 共 188 条记录：
  `u32 prop_count + {u8 type, u8 key_len, u16 value_len, key, value}`。
- 记录 type 实测三种：`0x06 ×75`、`0x07 ×484`、`0x0E ×70`；
  旧脚本注释“恒为 0x07”**已修正**。
- [推测] type 语义对应 AWTK `value_type_t`：0x06=INT32、0x07=UINT32(color)、
  0x0E=WSTRING（wstr 内部 UTF-8，故呈 NUL 结尾 ASCII）。
- 条目覆盖 **50 个控件类**（含 `rich_text`、`svg`、`overlay`、`hscroll_label`、
  `slide_menu`、`slide_view`、`slide_indicator_arc`、`text_selector`、`line_number`、
  `mledit`、`candidates`、`system_bar_bottom`、`combo_box_ex`、`dragger`、
  `calibration_win`、`color_component`、`progress_circle`、`gif` 等），
  19 个状态名、13 个样式名；尾部有 32B `window` 类型槽，
  且 @0x497C 的全局默认记录（normal/default，#F4F4F4/#444444）未被任何 entry 引用。

### 4.3 `assets/__assets_default.inc`（[实测]）

- 649 B、CRLF、29 行；三版字节相同，md5 `6d8a7054bb3f085daeceaf42d27b52e9`。
- 宏仅 `WITH_FS_RES` / `WITH_STB_IMAGE` / `WITH_VGCANVAS` / `WITH_TRUETYPE_FONT`；
  函数 `assets_init_default` / `assets_manager` / `assets_manager_preload` / `tk_init_assets`；
  `WITH_FS_RES` 分支只调 `assets_manager_preload(am, ASSET_TYPE_STYLE, "default")`，
  图片/字体块为空 → FS 资源模式，只预载 STYLE。

### 4.4 格式对版本的约束力（诚实的边界）

- [推测] 这些格式**不是版本唯一指纹**：同一 minor 内生成器输出通常稳定，
  1.7/1.8/2.0 的格式差异未知。但它们是**往返测试的判据**：
  用某 tag 的工具重生成 `default.bin`，若不等于设备上的 31K 文件，该 tag 即可疑。
- [推测] `rich_text`/`svg` 若确为 1.8 引入，则 50 类清单指 1.8.x；
  若 1.7 已有，则格式对 1.7/1.8 不区分。
- [实测] `ui_loader_bin.c` / `ui_loader_default.c` 的 `__FILE__` 路径字符串在固件中计数为 0，
  **不能**用文件名存在性排除 tag（与 §3.2 的 `ui_loader_load_default` 函数名区分开）。

---

## 5. nanovg 交叉验证

[实测] 结论：**nanovg 方向不能用于 AWTK 定版，只能定血统与后端。**

- nanovg 使用独立源码树 `E:\proj\HMI\SW\HMI_AWTK_SDK\nanovg\`，
  块内只有 `stb_truetype.h`（0x230084）、`fontstash.h`（0x230260）两条路径；
  **无** `nanovg.c/h`、`fontstash.c`。AWTK 侧只有厂商适配层
  `3rd/xm/src/vgcanvas_nanovg_vg.c`（0x24980c），上游 `src/blend/vgcanvas_nanovg.c` 未出现。
- fontstash 被深度改造为 OpenVG VGPath 字形缓存
  （`fonsAddFont_use_ttf_file_cache`、`glyf_cache`、`vgCreateFont`、`path_valid`、`ref_count`），
  **不能套上游 fontstash 版本号**。
- nanovg 保留 memononen 血统（`nvgCreateInternal`、`nvg__appendCommands`、`createVgPath`），
  有 8 处 `nvgXXX NAN` 入参保护；GL/GLES 后端符号 0 命中（只有 OpenVG）。
- 块内无任何 `NVG_VERSION` / `FONS_VERSION` / `STBTT_VERSION` / AWTK 版本串。
- stb_truetype 断言未关闭：11 条断言、CFF 支持证据（`stbtt__cff_*`、`!info->cff.size`），
  [推测] 基线 ≥ 上游 v1.10/v1.11；可作为**独立**的 stb_truetype tag 比对项，
  但与 AWTK 版本无因果关系（AWTK 各版本打包的 stb 版本可能不同）。
- 交叉证据价值：E: 树（nanovg/OpenVG）与 F: 树（AWTK）是**两套独立构建树**，
  说明厂商把 backend 与 AWTK 分开维护；**不要用 E: 树的任何日期/版本推断 AWTK**。

---

## 6. 如何最终确认（tag 比对 + 往返测试）

### 6.0 总原则

版本判定分两阶段：

1. **静态判定**（D0–D4）：用户拿 GitHub 各 tag 源码，逐条核对签名、文件、行号、符号。
   命中全部条目且无冲突的 tag = 版本候选。
2. **动态裁决**（D5–D6）：用该 tag 的工具做资源重生成与**原样往返字节一致**测试。
   只有动态通过，才允许用它改正式资源。

### 6.1 D0：先查 tag 日期（10 秒，优先级最高）

```
git -C awtk for-each-ref --sort=creatordate \
  --format='%(refname:short) %(creatordate:short)' refs/tags | tail -40
```

- **判据：** 取“发布日期 ≤ 2022-11-02 的最新 tag”。BSP 快照不可能包含
  晚于快照日发布的 AWTK（前提：`20221102_BSP...` 确为冻结日，[推测]）。
- 若该 tag 是 1.8.x → 主推成立；若是 1.7.x → 主推改为 1.7.x（本报告的 1.8 主推作废，
  但区间结论不变）。
- 若 1.8.0 恰好是 2022-11 月初发布，仍以签名比对（D1–D4）为准，不靠日期硬猜。

### 6.2 D1：签名比对（每条可独立判定）

在候选 tag 源码中 grep 函数定义，核对**形参个数与顺序**。
下表“在 tag 中查什么”的文件名只是**检索起点**（按上游常见布局），
以 `git grep -n <函数名> <tag> -- src` 的实际命中为准：

| 条目 | 固件期望值 | 在 tag 中查什么 | 通过条件 |
|---|---|---|---|
| `assets_manager_build_asset_filename` | 8 参：`am,path,size,theme,ratio,subpath,name,extname` | `src/base/assets_manager.c` | 形参 8 个且顺序一致 |
| `build_asset_filename_one_theme` | 8 参 | 同上 | 形参 8 个 |
| `build_asset_dir_one_theme` | 6 参 | 同上 | 形参 6 个 |
| `custom_build_asset_dir`（回调 typedef） | 6 参（首参 ctx） | `src/base/assets_manager.h` | 回调 6 参 |
| `line_parser_init` | 8 参，末两参 `line_wrap, word_wrap` | `src/base/line_parser.c/.h` | 有 `word_wrap` 形参 |
| `widget_get_children_for_layout` | 4 参：`widget, result, keep_disable, keep_invisible` | `src/base/widget.c` | 4 参 |
| `widget_get_window_theme` | 3 参 | `src/base/widget.c` | 3 参 |
| `theme_find_style` | 4 参，返回 `style_t*` | `src/base/theme.c` | 返回类型为 `style_t*`，无第 5 个出参 |
| `theme_set_theme_data` | 2 参 | `src/base/theme.c` | `(theme, data)` |
| `tk_init` | 5 参：`w,h,app_type,app_name,app_root` | `src/awtk_global.c` / `src/awtk.h` | 5 参且含 app_* |
| `native_window_get_info` | 2 参 | `src/base/native_window.c` | 2 参 |
| `widget_animator_init` | 5 参 | `src/base/widget_animator.c` | 5 参 |
| `widget_animator_create` | 2 参 | 同 | 2 参 |
| `clip_board_get_data` | 4 参 | `src/clip_board/` | 4 参 |
| `darray_init` | 4 参 | `src/tkc/darray.c` | 4 参 |
| `font_manager_set_assets_manager` | 2 参 | `src/base/font_manager.c` | 2 参 |
| `event_source_manager_prepare` | 1 参 | `src/base/event_source_manager.c` | 1 参 |
| `general_factory_register_table` | 2 参 | `src/tkc/general_factory.h` | 2 参 |
| `mem_allocator_composite_init_va` | 1 参 | `src/tkc/mem_allocator_composite.c` | 1 参 |
| `tk_mem_init_stage2` | 0 参 | `src/tkc/mem.c` | 存在且 0 参 |
| `asset_info_get_formatted_name` | 1 参 | `src/base/asset_info.c` | 1 参 |
| `bsvg_init` | 3 参 | `src/svg/bsvg.c` | 3 参 |
| `gradient_init` | 1 参 | `src/base/gradient.c` | 1 参 |
| `widget_exec_code` | 2 参 | `src/base/widget.c` | 2 参 |

**通过条件：全部条目一致，任一不符即淘汰该 tag。**

### 6.3 D2：源文件存在性

```
git -C awtk ls-tree -r --name-only <tag> -- src 3rd > /tmp/<tag>.files
# 与本目录 T11-awtk-srcfiles.txt（45 条，去掉 nanovg/ 两条）求差集
```

- 必须存在（强正面证据）：`src/tkc/fscript.c`、`src/base/asset_loader_default.c`、
  `src/base/canvas_offline.inc`、`src/svg/{bsvg_draw,svg_path,svg_shape}.c`、
  `src/blend/image_g2d.c`、`src/window_manager/window_manager_default.c`、
  `src/window_animators/window_animator_common.c`、
  `src/ext_widgets/scroll_view/children_layouter_list_view.c`、
  `src/tkc/{general_factory.h,mem_allocator_composite.h,mem_allocator_lock.h}`、
  `src/ui_loader/ui_loader_xml.c`、`src/ext_widgets/{file_browser/file_browser.c,keyboard/candidates.c,mledit/mledit.c}`。
- 不要求上游存在（厂商私有）：`3rd/xm/src/vgcanvas_nanovg_vg.c`、
  `nanovg/stb_truetype.h`、`nanovg/fontstash.h`。
- **注意：缺席是弱证据**（`--gc-sections` 会删 `__FILE__`），不要用“固件里没有
  `ui_loader_bin.c`”去否定 tag。存在才是有力证据。

### 6.4 D3：函数@行号指纹

- 在 tag 中打开对应源文件，检查**同一模板原文**是否出现在**同一行附近**。
- 优先看高区分度条目（全部 [实测]，行号来自启发式，偏差以模板匹配为准）：
  `try_load_image@250/254`、`try_load_assets@306`、`assets_manager_build_asset_filename@191`、
  `build_asset_filename_custom@153–156`、`build_asset_filename_default@169`、
  `build_asset_filename_one_theme@134–140`、`line_parser_init@75/76`、
  `label_paint_text@85/88`、`children_layouter_default_layout@250/260/296/342/374`、
  `widget_get_children_for_layout@188`、`widget_is_style_exist@96/399`、
  `native_window_get_info@108/109`、`theme_set_theme_data@151/155`、
  `theme_find_style@114/121`、`theme_destroy@181`、`event_source_manager_prepare@46`、
  `general_factory_register_table@138`、`mem_allocator_composite_init_va@195`、
  `tk_mem_init_stage2@113`、`asset_info_get_formatted_name@28`、
  `assets_manager_load_ex@541`、`assets_manager_ref_ex@698`、
  `font_manager_set_assets_manager@86`、`widget_exec_code@1867`。
- **通过条件：** 模板原文逐字一致（可容忍行号 ±几行的版本漂移，但模板一致是硬条件）。
  行号大面积偏移而模板一致 → 可能是相邻 patch；模板也不一致 → 不是该 tag。

### 6.5 D4：符号存在性

在 tag 源码/头文件中 grep 下列名字（不是 nm 二进制）：

```
theme_set_theme_data theme_find_style theme_default_create
widget_get_window_theme
event_source_manager_prepare event_source_manager_default_create
general_factory_register_table general_factory_find
mem_allocator_composite_init_va mem_allocator_lock_init tk_mem_init_stage2
style_const_create style_mutable_create
native_window_create native_window_get_info
assets_manager_load_ex assets_manager_ref_ex asset_info_get_formatted_name
font_manager_set_assets_manager widget_exec_code
bsvg_init gradient_init vgcanvas_asset_manager_create
ui_loader_load_default
```

- **通过条件：** 全部存在，且不存在“旧形态”符号（如 5 参 `theme_find_style`、
  旧式 `widget_set_theme`），即该 tag 与该指纹代际一致。
- 若某符号只在该 tag 之后的版本出现 → 该 tag 太老；反之若某符号在该 tag 已删除 → 太新。

### 6.6 D5：资源生成器比对（区分 patch 的关键）

- 用 tag 的 `default.xml` + 样式生成器（`style_gen` 或等价工具，随 tag 版本路径不同）
  生成 `default.bin`，与设备文件比对：
  - 通过：**字节一致**（md5 `a1f8ec57d78b6ae0fcaddb4be10a46ac`），
    或至少同时满足 188 记录 / 187 entry / 100 B entry / type ∈ {0x06,0x07,0x0E} /
    50 个控件类 / 19 状态 / 13 样式。
  - 失败：记录数、entry 尺寸、type 集合任一不符 → 该 tag 的样式 schema 不对。
- 用 tag 的资源生成器重生成 `__assets_default.inc`，与 649 B 文件比对
  （md5 `6d8a7054bb3f085daeceaf42d27b52e9`）；宏集合与函数名必须一致。
- 若 tag 内没有对应生成器/模板，记录该项为“无法判定”，不要据此淘汰。

### 6.7 D6：原样往返字节一致测试（最终裁决）

**被测文件（只读副本）：**

| 文件 | 大小 | 原件 md5 | 用途 |
|---|---|---|---|
| `extracted/instrument/v1_09/roma/assets/default/raw/ui/home_window.bin` | 61,106 B | `a20a0f679f5bf82a561a050efd63f9f9` | 主界面，386 控件，覆盖最多属性 |
| `extracted/instrument/v1_09/roma/assets/default/raw/ui/upgrade_window.bin` | 2,192 B | `bfd06c542c26546cd9d35fc6e07ce8ef` | 小样本，快速定位失败 |
| `extracted/instrument/v1_09/roma/assets/default/raw/styles/default.bin` | 32,156 B | `a1f8ec57d78b6ae0fcaddb4be10a46ac` | 样式生成器比对 |

**步骤：**

```bash
# 0) 固化原件
cp home_window.bin /tmp/home_window.orig.bin
md5sum /tmp/home_window.orig.bin            # 记录基线（macOS 用 md5）

# 1) 用候选 tag 构建工具（Linux；按该 tag 的构建说明，scons 默认构建 bin/ 下工具）
#    产物：bin/bin2xml、bin/xml_to_bin（不同 tag 路径可能略有差异；用法以 --help 为准）

# 2) 反编译
bin2xml /tmp/home_window.orig.bin /tmp/home_window.xml

# 3) 原样回编
xml_to_bin /tmp/home_window.xml /tmp/home_window.rt.bin

# 4) 字节比较
cmp /tmp/home_window.orig.bin /tmp/home_window.rt.bin
md5sum /tmp/home_window.orig.bin /tmp/home_window.rt.bin
```

**判据（按强度）：**

| 结果 | 判定 | 处理 |
|---|---|---|
| `cmp` 退出 0 且 md5 相等（两个 UI bin 都过） | **PASS（版本确认）** | 该 tag 即 U-05 答案；可进入“改 XML 重打包”流程 |
| bin2xml 报错 / magic 不符 / 解析中断 | **FAIL（版本不符或 loader 不同）** | 淘汰该 tag |
| 能解析、能回编，但字节不等 | 进入下一级判定 | 用自写解析器对比属性多重集 |
| 属性 key/value/type 多重集**完全一致**，仅顺序/填充不同 | **无损但非字节一致** | 可用于编辑，但必须记录差异；**不算 PASS**，需再验一版 |
| 原文件有、回编后**缺失任一属性 key** | **FAIL（静默丢属性）** | 立即淘汰该 tag——这正是 U-05 要防的事故 |
| 回编后多出属性或类型改变 | **FAIL** | 淘汰 |

**属性多重集比对方法（本地已具备）：**

```
python3 -I scripts/awtk_bin2tree.py <bin> > /tmp/a.txt
python3 -I scripts/awtk_bin2tree.py <rt.bin> > /tmp/b.txt
diff /tmp/a.txt /tmp/b.txt
```

比较单位是 `(控件路径, 属性 key, value, type)` 四元组；diff 必须为空。

**样式与 inc：**

- `style_gen` 重生成 `default.bin` 后 `cmp` 原件；字节一致为强 PASS。
- 资源 inc 重生成后与 649 B 文件 `cmp`；不一致不单独淘汰 tag（生成器版本差异），
  但必须记录。

**通过后的编辑验证（第二道闸）：**

1. 只改一个属性（例如某控件 `x`），重新 `xml_to_bin`；
2. 用 `awtk_bin2tree.py` 对比新旧 bin，**diff 必须恰好只有该属性**；
3. 若出现额外差异 → 该工具链不可用于正式改包。

### 6.8 建议的 tag 尝试顺序

1. **D0 得到的最新 tag（≤2022-11-02）** —— 若为 1.8.x，先 1.8.0/该 minor 最新；
2. 同 minor 的其他 patch（若资源生成器不一致）；
3. 1.7.x 最新（若 D0 显示 1.8 晚于快照日，则从 1.7.x 开始）；
4. 2.0.x（仅当 1.7/1.8 全部签名不符时）。

每一步都先跑 D1–D4（静态，便宜），只对“全过”的 tag 跑 D5–D6（构建工具，较贵）。

---

## 7. 未确定与风险

| 项 | 状态 | 说明 / 解法 |
|---|---|---|
| 精确 minor（1.7 vs 1.8） | **未定** | D0 tag 日期 + D1/D3 指纹；这是当前最大不确定项 |
| 精确 patch（x.y.Z） | **未定，且签名法无效** | D5 资源生成器 + D6 往返测试；同 minor 内工具输出通常稳定 |
| 是否 2.0 | 低概率未排除 | D4 符号是否存在 2.0-only；D6 格式是否兼容 |
| BSP 快照日是否等于 AWTK 拉取日 | [推测] | 厂商可能在 2022-11-02 之后替换树内 AWTK 而不改目录名；反向也可能滞后。D0 只能给上界 |
| 厂商对 AWTK 核心的定制程度 | 未知 | 已知 `3rd/xm`、fontstash、mem_allocator_lock 有定制；若核心也被改，行号指纹可能整体偏移，需以模板原文而非行号为准 |
| `ui_loader_bin.c` 路径缺失 | [实测] 缺失 | 不影响定版；函数名 `ui_loader_load_default` 已实测存在 |
| stb_truetype 精确 tag | 未定 | 独立比对项；与 AWTK 版本无因果关系 |
| 断言行号回溯误差 | [推测] 约 80% 覆盖，个别行号可能偏 | 比对时模板原文优先；行号只作辅助 |
| 1.7 是否已有 `word_wrap` / `theme_data` / `load_ex` | 未定 | 这正是 1.7/1.8 的分水岭，D1/D3 直接回答 |
| 版本确认后能否直接改包 | 未定 | 取决于 D6 是否“字节一致”；若只是“属性无损”，仍需评估 ROMA/UPDF 重封装 |

**风险提示（重申）：**

- 所有“1.8 引入某特性”的陈述都是离线知识 [推测]，**不能**当事实引用。
- 若用户侧只能做一件事：先跑 D0 的 tag 日期命令，它用 10 秒消解本报告最大的方向冲突。

---

## 附录 A：产物索引

| 文件 | 内容 |
|---|---|
| `docs/analysis/logs/T11-assertions.txt` | 1,422 条断言原文（一行一条，块内偏移 + 原文） |
| `docs/analysis/logs/T11-assert-uniq.txt` | 1,133 条去重模板 |
| `docs/analysis/logs/T11-api-signatures.txt` | 118 个 `(函数, 实参个数)` 组合 + 原文 + 偏移 |
| `docs/analysis/logs/T11-api-signatures-summary.txt` | 函数 → 实参个数分布 |
| `docs/analysis/logs/T11-api-signatures-extra.txt` | 非 condition 断言 / 格式串 |
| `docs/analysis/logs/T11-assert-sites.txt` | 2,599 个 `函数@行号` 断言点 |
| `docs/analysis/logs/T11-assert-sites-by-func.txt` | 按函数聚合的行号 |
| `docs/analysis/logs/T11-awtk-symbols.txt` | AWTK 符号名表（4,864 条） |
| `docs/analysis/logs/T11-version-checkpoints.txt` | 版本比对检查点（签名/符号/文件/往返设计） |
| `docs/analysis/logs/T11-awtk-srcfiles.txt` | 45 条 AWTK 侧源路径（含 2 条 nanovg） |
| `docs/analysis/logs/T11-srcfiles-all.txt` | 136 条绝对路径（含 Vivante/BSP） |
| `docs/analysis/logs/T11-srcfile-timeline.txt` | 逐文件版本判断 |
| `docs/analysis/logs/T11-srcfile-discriminators.txt` | 文件存在性比对方法 |
| `docs/analysis/logs/T11-apis.txt` | API 存在性/xref/反汇编节选（1,368 行） |
| `docs/analysis/logs/T11-formats.txt` | UI/styles/inc 格式解析 |
| `docs/analysis/logs/T11-nanovg.txt` | nanovg/fontstash/stb_truetype 指纹 |
| `docs/analysis/logs/T11-buildinfo.txt` | 构建戳/版本串全量扫描 |
| `scripts/t11_*.py` | 各方向生成脚本（可复现） |

## 附录 B：复现命令

```bash
cd /Users/sakura/个人文件/车机项目/car-reverse

python3 -I scripts/t11_api_signatures.py
python3 -I scripts/t11_assert_sites.py
python3 -I scripts/t11_srcfiles_timeline.py
python3 -I scripts/t11_formats.py
python3 -I scripts/t11_nanovg.py
python3 -I scripts/t11_buildinfo.py

# 资源树还原（已有）
python3 -I scripts/awtk_bin2tree.py <file.bin>
python3 -I scripts/awtk_style2tree.py <styles/default.bin>
```

---

*本报告只做本地静态分析，未访问 GitHub。所有版本归属的最终裁决权在
「上游 tag 比对 + 原样往返字节一致」两项测试，不在这份文档的推断里。*
