# Review Checks — Adaptador Svelte

Checklist especializado para carregar em [`processes/phase-code-review.md`](../../../processes/phase-code-review.md) (§2, §3, §4, §5 e §7–§8) quando o adaptador `svelte` estiver acoplado ao projeto.

## §2 Code Quality & Patterns (Svelte)

- [ ] Padrão de reatividade consistente com a versão do host (runes Svelte 5 **ou** legado Svelte 4 — sem mistura acidental).
- [ ] Props/events tipados quando houver TypeScript; sem `any` injustificado.
- [ ] Estado derivado via `$derived` / `$:` em vez de estado duplicado sincronizado por efeito.
- [ ] `$effect` / efeitos restritos a sincronização externa, com cleanup quando necessário.
- [ ] `{#each}` com chave estável de domínio (sem índice em listas dinâmicas).
- [ ] Sem imports mortos, código comentado obsoleto ou `console.log` em produção.

## §3 Architecture & Layer Consistency (Svelte)

- [ ] Helpers/regras puras separados de componentes de apresentação quando o host organiza assim.
- [ ] Componentes reutilizáveis centralizados (`lib` / design system), sem cópia entre features.
- [ ] Com **Inertia:** props tratadas como contrato; uso dos helpers `@inertiajs/svelte` do host; sem reimplementar navegação/XHR ad hoc.
- [ ] Com **SvelteKit:** dados sensíveis só no server; `load` e fronteiras server/client respeitadas.
- [ ] Estados de carregamento, vazio e erro tratados na UI dos fluxos críticos.

## §4 Bug Detection (Svelte)

- [ ] **Vazamentos:** listeners, timers ou subscriptions em efeitos sem cleanup.
- [ ] **Reatividade:** mutações que o compilador/runes não rastreiam (ex.: alterar campo aninhado sem padrão do host).
- [ ] **Listas:** reordenação/filtro quebrando estado de input por `key` inadequada.
- [ ] **Segurança:** XSS via `{@html}` sem sanitização; URLs dinâmicas em `href`/`src` sem validação de protocolo; secrets em `VITE_*` / env público.
- [ ] **Inertia:** props grandes demais ou dados sensíveis enviados ao cliente sem necessidade.

## §5 Accessibility & Tests (Svelte)

- [ ] HTML semântico, labels associados, `aria-label` em ícones, foco/teclado em overlays.
- [ ] Testes de componente focados em comportamento (quando existirem).
- [ ] **E2E:** convenção de seletores do projeto (sem acoplar a classes CSS voláteis).

## §7–§8 Quality Checks & Static Analysis (exemplos condicionais Svelte)

Execute **apenas** ferramentas confirmadas no host (`.claude/PROJECT_REFERENCE.md` / `package.json`). Evite `npx` sem `--no-install` contra bins ausentes.

Exemplos condicionais:

```bash
npm run check                                    # typecheck do host (ex.: SvelteKit: sync + svelte-check)
npm run lint                                     # somente se o host tiver um linter real separado
./node_modules/.bin/svelte-check                 # binário local, se instalado e sem script de check
npm test                                         # Vitest/Jest se configurado
npm run build                                    # Vite / SvelteKit build
npm run test:e2e                                 # Playwright ou runner E2E do host
```

Sinais comuns:
- erros de `svelte-check` / TypeScript em props e events;
- a11y warnings do compilador Svelte ignorados sem justificativa;
- imports de módulos server-only no cliente (SvelteKit).
