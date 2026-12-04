"""PreToolUse(Bash) koruması: Mindex iş akışı kurallarını Claude Code için zorlar.

permissions.deny basit önekleri yakalar; bu betik bileşik ve gizlenmiş biçimleri
yakalar: main dalına yazan git komutları (commit, merge, cherry-pick, revert, am),
main'e push (refspec hedefi ya da main dalındayken yalın push), zorla push,
--no-verify / commit -n, git -c core.hooksPath, çözülemeyen git -C hedefi,
gh pr merge --admin, .env okuma ya da commitleme.

Komut parçalara bölünür; parçalar arasında `cd <yol>` ve `git switch/checkout main`
izlenir. Heredoc gövdeleri (ör. commit mesajı) komut sayılmaz.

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
    "tac",
    "type",
    "read",  # rtk read
    "grep",
    "rg",
    "sed",
    "awk",
    "bat",
    "nl",
    "sort",
    "uniq",
    "cut",
    "diff",
    "cmp",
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
# Ana dalı değiştiren git alt komutları.
WRITE_SUBCOMMANDS = {"commit", "merge", "cherry-pick", "revert", "am"}
MAIN_BRANCHES = {"main", "master"}
# .env, .env.local, .env.production ... engellenir; commitlenen .env.example ve
# frontend/.env.development (gizli bilgi içermeyen Vite varsayılanı) serbesttir.
_END = r"(?=$|[\s'\";|&*])"
ENV_FILE = re.compile(
    r"(?:^|[\s/'\"=])\.env(?:\.(?!(?:example|development)" + _END + r")[\w.-]+)?" + _END
)
SEGMENT_SPLIT = re.compile(r"\|\||&&|[;|&\n]|\$\(|`")
MAIN_REF = re.compile(r"(refs/heads/)?(main|master)")
# <<EOF ... EOF, <<'EOF', <<"EOF", <<-EOF: gövde veridir, komut değildir.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)
FORCE_SHORT = re.compile(r"-[a-zA-Z]*f[a-zA-Z]*")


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


def resolve(base: str | None, path: str) -> str:
    return os.path.join(base or os.getcwd(), native_path(path))


def current_branch(cwd: str | None) -> str:
    """Dalın adı; henüz commit'i olmayan dalda da çalışır, ayrık HEAD'de boş döner."""
    try:
        out = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd or None,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def push_targets_main(rest: list[str], on_main: bool) -> bool:
    """push argümanlarında hedefi main olan bir refspec var mı ya da yalın push main'den mi?"""
    positionals = [a for a in rest[1:] if not a.startswith("-")]
    refspecs = positionals[1:]  # ilki uzak depo adı
    if not refspecs:
        return on_main
    for spec in refspecs:
        # "kaynak:hedef" ya da yalnızca "dal" (hedef = kaynak); "+" zorla push öneki.
        dst = spec.lstrip("+").split(":", 1)[-1].lower()
        if MAIN_REF.fullmatch(dst) or (dst == "head" and ":" not in spec and on_main):
            return True
    return False


class State:
    """Bir komut zinciri boyunca değişen bağlam: çalışma klasörü ve main'e geçiş."""

    def __init__(self, cwd: str | None) -> None:
        self.cwd = cwd
        self.switched: bool | None = None  # None: bu komutta dal değişmedi

    def on_main(self, target: str | None) -> bool:
        if self.switched is not None and target == self.cwd:
            return self.switched
        return current_branch(target) in MAIN_BRANCHES


def check_git(args: list[str], state: State) -> None:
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
    # "-C $(pwd)" biçiminde komut "$(" yerinden bölünür ve alt komut bu parçada kalmaz.
    # Alt komutu ham metinde aramak gizlemeyle (c''ommit) atlatılır; hepsi reddedilir.
    if c_path is not None and not rest:
        block("git -C ile alt komut ayrıştırılamadı (yolu açıkça yaz)")
    target = resolve(state.cwd, c_path) if c_path else state.cwd
    # Kanca $DEGISKEN ve ~ genişletmez; dizin değilse dal doğrulanamaz.
    if c_path and sub in WRITE_SUBCOMMANDS | {"push"} and not os.path.isdir(target or ""):
        block("git -C hedefi çözülemedi; dalı doğrulanamayan yazma yasak (yolu açıkça yaz)")

    if sub in {"switch", "checkout"}:
        creating = any(a in {"-c", "-b", "-C", "-B", "--create", "--orphan"} for a in rest[1:])
        names = [a for a in rest[1:] if not a.startswith("-")]
        if names and not creating and target == state.cwd:
            state.switched = names[0].lower() in MAIN_BRANCHES
    elif sub == "push":
        if any(
            a in {"--force", "-f"} or FORCE_SHORT.fullmatch(a) or (a.startswith("+") and len(a) > 1)
            for a in rest[1:]
        ):
            block("zorla push (force) yasak; gerekirse --force-with-lease")
        if push_targets_main(rest, state.on_main(target)):
            block("main dalına doğrudan push yasak; dal + PR kullan")
    elif sub in WRITE_SUBCOMMANDS and state.on_main(target):
        block(f"main dalında 'git {sub}' yasak; önce 'feat/...', 'fix/...' gibi bir dal aç")
    elif sub == "add" and ENV_FILE.search(" " + " ".join(rest[1:])):
        block("gizli bilgi dosyası (.env) commitlenemez")


def check(command: str, cwd: str | None) -> None:
    state = State(cwd)
    for segment in SEGMENT_SPLIT.split(HEREDOC.sub("", command)):
        tokens = tokens_of(segment.strip())
        if not tokens:
            continue
        name, args = head_command(tokens)
        lowered = [a.lower() for a in args]

        if name == "cd":
            state.cwd = resolve(state.cwd, args[0]) if args else state.cwd
            state.switched = None
            continue

        if name == "git":
            check_git(args, state)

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
