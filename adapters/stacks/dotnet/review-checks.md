# Review Checks — Adaptador .NET

Checklist especializado para carregar em [`processes/phase-code-review.md`](../../../processes/phase-code-review.md) (§2, §3, §4, §5 e §7–§8) quando o adaptador `dotnet` estiver acoplado ao projeto.

## §2 Code Quality & Patterns (.NET)

- [ ] **Controllers finos:** apenas roteiam, autorizam, extraem claims/headers e delegam a `I<Context>Service`; sem validação manual ou regra de negócio no controller.
- [ ] **Contratos de Response obrigatórios:** todo endpoint retorna `<Verb><Action>Response` dentro de `ResponseApiSucess` ou `ResponsePaginationBase<{Verb}{Action}Response>` (sem Entities cruas, objetos anônimos ou primitivos sem contrato).
- [ ] **Erros orientados a `EnumErrosApi`:** todos os retornos tratados expõem `{ code: (int)enumValue, message: enumValue.GetDescription() }` via `ApiMessageItem`, sem renumeração de membros existentes do enum.
- [ ] **`FluentValidation` plano:** apenas regras built-in encadeadas diretamente em `RuleFor(x => x.<PropOrGetter>)` com `.WithErrorCode(...).WithMessage(...)`; sem blocos `When(..., () => { ... })` aninhados, `RuleFor(x => x)` de objeto inteiro ou `.Must(...)` redundante (checagens cross-field/estado ficam no Service).
- [ ] **Assincronia ponta a ponta:** sem `.Result`, `.Wait()` ou `Task.Run` bloqueando operações assíncronas.
- [ ] **Documentação:** XML `<summary>` presente em tipos/membros públicos e comentários naturais sem meta-comentários de IA.

## §3 Architecture & Layer Consistency (.NET)

- [ ] **Acesso a dados isolado em Models:** nenhum `DbContext` ou SQL direto dentro de Services ou Controllers.
- [ ] **Leitura vs escrita:** `*Replica` usado para leituras e `*Origin` para escritas/exclusões.
- [ ] **Split EF Core vs Dapper respeitado:** EF Core usado somente para operações simples em tabela única com `&&` planos (incluindo `ids.Contains`); `JOIN`s, `COUNT(*) OVER()` e queries/updates/deletes complexos com `OR` / `AND`/`OR` agrupados delegados a Dapper parametrizado.
- [ ] **Registro de DI e views:** toda nova Entity tem `<Name>View` (construtor sem parâmetros + construtor a partir da Entity + `[JsonIgnore] Records`), `DbSet<{Name}Entity>` no `DbContext` e `AddScoped` registrado em `Startup.cs`/`Program.cs`.
- [ ] **Escopo respeitado:** alterações mantidas nas camadas backend `.NET`, `*Tests/` e migrations autorizadas, sem editar arquivos fora do escopo da entrega.

## §4 Bug Detection (.NET)

- [ ] **Filtro `active = true` ausente:** leituras (EF Core e Dapper, incluindo tabelas em `JOIN`) sem filtro `active = true`, salvo exceção explícita documentada.
- [ ] **SQL Injection / LINQ indevido:** SQL montado com concatenação/interpolação de string sem `DynamicParameters`, ou uso de `.Include()` / LINQ `.Join()` no lugar de Dapper parametrizado (`= ANY(@ids)` PG / `IN @ids` SQL Server/MySQL).
- [ ] **N+1 e paginação:** queries em loop ou falta de curto-circuito quando a lista/contagem paginada é vazia.
- [ ] **Segredos e `.env`:** credenciais, tokens ou connection strings hardcoded, ou leitura/edição de `.env*` / `mcp_secrets.env` (permitido apenas `env-example.txt` / `.env-example`).
- [ ] **Stub esquecido:** endpoint pronto ainda lançando `NotImplementedException`.
- [ ] **Migrations (quando aplicável):** ausência de colunas de auditoria (`active`, `created_at`, `updated_at`), nomes acima de 63 bytes, falta de guardas de idempotência (`IF NOT EXISTS`, `pg_constraint`) ou `downgrade()` inseguro com FKs.

## §5 Testes (.NET)

- [ ] **Gate de prontidão:** Controller, endpoint e Service concreto existem e não lançam `NotImplementedException`.
- [ ] **Cobertura de 100% dos retornos tratados:** 1 `[Fact]` simples para cada regra do `FluentValidation` (`400`), cada ramo `EnumErrosApi` e cada ramo de sucesso (lista vazia, retorno populado, filtros, mutações).
- [ ] **Log via `ITestOutputHelper`:** todo `[Fact]` imprime o payload serializado (`code` + `message` ou dados) e `[PASS]`/`[FAIL]`.
- [ ] **Isolamento:** builders/fakers (`Bogus`) sem credenciais reais e sem dependência de estado externo; testes de Controller mockam `I<Context>Service` com `NSubstitute`.
- [ ] **Execução limpa:** `dotnet build` e `dotnet test` com 0 falhas e 0 skips.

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
- queries SQL não parametrizadas ou uso indevido de `.Include()` / `.Join()` em EF Core.
