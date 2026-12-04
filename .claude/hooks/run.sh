#!/usr/bin/env sh
# Mindex kanca çalıştırıcısı: Windows (Git Bash), WSL ve Linux'ta uygun Python'u bulur.
# Kullanım: sh run.sh <betik.py>   (kanca girdisi stdin'den aynen aktarılır)
# Python 3.10+ bulunamazsa uyarı verip geçer (fail-open). Kesin yasaklar zaten
# .claude/settings.json içindeki permissions.deny kurallarıyla zorlanır.
dir="${CLAUDE_PROJECT_DIR:-.}/.claude/hooks"
if [ ! -f "$dir/$1" ]; then
  echo "[Mindex kanca] $1 bulunamadı; atlandı." >&2
  exit 0
fi
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 \
     && "$py" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" </dev/null >/dev/null 2>&1; then
    exec "$py" "$dir/$1"
  fi
done
echo "[Mindex kanca] Python 3.10+ bulunamadı; $1 atlandı." >&2
exit 0
