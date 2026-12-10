# Review Checks — Adaptador Laravel

Checklist especializado para carregar em [`processes/phase-code-review.md`](../../../processes/phase-code-review.md) (§2, §3, §4, §5 e §7–§8) quando o adaptador `laravel` estiver acoplado ao projeto.

## §2 Code Quality & Patterns (Laravel)

- [ ] Tipagem explícita em APIs públicas PHP; sem `mixed`/tipos ausentes injustificados nem `@phpstan-ignore` sem justificativa quando o host usa análise estática.
- [ ] Controllers finos; validação de entrada no Form Request ou em `$request->validate()` simples, alinhado ao host; `create()`/`update()` recebem os dados validados (`$request->validated()` ou o retorno de `validate()`), não `$request->all()` — mesmo validada, a requisição pode trazer campos que não passaram pela validação.
- [ ] Autorização da ação explícita: `authorize()` do Form Request, policy, gate ou middleware do host. `$request->validate()` não autoriza; validação inline exige autorização por um desses meios.
- [ ] Estilo alinhado ao formatador do host (Pint ou outro) sem desabilitar regras sem justificativa.
- [ ] Sem `dd`, `dump`, `ray` ou `var_dump` deixados em código de produção.
- [ ] Facades/helpers usados de forma consistente com as camadas do host (sem furar fronteiras “sem Illuminate”).

## §3 Architecture & Layer Consistency (Laravel)

- [ ] Regras de negócio fora de controllers/views quando o projeto separa Actions/Commands/Domain.
- [ ] Policies/Gates (ou middleware de authz) aplicados nas rotas e ações sensíveis.
- [ ] Rotas nomeadas e geração de URL via `route()` (ou helper equivalente do host).
- [ ] Jobs/filas usados para trabalho lento ou externo quando o projeto já adota filas.
- [ ] Com Inertia/Livewire/Blade: contrato de props/views estável; domínio não embutido na camada de apresentação.

## §4 Bug Detection (Laravel)

- [ ] **N+1:** relações acessadas em loops sem eager loading adequado.
- [ ] **Mass assignment / vazamento:** atributos sensíveis expostos em JSON / `$hidden` ou `#[Hidden]` incompleto; `$fillable` / `#[Fillable]` amplo demais ou `$guarded` / `#[Guarded]` vazio sem necessidade.
- [ ] **Migrations:** coluna obrigatória ou única adicionada a tabela populada sem etapas seguras; migration já aplicada em ambiente compartilhado editada em vez de criada uma nova; backfill grande e não reexecutável dentro de migration, quando o host separa esses passos.
- [ ] **Segurança:** secrets em código ou props públicas de frontend; `env()` fora de `config/`; SQL raw sem binding; input sem validação; CSRF/auth bypass em rotas web.
- [ ] **Concorrência / jobs:** jobs sem idempotência onde retry é possível; exceções engolidas.

## §5 Testes (Laravel)

- [ ] Testes de feature cobrem authz (403) e validação, não só o caminho feliz.
- [ ] Factories/seeders de teste usados de forma isolada; sem depender de estado manual da máquina.
- [ ] **E2E (se houver):** convenção de seletores do projeto respeitada (sem acoplar a classes CSS voláteis).

## §7–§8 Quality Checks & Static Analysis (exemplos condicionais Laravel)

Execute **apenas** os scripts e ferramentas realmente instalados e confirmados no projeto host (`.claude/PROJECT_REFERENCE.md` / `composer.json` / `package.json`). Evite invocar binários ausentes ou `npx` sem `--no-install` em revisões não interativas.

Exemplos condicionais (somente quando a ferramenta existir):

```bash
vendor/bin/pint --test                          # ou o script composer de estilo do host
vendor/bin/phpstan analyse                      # Larastan/PHPStan, se configurado
php artisan test --compact                      # Pest/PHPUnit via Artisan
composer test                                   # se o host centraliza a suíte assim
npm run build                                   # somente se a mudança tocar o frontend bundlado pelo Laravel
```

Sinais comuns em análise estática Laravel/PHP:
- queries N+1 / lazy loading inesperado em caminhos quentes;
- tipos incompatíveis com PHPStan level do projeto;
- uso de APIs removidas/depreciadas da major do Laravel instalada.
