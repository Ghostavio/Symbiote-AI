# Adaptador de Stack — .NET

Convenções recomendadas para projetos backend **.NET / ASP.NET Core Web API** acoplados ao **Symbiote-AI**. Ao aplicar este adaptador via `simbiose`, incorpore apenas o que se alinha à versão do .NET, ao banco de dados e às bibliotecas reais do projeto host no `.claude/PROJECT_REFERENCE.md`.

## Padrões de nomenclatura e opções de replace

Os nomes entre `<...>` abaixo são placeholders padronizados no estilo C# / .NET (`PascalCase` para tipos e `_camelCase` para campos privados). Durante o `simbiose`, substitua-os pelos tipos e convenções reais do projeto host:

| Placeholder padrão (C# / .NET) | Opções de replace (padrão da linguagem) |
|---|---|
| `<ServiceResult<T>>` | `ServiceResult<T>`, `Result<T>`, `OneOf<T, TError>`, ou DTO de domínio |
| `<ApiResponse>` / `<ApiResponse<T>>` | `ApiResponse<T>`, `Result<T>`, ou retorno direto `ActionResult<T>` / DTO |
| `<PagedResponse<T>>` | `PagedResponse<T>`, `PagedResult<T>`, `PaginatedResponse<T>` |
| `<ApiErrorResponse>` | `ProblemDetails` / `ValidationProblemDetails` (RFC 9457), `ApiErrorResponse`, `ErrorResponse` |
| `<ApiErrorItem>` | `ApiErrorItem`, `ErrorDetail`, `ErrorMessage` |
| `<ApiErrorCode>` (`<ApplicationProject>/.../Enums/<ApiErrorCode>.cs`) | `ApiErrorCode`, `ErrorCode`, `DomainErrorCode`, ou códigos em `ProblemDetails` |
| `<Context>ServiceTestBase` | `<Context>ServiceTestBase`, `ServiceTestBase`, `IntegrationTestBase` |
| `<TestDbContextFactory>` | `InMemoryDbContextFactory`, `SqliteDbContextFactory`, `TestDbContextFactory` |
| `<WriteDbContext>` / `<ReadDbContext>` | `AppWriteDbContext` / `AppReadDbContext`, `OriginDbContext` / `ReplicaDbContext`, ou `AppDbContext` único |
| `_writeDbContext` / `_readDbContext` | `_originDatabase` / `_replicaDatabase`, `_primaryDbContext` / `_readOnlyDbContext`, `_dbContext` |
| Claims autenticadas (ASP.NET Core) | `User.FindFirstValue(ClaimTypes.Email)` (controller) e `ClaimsPrincipal` (testes) |
| Templates de configuração | `.env.example`, `appsettings.Example.json` (nunca ler `.env*`, `appsettings.*.local.json` ou `secrets.json`) |

## Arquitetura, camadas e contratos de API

- **Descoberta da variante Web API (Controllers vs Minimal APIs):** ao inspecionar `*.csproj` e `Program.cs`, verifique o atributo `Sdk` do projeto (`<Project Sdk="Microsoft.NET.Sdk.Web">`), pacotes como `Microsoft.AspNetCore.OpenApi` / `Swashbuckle.AspNetCore` e se o host registra `AddControllers()`/`MapControllers()` com pasta `Controllers/` (`dotnet new webapi --use-controllers`) ou endpoints Minimal API diretamente em `Program.cs` (padrão do `dotnet new webapi`).
- **Controllers finos:** controllers herdam de `ControllerBase` (ou usam Minimal APIs, conforme o projeto host), apenas roteiam, aplicam autorização (`[Authorize]`/`[AllowAnonymous]`), extraem claims do pipeline via `ClaimsPrincipal` (`User.FindFirst(...)` / `User.FindFirstValue(ClaimTypes.Email)`), delegam para `I<Context>Service` e traduzem `<ServiceResult<T>>` para HTTP (`IActionResult` / `ActionResult<T>`) — zero validação manual ou regra de negócio no controller.
- **Services desacoplados do MVC:** implementações em `Application/Services/Base/<Context>Service.cs` (`<Context>Service : I<Context>Service`) **nunca** herdam de `Controller` ou `ControllerBase` e `I<Context>Service` retorna tipos/resultados de domínio (`<ServiceResult<T>>`), nunca `IActionResult`.
- **Stub obrigatório no scaffold:** ao adicionar um endpoint conectando Controller → `I<Context>Service`, crie a assinatura na interface e o método correspondente em `Application/Services/Base/<Context>Service.cs` lançando `new NotImplementedException();` até a implementação concreta na camada de serviço.
- **Contratos dedicados de Request e Response:** cada endpoint deve possuir `<Verb><Action>Request` e `<Verb><Action>Response` dedicados, encapsulados em `<ApiResponse>` (ou `<ApiResponse<T>>`) ou `<PagedResponse<{Verb}{Action}Response>>` (e `<ApiErrorResponse>` nos retornos de erro, ex.: `ProblemDetails` / `ApiErrorResponse`). Nunca retorne Entities cruas, objetos anônimos (`new { ... }`) ou primitivos sem contrato.
- **Respostas 400 automáticas no ASP.NET Core (`[ApiController]`):** com `[ApiController]`, um corpo inválido na desserialização ou no model binding (por exemplo, um valor incompatível com o tipo da propriedade) dispara o `ModelStateInvalidFilter` e retorna `400 Bad Request` antes de chegar ao Service. Como a fábrica padrão (`ApiBehaviorOptions.InvalidModelStateResponseFactory`) retorna `ValidationProblemDetails` (RFC 9457) em vez de um wrapper customizado de `<ApiErrorResponse>`, confira sempre no host se `InvalidModelStateResponseFactory` é personalizada (ou se `SuppressModelStateInvalidFilter` está habilitado) antes de declarar `[ProducesResponseType(..., StatusCodes.Status400BadRequest)]`, documentando o formato real retornado ou alinhando a fábrica do host ao contrato esperado.
- **Erros e status orientados a Enum:** mapeie todo cenário de validação, erro ou confirmação em `<ApiErrorCode>` (ex.: `<ApplicationProject>/.../Enums/<ApiErrorCode>.cs`, com XML `<summary>` e `[Description("...")]`) e exponha `{ code: (int)enumValue, message: enumValue.GetDescription() }` via `<ApiErrorItem>`. Nunca renumere valores existentes do enum.
- **Documentação no código:** escreva XML `<summary>` e comentários humanos naturais em classes, propriedades e membros públicos, sem meta-comentários de IA.

## Validação, performance e Cache-Aside

- **`FluentValidation` idiomático antes de I/O:** mantenha `Interfaces/Validator/<Verb><Action>ValidatorAsync.cs` legível e livre de I/O/efeitos colaterais. Prefira validadores built-in diretamente em `RuleFor(x => x.<PropOrGetter>)` para checagens básicas (em vez de lambdas `.Must(...)` redundantes), com `.WithErrorCode(((int)<ApiErrorCode>.<ENUM>).ToString())` e `.WithMessage(<ApiErrorCode>.<ENUM>.GetDescription())` (ou a convenção de erros do host). Regras condicionais e compostas (`When(...)`, `Unless(...)`, `RuleFor(x => x)`, `.Must(...)`) são válidas quando há validação condicional ou cross-field do request (ex.: campos opcionais de `PATCH`, intervalos de data, formatos de domínio); checagens de estado de negócio que dependam de banco/serviços externos pertencem ao **Service**.
- **Execução assíncrona ponta a ponta:** use `async`/`await` em toda a cadeia — nunca bloqueie I/O com `.Result`, `.Wait()` ou `Task.Run`.
- **Performance, paginação e Cache-Aside:** evite queries N+1, valide `page >= 1` e defina **limites máximos explícitos** tanto para `pageSize` quanto para **coleções recebidas pela API** (listas/arrays em `[FromBody]` ou `[FromQuery]`) no `FluentValidation` antes de consultar o banco, faça curto-circuito apenas de consultas extras de enriquecimento quando a página estiver vazia e aplique Redis Cache-Aside (`Get<Entity>WithCacheAsync`) para dados de referência quentes quando o projeto usar Redis. Em consultas paginadas de grande volume, meça o custo de `COUNT(*) OVER()` (ex.: plano de execução / `EXPLAIN (ANALYZE, BUFFERS)` ou `SET STATISTICS IO ON`); quando a interface precisar apenas saber se há próxima página (`hasNextPage`), prefira **paginação por cursor (keyset)** buscando `pageSize + 1` linhas (`hasNextPage = rows.Count > pageSize`) para evitar a contagem completa e `OFFSET` profundo. Quando o contrato exigir o total filtrado e `COUNT(*) OVER()` retornar lista vazia com deslocamento positivo (`items.Count == 0 && offset > 0`), execute `COUNT(*)` com os mesmos filtros (inclusive os filtros do `JOIN`) ou retorne o total em um resultado separado (`QueryMultipleAsync`) em vez de devolver `0`.

## Dados, EF Core vs Dapper e Migrations

- **Entity + DbContext, projeções/Views e Composição no acesso a dados:** nunca exponha Entities cruas diretamente nos contratos da API (mapeie para DTOs de Response, projeções `.Select(...)` ou `<Name>View` quando o projeto adotar Views dedicadas). Quando o host adotar o padrão `<Name>View` / Dapper com paginação por janela, inclua construtor sem parâmetros, construtor `public <Name>View(<Name>Entity entity)` e `[JsonIgnore] public int Records { get; set; }`. Registre `DbSet<{Name}Entity>` no `DbContext` base (herdado por `<WriteDbContext>` e `<ReadDbContext>`, ex.: `OriginDbContext` / `ReplicaDbContext` ou `AppDbContext` único). Classes de acesso a dados (`<Name>Repository` / `<Name>Model`) usam **composição** (injetando o `DbContext` via construtor) e **nunca** herdam de `<Name>Entity`.
- **EF Core e Dapper (conforme convenção do host):**
  - Siga a estratégia de acesso a dados do projeto host (EF Core-first, Dapper-first ou híbrida). No **EF Core ORM** (`<ReadDbContext>` para leitura, `<WriteDbContext>` para escrita), são válidos projeções `.Select(...)`, `.Include()` (com `.AsNoTracking()` em leituras e `.AsSplitQuery()` quando múltiplos `.Include()` de coleção puderem causar explosão cartesiana), LINQ `.Join()`, predicados `OR` (`||`) e `ExecuteUpdateAsync`/`ExecuteDeleteAsync`.
  - Use **Dapper SQL parametrizado** (`DynamicParameters`, nunca concatenação de string ou interpolação sem parametrização; `= ANY(@ids)` no PostgreSQL ou `IN @ids` no SQL Server/MySQL) como complemento opcional quando o host adotar abordagem híbrida ou em consultas analíticas complexas, CTEs e funções de janela (`COUNT(*) OVER()`). Leituras Dapper rodam em `_readDbContext.Database.GetDbConnection()` (`QueryAsync<{Name}View>`) e escritas/exclusões em `_writeDbContext.Database.GetDbConnection()` (`ExecuteAsync`) — ex. de replace no padrão C#: `_replicaDatabase` / `_originDatabase`.
- **Atomicidade em escritas híbridas (EF Core + Dapper):** quando uma operação de negócio combinar escritas via EF Core e Dapper e precisar ser atômica, ambas devem compartilhar a **mesma conexão e transação local** de `<WriteDbContext>` (`await using var tx = await _writeDbContext.Database.BeginTransactionAsync(ct);`, passando `transaction: tx.GetDbTransaction()` — de `Microsoft.EntityFrameworkCore.Storage` — nas chamadas Dapper em `_writeDbContext.Database.GetDbConnection()`, e envolvendo o fluxo em `_writeDbContext.Database.CreateExecutionStrategy().ExecuteAsync(...)` quando o provedor habilitar retry-on-failure), realizando `await tx.CommitAsync(ct)` somente após todas as escritas sucederem.
- **Isolamento multitenant e filtros globais (`HasQueryFilter` vs. Dapper):** consultas Dapper não herdam `HasQueryFilter` do EF Core mesmo usando `Database.GetDbConnection()` do `DbContext`; uma query parametrizada ainda pode vazar dados ou contagens de outra empresa. Em hosts multitenant ou com filtros globais de acesso, identifique os filtros do `DbContext` e preserve-os explicitamente (a partir do contexto autenticado) em leituras, junções, contagens (`COUNT(*)` / `COUNT(*) OVER()`), atualizações e exclusões.
- **Soft-delete e colunas de auditoria (conforme schema do host):** aplique filtros de soft-delete (`active = true`, `deleted_at IS NULL` ou `HasQueryFilter(...)` no EF Core) e colunas de auditoria apenas nas tabelas e schemas em que o host adotar esse padrão, salvo exigência explícita de regra de negócio.
- **Migrations (EF Core Migrations por padrão em .NET; ou DbUp / FluentMigrator / Flyway, e Alembic apenas se o host adotar):**
  - Inspecione o histórico de migrations do host em ordem cronológica (`Migrations/` e `<DbContext>ModelSnapshot.cs` no EF Core; scripts/classes em DbUp, FluentMigrator ou Flyway; ou `alembic/env.py` + `alembic/versions/` somente se o host usar Alembic) e obtenha **confirmação explícita** do DDL/SQL de subida e reversão (`Up()`/`Down()`, scripts SQL ou `upgrade()`/`downgrade()`) antes de gerar qualquer migration.
  - Siga as colunas de auditoria/soft-delete adotadas pelo host quando aplicável (ex.: `active`, `created_at`, `updated_at`), nomes determinísticos (até 63 bytes no PostgreSQL: `pk_`, `fk_`, `idx_`, `idx_unic_`), guardas de idempotência quando apropriado (`IF NOT EXISTS`, `pg_constraint` quando aplicável, `DROP INDEX IF EXISTS <schema>.<index>`) e reversão (`Down()` / rollback) segura com FKs.

## Segurança e segredos

- **Hospedagem, configuração e autenticação modernas (.NET 8+):** adote `Program.cs` (minimal hosting), `IConfiguration` / `IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets` em desenvolvimento e `ClaimsPrincipal` (`User.FindFirst(...)`) do pipeline de autenticação — evitando padrões legados como `Startup.cs` (`ConfigureServices`), `DotNetEnv.Env.GetString(...)`, `[FromHeader] string authorization` com decodificação manual de JWT ou `new JsonWebTokenService(null!)` em testes.
- **Para o agente (segurança de arquivos de ambiente):** não leia nem edite `.env`, `.env.local`, `.env.development`, `.env.staging`, `.env.production`, `.env.*`, `appsettings.*.local.json` ou `secrets.json` — inspecione apenas templates como `.env.example`, `.env-example` ou `appsettings.Example.json`.
- **Para o código (configuração e segredos):** não grave credenciais, senhas, connection strings ou tokens hardcoded em código C#, SQL ou fixtures de teste; carregue valores sensíveis em runtime via `IConfiguration` / `IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets` (sem `DotNetEnv`).

## Fluxo recomendado com as skills `.NET` do adaptador

Para entregas multi-camada em projetos .NET, execute as skills deste adaptador na ordem de dependência (instaladas seletivamente pelo `simbiose` via `files.skills`, mantendo cada gate por camada):

1. [`dotnet-gen-entity`](skills/dotnet-gen-entity/SKILL.md) — Entity, projeção/View opcional, `DbSet` no `DbContext` e Model/Repository (EF Core / Dapper conforme convenção do host).
2. [`dotnet-gen-controller`](skills/dotnet-gen-controller/SKILL.md) — Controller fino, Request/Response DTOs, interface `I<Context>Service`, stub `NotImplementedException` e DI.
3. [`dotnet-gen-service`](skills/dotnet-gen-service/SKILL.md) — `<ApiErrorCode>`, `FluentValidation`, Cache-Aside e regras de negócio.
4. [`dotnet-gen-test`](skills/dotnet-gen-test/SKILL.md) — Gate de prontidão (sem `NotImplementedException`) e cobertura de 100% dos retornos tratados em xUnit.

## Organização (referência)

Preserve a divisão de projetos e namespaces já adotada no repositório host. Uma referência comum para backends .NET com migrations externas ou embutidas:

```text
<SolutionRoot>/
├── <Solution>.sln|.slnx
├── <ApiProject>/
│   ├── Controllers/<Scope>/v1/       # Controllers finos ([ApiController], ControllerBase)
│   └── Program.cs                    # Minimal hosting (.NET 8+): DI, DbContext, Auth, Swagger
├── Application/
│   ├── Data/{Entities,Views}/        # Entities mapeadas + Views + DbContext (e Migrations/ no EF Core)
│   ├── Interfaces/
│   │   ├── Enums/                    # <ApiErrorCode>
│   │   ├── Request/                  # <Verb><Action>Request
│   │   ├── Response/                 # <Verb><Action>Response
│   │   ├── Services/                 # I<Context>Service
│   │   └── Validator/                # <Verb><Action>ValidatorAsync
│   ├── Models/                       # Acesso a dados (EF Core vs Dapper)
│   └── Services/Base/                # Implementações de Service
├── <TestsProject>/                   # Testes xUnit (Controller + Service)
└── Migrations/ | Scripts/            # (EF Core Migrations, DbUp/FluentMigrator/Flyway; ou alembic/ se o host usar)
```

## Testes e comandos

### Comandos do projeto

Preencha `<BUILD_CMD>`, `<TEST_CMD>` e `<LINT_CMD>` no `.claude/PROJECT_REFERENCE.md` **apenas com comandos confirmados no host** (ex.: `dotnet build`, `dotnet test`, `dotnet format --verify-no-changes`). Este adaptador **não** declara `commands` no `adapter.json`, para que o `simbiose`/`integrar` não preencha ferramentas não confirmadas.

### Unitários e integração (xUnit)

- **Gate de prontidão:** pare antes de gerar testes se o Controller, o endpoint ou o método concreto do Service não existir ou ainda lançar `NotImplementedException`.
- **Cobertura direta e simples:** escreva 1 `[Fact]` direto por regra do `FluentValidation` (`400`), 1 `[Fact]` por ramo de erro de negócio do `<ApiErrorCode>` e 1 `[Fact]` por ramo de sucesso (lista vazia, retorno populado, filtros, mutações no banco).
- **Infraestrutura e isolamento:** use Request Builders (`Bogus.Faker("pt_BR")`), Entity Fakers, `NSubstitute` nos testes de Controller (validando status/corpo HTTP e propagação de claims extraídas ao request) e teste de integração isolado no mesmo mecanismo do host (ex.: **Testcontainers** ou banco de teste dedicado no mesmo SGBD) para SQL/Dapper específico do provedor — reservando SQLite em memória apenas para consultas compatíveis e garantindo que leituras após escrita/exclusão consultem a mesma fonte de dados (sem cópias anexadas dessincronizadas). Para operações atômicas combinando escritas EF Core + Dapper, inclua teste de integração em banco relacional com suporte real a transações (nunca EF Core `InMemory`, que não oferece transações reais) **provocando uma falha na segunda escrita** e **confirmando o rollback da primeira**.
- **Teste HTTP para model binding / corpo inválido:** chamar o método do controller diretamente em teste unitário pula o pipeline de model binding e o filtro automático de `[ApiController]`; portanto, para endpoints que recebem corpo (`[FromBody]`), inclua também um teste HTTP (ex.: `WebApplicationFactory<Program>` + `HttpClient`) enviando um corpo inválido (como um valor incompatível com o tipo da propriedade) e conferindo tanto o status `400` quanto a estrutura real da resposta (`ValidationProblemDetails` ou o `<ApiErrorResponse>` configurado em `InvalidModelStateResponseFactory`).
- **Diagnóstico opcional (`ITestOutputHelper`):** o uso de `ITestOutputHelper` é opcional apenas para diagnóstico pontual; não serialize nem imprima o payload completo da resposta nos logs do CI (para evitar expor dados de teste), registrando somente metadados não sensíveis quando necessário e deixando o relato de aprovação/falha sob responsabilidade das asserções do xUnit.

## Preferências de editor (opcional)

O arquivo [`editor-settings.json`](editor-settings.json) traz overrides apenas para `[csharp]` (`ms-dotnettools.csharp` com formatação ao salvar), respeitando o `.editorconfig` do repositório quando presente. Mescle em `.cursor/settings.json` apenas mediante aprovação no plano de integração.
