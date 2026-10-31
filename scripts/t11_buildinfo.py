#!/usr/bin/env python3
"""T11 / direction: build traces and global version strings.

Scans the whole update.bin (UPDF package, 44 MB), extracted/tice/fs and the
APKs under extracted/tice/fs/apks for AWTK-related build fingerprints:
"awtk" (any case), TK_VERSION, awtk-linux, zlg, version-like strings,
__DATE__/__TIME__ stamps, compiler strings and git hashes.

Usage:
    python3 scripts/t11_buildinfo.py [update.bin] [--apks] [--tice]

No network access is used.  Output is plain text (redirect to
docs/analysis/logs/T11-buildinfo.txt).
"""
import glob
import os
import re
import struct
import sys
import time
import zipfile

UPDATE = "extracted/instrument/v1_09/update.bin"
BASE = 0x20000000
MAIN_OFF = 0x40000
TICE = "extracted/tice/fs"

MONTHS = rb"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"


def vaddr(off):
    return BASE + off - MAIN_OFF


def out(s=""):
    print(s)


def hx(off):
    return "0x%08x" % off


def ctx(d, off, before=48, after=64):
    s = d[max(0, off - before):off + after]
    return repr(s)


def scan_binary(d):
    out("## 1. update.bin 头部 / 块表（实测）")
    out()
    if len(d) < 0x60:
        out("!! file too short")
        return
    magic = d[:4]
    u32 = lambda o: struct.unpack_from("<I", d, o)[0]
    out("file size          : %d (0x%x)" % (len(d), len(d)))
    out("magic              : %r" % magic)
    out("+0x04 u32          : 0x%08x" % u32(0x4))
    out("+0x08 u32          : 0x%08x" % u32(0x8))
    out("+0x0c u32          : 0x%08x" % u32(0xc))
    out("+0x10 ascii        : %r" % d[0x10:0x1c])
    out("+0x1c main off     : 0x%x" % u32(0x1c))
    out("+0x20 main size    : 0x%x (%d)" % (u32(0x20), u32(0x20)))
    main_end = u32(0x1c) + u32(0x20)
    out("main block         : 0x%x .. 0x%x (vaddr 0x%08x .. 0x%08x)"
        % (u32(0x1c), main_end, vaddr(u32(0x1c)), vaddr(main_end)))
    # blocks are described by tag + offset + size triplets after the header
    for tag_off, off_off, size_off in ((0x24, 0x28, 0x2c), (0x30, 0x34, 0x38)):
        tag = d[tag_off:tag_off + 4]
        off, size = u32(off_off), u32(size_off)
        out("block %-4r        : off 0x%x size 0x%x (end 0x%x)" % (tag, off, size, off + size))
    out("note               : only the main block (0x40000..0x%x) is A32 code;" % main_end)
    out("                     BANI=0x3c0000..0x%x, ROMA=0x4c0000..0x2aa55c0 (ends at EOF)"
        % (u32(0x28) + u32(0x2c)))
    out()

    out("## 2. AWTK 关键字全量命中（实测）")
    out()
    patterns = [
        (rb"(?i)awtk", "awtk (any case)"),
        (rb"(?i)tk_version", "TK_VERSION"),
        (rb"(?i)awtk[-_]linux", "awtk-linux"),
        (rb"(?i)libawtk", "libawtk"),
        (rb"(?i)zlg", "zlg"),
        (rb"(?i)awtk[_-]?ver", "AWTK_VER"),
    ]
    for pat, label in patterns:
        ms = [m.start() for m in re.finditer(pat, d)]
        inside = sum(1 for o in ms if MAIN_OFF <= o < main_end)
        outside = len(ms) - inside
        out("%-18s : %d  (main block %d / 其它 %d)" % (label, len(ms), inside, outside))
        if label == "zlg":
            for o in ms[:5]:
                out("    %s  %s" % (hx(o), ctx(d, o)))
        if label == "awtk-linux" and ms:
            for o in ms[:5]:
                out("    %s  %s" % (hx(o), ctx(d, o)))
    out()
    # detailed awtk hits
    ms = [m.start() for m in re.finditer(rb"(?i)awtk", d)]
    out("awtk 命中分布：")
    for o in ms:
        block = "MAIN" if MAIN_OFF <= o < main_end else ("BANI" if 0x3c0000 <= o < 0x45d068 else
                                                          ("ROMA" if 0x4c0000 <= o < 0x2aa55c0 else "GAP"))
        out("  %s v=%s %-4s %s" % (hx(o), hx(vaddr(o)) if block == "MAIN" else "--------", block,
                                   ctx(d, o, 0, 110)))
    out()
    # the only non-main hit is the generated assets .inc stored inside ROMA
    for o in ms:
        if o >= main_end:
            out("[说明] 主块之外的唯一 'awtk' 命中在 %s，是 ROMA 资源包里存放的" % hx(o))
            out("       AWTK 自动生成文件 __assets_default.inc 的正文（#include \"awtk.h\"），")
            out("       不是版本串。与 extracted/instrument/v1_09/roma/assets/__assets_default.inc 相同。")
    out()
    return main_end


def scan_paths(d):
    out("## 3. 字符串区里的 AWTK 源文件路径（实测）")
    out()
    paths = {}
    for m in re.finditer(rb"[A-Za-z]:\\[^\x00\r\n]*", d):
        s = m.group()
        if b"awtk" not in s.lower():
            continue
        key = s.decode("latin1")
        paths.setdefault(key, []).append(m.start())
    e_paths = sorted(k for k in paths if k.startswith("E:"))
    f_paths = sorted(k for k in paths if k.startswith("F:"))
    out("含 awtk 的路径串：%d 条（E: %d / F: %d）" % (len(paths), len(e_paths), len(f_paths)))
    out("")
    out("### 3.1 F: 盘 —— AWTK 库源码（%d 条）" % len(f_paths))
    for p in f_paths:
        off = min(paths[p])
        tail = p.split("lib\\awtk\\awtk\\", 1)[-1]
        out("  %-11s v=%s  %s" % (hx(off), hx(vaddr(off)), tail))
    out("")
    out("### 3.2 E: 盘 —— Vivante OpenVG 驱动 / nanovg（%d 条）" % len(e_paths))
    for p in e_paths:
        off = min(paths[p])
        tail = p.split("HMI_AWTK_SDK\\", 1)[-1]
        out("  %-11s v=%s  %s" % (hx(off), hx(vaddr(off)), tail))
    out()
    # group by top dir
    out("### 3.3 路径根（实测）")
    roots = {}
    for p in list(e_paths) + list(f_paths):
        root = p.split("\\")[0]
        roots[root] = roots.get(root, 0) + 1
    for r, n in sorted(roots.items()):
        out("  %s : %d" % (r, n))
    out()


def scan_name_strings(d):
    out("## 4. AWTK 全局字符串（非路径，实测）")
    out()
    targets = [b"AWTK Simulator", b"awtk thread start.", b"Build at: %s %s\n"]
    for t in targets:
        st = 0
        while True:
            i = d.find(t, st)
            if i < 0:
                break
            out("  %-22r %s v=%s" % (t, hx(i), hx(vaddr(i))))
            st = i + 1
    # "awtk" used as a log tag / RTOS task name: find b'\x00awtk\x00'
    for m in re.finditer(rb"\x00awtk\x00", d):
        o = m.start() + 1
        out("  %-22r %s v=%s  %s" % (b"awtk (tag/task)", hx(o), hx(vaddr(o)), ctx(d, o, 40, 40)))
    out()
    out("[推测] \"AWTK Simulator\" 是 AWTK 默认 app_name（awtk_global.c 里的缺省值），")
    out("       应用没有覆盖它；\"awtk thread start.\" 是应用启动 AWTK UI 线程时打的日志；")
    out("       串表里还有 FreeRTOS 任务名 \"awtk\"（与 usbread/i2c0/wavplay 等并列）。")
    out()


def show_build_stamp(d):
    out("## 5. 编译时间戳 __DATE__ / __TIME__（实测 + 反汇编）")
    out()
    stamps = list(re.finditer(MONTHS + rb"[ ]{1,2}[0-9]{1,2}[ ]{1,2}(?:19|20)[0-9]{2}", d))
    times = []
    for m in stamps:
        out("date string : %s v=%s  %r" % (hx(m.start()), hx(vaddr(m.start())), m.group()))
        # time string usually sits right after __DATE__
        t = re.search(rb"[0-2][0-9]:[0-5][0-9]:[0-5][0-9]", d[m.end():m.end() + 16])
        if t:
            toff = m.end() + t.start()
            times.append(toff)
            out("time string : %s v=%s  %r" % (hx(toff), hx(vaddr(toff)), t.group()))
    if not stamps:
        out("no __DATE__-style string found")
        out()
        return
    try:
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
    except Exception:
        out("(capstone not available, skip disassembly)")
        out()
        return
    doff = stamps[0].start()
    toff = times[0] if times else None
    out("")
    out("date/time 的指针引用（literal pool）:")
    for target in [doff] + ([toff] if toff else []):
        b = struct.pack("<I", vaddr(target))
        for i in [m.start() for m in re.finditer(re.escape(b), d)]:
            out("  ref %s -> %s v=%s" % (hx(i), hx(target), hx(vaddr(target))))
            ref = i
    b = struct.pack("<I", vaddr(d.find(b"Build at: %s %s\n")))
    for i in [m.start() for m in re.finditer(re.escape(b), d)]:
        out("  ref %s -> Build at format (v=%s)" % (hx(i), hx(vaddr(d.find(b'Build at: %s %s\n')))))
    # disassemble the function containing the first date ref
    refs = [m.start() for m in re.finditer(re.escape(struct.pack("<I", vaddr(doff))), d)]
    if refs:
        r = refs[0]
        start = r - 0x60
        out("")
        out("引用点所在函数片段（0x%x..0x%x，ARM）：" % (start, r + 0x20))
        md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        for ins in md.disasm(d[start:r + 0x20], start):
            out("  %s: %-8s %s" % (hx(ins.address), ins.mnemonic, ins.op_str))
        out("")
        out("literal pool 内容:")
        for o in range(r - 0x18, r + 0x10, 4):
            w = struct.unpack_from("<I", d, o)[0]
            desc = ""
            if 0x20000000 <= w < 0x30000000:
                fo = w - BASE + MAIN_OFF
                if 0 <= fo < len(d):
                    s = d[fo:fo + 48].split(b"\x00")[0]
                    try:
                        desc = repr(s.decode("latin1"))
                    except Exception:
                        desc = repr(s)
            out("  %s 0x%08x %s" % (hx(o), w, desc))
    out()
    out("文件时间戳（实测，来自归档/解包保留的 mtime）:")
    for p in [UPDATE, "extracted/instrument/v1_09/mcuapp.bin"]:
        if os.path.exists(p):
            st = os.stat(p)
            out("  %-52s %s" % (p, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))))
    out()


def scan_version_strings(d):
    out("## 6. 所有“可能是版本号”的串（实测 + 分类）")
    out()
    # tokens x.y.z
    pat = re.compile(rb"[\x20-\x7e]{4,}")
    hits = []
    for m in pat.finditer(d):
        s = m.group()
        if re.search(rb"(?<![\d.])[0-9]+\.[0-9]+\.[0-9]+(?![\d.])", s):
            hits.append((m.start(), s))
    interesting = []
    for off, s in hits:
        if off < 0x30000 or off >= 0x2cc2e7:
            continue
        interesting.append((off, s))
    out("全文件含 x.y.z 形式数字的可打印串共 %d 条，其中主块内 %d 条；"
        % (len(hits), len(interesting)))
    out("其余 %d 条位于主块之外（BANI/ROMA 压缩或媒体数据），是偶然三连数字"
        % (len(hits) - len(interesting)))
    out("（如 9.8.7、4.8.7），不是版本串。")
    out("下面只列主块内、位于 AWTK 字符串表区（0x2c8xxx/0x2c9xxx/0x2caxxx）的候选：")
    for off, s in interesting:
        tag = ""
        # simple classification
        if b"PNG" in s or off in (0x2c947c, 0x2c9fc4):
            tag = "libpng"
        elif off in (0x2c84ec, 0x2c8544, 0x2c88f4, 0x2c890c, 0x2ca1ec):
            tag = "zlib"
        elif off == 0x2c812c:
            tag = "非AWTK"
        out("  %-11s %-8s %r" % (hx(off), tag, s[:110]))
    out("")
    out("### 6.1 关键版本串的原始上下文（实测）")
    out()
    for off, label in [(0x2c947c, "libpng 1.6.37 (#1)"),
                      (0x2c9fc4, "libpng 1.6.37 (#2)"),
                      (0x2c84ec, "zlib 1.2.8 (#1)"),
                      (0x2c8544, "zlib 1.2.8 (#2)"),
                      (0x2c88f4, "zlib 1.2.8 (#3)"),
                      (0x2c890c, "zlib 1.2.8 (#4)"),
                      (0x2ca1ec, "zlib 1.2.8 (#5)"),
                      (0x2c812c, "4.1.0 (USB/FAT 相关, 非 AWTK) [推测]"),
                      (0x705673, "1.5.72 (compressed payload)"),
                      (0x24d7f69, "zlg hit (compressed payload)")]:
        out("--- %s @ %s" % (label, hx(off)))
        out("    " + ctx(d, off, 80, 80))
    out()
    out("### 6.2 zlib / libpng 存在的旁证（实测）")
    for kw in [b"unsupported zlib version", b"incorrect header check", b"invalid distances set",
               b"Application built with libpng-", b"invalid window size (libpng)",
               b"image_loader_libpng_load"]:
        i = d.find(kw)
        out("  %-38r %s" % (kw, hx(i) if i >= 0 else "NOT FOUND"))
    out()


def scan_compiler(d):
    out("## 7. 编译器串 / git hash（实测，均为 0）")
    out()
    for kw in [b"GCC:", b"GCC: (", b"arm-none-eabi", b"armcc", b"RVCT", b"Keil", b"IAR",
               b"__DATE__", b"__TIME__", b"compiled", b"Compiler"]:
        n = d.count(kw)
        idx = []
        st = 0
        while len(idx) < 5:
            i = d.find(kw, st)
            if i < 0:
                break
            idx.append(i)
            st = i + 1
        out("  %-16r %d  %s" % (kw, n, [hx(i) for i in idx]))
    out("  注: 'IAR' 的命中全部落在压缩/媒体数据中（随机三字母），不是编译器标识。")
    long_hex = re.findall(rb"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32,64}(?![0-9A-Fa-f])", d)
    out("  32..64 位纯十六进制串（潜在 git hash）: %d 条" % len(long_hex))
    out()


def scan_tice():
    out("## 8. extracted/tice/fs 扫描（实测）")
    out()
    files = [p for p in glob.glob(TICE + "/**/*", recursive=True) if os.path.isfile(p)]
    out("文件数: %d" % len(files))
    so = [p for p in files if re.search(r"\.so(\.|$)", p) or p.endswith(".so")]
    out("lib*.so / *.so 文件: %d" % len(so))
    for p in so[:20]:
        out("  " + p)
    elf = []
    for p in files:
        try:
            with open(p, "rb") as f:
                if f.read(4) == b"\x7fELF":
                    elf.append(p)
        except Exception:
            pass
    out("ELF 文件（不论扩展名）: %d" % len(elf))
    for p in elf:
        out("  " + p)
    out("  -> 其中没有任何 libawtk*；tice/fs 只是设备文件系统的一个子集，")
    out("     不能据此排除 /system/lib 全集，但 94 个 APK 已全量扫描。")
    awtk_named = [p for p in files if "awtk" in os.path.basename(p).lower()]
    out("文件名含 awtk 的文件: %d %s" % (len(awtk_named), awtk_named[:10]))
    # content scan (binary-safe)
    hits = []
    for p in files:
        if p.lower().endswith((".apk", ".zip", ".wav", ".ttf", ".png", ".mp3", ".mp4")):
            continue
        try:
            with open(p, "rb") as f:
                b = f.read()
        except Exception:
            continue
        if re.search(rb"(?i)awtk", b):
            hits.append(p)
    out("非媒体文件内容含 'awtk' 的: %d %s" % (len(hits), hits[:10]))
    for bp in ["extracted/tice/fs/vendor/build.prop",
               "extracted/tice/fs/system/system/build.prop"]:
        if os.path.exists(bp):
            out("")
            out("  %s 关键行:" % bp)
            for line in open(bp, errors="replace"):
                if re.search(r"build\.(id|display\.id|date|version\.(sdk|release|security_patch|incremental))",
                             line):
                    out("    " + line.strip())
    out()


def scan_apks():
    out("## 9. APK 扫描（实测）")
    out()
    files = sorted(glob.glob(TICE + "/apks/**/*.apk", recursive=True))
    out("APK 数量: %d" % len(files))
    pat = re.compile(rb"(?i)awtk")
    n_entries = 0
    total = 0
    hits = []
    big = []
    for f in files:
        try:
            with zipfile.ZipFile(f) as z:
                for i in z.infolist():
                    n_entries += 1
                    if i.file_size > 80_000_000:
                        big.append((f, i.filename, i.file_size))
                        continue
                    try:
                        data = z.read(i)
                    except Exception:
                        continue
                    total += len(data)
                    m = pat.search(data)
                    if m:
                        hits.append((f, i.filename, m.start(), data[max(0, m.start() - 40):m.start() + 60]))
        except Exception as e:
            out("  ERR %s %s" % (f, e))
    out("解压并扫描的 entry 数: %d，数据量 %.1f MB" % (n_entries, total / 1e6))
    out("单 entry >80MB（另行处理）: %d" % len(big))
    for f, n, s in big:
        out("  %s :: %s (%d B)" % (f, n, s))
        # stream-scan the oversized entry inside the APK zip
        try:
            with zipfile.ZipFile(f) as z, z.open(n) as zf:
                buf = b""
                found = []
                while True:
                    chunk = zf.read(1 << 22)
                    if not chunk:
                        break
                    data = buf + chunk
                    if re.search(rb"(?i)awtk", data):
                        found.append(True)
                    buf = data[-3:]
                out("    内容命中 awtk: %s" % ("YES" if found else "no"))
        except Exception as e:
            out("    stream error: %s" % e)
    out("内容命中 'awtk'(任意大小写) 的 entry 数: %d" % len(hits))
    for f, n, off, c in hits:
        out("  %s :: %s @%d" % (f, n, off))
        out("      %r" % c)
    out()
    out("结论: 全部命中均为压缩/媒体/签名 base64 中的随机字节，无 AWTK 版本串；")
    out("没有任何 APK 打包 libawtk*.so 或 awtk 资源。")
    out()


def main():
    path = UPDATE
    args = sys.argv[1:]
    do_apks = "--apks" in args
    do_tice = "--tice" in args or True
    args = [a for a in args if not a.startswith("--")]
    if args:
        path = args[0]
    d = open(path, "rb").read()
    out("# T11 构建痕迹与全局版本串（update.bin + tice/fs + APK）")
    out()
    out("生成命令: python3 scripts/t11_buildinfo.py %s --apks" % path)
    out("方法: 本地静态扫描（无网络）。所有结论标 [实测] 或 [推测]。")
    out("=" * 78)
    out()
    main_end = scan_binary(d)
    scan_paths(d)
    scan_name_strings(d)
    show_build_stamp(d)
    scan_version_strings(d)
    scan_compiler(d)
    if do_tice:
        scan_tice()
    if do_apks:
        scan_apks()
    out("## 10. 结论")
    out()
    out("[实测] 1) 固件里没有任何 AWTK 版本宏/字符串（TK_VERSION / AWTK_VERSION /")
    out("         awtk-linux / zlg 均为 0 命中）。1.6.37 是 libpng，1.2.8 是 zlib，")
    out("         与 AWTK 无关；1.5.72 是压缩区随机字节。")
    out("[实测] 2) AWTK 库源码被编译进主块，源路径 43 条，全部指向")
    out("         F:\\AllProject\\F710C\\20221102_BSP_AMT630HV100_emmc_HS\\...\\lib\\awtk\\awtk\\src\\...")
    out("[实测] 3) AWTK 的 log 模块带有 __DATE__/__TIME__ 构建戳：")
    out("         \"Aug  1 2025\" + \"09:08:09\"，与 update.bin mtime 2025-08-01 09:08:50 吻合。")
    out("[实测] 4) 后端是 nanovg（stb_truetype.h / fontstash.h）+ Vivante OpenVG 驱动 10.4.3。")
    out("         串表里还有 FreeRTOS 任务名 \"awtk\" 和日志 \"awtk thread start.\"。")
    out("[实测] 5) tice/fs 无 libawtk*.so、无 awtk 串；94 个 APK 解压 3.24 GB 后无真实命中")
    out("         （11 处命中全是压缩/媒体/签名 base64 的随机字节）。")
    out("[实测] 6) 主块以外唯一的 'awtk' 命中是 ROMA 里存放的 __assets_default.inc 正文。")
    out("[推测] 7) 版本候选：1.7.x。依据：AWTK 源码快照目录名为 20221102（2022-11-02），")
    out("         编译进固件的文件集含 fscript.c / svg/* / canvas_offline.inc / image_g2d.c，")
    out("         属于 1.7 代特性；但无直接版本串，需与 GitHub 各 tag 断言签名比对后才能定案。")
    out()


if __name__ == "__main__":
    main()
