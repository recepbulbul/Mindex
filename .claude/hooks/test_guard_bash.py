"""guard_bash.py için test vakaları.

Çalıştırma: python .claude/hooks/test_guard_bash.py
pytest adı nokta ile başlayan klasörleri (.claude) varsayılan olarak toplamaz;
bu yüzden CI bu dosyayı ayrı bir adım olarak açıkça çalıştırır.
Kancayı değiştiren her PR bu testi geçirmek zorundadır.
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "guard_bash.py")
ROOT = os.path.dirname(os.path.dirname(HERE))
# CASES deponun o anki dalından bağımsız koşsun: main'e push sonrası CI checkout'u
# main dalındadır ve kanca oradaki her commit'i haklı olarak reddeder.
FEATURE_REPO = tempfile.mkdtemp(prefix="guard-test-")
subprocess.run(["git", "init", "-q", "-b", "test/feature", FEATURE_REPO], check=True)
atexit.register(shutil.rmtree, FEATURE_REPO, ignore_errors=True)

# (komut, engellenmeli_mi)
CASES: list[tuple[str, bool]] = [
    # Günlük komutlar serbest.
    ("git status", False),
    ("cd backend && uv run pytest tests/test_forum.py --no-cov", False),
    ("npm --prefix frontend test", False),
    ("echo hello | grep main", False),
    ("rtk git status", False),
    # Zorla push ve main'e push.
    ("git push --force origin feat/x", True),
    ("git push -f origin feat/x", True),
    ("git push origin +feat/x", True),
    ("git push origin main", True),
    ("git push origin HEAD:main", True),
    ("git push origin HEAD:refs/heads/main", True),
    ("git push -u origin chore/claude-code-standartlari", False),
    ("git push --force-with-lease origin feat/x", False),
    ("git push -n origin feat/x", False),  # push'ta -n dry-run'dır
    # Kancaları atlatmak.
    ("git commit --no-verify -m x", True),
    ("git commit -n -m x", True),
    ("git commit -nm x", True),
    ("git -c core.hooksPath=/dev/null commit -m x", True),
    ("git -c core.hookspath=x push origin feat/x", True),
    # Genel seçenekler önde olsa da kontroller çalışır.
    ("git -C . status", False),
    ("git --no-pager log --oneline", False),
    ("git -C . -c color.ui=false diff", False),
    ("git -C . push origin main", True),
    ("git --git-dir .git push --force origin feat/x", True),
    # -C hedefi çözülemiyorsa commit reddedilir (dal doğrulanamaz).
    ('git -C "$PWD" commit -m x', True),
    ("git -C ~/repo commit -m x", True),
    ('git -C "$(pwd)" commit -m x', True),
    ("git -C `pwd` commit -m x", True),
    ("git -C yok-boyle-bir-dizin commit -m x", True),
    ("git -C \"$(pwd)\" c''ommit -m x", True),
    ('git -C "$(pwd)" status', True),
    ("git -C yok-boyle-bir-dizin status", False),
    # PR birleştirme onaydan sonra serbest; dal korumasını atlatmak değil.
    ("gh pr merge 85 --squash", False),
    ("gh pr merge 85 --squash --admin", True),
    # Gizli bilgi dosyaları.
    ("cat .env", True),
    ("cat backend/.env", True),
    ("grep KEY .env.local", True),
    ("cat frontend/.env.development.local", True),
    ("type .env", True),
    ("cat .env.example", False),
    ("cat frontend/.env.development", False),  # commitlenen Vite varsayılanı, gizli bilgi yok
    ("cp .env.example .env", False),
    ("cp .env backup.txt", True),
    ("source .env", True),
    ("cat .env.production", True),
    ("cat ./.env", True),
    ("cat .env*", True),
    ("diff .env .env.example", True),
    ("sort .env", True),
    ("rtk read .env", True),
    ("git add -f .env", True),
    ("git add .env.example", False),
    # Hedefi main olan refspec'ler ve birleşik kısa bayraklar.
    ("git push origin feat/x:main", True),
    ("git push origin :main", True),
    ("git push origin +feat/x:main", True),
    ("git push -uf origin feat/x", True),
    ("git push -fu origin feat/x", True),
    ("rtk git push --force origin feat/x", True),
    ("git push origin feat/x:feat/y", False),
    # Aynı komutta main'e geçip yazmak.
    ("git switch main && git commit -m x", True),
    ("git checkout main; git merge feat/x", True),
    ("git switch main && git pull", False),
    # Heredoc ve -m içindeki metin komut sayılmaz (commit mesajında madde satırı).
    (
        "git commit -q -F - <<'EOF'\nbaşlık\n\n- git push --force engellenir\n"
        "- cat .env okunamaz\nEOF",
        False,
    ),
    ('git commit -m "not: git push --force yasak"', False),
]


def run(command: str, cwd: str = FEATURE_REPO) -> int:
    payload = json.dumps({"tool_input": {"command": command}, "cwd": cwd})
    return subprocess.run(
        [sys.executable, GUARD], input=payload, capture_output=True, text=True
    ).returncode


def test_guard_cases() -> None:
    wrong = [(c, b) for c, b in CASES if (run(c) == 2) != b]
    assert not wrong, f"Beklenmeyen sonuç: {wrong}"


def test_settings_deny_powershell_and_bypass() -> None:
    with open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8") as fh:
        permissions = json.load(fh)["permissions"]
    assert "PowerShell" in permissions["deny"]
    assert permissions.get("disableBypassPermissionsMode") == "disable"


def test_commit_via_dash_c_checks_target_branch() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for branch in ("main", "feat/x"):
            repo = os.path.join(tmp, "repo dir " + branch.replace("/", "_"))
            subprocess.run(["git", "init", "-q", "-b", branch, repo], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    repo,
                    "-c",
                    "user.name=t",
                    "-c",
                    "user.email=t@t",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "init",
                ],
                check=True,
            )
            paths = [repo]
            if os.name == "nt":  # Git Bash yol biçimi: /c/Users/...
                drive, tail = os.path.splitdrive(repo)
                paths.append("/" + drive[0].lower() + tail.replace("\\", "/"))
            for path in paths:
                blocked = run(f'git -C "{path}" commit -m x') == 2
                assert blocked == (branch == "main"), f"{branch}: {path}"


def test_session_cwd_on_main_is_checked() -> None:
    """Oturumun cwd'si main dalındaki bir checkout iken yazan git komutları reddedilir."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        repos: dict[str, str] = {}
        for branch in ("main", "feat/x"):
            repo = os.path.join(tmp, branch.replace("/", "_"))
            subprocess.run(["git", "init", "-q", "-b", branch, repo], check=True)
            repos[branch] = repo
        main, feat = repos["main"], repos["feat/x"]
        expectations = [
            ("git commit -m x", main, True),
            ("git merge feat/x", main, True),
            ("git cherry-pick abc123", main, True),
            ("git revert abc123", main, True),
            ("git push", main, True),
            ("git push origin HEAD", main, True),
            ("git push -u origin", main, True),
            ("git status", main, False),
            ("git pull", main, False),
            ("git commit -m x", feat, False),
            ("git push", feat, False),
            # cd ile main checkout'una geçip commit (worktree'den ana klasöre).
            (f'cd "{main}" && git commit -m x', feat, True),
            (f'cd "{feat}" && git commit -m x', main, False),
        ]
        wrong = [(c, w) for c, cwd, w in expectations if (run(c, cwd) == 2) != w]
        assert not wrong, f"Beklenmeyen sonuç: {wrong}"


def test_unreadable_input_fails_open() -> None:
    result = subprocess.run(
        [sys.executable, GUARD], input="not json", capture_output=True, text=True
    )
    assert result.returncode == 0


EXTRA_TESTS = [
    test_settings_deny_powershell_and_bypass,
    test_commit_via_dash_c_checks_target_branch,
    test_session_cwd_on_main_is_checked,
    test_unreadable_input_fails_open,
]


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    failures = 0
    for command, should_block in CASES:
        blocked = run(command) == 2
        ok = blocked == should_block
        failures += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {'engel' if blocked else 'izin '} | {command}")
    for test in EXTRA_TESTS:
        try:
            test()
            print(f"OK   test  | {test.__name__}")
        except (AssertionError, OSError, KeyError) as exc:
            failures += 1
            print(f"FAIL test  | {test.__name__} {exc!r}")
    total = len(CASES) + len(EXTRA_TESTS)
    print(f"{total - failures}/{total} geçti")
    sys.exit(1 if failures else 0)
