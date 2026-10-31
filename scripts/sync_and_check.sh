#!/bin/bash
# sync_and_check.sh —— 每轮任务收尾：检查进度文档一致性 + 提交 + 推送
#
# 用法：
#   sync_and_check.sh "commit message"        # 检查 + 提交 + 推送
#   sync_and_check.sh --check-only            # 只检查不提交
#
# 检查项（1–6 不通过计为失败，7 只提醒；都由人判断）：
#   1. git 状态 / 未推送 commit
#   2. PROGRESS.md 最后阶段
#   3. README.md 里的 commit 数是否与实际一致
#   4. README.md 里的 U-xx 是否都还存在于 UNKNOWNS（防悬空引用）
#   5. docs/INDEX.md 是否覆盖 analysis/ 下全部文档
#   6. UNKNOWNS 汇总表是否覆盖全部章节
#   7. GAPS.md / SYSTEM-DATAFLOW.md 引用的 U-xx 是否已解但仍被当作待办（跨文档同步）

set -uo pipefail
REPO=${REPO:-$HOME/个人文件/车机项目/car-reverse}
cd "$REPO" || { echo "repo not found: $REPO"; exit 1; }

CHECK_ONLY=0
MSG=""
if [ "${1:-}" = "--check-only" ]; then CHECK_ONLY=1; else MSG="${1:-chore: 同步进度}"; fi

fail=0
note() { printf '  %s\n' "$1"; }
bad()  { printf '  ✗ %s\n' "$1"; fail=$((fail+1)); }
ok()   { printf '  ✓ %s\n' "$1"; }

echo "=== 1. git 状态 ==="
COMMITS=$(git rev-list --count HEAD)
AHEAD=$(git rev-list origin/main..HEAD --count 2>/dev/null || echo 0)
note "本地 commit: $COMMITS, 未推送: $AHEAD"
[ -n "$(git status --porcelain)" ] && note "工作区有未提交改动"

echo "=== 2. PROGRESS.md 阶段完整性 ==="
LAST_PHASE=$(grep -o '^## \[P[0-9]*\]' PROGRESS.md | tail -1 | tr -d '#[] ')
note "最后阶段: $LAST_PHASE"
[ -f docs/analysis/README ] && bad "不该存在 docs/analysis/README"

echo "=== 3. README 进度表 commit 数 ==="
if grep -q '个 commit' README.md 2>/dev/null; then
  DOC_N=$(grep -oE '[0-9]+ 个 commit' README.md | grep -oE '^[0-9]+' | head -1)
  DOC_N=${DOC_N:-?}
  if [ "$DOC_N" = "$COMMITS" ]; then ok "README 记 ${DOC_N} 个 commit，与实际一致"
  else bad "README 记 ${DOC_N} 个 commit，实际 ${COMMITS} —— 需更新"; fi
else
  ok "README 未写死 commit 数（推荐，避免每次提交都要改）"
fi

echo "=== 4. README 里引用的 U-xx 是否存在 ==="
MISSING=""
for u in $(grep -o 'U-[0-9][0-9]' README.md | sort -u); do
  grep -q "^## $u" docs/UNKNOWNS.md || MISSING="$MISSING $u"
done
if [ -z "$MISSING" ]; then ok "README 引用的 U-xx 全部存在"
else bad "README 引用了 UNKNOWNS 里不存在的:$MISSING"; fi

echo "=== 5. INDEX 是否漏了 analysis 文档 ==="
MISS=""
for f in docs/analysis/*.md; do
  b=$(basename "$f")
  grep -q "$b" docs/INDEX.md || MISS="$MISS $b"
done
if [ -z "$MISS" ]; then ok "INDEX 覆盖全部 analysis 文档"
else bad "INDEX 漏了:$MISS"; fi

echo "=== 6. UNKNOWNS 汇总表与实际章节是否一致 ==="
for u in $(grep -o '^## U-[0-9][0-9]' docs/UNKNOWNS.md | awk '{print $2}' | sort -u); do
  grep -q "^| $u " docs/UNKNOWNS.md || bad "汇总表缺 $u"
done
ok "汇总表检查完毕"

echo "=== 7. 跨文档状态同步（GAPS / SYSTEM-DATAFLOW 引用的 U-xx）==="
SYNC_OUT=$(python3 - <<'PY'
import re, sys

def solved_set(path):
    out = set()
    cur = None
    for ln in open(path, encoding='utf-8'):
        m = re.match(r'## (U-\d+)', ln)
        if m:
            cur = m.group(1)
            if '✅' in ln:
                out.add(cur)
        elif cur and re.match(r'## ', ln):
            cur = None
    return out

solved = solved_set('docs/UNKNOWNS.md')
warn = 0
for path in ('docs/GAPS.md', 'docs/SYSTEM-DATAFLOW.md'):
    section = ''
    for i, ln in enumerate(open(path, encoding='utf-8'), 1):
        if ln.startswith('#'):
            section = ln
        for u in set(re.findall(r'\bU-\d+\b', ln)):
            if u not in solved:
                continue
            if '~~' in ln or '✅' in ln or '已解' in ln or '已完成' in ln:
                continue
            if '已完成' in section or '已解' in section:
                continue
            # 只把「确实当作待办」的行算进来：
            #   GAPS 的 A/B/C 待做表格行；SYSTEM-DATAFLOW 里明确写「未解 U-xx」的行
            is_pending_row = bool(re.match(r'\|\s*[ABC]\d', ln))
            claims_unsolved = ('未解' in ln)
            if not (is_pending_row or claims_unsolved):
                continue
            # 已知残留（如 U-09 下仍有 partNumber 待验证）会在行内写明，视为可接受
            if '待定' in ln or '另需' in ln:
                continue
            print(f'  ⚠ {path}:{i} 引用 {u}，但 UNKNOWNS 中 {u} 已标 ✅ —— 确认是否该移出待办')
            warn += 1
print(f'U-xx 状态同步提醒: {warn} 条')
sys.exit(0)
PY
)
echo "$SYNC_OUT"
SYNC_WARN=$(echo "$SYNC_OUT" | grep -c '⚠ ' || true)
[ "$SYNC_WARN" -gt 0 ] && note "第 7 项为提醒（不计入失败），请人工确认后修正"

echo
if [ "$fail" -gt 0 ]; then
  echo "⚠️  $fail 项待修（见上）。修完再同步。"
  [ "$CHECK_ONLY" -eq 1 ] && exit 1
fi

[ "$CHECK_ONLY" -eq 1 ] && { echo "仅检查模式，未提交。"; exit 0; }

echo "=== 提交并推送 ==="
if [ -z "$(git status --porcelain)" ]; then
  echo "  无改动，跳过提交"
else
  git add -A
  git commit -q -m "$MSG" || { echo "commit 失败"; exit 1; }
  echo "  已提交: $(git log --oneline | head -1)"
fi
git push origin main 2>&1 | tail -2
LOCAL=$(git rev-parse HEAD); REMOTE=$(git ls-remote --heads origin refs/heads/main | cut -f1)
[ "$LOCAL" = "$REMOTE" ] && echo "  ✓ 本地=远端 ${LOCAL:0:7}" || echo "  ✗ 推送未完成"
