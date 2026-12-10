# Adaptador de Stack — Laravel

Convenções recomendadas para projetos **Laravel** acoplados ao **Symbiote-AI**. Ao aplicar este adaptador via `simbiose`, incorpore apenas o que se alinha à versão do Laravel, ao PHP e às bibliotecas reais do projeto host no `.claude/PROJECT_REFERENCE.md` (ajuste Pint, PHPStan/Larastan, Pest/PHPUnit, filas e frontend).

## PHP e estilo Laravel

- **Versão e tipagem:** use a API da major version instalada do Laravel e do PHP; declare tipos em parâmetros, retornos e propriedades; prefira `declare(strict_types=1);` em código novo de domínio/aplicação quando o projeto já adota.
- **Estilo:** siga o formatador do projeto (em geral Laravel Pint). Não invente regras de estilo paralelas.
- **Artisan primeiro:** crie migrations, models, controllers, Form Requests, jobs e tests com `php artisan make:* --no-interaction` (e opções corretas), alinhado às convenções do host.
- **Facades e helpers:** use as facades/helpers Laravel onde o projeto já as usa; em camadas que o host marca como “sem framework”, respeite essa fronteira em vez de forçar Eloquent ou `Illuminate\*`.

## HTTP, validação e autorização

- **Controllers finos:** orquestrem Form Requests, policies/gates e serviços/commands; evite regras de negócio longas no controller.
- **Validação HTTP:** em fluxos simples, `$request->validate()` no controller é idiomático; use Form Request (ou equivalente do projeto) quando a validação for reutilizada ou mais complexa. `$request->validate()` só valida a entrada: a autorização da ação fica no `authorize()` do Form Request, em policy, gate ou middleware, conforme o host.
- **Policies / Gates:** proteja rotas e ações com o mecanismo de autorização já adotado; nunca confie só em ocultar UI.
- **Rotas nomeadas:** prefira rotas nomeadas e `route()` para URLs; registre middlewares no lugar certo (grupo de rotas / bootstrap).
- **API Resources:** em APIs JSON, prefira Eloquent API Resources (ou o serializador do host) em vez de expor models crus.

## Eloquent, banco e migrations

- **N+1:** ao carregar relações para listagens/detalhes, use eager loading (`with`, `loadMissing`) ou a estratégia do projeto; revise loops que disparam queries.
- **Mass assignment:** mantenha `$fillable` / `$guarded` ou os atributos equivalentes do Laravel 13 (`#[Fillable]`, `#[Guarded]`) e a seleção explícita de atributos alinhados ao host; não desative essa proteção sem necessidade. Casts não substituem mass assignment.
- **Casts:** usam-se para transformar valores (datas, enums, `encrypted`, etc.); para credenciais recuperáveis, prefira cast `encrypted` (ou vault do host). Marque atributos sensíveis com `$hidden` ou `#[Hidden]` na serialização.
- **Migrations e dados:** siga a prática do host. Backfill grande funciona melhor como comando ou job reexecutável; mudança pequena e determinística de dados pode ficar na migration, avaliando lock, transação e ordem de deploy. Não edite migration já aplicada em ambiente compartilhado — crie uma nova.
- **IDs:** siga o padrão do host (UUID, ULID, bigint). Não troque o esquema de chaves sem decisão explícita.

## Filas, jobs e efeitos colaterais

- **Trabalho lento fora do request:** e-mails, webhooks de saída, processamento pesado e integrações externas vão para jobs/filas quando o projeto as usa.
- **Idempotência:** jobs reexecutáveis devem tolerar retry; evite efeitos colaterais duplicados sem guarda.
- **Falhas:** configure `tries` / backoff / `failed()` de acordo com o risco; não engula exceções silenciosamente.

## Frontend acoplado (Blade, Livewire, Inertia)

Laravel frequentemente serve HTML via Blade, Livewire ou **Inertia**. Este adaptador cobre o backend PHP:

- Com **Inertia**, o contrato de props e as páginas ficam no adaptador da UI (`react` ou `svelte`); o Laravel valida, autoriza e devolve props tipadas/estáveis.
- Não misture lógica de domínio pesada em views Blade ou em callbacks de página Inertia.

## Organização (referência)

Quando o host organizar por domínio ou módulos, preserve o isolamento que ele já definiu. Uma referência comum (ajuste aos nomes reais do repo):

```text
app/
├── Http/           # Controllers, middleware, Form Requests
├── Models/         # Eloquent (ou Persistence do módulo)
├── Actions|…/      # Casos de uso / commands de aplicação
└── …
```

- **Regras puras:** preferíveis sem HTTP/Eloquent quando o projeto separa domínio.
- **Config:** chame `env()` só dentro de `config/`; no código da aplicação, use `config()`. Não hardcode chaves nem commite `.env`.

## Testes e comandos

### Comandos do projeto

Preencha `<LINT_CMD>`, `<TYPECHECK_CMD>`, `<TEST_CMD>`, `<E2E_CMD>`, `<BUILD_CMD>` e `<DEV_CMD>` no `.claude/PROJECT_REFERENCE.md` **apenas com ferramentas e scripts confirmados no host** (ex.: `vendor/bin/pint`, `vendor/bin/phpstan` se existir, `php artisan test`, `composer test` / `composer ci:check`, scripts npm do frontend quando o app os tiver). Este adaptador **não** declara `commands` no `adapter.json`, para o `simbiose`/`integrar` não preencher ferramentas não confirmadas.

### Feature / unit (Pest ou PHPUnit)

- Prefira testes de feature HTTP para fluxos autenticados e políticas; use factories do model em vez de inserts manuais opacos.
- Cubra caminhos felizes e falhas importantes (403, validação, estados inválidos); não exija cobertura cosmética.
- **Isolamento:** use o banco/transação/RefreshDatabase do projeto; não dependa de dados locais não versionados.

### E2E

Se houver Playwright (ou outro runner) no host, registre a convenção de seletores em `.claude/PROJECT_REFERENCE.md`. Em projetos que adotam [`docs/e2e.md`](../../../docs/e2e.md), use POM e `data-testid`.

## Preferências de editor (opcional)

O arquivo [`editor-settings.json`](editor-settings.json) traz overrides por linguagem (`[php]`, `[blade]`) para as extensões `open-southeners.laravel-pint` e `shufo.vscode-blade-formatter`. A extensão do Pint recorre a um Pint global quando o projeto não tem o binário (`laravel-pint.fallbackToGlobalBin`, ligado por padrão): em host sem Pint, não mescle a chave `[php]` ou desligue essa opção nas configurações do host. Os imports ficam com o próprio Pint (o preset `laravel` dele ordena e remove os não usados), por isso o arquivo não pede `source.organizeImports`. Mescle em `.cursor/settings.json` apenas mediante aprovação no plano de integração.
