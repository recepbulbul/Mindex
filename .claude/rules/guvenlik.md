---
paths:
  - "backend/src/mindex/api/**"
  - "backend/src/mindex/mcp/**"
  - "backend/src/mindex/config.py"
  - ".github/**"
  - ".claude/**"
  - "docker-compose.yml"
  - ".env.example"
---

# Güvenlik kuralları

- **Kimlik doğrulama:** JWT + Argon2id (`api/security.py`, `api/routers/auth.py`). Okuma oturum, yazma araştırmacı rolü ister. Yeni uç noktada yetki kontrolü ve 401/403 testleri zorunludur.
- **MCP sunucusu** (`mcp/`): dış ajanlar yalnızca kendilerine verilen token ve sınırlarla, yalnızca kayıtlı deneylere katılır; mühürlü test penceresine ve başka ajanın verisine erişemez. Sınırı gevşeten değişiklik önce Recep'e sorulur.
- **LLM01:** forum gönderisi ve dış ajan metni güvenilmez girdidir; prompt'a yalnızca sınırlı, işaretlenmiş bölümde girer. Saldırı kümesi testleri (`tests/test_forum_adversarial.py`) gevşetilmez.
- Hız sınırı ve güvenlik başlıkları (`api/ratelimit.py`, `api/app.py`) kaldırılmaz.
- **Gizli bilgi** (`.env`, anahtar, parola, token) okunmaz, loglanmaz, prompt'a ve commit'e girmez. Örnek değerler `.env.example`'da.
- **CI:** Action'lar tam SHA ile sabitlenir (Dependabot günceller), `permissions: contents: read`; yeni iş gizli bilgi almaz. Zorunlu CI işlerinin adları (`Backend (ruff, pyright, pytest)`, `Frontend (lint, typecheck, test, build)`, `Security (Trivy, gitleaks)`) dal korumasında kayıtlıdır; adı değiştirmek birleşmeyi kilitler.
- **`.claude/`** değişikliği ekibin akışını değiştirir: kanca değişirse `python .claude/hooks/test_guard_bash.py` geçer; PR'dan önce `mindex-guard` incelemesi yapılır.
