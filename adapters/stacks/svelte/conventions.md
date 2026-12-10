# Adaptador de Stack — Svelte

Convenções recomendadas para projetos **Svelte** acoplados ao **Symbiote-AI**. Ao aplicar este adaptador via `simbiose`, incorpore apenas o que se alinha à versão do Svelte (Svelte 5 é o padrão atual; SvelteKit 3 e `@inertiajs/svelte` 3 exigem Svelte 5), ao bundler (Vite, SvelteKit) e às bibliotecas reais do projeto host no `.claude/PROJECT_REFERENCE.md`.

## Componentes e reatividade

- **Svelte 5 (runes):** prefira `$state`, `$derived`, `$effect` e `$props` / `$bindable`; evite misturar padrões legados de `let` reativo e stores sem necessidade.
- **Sintaxe Svelte 4 (legado):** o Svelte 5 ainda compila por componente a sintaxe legada (`let`, `$:`, `on:click`, `<slot>`, `export let`); preserve-a onde o host ainda a usa e **não migre sem decisão explícita**.
- **Props e eventos:** contratos claros nas fronteiras do componente; em TypeScript, tipagem explícita de props/events; evite `any` injustificado.
- **`$effect` com parcimônia:** use efeitos para sincronizar com o mundo externo (APIs do browser, timers, SDKs), com cleanup quando o efeito registra algo (listener, timer, assinatura); lógica disparada por ação do usuário pertence a handlers, não a efeitos.
- **Estado mínimo:** derive valores com `$derived` / `$:` em vez de duplicar estado sincronizado; eleve estado só quando compartilhado de verdade. Objeto/array em `$state` é reativo em profundidade; use `$state.raw` quando quiser exigir reatribuição.
- **Listas:** use `{#each}` com chave estável de domínio, como `{#each itens as item (item.id)}` (nunca índice em listas dinâmicas, filtráveis ou reordenáveis).

## Organização por feature (referência)

Quando o projeto organizar por feature ou páginas, mantenha UI desacoplada de regras puras:

```text
src/
├── lib/components/   # UI reutilizável
├── lib/utils/        # Helpers puros
├── routes/|pages/    # Telas (SvelteKit) ou pages (SPA / Inertia)
└── …
```

- **Helpers puros:** sem dependência de `window`/DOM quando testáveis unitariamente.
- **Compartilhados:** evite duplicar botões, formulários e layouts entre features; centralize no design system / `lib` do host.

## Estilização, idioma e acessibilidade

- **Idioma da UI:** siga o idioma configurado no projeto (padrão pt-BR com acentuação correta).
- **Estilização:** preserve a estratégia do host (Tailwind, CSS scoped de Svelte, design tokens); não introduza outro sistema de estilo sem acordo.
- **Acessibilidade:** HTML semântico (`<button>`, `<a href>`, `<label for>`), `aria-label` em controles só com ícone, foco/teclado em diálogos e menus. Para E2E, siga a convenção de seletores do projeto (nunca acoplar testes a classes CSS voláteis).

## Acoplamento com Inertia (opcional)

Muitos apps **Laravel + Inertia + Svelte** acoplam este adaptador junto com `stacks/laravel`:

- Páginas Inertia vivem no frontend (ex.: `resources/js/pages`); props vêm do backend — trate-as como contrato versionável.
- Use as primitivas do `@inertiajs/svelte` adotadas pelo host (`<Form>`, `router`, `useForm`, visitas, deferred props) em vez de reinventar XHR.
- Não coloque regras de negócio de servidor no cliente; validação de UI complementa, não substitui, a validação no Laravel.
- SSR/Vite: siga o pipeline do host (`@inertiajs/vite`, manifest); se a UI não aparecer após mudança de assets, rebuild/`npm run dev` conforme o projeto.

## SvelteKit (quando aplicável)

- Respeite `load` functions, `+page`/`+layout` e fronteiras server/client do Kit.
- Dados sensíveis ficam só no server. Tudo que é `VITE_*` (Vite e Inertia), `PUBLIC_*` (SvelteKit 2 via `$env/.../public`) ou declarado com `public: true` em `src/env.ts` (SvelteKit 3 via `$app/env/public`) vai para o cliente: nunca ponha secret aí.
- Evite estado em variável de módulo no server (fica compartilhado entre requisições).

## Testes e comandos

### Comandos do projeto

Preencha `<LINT_CMD>`, `<TYPECHECK_CMD>`, `<TEST_CMD>`, `<E2E_CMD>`, `<BUILD_CMD>` e `<DEV_CMD>` no `.claude/PROJECT_REFERENCE.md` **apenas com scripts confirmados** no `package.json` do host. No template oficial do SvelteKit, o script `check` costuma ser a checagem de tipos (inclui `svelte-kit sync` e pode usar `jsconfig.json`); mapeie-o para `<TYPECHECK_CMD>` quando for o caso, e só preencha `<LINT_CMD>` se existir um linter real separado. Evite `npx` sem `--no-install` (pode baixar fora do lockfile). Este adaptador **não** declara `commands` no `adapter.json`, para o `simbiose`/`integrar` não preencher ferramentas não confirmadas.

### Componentes / unitários

- Teste comportamento visível e interações; prefira queries acessíveis quando usar Testing Library / Vitest.
- Mocke fronteiras (HTTP, Inertia router) em vez de detalhes internos do compilador Svelte.

### E2E

Se o host adotar [`docs/e2e.md`](../../../docs/e2e.md), use POM e `data-testid`. Caso contrário, registre a convenção em `.claude/PROJECT_REFERENCE.md`.

## Preferências de editor (opcional)

O arquivo [`editor-settings.json`](editor-settings.json) traz overrides para `[svelte]`, `[typescript]`, `[javascript]` e `[css]`. A chave `[svelte]` usa a extensão Svelte; as demais assumem Prettier/ESLint no host — se o projeto formata com outra ferramenta (ex.: `vp check` no starter Laravel + Svelte), mescle só o que fizer sentido. Mescle em `.cursor/settings.json` apenas mediante aprovação no plano de integração.
