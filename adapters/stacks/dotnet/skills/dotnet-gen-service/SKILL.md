---
name: dotnet-gen-service
description: "Use quando precisar implementar regras de negócio em Services .NET com validação FluentValidation, mapeamento de erros estruturados, contratos de Response e orquestração de acesso a dados/cache."
---

# Implementação de Service .NET (`dotnet-gen-service`)

## Diretrizes

1. **Erros e status estruturados (`<ApiErrorItem>`)**: todo erro ou retorno de status tratado precisa expor `{ code: (int)enumValue, message: enumValue.GetDescription() }`, garantindo rastreabilidade consistente para clientes e logs.
2. **Aderência estrita aos contratos `<Verb><Action>Response` e `<ServiceResult<T>>`**: serviços implementam `I<Context>Service` sem herdar de `Controller` ou `ControllerBase`, retornam por padrão o DTO `<Verb><Action>Response` (ou `<PagedResponse<{Verb}{Action}Response>>`) dentro de `<ServiceResult<T>>` e nunca `IActionResult` — deixando o eventual envelope HTTP `<ApiResponse<T>>` a cargo do controller/handler (só devolva `<ApiResponse<T>>` dentro de `<ServiceResult<T>>` se a assinatura de `I<Context>Service` no host adotar esse formato explicitamente, sem nunca envolver o payload duas vezes). Evite objetos anônimos (`new { ... }`), Entities cruas ou primitivos sem contrato para preservar tipagem forte e o contrato da API.
   - *Opções de replace*: `<ServiceResult<T>>` -> `ServiceResult<T>` / `Result<T>` / `OneOf<T, TError>`; `<ApiResponse>` -> `ApiResponse<T>` / `Result<T>`; `<PagedResponse<T>>` -> `PagedResponse<T>` / `PagedResult<T>`; `<ApiErrorResponse>` -> `ProblemDetails` / `ApiErrorResponse`; `<ApiErrorCode>` -> `ApiErrorCode` / `ErrorCode`.
3. **Regras de negócio orientadas a Enum**: mapeie cenários de validação e erro em `<ApplicationProject>/.../Enums/<ApiErrorCode>.cs` (`#region <MethodName>`, `<ENDPOINT>_<SERVICE>_<HTTP_STATUS>_<ERROR_NAME>`, XML `<summary>`, `[Description("...")]`). Não renumere valores existentes do enum para não quebrar clientes e integrações que dependem dos códigos numéricos. Respostas de sucesso/confirmação (`200 OK` / `201 Created`) podem usar DTOs ou enums próprios de confirmação do host sem precisar sobrecarregar um enum exclusivo de erro.
4. **Performance, camadas, consistência e assincronia**: falhe rápido com `FluentValidation` antes de executar I/O (incluindo limites máximos para `pageSize` e para coleções recebidas pela API); mantenha todo acesso a dados dentro de Models/Repositories (`<ReadDbContext>` para leituras tolerantes a consistência eventual, `<WriteDbContext>` para escritas e leituras críticas de consistência — como revogação de permissão, bloqueio de conta ou *read-your-writes*, já que réplicas assíncronas podem ter atraso — ex.: `ReplicaDbContext` / `OriginDbContext` ou um único `AppDbContext`, evitando `DbContext`/SQL direto nos Services), seguindo a estratégia de EF Core / Dapper do host (via `dotnet-gen-entity`); quando uma operação de negócio combinar escritas via EF Core e Dapper e precisar ser atômica, orquestre no Model/Repository compartilhando a mesma conexão e transação local de `<WriteDbContext>`; use `.AsNoTracking()` / projeções `.Select(...)` em leituras, `.AsSplitQuery()` quando múltiplos `.Include()` de coleção arriscarem explosão cartesiana, Redis Cache-Aside com escopo de chave por tenant/permissão, TTL explícito e estratégia de invalidação ativa para dados de referência quentes quando adotado, evite queries N+1, faça curto-circuito em paginações vazias e mantenha `async`/`await` ponta a ponta (evitando `.Result`, `.Wait()` ou `Task.Run` para não causar deadlocks ou esgotamento de threads).
5. **Validadores `FluentValidation` idiomáticos**: mantenha `Interfaces/Validator/<Verb><Action>ValidatorAsync.cs` legível e livre de acesso a banco ou efeitos colaterais de I/O. Prefira validadores built-in (`.NotEmpty()`, `.NotNull()`, `.EmailAddress()`, `.MinimumLength()`, `.MaximumLength()`, `.Length()`, `.GreaterThan()`, `.GreaterThanOrEqualTo()`, `.LessThan()`, `.LessThanOrEqualTo()`, `.InclusiveBetween()`, `.ExclusiveBetween()`, `.Matches()`, `.IsInEnum()`) em vez de lambdas `.Must(...)` redundantes para checagens básicas, vinculados com `.WithErrorCode(((int)<ApiErrorCode>.<ENUM>).ToString())` e `.WithMessage(<ApiErrorCode>.<ENUM>.GetDescription())` (ou à convenção de erros do host). Em endpoints paginados ou que recebem listas/arrays (`[FromBody]`/`[FromQuery]`), valide explicitamente o intervalo permitido de `pageSize` (ex.: `InclusiveBetween(1, MaxPageSize)`) e o tamanho máximo das coleções de entrada (ex.: `RuleFor(x => x.Ids.Count).LessThanOrEqualTo(MaxBatchSize)` quando não nulas) antes de qualquer I/O. Regras condicionais e compostas (`When(...)`, `Unless(...)`, `RuleFor(x => x)`, `.Must(...)`) são válidas quando a validação condicional ou cross-field do request realmente exigir (ex.: campos opcionais em `PATCH`, intervalos de data ou formatos de domínio). Checagens de estado de negócio que dependam de banco ou estado externo pertencem ao **Service**, não ao Validator.
6. **Proteção de segredos e arquivos de ambiente (agente vs. código)**: para o **agente**, não leia nem edite `.env*`, `appsettings.*.local.json` nem `secrets.json` (apenas `.env.example` / `appsettings.Example.json`); para o **código**, injete segredos via `IConfiguration` / `IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets`, sem gravar segredos fixos no código.

---

## Fluxo de execução

1. **Inspecionar componentes e regras**: leia `I<Context>Service.cs`, `<Context>Service.cs`, `Response/<Verb><Action>Response.cs` (crie via `dotnet-gen-controller` se ainda não existir), `Request/<Verb><Action>Request.cs`, `<ApiErrorCode>.cs`, `EnumExtensions.cs`, Models, serviços de cache e `Program.cs` (minimal hosting, lendo configurações via `IConfiguration` / `IOptions<T>`). Esclareça regras de negócio ou códigos HTTP ambíguos antes de implementar.
2. **Definir membros em `<ApiErrorCode>`**: adicione XML `<summary>` + `[Description("...")]` sob `#region <MethodName>`.
3. **Completar camadas inferiores e skills relacionadas**:
   - Entity, View, `DbSet` ou consulta em Model ausente -> utilize `dotnet-gen-entity`.
   - **Validator** (`Interfaces/Validator/<Verb><Action>ValidatorAsync.cs`): prefira checagens built-in do FluentValidation para regras básicas vinculadas a `(int)Enum` via `.WithErrorCode(...).WithMessage(...)` (usando `When(...)`/`Unless(...)`/`.Must(...)` apenas para validação condicional ou cross-field do request e mantendo checagens de estado de negócio no Service), convertendo falhas para `List<{ApiErrorItem}>` (`<ApiErrorResponse>`):

     ```csharp
     RuleFor(x => x.GetEmail())
         .NotEmpty()
             .WithErrorCode(((int)<ApiErrorCode>.<ENUM_EMPTY>).ToString())
             .WithMessage(<ApiErrorCode>.<ENUM_EMPTY>.GetDescription())
         .EmailAddress()
             .WithErrorCode(((int)<ApiErrorCode>.<ENUM_INVALID>).ToString())
             .WithMessage(<ApiErrorCode>.<ENUM_INVALID>.GetDescription());

     // Prefira validadores built-in para checagens básicas de nulo/tamanho/formato e limite explícito de pageSize/coleções
     // (ex.: RuleFor(x => x.PageSize).InclusiveBetween(1, 100); RuleFor(x => x.Ids.Count).LessThanOrEqualTo(100).When(x => x.Ids != null););
     // use When(...)/Unless(...)/.Must(...) para validação condicional ou cross-field do request e mantenha checagens de estado de negócio no Service.

     if (!validatorResult.IsValid)
     {
         // Toda regra do Validator acima deve vincular um (int)<ApiErrorCode> válido via .WithErrorCode(...);
         // se o host usar ValidationProblemDetails (RFC 9457) ou código textual, converta os erros diretamente para o contrato do host sem fallback silencioso para 0.
         var errors = validatorResult.Errors
             .Select(e => new <ApiErrorItem>(int.Parse(e.ErrorCode), e.ErrorMessage))
             .ToList();
         return <ServiceResult<{Verb}{Action}Response>>.BadRequest(new <ApiErrorResponse>(errors));
     }
     ```

     *(Ou `.Failure(StatusCodes.Status400BadRequest, ...)` / `HttpStatusCode.BadRequest`, sem chamar métodos de `ControllerBase` do MVC. Confirme com o usuário se o host usa `ValidationProblemDetails` ou um wrapper de erro compartilhado.)*
   - **Cache-Aside e Helpers**: extraia helpers privados (`Get<Entity>WithCacheAsync`) ou utilitários em `Application/Helper/`; injete configuração via `IConfiguration` / `IOptions<T>` e registre novos Models/Helpers em `Program.cs`. Ao adotar Redis Cache-Aside, defina sempre (1) **escopo de chave por tenant e permissão/usuário** quando aplicável (ex.: `<service>:<tenantId>:<permissionScope|userId>:<entity>:<id>`), (2) **TTL explícito** compatível com a volatilidade do dado, e (3) **estratégia de invalidação** após commit no `<WriteDbContext>` (remoção da chave afetada ou versionamento/epoch de chave) para garantir que uma permissão revogada ou conta bloqueada não continue sendo servida do cache.
4. **Implementar contratos de retorno**:
   - Status/confirmação: `return <ServiceResult<{Verb}{Action}Response>>.Created(new <Verb><Action>Response(<ConfirmationMessage>));` (ou DTO/enum de confirmação do host, sem precisar misturar sucesso em enum exclusivo de erro)
   - Item único: `return <ServiceResult<{Verb}{Action}Response>>.Ok(new <Verb><Action>Response(view));`
   - Paginado (defina e valide limites máximos explícitos para `pageSize` — além de `page >= 1` — e para coleções recebidas na requisição; em consultas de grande volume, meça o custo de `COUNT(*) OVER()` e, quando a interface precisar apenas saber se há próxima página, prefira paginação por cursor buscando `pageSize + 1` linhas para retornar `hasNextPage` sem contagem completa; quando o contrato exigir o total filtrado via `COUNT(*) OVER()` e a página vier vazia com deslocamento positivo `offset > 0`, faça `COUNT(*)` com os mesmos filtros — inclusive os do `JOIN` — ou retorne o total em um resultado separado via `QueryMultipleAsync`, aplicando curto-circuito apenas para pular consultas extras de enriquecimento quando `items.Count == 0`): `return <ServiceResult<{PagedResponse}<{Verb}{Action}Response>>>.Ok(new <PagedResponse<{Verb}{Action}Response>>(request.Page, request.PageSize, records, items.Select(x => new <Verb><Action>Response(x)).ToList()));`
   - **Paridade com o Controller/endpoint**: confirme que o tipo retornado dentro de `<ServiceResult<T>>` bate com o mapeamento HTTP e o `[ProducesResponseType]` / `Produces<T>()` do endpoint (`dotnet-gen-controller`) — envolvendo `result.Value` em `<ApiResponse<T>>` no controller quando o host usar envelope, ou declarando e serializando o DTO diretamente quando o contrato for direto.
5. **Compilar e seguir para os testes**: execute `<BUILD_CMD>` (confirmado em `.claude/PROJECT_REFERENCE.md`, ex.: `dotnet build`) e prossiga para `dotnet-gen-test`.
