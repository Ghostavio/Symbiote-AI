---
name: dotnet-gen-controller
description: "Use quando precisar criar ou expandir um endpoint Web API .NET (controller fino ou Minimal API), contratos dedicados de Request/Response, interface de serviço, registro de DI e stub com NotImplementedException."
---

# Gerador de Controller .NET (`dotnet-gen-controller`)

## Diretrizes

1. **Stub de serviço com `NotImplementedException`**: sempre que criar um endpoint ligando o Controller a `I<Context>Service`, adicione a assinatura em `I<Context>Service` e crie ou atualize `Application/Services/Base/<Context>Service.cs` lançando `new NotImplementedException();`. Isso garante que o projeto compile durante o scaffold e deixa explícito que a regra de negócio será implementada em `dotnet-gen-service`.
2. **Contrato de Response dedicado por endpoint (e paridade OpenAPI × payload)**: cada endpoint precisa de `Application/Interfaces/Response/<Verb><Action>Response.cs` (tanto para payloads de dados quanto para itens paginados dentro de `<PagedResponse<{Verb}{Action}Response>>` ou confirmações de status `{ Code, Message }`), encapsulado em `<ApiResponse<T>>` quando o host usa envelope ou retornado diretamente (`<Verb><Action>Response`) quando o contrato do host é direto (e `<ApiErrorResponse>` nos erros — opções de replace: `ApiResponse<T>` / `PagedResponse<T>` / `ProblemDetails` ou o contrato do host). O tipo declarado em `[ProducesResponseType]` (registrado pelo `ApiExplorer`/OpenAPI) deve coincidir exatamente com o tipo serializado pelo controller em runtime: se o serviço devolve o DTO em `<ServiceResult<T>>` e o host usa envelope, envolva `result.Value` em `<ApiResponse<T>>` ao mapear o sucesso para HTTP (sem envolver duas vezes se o serviço já devolver o envelope); se o contrato for direto, declare o DTO no `[ProducesResponseType]` e retorne `result.Value` diretamente. Contratos explícitos mantêm a documentação OpenAPI/Swagger previsível e evitam vazar Entities.
3. **Respostas automáticas do pipeline (`400`, `401` e `403`)**:
   - **`400 Bad Request` (`[ApiController]`)**: um corpo inválido na desserialização ou model binding (ex.: valor incompatível com o tipo da propriedade) dispara `ModelStateInvalidFilter` e retorna `400 Bad Request` antes de chegar ao Service. Por padrão, `ApiBehaviorOptions.InvalidModelStateResponseFactory` retorna `ValidationProblemDetails` (RFC 9457) e não um wrapper customizado de `<ApiErrorResponse>`. Antes de declarar `<ApiErrorResponse>` no `400`, confira no host se `InvalidModelStateResponseFactory` é personalizada (ou se `SuppressModelStateInvalidFilter` está ativo) e documente o formato real retornado.
   - **`401 Unauthorized` e `403 Forbidden` (autenticação e autorização)**: nos handlers padrão do ASP.NET Core (ex.: `AddBearerToken`, `AddJwtBearer` sem customização), o tratamento de autorização/autenticação encerra `401` e `403` antes da action com **corpo vazio (0 bytes)**, enviando apenas status e cabeçalhos. Declarar `typeof(<ApiErrorResponse>)` — ou mesmo omitir o tipo em `[ProducesResponseType(StatusCodes.Status401Unauthorized)]`, pois o MVC ainda infere `ProblemDetails` no `ApiExplorer` — anuncia um JSON inexistente em runtime. Quando o pipeline do host retornar corpo vazio, declare `[ProducesResponseType(typeof(void), StatusCodes.Status401Unauthorized)]` e `[ProducesResponseType(typeof(void), StatusCodes.Status403Forbidden)]` (registrando `System.Void`); só declare `typeof(<ApiErrorResponse>)` se o host realmente escrever esse corpo (ex.: via `OnChallenge`/`OnForbidden`, `IAuthorizationMiddlewareResultHandler` ou `UseStatusCodePages` configurado).
4. **Controllers finos**: controllers herdam de `ControllerBase` (ou usam Minimal APIs, se o host adotar), aplicam autorização por atributos/políticas, extraem claims autenticadas do `ClaimsPrincipal` (`User.FindFirstValue(ClaimTypes.Email)` / `User.FindFirst(...)`) preenchido pelo pipeline de autenticação do ASP.NET Core — evitando `[FromHeader] string authorization` com decodificação manual de JWT, que burla o pipeline de auth — delegam para `_<context>Service.<MethodName>(request, ct)` e mapeiam o resultado de domínio/aplicação (`<ServiceResult<T>>`) para HTTP (`IActionResult` / `ActionResult<T>`), envolvendo `result.Value` em `<ApiResponse<T>>` quando o host usar envelope e o serviço devolver o DTO (ou retornando `result.Value` diretamente quando o contrato for direto), sem validação nem lógica de negócio no controller.
5. **Proteção de segredos e arquivos de ambiente (agente vs. código)**: para o **agente**, não leia nem edite `.env*`, `appsettings.*.local.json` nem `secrets.json` (use apenas `.env.example` / `appsettings.Example.json`); para o **código**, use `IConfiguration` / `IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets`, sem gravar credenciais fixas no código.

---

## Fluxo de execução

1. **Coletar entradas e inspecionar**: confirme o nome do endpoint e o contexto; inspecione `.slnx`/`.sln`, `*.csproj` (verifique `<Project Sdk="Microsoft.NET.Sdk.Web">` e pacotes como `Microsoft.AspNetCore.OpenApi` / `Swashbuckle.AspNetCore`), `Program.cs` (minimal hosting; confira se o host registra `AddControllers()`/`MapControllers()` com pasta `Controllers/` — como em `dotnet new webapi --use-controllers` — ou Minimal APIs, já que `dotnet new webapi` padrão não gera `Controllers/`; verifique também se o host personaliza `ApiBehaviorOptions.InvalidModelStateResponseFactory` ou define `SuppressModelStateInvalidFilter` para o `400`, e se os handlers/middlewares de autenticação e autorização — como `AddBearerToken`, `AddJwtBearer` (`OnChallenge`/`OnForbidden`), `IAuthorizationMiddlewareResultHandler` ou `UseStatusCodePages` — escrevem corpo JSON em `401`/`403` ou encerram com corpo vazio), controllers existentes (confirmando se o host encapsula sucessos em um envelope como `<ApiResponse<T>>` ou retorna o DTO `<Verb><Action>Response` diretamente), `Application/Interfaces/{Request,Response,Services}` e `Application/Services/Base/`. Esclareça detalhes faltantes: projeto API alvo, escopo (`Public`/`Private`/`Admin`) e versão (`v1` por padrão), verbo HTTP e rota, `[Authorize]`/`[AllowAnonymous]` e claims exigidas, além do formato base de Request/Response (`ClaimRequestBase`, `PaginationRequestBase`, `PaginationClaimRequestBase`).
2. **Pacotes e referências**: verifique `Application`, `Microsoft.AspNetCore.Authentication.JwtBearer` e `Swashbuckle.AspNetCore` (ou `Microsoft.AspNetCore.OpenApi`, conforme o host) no `.csproj`; adicione apenas as referências estritamente necessárias.
3. **Criar contratos** (com XML `<summary>`, `[JsonPropertyName("snake_case")]` e `[FromQuery(Name = "snake_case")]`):
   - **Request**: `Application/Interfaces/Request/<Verb><Action>Request.cs` (herdando `ClaimRequestBase` / `PaginationRequestBase` / `PaginationClaimRequestBase`, ou usando cursor `AfterId`/`Cursor` + `PageSize`, conforme necessário; endpoints paginados ou em lote devem respeitar limites máximos definidos para `pageSize` e coleções recebidas pela API, validados no `FluentValidation`).
   - **Response**: `Application/Interfaces/Response/<Verb><Action>Response.cs` (encapsulado em `<ApiResponse<{Verb}{Action}Response>>` ou `<PagedResponse<{Verb}{Action}Response>>` — ou contrato cursorado com `Items`, `HasNextPage` e `NextCursor` quando a UI precisar apenas saber se há próxima página com `pageSize + 1`, evitando `COUNT(*) OVER()` em alto volume — / `<Verb><Action>Response` direto e `<ApiErrorResponse>` — ex.: `ProblemDetails` / `ValidationProblemDetails` RFC 9457 — em `[ProducesResponseType]`, conforme o contrato do host):
     - Dados/paginação: construtor sem parâmetros e `public <Verb><Action>Response(<Domain>View view)` mapeando as propriedades.
     - Status/confirmação (quando o host adotar confirmações orientadas a enum): `[JsonPropertyName("code")] public int Code { get; set; }`, `[JsonPropertyName("message")] public string Message { get; set; }`, construtor sem parâmetros e `public <Verb><Action>Response(System.Enum enumValue) { Code = Convert.ToInt32(enumValue); Message = enumValue.GetDescription(); }`.
4. **Interface e stub do serviço**:
   - Crie/atualize `Application/Interfaces/Services/I<Context>Service.cs` (ou `IPublic<Context>Service` / `IPrivate<Context>Service`) com `Task<{ServiceResult}<{Verb}{Action}Response>> <MethodName>(<Verb><Action>Request request, CancellationToken ct = default);` (opções de replace: `ServiceResult<T>`, `Result<T>`, `OneOf<T, TError>` ou resultado de domínio do host — não use `IActionResult` na camada de serviço). O serviço devolve o DTO (`<Verb><Action>Response`) dentro de `<ServiceResult<T>>`, mantendo o envelope HTTP (`<ApiResponse<T>>`, quando adotado pelo host) sob responsabilidade do mapeamento no controller/handler.
   - Crie/atualize `Application/Services/Base/<Context>Service.cs` (`public class <Context>Service : I<Context>Service`, sem herdar de `Controller` ou `ControllerBase` para manter o serviço desacoplado do MVC) lançando `new NotImplementedException();`.
5. **Controller** (`<ApiProject>/Controllers/<Scope>/v1/<Context>Controller.cs`):

   ```csharp
   using System.Security.Claims;

   namespace <ApiProject>.Controllers.<Scope>;

   [ApiController]
   [Route("api/<scope_lower>/v1/[controller]")]
   public class <Context>Controller : ControllerBase
   {
       private readonly I<Context>Service _<context>Service;

       public <Context>Controller(I<Context>Service <context>Service)
       {
           _<context>Service = <context>Service;
       }

       [HttpPost("<subroute>")]
       [Authorize]
       // Mantenha [ProducesResponseType] e o corpo retornado abaixo no mesmo tipo:
       // - Host com envelope (exemplo abaixo): typeof(<ApiResponse<<Verb><Action>Response>>) + new <ApiResponse<<Verb><Action>Response>>(result.Value!)
       // - Host com contrato direto (sem envelope): typeof(<Verb><Action>Response) + result.Value
       [ProducesResponseType(typeof(<ApiResponse<<Verb><Action>Response>>), StatusCodes.Status201Created)]
       // Só declare apenas typeof(<ApiErrorResponse>) para 400 se o host usar ValidationProblemDetails como <ApiErrorResponse>
       // ou personalizar ApiBehaviorOptions.InvalidModelStateResponseFactory para emitir <ApiErrorResponse>;
       // caso contrário, documente também o formato real (ex.: ValidationProblemDetails para erro de model binding) ou alinhe a fábrica no host.
       [ProducesResponseType(typeof(<ApiErrorResponse>), StatusCodes.Status400BadRequest)]
       // Nos handlers padrão do ASP.NET Core (ex.: AddBearerToken / AddJwtBearer sem middleware ou eventos escrevendo corpo),
       // 401 e 403 encerram antes da action com corpo vazio (0 bytes).
       // Use typeof(void) para respostas vazias (omitir apenas o tipo ainda leva o MVC a inferir ProblemDetails no ApiExplorer);
       // só declare typeof(<ApiErrorResponse>) se o pipeline do host realmente serializar esse corpo (ex.: OnChallenge/OnForbidden, IAuthorizationMiddlewareResultHandler ou UseStatusCodePages).
       [ProducesResponseType(typeof(void), StatusCodes.Status401Unauthorized)]
       [ProducesResponseType(typeof(void), StatusCodes.Status403Forbidden)]
       // Inclua também Status404NotFound / Status409Conflict quando as regras do endpoint retornarem esses códigos
       public async Task<IActionResult> <MethodName>([FromBody] <Verb><Action>Request request, CancellationToken ct)
       {
           request.SetEmail(User.FindFirstValue(ClaimTypes.Email));
           var result = await _<context>Service.<MethodName>(request, ct);
           if (!result.IsSuccess)
               return StatusCode(result.StatusCode, result.Error);
           if (result.StatusCode == StatusCodes.Status204NoContent)
               return NoContent();
           // O serviço devolve <ServiceResult<<Verb><Action>Response>> (DTO).
           // Como o host usa envelope, envolva result.Value em <ApiResponse<T>> (ou use a fábrica de envelope do host) para alinhar com o 201 acima.
           // Se o contrato do host for o DTO direto (sem envelope), declare typeof(<Verb><Action>Response) no 201 e retorne StatusCode(result.StatusCode, result.Value).
           return StatusCode(result.StatusCode, new <ApiResponse<<Verb><Action>Response>>(result.Value!));
       }
   }
   ```

   - **Alinhamento de contrato (envelope vs. direto e Minimal APIs)**:
     - **Com envelope no host (`<ApiResponse<T>>`)**: o serviço devolve `<ServiceResult<{Verb}{Action}Response>>` (como no passo 4 e em `dotnet-gen-service`), o `201`/`200` declara `typeof(<ApiResponse<{Verb}{Action}Response>>)` e o controller envolve o sucesso em `new <ApiResponse<{Verb}{Action}Response>>(result.Value!)` (ou na fábrica equivalente do host). Se o host já usar `<PagedResponse<T>>` como envelope de topo ou se `I<Context>Service` já devolver `<ApiResponse<T>>`, não envolva duas vezes — mantenha `typeof(...)` e o corpo retornado idênticos.
     - **Com contrato direto (sem envelope)**: declare `[ProducesResponseType(typeof(<Verb><Action>Response), StatusCodes.Status201Created)]` e retorne `StatusCode(result.StatusCode, result.Value)`. Em Minimal APIs, aplique a mesma paridade entre `Produces<T>(...)` / `TypedResults` e o objeto serializado.

6. **DI e compilação**: registre `builder.Services.AddScoped<I<Context>Service, <Context>Service>();` em `Program.cs` (minimal hosting — ou em um método de extensão de DI chamado a partir de `Program.cs`) e execute `<BUILD_CMD>` (confirmado em `.claude/PROJECT_REFERENCE.md`, ex.: `dotnet build`).
7. **Próximos passos**: implemente a lógica em `dotnet-gen-service` e depois crie os testes em `dotnet-gen-test`.
