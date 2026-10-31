#!/bin/bash
# sync_and_check.sh —— 每轮任务收尾：检查进度文档一致性 + 提交 + 推送
#
# 用法：
#   sync_and_check.sh "commit message"        # 检查 + 提交 + 推送
#   sync_and_check.sh --check-only            # 只检查不提交
#
# 检查项（任一不通过就报警，不阻止提交，由人判断）：
#   1. PROGRESS.md 是否有未 push 的 phase
#   2. README.md 「当前进度」表格里的 commit 数是否与实际一致
#   3. README.md 里的 U-xx 是否都还存在于 UNKNOWNS（防悬空引用）
#   4. docs/INDEX.md 是否漏了 analysis/ 下的新文档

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
