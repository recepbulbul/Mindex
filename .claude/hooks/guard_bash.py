"""PreToolUse(Bash) koruması: Mindex iş akışı kurallarını Claude Code için zorlar.

permissions.deny basit önekleri yakalar; bu betik bileşik ve gizlenmiş biçimleri
yakalar: main dalına commit ya da push, zorla push, --no-verify / commit -n,
git -c core.hooksPath, çözülemeyen git -C hedefi, gh pr merge --admin, .env okuma.

Çıkış kodu 2 = engelle (stderr Claude'a gösterilir). Beklenmeyen bir hatada
fail-open davranır (çıkış 0 + uyarı); kesin yasaklar deny kurallarındadır.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

# Komutu saran ya da yeniden yazan önekler; asıl komut bunlardan sonra gelir.
PREFIX_CMDS = {
    "sudo",
    "doas",
    "env",
    "time",
    "nohup",
    "nice",
    "exec",
    "command",
    "builtin",
    "stdbuf",
    "xargs",
    "rtk",
}
SECRET_READERS = {
    "cat",
    "less",
    "more",
    "head",
    "tail",
    "type",
    "grep",
    "rg",
    "sed",
    "awk",
    "bat",
    "nl",
    "strings",
    "xxd",
    "od",
    "base64",
    "source",
    ".",
    "cp",
    "mv",
    "scp",
    "curl",
}
# .env, .env.local, .env.production ... engellenir; commitlenen .env.example ve
# frontend/.env.development (gizli bilgi içermeyen Vite varsayılanı) serbesttir.
_END = r"(?=$|[\s'\";|&])"
ENV_FILE = re.compile(
    r"(?:^|[\s/'\"=])\.env(?:\.(?!(?:example|development)" + _END + r")[\w.-]+)?" + _END
)
SEGMENT_SPLIT = re.compile(r"\|\||&&|[;|&\n]|\$\(|`")
MAIN_REF = re.compile(r"(head:)?(refs/heads/)?(main|master)")


def block(reason: str) -> None:
    print(f"[Mindex koruma] Engellendi: {reason}. Ayrıntı: CLAUDE.md, İş akışı.", file=sys.stderr)
    sys.exit(2)


def tokens_of(segment: str) -> list[str]:
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def head_command(tokens: list[str]) -> tuple[str, list[str]]:
    """Önekleri (sudo, env, VAR=x, timeout N ...) atlayıp asıl komutu döndürür."""
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t) or t in PREFIX_CMDS or t.startswith("-"):
            i += 1
            continue
        if t == "timeout":
            i += 2  # timeout <süre>
            continue
        break
    if i >= len(tokens):
        return "", []
    name = re.sub(r"\.exe$", "", os.path.basename(tokens[i]).lower())
    return name, tokens[i + 1 :]


def split_git_args(args: list[str]) -> tuple[str | None, list[str], list[str]]:
    """Alt komuttan önceki git genel seçeneklerini ayırır.

    Dönüş: (son -C değeri, tüm -c değerleri, alt komutla başlayan kalan argümanlar).
    Büyük/küçük harf önemlidir (-C ile -c farklı); özgün argümanlar verilmelidir.
    """
    c_path: str | None = None
    config_values: list[str] = []
    i = 0
    while i < len(args) and args[i].startswith("-"):
        option = args[i]
        value = args[i + 1] if i + 1 < len(args) else ""
        if option == "-C":
            c_path = value
            i += 2
        elif option == "-c":
            config_values.append(value)
            i += 2
        elif option in {"--git-dir", "--work-tree", "--namespace", "--exec-path"}:
            i += 2
        else:  # değer almayan bayraklar ve --secenek=deger biçimi
            i += 1
    return c_path, config_values, args[i:]


def native_path(path: str) -> str:
    """Git Bash yolunu (/c/Users/...) Windows'ta Python'un açabileceği biçime çevirir."""
    if os.name == "nt":
        return re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", path)
    return path


def current_branch(cwd: str | None) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd or None,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def check_git(args: list[str], cwd: str | None) -> None:
    c_path, config_values, rest = split_git_args(args)
    lowered = [a.lower() for a in rest]
    sub = lowered[0] if lowered else ""
    if any(v.split("=", 1)[0].lower() == "core.hookspath" for v in config_values):
        block("git -c core.hooksPath ile kancalar atlanamaz")
    # commit'te -n (tek ya da "-nm" gibi grup) --no-verify demektir; push'ta dry-run'dır.
    if "--no-verify" in lowered or (
        sub == "commit" and any(re.match(r"-(?!-).*n", a) for a in rest[1:])
    ):
        block("--no-verify ile git kancaları atlanamaz")
    if sub == "push":
        if any(a in {"--force", "-f"} or (a.startswith("+") and len(a) > 1) for a in rest):
            block("zorla push (force) yasak; gerekirse --force-with-lease")
        if any(MAIN_REF.fullmatch(a) for a in lowered[1:]):
            block("main dalına doğrudan push yasak; dal + PR kullan")
    # "-C $(pwd)" biçiminde komut "$(" yerinden bölünür ve alt komut bu parçada kalmaz.
    # Alt komutu ham metinde aramak gizlemeyle (c''ommit) atlatılır; hepsi reddedilir.
    if c_path is not None and not rest:
        block("git -C ile alt komut ayrıştırılamadı (yolu açıkça yaz)")
    if sub == "commit":
        target = os.path.join(cwd or os.getcwd(), native_path(c_path)) if c_path else cwd
        # Kanca $DEGISKEN ve ~ genişletmez; dizin değilse dal doğrulanamaz.
        if c_path and not os.path.isdir(target or ""):
            block("git -C hedefi çözülemedi; dalı doğrulanamayan commit yasak (yolu açıkça yaz)")
        if current_branch(target) in {"main", "master"}:
            block("main dalına doğrudan commit yasak; önce 'feat/...', 'fix/...' gibi bir dal aç")


def check(command: str, cwd: str | None) -> None:
    for segment in SEGMENT_SPLIT.split(command):
        tokens = tokens_of(segment.strip())
        if not tokens:
            continue
        name, args = head_command(tokens)
        lowered = [a.lower() for a in args]

        if name == "git":
            check_git(args, cwd)

        if name == "gh" and lowered[:2] == ["pr", "merge"] and "--admin" in lowered:
            block("gh pr merge --admin dal korumasını atlar")

        if name in SECRET_READERS and ENV_FILE.search(" " + " ".join(args)):
            if not (name == "cp" and args and args[0].endswith(".env.example")):
                block("gizli bilgi dosyası (.env) okunamaz ya da kopyalanamaz")


def main() -> None:
    try:
        sys.stderr.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler bozulmasın
    except Exception:
        pass
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command") or ""
        cwd = payload.get("cwd")
    except Exception as exc:  # girdi okunamazsa fail-open
        print(f"[Mindex koruma] girdi okunamadı, kontrol atlandı: {exc}", file=sys.stderr)
        sys.exit(0)
    check(command, cwd)
    sys.exit(0)


if __name__ == "__main__":
    main()
