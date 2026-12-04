"""guard_bash.py için test vakaları.

Çalıştırma: python .claude/hooks/test_guard_bash.py
pytest adı nokta ile başlayan klasörleri (.claude) varsayılan olarak toplamaz;
bu yüzden CI bu dosyayı ayrı bir adım olarak açıkça çalıştırır.
Kancayı değiştiren her PR bu testi geçirmek zorundadır.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "guard_bash.py")
ROOT = os.path.dirname(os.path.dirname(HERE))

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
]


def run(command: str) -> int:
    payload = json.dumps({"tool_input": {"command": command}, "cwd": ROOT})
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


def test_unreadable_input_fails_open() -> None:
    result = subprocess.run(
        [sys.executable, GUARD], input="not json", capture_output=True, text=True
    )
    assert result.returncode == 0


EXTRA_TESTS = [
    test_settings_deny_powershell_and_bypass,
    test_commit_via_dash_c_checks_target_branch,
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
