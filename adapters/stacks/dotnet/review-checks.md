# Review Checks — Adaptador .NET

Checklist especializado para carregar em [`processes/phase-code-review.md`](../../../processes/phase-code-review.md) (§2, §3, §4, §5 e §7–§8) quando o adaptador `dotnet` estiver acoplado ao projeto.

## §2 Code Quality & Patterns (.NET)

- [ ] **Controllers finos:** herdam de `ControllerBase` (ou usam Minimal APIs), apenas roteiam, autorizam, extraem identidade via `ClaimsPrincipal` (`User.FindFirst(...)` / `User.FindFirstValue(...)`, nunca `[FromHeader] string authorization` com decodificação manual de JWT) e delegam a `I<Context>Service`; sem validação manual ou regra de negócio no controller.
- [ ] **Configuração e hospedagem modernas (.NET 8+):** usa `Program.cs` (minimal hosting), `IConfiguration` / `IOptions<T>` e `dotnet user-secrets` em vez de `Startup.cs` ou `DotNetEnv`.
- [ ] **Contratos de Response obrigatórios:** todo endpoint retorna `<Verb><Action>Response` dentro de `<ApiResponse>` (ou `<ApiResponse<T>>`) ou `<PagedResponse<{Verb}{Action}Response>>` — ou contrato equivalente configurado no host (sem Entities cruas, objetos anônimos ou primitivos sem contrato).
- [ ] **Respostas 400 automáticas (`[ApiController]` / `InvalidModelStateResponseFactory`):** antes de anunciar um `<ApiErrorResponse>` customizado em `[ProducesResponseType(..., StatusCodes.Status400BadRequest)]`, foi verificado se o host personaliza `ApiBehaviorOptions.InvalidModelStateResponseFactory` (ou usa `SuppressModelStateInvalidFilter`), garantindo que o contrato documentado reflita o formato real retornado em `ModelState` inválido (`ValidationProblemDetails` na fábrica padrão vs contrato customizado).
- [ ] **Erros orientados a `<ApiErrorCode>`:** todos os retornos tratados expõem `{ code: (int)enumValue, message: enumValue.GetDescription() }` via `<ApiErrorItem>`, sem renumeração de membros existentes do enum.
- [ ] **`FluentValidation` legível e sem I/O:** regras claras em `RuleFor(...)` com `.WithErrorCode(...).WithMessage(...)` (ou padrão de erros do host), preferindo validadores built-in sobre lambdas `.Must(...)` redundantes para checagens básicas; `When(...)`, `Unless(...)` e `.Must(...)` usados de forma criteriosa para validação condicional/cross-field do request, mantendo checagens de estado de negócio no Service.
- [ ] **Assincronia ponta a ponta:** sem `.Result`, `.Wait()` ou `Task.Run` bloqueando operações assíncronas.
- [ ] **Documentação:** XML `<summary>` presente em tipos/membros públicos e comentários naturais sem meta-comentários de IA.

## §3 Architecture & Layer Consistency (.NET)

- [ ] **Services desacoplados do MVC:** `<Context>Service : I<Context>Service` não herda de `Controller` ou `ControllerBase`, e `I<Context>Service` retorna resultado de domínio/aplicação (`<ServiceResult<T>>`), nunca `IActionResult`.
- [ ] **Composição no acesso a dados:** `<Name>Model` / `<Name>Repository` usa composição (injetando `DbContext`) e nunca herda de `<Name>Entity`.
- [ ] **Acesso a dados isolado em Models:** nenhum `DbContext` ou SQL direto dentro de Services ou Controllers.
- [ ] **Leitura vs escrita:** `<ReadDbContext>` usado para leituras e `<WriteDbContext>` para escritas/exclusões (ex.: `ReplicaDbContext` / `OriginDbContext`, quando o projeto separar leitura e escrita).
- [ ] **Acesso a dados (EF Core / Dapper) alinhado ao host:** respeita a estratégia do host (EF Core-first, Dapper-first ou híbrida), usando `.AsNoTracking()` / projeções `.Select(...)` em leituras EF Core, `.AsSplitQuery()` quando múltiplos `.Include()` de coleção arriscarem explosão cartesiana, e Dapper/SQL parametrizado (`DynamicParameters`) quando houver SQL customizado, CTEs ou funções de janela (`COUNT(*) OVER()`), replicando explicitamente eventuais filtros globais do `DbContext` (`HasQueryFilter`), pois queries Dapper não os herdam mesmo usando `Database.GetDbConnection()`.
- [ ] **Registro de DI, `DbSet` e Views (quando adotadas):** `DbSet<{Name}Entity>` no `DbContext`, `AddScoped` registrado em `Program.cs` (ou extensão de DI chamada a partir de `Program.cs`) e, quando o host adotar Views dedicadas / Dapper `COUNT(*) OVER()`, `<Name>View` correspondente com construtores e `[JsonIgnore] Records`.
- [ ] **Escopo respeitado:** alterações mantidas nas camadas backend `.NET`, `*Tests/` e migrations autorizadas, sem editar arquivos fora do escopo da entrega.

## §4 Bug Detection (.NET)

- [ ] **Soft-delete ausente (quando aplicável):** em tabelas e schemas que adotam soft-delete (`active = true`, `deleted_at IS NULL` ou `HasQueryFilter` no EF Core), leituras sem o filtro esperado e sem exceção documentada.
- [ ] **Isolamento multitenant e filtros globais em Dapper/SQL direto (quando aplicável):** em projetos multitenant ou com `HasQueryFilter` no EF Core (ex.: restrição à empresa/tenant do usuário autenticado), toda consulta Dapper/SQL direto — mesmo parametrizada e executada na conexão obtida via `Database.GetDbConnection()` do `DbContext` — identifica e preserva explicitamente as restrições de acesso (obtidas do contexto autenticado) em **leituras**, **junções (`JOIN`, incluindo tabelas relacionadas sujeitas a filtro)**, **contagens** (`COUNT(*)`, `COUNT(*) OVER()`, `QueryMultipleAsync`, sem revelar a existência de registros fora do escopo), **atualizações (`UPDATE`)** e **exclusões (`DELETE` / soft-delete)**; eventuais usos de `.IgnoreQueryFilters()` no EF Core são intencionais e justificados.
- [ ] **SQL Injection e consultas ineficientes:** SQL montado com concatenação/interpolação de string sem `DynamicParameters`/parametrização (`= ANY(@ids)` PG / `IN @ids` SQL Server/MySQL), explosão cartesiana em múltiplos `.Include()` sem `.AsSplitQuery()`, ou avaliação client-side acidental em LINQ.
- [ ] **Atomicidade em escritas híbridas (EF Core + Dapper):** quando uma operação de negócio combina escritas via EF Core e Dapper e exige atomicidade, ambas compartilham explicitamente a mesma conexão (`_writeDbContext.Database.GetDbConnection()`) e transação local (`BeginTransactionAsync` + `transaction: tx.GetDbTransaction()` no Dapper, envolvendo em `CreateExecutionStrategy()` se houver retry-on-failure).
- [ ] **N+1, limites de entrada e paginação:** queries em loop, ausência de validação de `page >= 1`, limite máximo de `pageSize` e **tamanho máximo de coleções recebidas pela API** antes de I/O, sintaxe de paginação incompatível com o SGBD (`LIMIT/OFFSET` vs `OFFSET ... FETCH NEXT`), uso de `COUNT(*) OVER()` em grande volume sem medição de custo ou quando uma paginação por cursor com `pageSize + 1` linhas (`hasNextPage`) bastaria para a UI, ou uso de `COUNT(*) OVER()` em contrato com total filtrado sem recalcular `COUNT(*)` com os mesmos filtros (inclusive do `JOIN` e de escopo/tenant) quando `items.Count == 0 && offset > 0` nem retornar o total em resultado separado (`QueryMultipleAsync`), mantendo curto-circuito apenas para pular queries extras de enriquecimento quando a página estiver vazia.
- [ ] **Segredos e arquivos de ambiente (código vs. agente):** no código, não há credenciais, tokens ou connection strings hardcoded, carregando configuração em runtime via `IConfiguration`/`IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets` (sem `DotNetEnv`); para o agente, não houve leitura nem edição de `.env*`, `appsettings.*.local.json` ou `secrets.json` (apenas `.env.example` / `appsettings.Example.json`).
- [ ] **Stub esquecido:** endpoint pronto ainda lançando `NotImplementedException`.
- [ ] **Migrations (quando aplicável):** ausência das colunas de auditoria/soft-delete adotadas pelo host (ex.: `active`, `created_at`, `updated_at`), nomes acima de 63 bytes (no PostgreSQL), falta de guardas de idempotência quando apropriado (`IF NOT EXISTS`, `pg_constraint`) ou reversão (`Down()` / rollback) insegura com FKs.

## §5 Testes (.NET)

- [ ] **Gate de prontidão:** Controller, endpoint e Service concreto existem e não lançam `NotImplementedException`.
- [ ] **Cobertura de 100% dos retornos tratados:** 1 `[Fact]` simples para cada regra do `FluentValidation` (`400`, incluindo limites máximos de `pageSize` e de coleções recebidas pela API), cada ramo `<ApiErrorCode>` e cada ramo de sucesso (lista vazia, retorno populado, filtros, paginação por cursor `hasNextPage` true/false e mutações).
- [ ] **Rollback em escritas híbridas EF Core + Dapper (quando aplicável):** operações atômicas que combinam EF Core e Dapper possuem teste em banco transacional real (Testcontainers ou SGBD do host, nunca EF `InMemory`) que provoca falha na segunda escrita e confirma o rollback da primeira.
- [ ] **Saída de teste limpa no CI:** testes não exigem `ITestOutputHelper` em todo `[Fact]` nem despejam payloads completos da resposta nos logs do CI (quando houver diagnóstico pontual, registra apenas metadados não sensíveis como cenário, status HTTP ou código de erro).
- [ ] **Isolamento e fidelidade:** builders/fakers (`Bogus`) sem credenciais reais e sem dependência de estado externo; testes de Controller mockam `I<Context>Service` com `NSubstitute` e validam propagação de claims ao request; queries Dapper/SQL específicas do provedor validadas em teste de integração isolado no mesmo mecanismo do host (Testcontainers/banco real), reservando SQLite em memória apenas para consultas compatíveis lendo sempre da mesma fonte de dados após mutações/exclusões.
- [ ] **Teste HTTP para corpo inválido (`[ApiController]`):** endpoints com `[FromBody]` possuem teste HTTP (ex.: `WebApplicationFactory`) enviando corpo inválido (como valor incompatível com o tipo da propriedade) e validando tanto o status `400` quanto a estrutura real da resposta, já que chamadas diretas ao método do controller pulam o model binding e o filtro automático de `ModelState`.
- [ ] **Execução limpa:** `<BUILD_CMD>` e `<TEST_CMD>` (confirmados em `.claude/PROJECT_REFERENCE.md`) com 0 falhas e 0 skips.

## §7–§8 Quality Checks & Static Analysis (exemplos condicionais .NET)

Execute **apenas** os comandos e ferramentas realmente confirmados no projeto host (`.claude/PROJECT_REFERENCE.md` / `*.sln` / `*.csproj`).

Exemplos condicionais (somente quando aplicável ao host):

```bash
dotnet format --verify-no-changes             # se o projeto adota dotnet format
dotnet build --no-restore                     # compilação e analyzers Roslyn configurados
dotnet test --no-build                        # suíte completa xUnit
```

Sinais comuns em análise estática C# / .NET:
- avisos de nulabilidade (`CS86xx`) e analyzers Roslyn habilitados no `.csproj` / `.editorconfig`;
- chamadas síncronas bloqueantes (`.Result`, `.Wait()`) em código assíncrono;
- queries SQL não parametrizadas, N+1 ou múltiplos `.Include()` de coleção sem `.AsSplitQuery()`.
