---
paths:
  - "frontend/**"
---

# Frontend kuralları

- React 19 + TypeScript (strict) + Vite. `any` yok; gerekiyorsa `unknown` + daraltma.
- **Sözleşme önce:** yeni uç nokta önce `src/api/types.ts` + `src/mocks/` MSW handler'ında tanımlanır. `src/api/generated.ts` elle düzenlenmez; `npm run gen:api` (backend'den `mindex openapi`) ile üretilir. `src/api/contract.ts` iki tarafı derleme zamanında bağlar.
- Lint `oxlint --deny-warnings` + `prettier --check` (`npm run lint`); ESLint yok. Biçimlendirme kancası düzenlenen dosyaya prettier uygular.
- Testler Vitest + Testing Library + MSW (`npm test`). Uçtan uca testler `e2e/` altında Playwright ile sahte API'ye karşı koşar; tarayıcı indirmesi (`npx playwright install`) Recep'in makinesinde yapılmaz, CI'da koşar.
- Bağımlılık `npm install <paket>` ile; `package-lock.json` commit edilir. Ağır paket eklemeden önce boyutunu PR açıklamasına yaz.
- Arayüz metinleri Türkçe. Tasarım kuralları `docs/09-design-system.md`; arayüz işinde `frontend-design`, `impeccable`, kod kalitesinde `react-best-practices`, `composition-patterns` skill'leri.
- Kullanıcıya LLM ya da forum metni gösterilirken HTML olarak işlenmez (`dangerouslySetInnerHTML` yok).
