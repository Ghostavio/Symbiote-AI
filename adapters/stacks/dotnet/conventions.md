# Adaptador de Stack — .NET

Convenções recomendadas para projetos backend **.NET / ASP.NET Core Web API** acoplados ao **Symbiote-AI**. Ao aplicar este adaptador via `simbiose`, incorpore apenas o que se alinha à versão do .NET, ao banco de dados e às bibliotecas reais do projeto host no `.claude/PROJECT_REFERENCE.md`.

## Arquitetura, camadas e contratos de API

- **Controllers finos:** controllers apenas roteiam, aplicam autorização (`[Authorize]`/`[AllowAnonymous]`), extraem claims/headers (ex.: `JsonWebTokenService.GetClaimValue(authorization, "email")`) e delegam para `I<Context>Service` — zero validação manual ou regra de negócio no controller.
- **Stub obrigatório no scaffold:** ao adicionar um endpoint conectando Controller → `I<Context>Service`, crie a assinatura na interface e o método correspondente em `Application/Services/Base/<Context>Service.cs` lançando `new NotImplementedException();` até a implementação concreta na camada de serviço.
- **Contratos dedicados de Request e Response:** cada endpoint deve possuir `<Verb><Action>Request` e `<Verb><Action>Response` dedicados, encapsulados em `ResponseApiSucess` ou `ResponsePaginationBase<{Verb}{Action}Response>` (e `ResponseApiError` nos retornos de erro). Nunca retorne Entities cruas, objetos anônimos (`new { ... }`) ou primitivos sem contrato.
- **Erros e status orientados a Enum:** mapeie todo cenário de validação, erro ou confirmação em `Application/Interfaces/Enum/EnumErrosApi.cs` (com XML `<summary>` e `[Description("...")]`) e exponha `{ code: (int)enumValue, message: enumValue.GetDescription() }` via `ApiMessageItem`. Nunca renumere valores existentes do enum.
- **Documentação no código:** escreva XML `<summary>` e comentários humanos naturais em classes, propriedades e membros públicos, sem meta-comentários de IA.

## Validação, performance e Cache-Aside

- **`FluentValidation` plano antes de I/O:** mantenha `Interfaces/Validator/<Verb><Action>ValidatorAsync.cs` plano, encadeando apenas validadores built-in diretamente em `RuleFor(x => x.<PropOrGetter>)` com `.WithErrorCode(((int)EnumErrosApi.<ENUM>).ToString())` e `.WithMessage(EnumErrosApi.<ENUM>.GetDescription())`.
  - Evite blocos `When(..., () => { ... })` aninhados, regras de objeto inteiro `RuleFor(x => x)` e lambdas `.Must(...)` customizados reimplementando checagens básicas. Validações cross-field ou de estado de negócio (ex.: "ao menos um campo atualizável" em `PATCH`) pertencem ao **Service**, não ao Validator.
- **Execução assíncrona ponta a ponta:** use `async`/`await` em toda a cadeia — nunca bloqueie I/O com `.Result`, `.Wait()` ou `Task.Run`.
- **Performance e Cache-Aside:** evite queries N+1, faça curto-circuito em paginações vazias e aplique Redis Cache-Aside (`Get<Entity>WithCacheAsync`) para dados de referência quentes quando o projeto usar Redis.

## Dados, EF Core vs Dapper e Migrations

- **Entity + View + DbContext:** toda Entity (`<Name>Entity`) deve possuir uma `<Name>View` correspondente com construtor sem parâmetros (para Dapper/serialização), construtor `public <Name>View(<Name>Entity entity)` e `[JsonIgnore] public int Records { get; set; }`, além de `DbSet<{Name}Entity>` registrado no `DbContext` base (herdado por `*Origin` e `*Replica`).
- **Split EF Core ORM vs Dapper SQL parametrizado:**
  - Use **EF Core ORM** (`*Replica` para leitura, `*Origin` para escrita) **somente** para operações simples em **tabela única** com filtros `&&` (`AND`) planos (incluindo `IN` simples via `ids.Contains(x.Prop)` combinado apenas com `&&`).
  - Use **Dapper SQL parametrizado** (`DynamicParameters`; `= ANY(@ids)` no PostgreSQL ou `IN @ids` no SQL Server/MySQL; nunca concatenação de string, `.Include()` ou LINQ `.Join()`) para qualquer `JOIN`, paginação com janela (`COUNT(*) OVER()`), subqueries/CTEs ou `SELECT`/`UPDATE`/`DELETE` complexos com `OR` (`||`) ou predicados `AND`/`OR` agrupados (incluindo `ExecuteUpdateAsync`/`ExecuteDeleteAsync` complexos). Leituras rodam em `_ReplicaDatabase.Database.GetDbConnection()` (`QueryAsync<{Name}View>`) e escritas/exclusões complexas em `_OriginDatabase.Database.GetDbConnection()` (`ExecuteAsync`).
- **Filtro padrão `active = true`:** toda query de leitura (EF Core e Dapper, incluindo cada tabela em `JOIN` que possua coluna `active`) deve filtrar `active = true`, salvo exigência explícita de regra de negócio.
- **Migrations (Alembic ou EF Core Migrations, conforme o host):**
  - Inspecione `alembic/env.py` + `alembic/versions/` em ordem cronológica (ou histórico equivalente do projeto) e obtenha **confirmação explícita** do SQL de `upgrade()`/`downgrade()` antes de gerar qualquer migration.
  - Exija colunas de auditoria (`active`, `created_at`, `updated_at`), nomes determinísticos com até 63 bytes (`pk_`, `fk_`, `idx_`, `idx_unic_`), guardas de idempotência (`IF NOT EXISTS`, `pg_constraint` quando aplicável, `DROP INDEX IF EXISTS <schema>.<index>`) e `downgrade()` seguro com FKs.

## Segurança e segredos

- Nunca leia ou edite `.env`, `.env.local`, `.env.development`, `.env.staging`, `.env.production`, `.env.*` ou `mcp_secrets.env` — inspecione apenas templates como `env-example.txt`, `.env-example` ou `.env.example`.
- Nunca hardcode credenciais, senhas, connection strings ou tokens em código C#, SQL ou fixtures de teste.

## Fluxo recomendado com as skills `.NET` do adaptador

Para entregas multi-camada em projetos .NET, execute as skills deste adaptador na ordem de dependência (instaladas seletivamente pelo `simbiose` via `files.skills`, mantendo cada gate por camada):

1. [`dotnet-gen-entity`](skills/dotnet-gen-entity/SKILL.md) — Entity, View, `DbSet` no `DbContext` e Model (split EF Core vs Dapper).
2. [`dotnet-gen-controller`](skills/dotnet-gen-controller/SKILL.md) — Controller fino, Request/Response DTOs, interface `I<Context>Service`, stub `NotImplementedException` e DI.
3. [`dotnet-gen-service`](skills/dotnet-gen-service/SKILL.md) — `EnumErrosApi`, `FluentValidation` plano, Cache-Aside e regras de negócio.
4. [`dotnet-gen-test`](skills/dotnet-gen-test/SKILL.md) — Gate de prontidão (sem `NotImplementedException`), cobertura de 100% dos retornos tratados em xUnit e log obrigatório via `ITestOutputHelper`.

## Organização (referência)

Preserve a divisão de projetos e namespaces já adotada no repositório host. Uma referência comum para backends .NET com migrations externas ou embutidas:

```text
<SolutionRoot>/
├── <Solution>.sln|.slnx
├── <ApiProject>/
│   ├── Controllers/<Scope>/v1/       # Controllers finos ([ApiController])
│   └── Startup.cs | Program.cs       # DI, DbContext, Auth, Swagger
├── Application/
│   ├── Data/{Entities,Views}/        # Entities mapeadas + Views + DbContext
│   ├── Interfaces/
│   │   ├── Enum/                     # EnumErrosApi
│   │   ├── Request/                  # <Verb><Action>Request
│   │   ├── Response/                 # <Verb><Action>Response
│   │   ├── Services/                 # I<Context>Service
│   │   └── Validator/                # <Verb><Action>ValidatorAsync
│   ├── Models/                       # Acesso a dados (EF Core vs Dapper)
│   └── Services/Base/                # Implementações de Service
├── <TestsProject>/                   # Testes xUnit (Controller + Service)
└── alembic/                          # (quando migrations forem gerenciadas via Alembic)
```

## Testes e comandos

### Comandos do projeto

Preencha `<BUILD_CMD>`, `<TEST_CMD>` e `<LINT_CMD>` no `.claude/PROJECT_REFERENCE.md` **apenas com comandos confirmados no host** (ex.: `dotnet build`, `dotnet test`, `dotnet format --verify-no-changes`). Este adaptador **não** declara `commands` no `adapter.json`, para que o `simbiose`/`integrar` não preencha ferramentas não confirmadas.

### Unitários e integração (xUnit)

- **Gate de prontidão:** pare antes de gerar testes se o Controller, o endpoint ou o método concreto do Service não existir ou ainda lançar `NotImplementedException`.
- **Cobertura direta e simples:** escreva 1 `[Fact]` direto por regra built-in do `FluentValidation` (`400`), 1 `[Fact]` por ramo de erro de negócio do `EnumErrosApi` e 1 `[Fact]` por ramo de sucesso (lista vazia, retorno populado, filtros, mutações no banco).
- **Infraestrutura e isolamento:** use Request Builders (`Bogus.Faker("pt_BR")`), Entity Fakers, `NSubstitute` + `FluentAssertions` nos testes de Controller e SQLite em memória (com sincronização de schemas anexados quando houver `JOIN` em Dapper).
- **Log obrigatório (`ITestOutputHelper`):** todo `[Fact]` deve registrar no output do teste o conteúdo serializado da resposta (`code` + `message` ou payload) e o status `[PASS]`/`[FAIL]`.

## Preferências de editor (opcional)

O arquivo [`editor-settings.json`](editor-settings.json) traz overrides apenas para `[csharp]` (`ms-dotnettools.csharp` com formatação ao salvar), respeitando o `.editorconfig` do repositório quando presente. Mescle em `.cursor/settings.json` apenas mediante aprovação no plano de integração.
