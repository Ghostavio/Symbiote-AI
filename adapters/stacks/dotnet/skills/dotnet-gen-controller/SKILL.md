---
name: dotnet-gen-controller
description: "Scaffolding thin .NET Web API controllers, Request and mandatory Response DTOs (<Verb><Action>Response), I<Context>Service, DI registration, and NotImplementedException service stubs."
---

# .NET Controller Generator (`dotnet-gen-controller`)

## Hard Rules

1. **Mandatory `NotImplementedException` Service Stub**: Whenever adding an endpoint linking Controller -> `I<Context>Service`, add the signature to `I<Context>Service` AND create/update `Application/Services/Base/<Context>Service.cs` throwing `new NotImplementedException();`. Business logic belongs exclusively to [dotnet-gen-service](../dotnet-gen-service/SKILL.md).
2. **Mandatory Dedicated Response Contract**: Every endpoint **must** have `Application/Interfaces/Response/<Verb><Action>Response.cs` (for data payloads, paginated items inside `ResponsePaginationBase<{Verb}{Action}Response>`, and status/confirmation `{ Code, Message }` responses alike).
3. **Thin Controllers Only**: Controllers only route, authorize, extract claims/headers (`JsonWebTokenService.GetClaimValue(authorization, "email")`), and delegate to `_<context>Service.<MethodName>(request)` — zero validation or business logic.
4. **Zero `.env` Reads**: Never read `.env*` or `mcp_secrets.env` (only `.env-example` / `env-example.txt`); never hardcode credentials.

---

## Execution Protocol

1. **Collect Inputs & Inspect**: Require endpoint name + context; inspect `.slnx`/`.sln`, Web API projects, `Startup.cs`/`Program.cs`, controllers, `Application/Interfaces/{Request,Response,Services}`, and `Application/Services/Base/`. Clarify any missing detail: target API project, scope (`Public`/`Private`/`Admin`) + version (`v1` default), HTTP verb & route, `[Authorize]`/`[AllowAnonymous]` & headers, and Request/Response shape (`ClaimRequestBase`, `PaginationRequestBase`, `PaginationClaimRequestBase`).
2. **Packages/References**: Verify `Application`, `Microsoft.AspNetCore.Authentication.JwtBearer`, `Swashbuckle.AspNetCore` in `.csproj`; add only strictly required references.
3. **Create Contracts** (XML `<summary>` + `[JsonPropertyName("snake_case")]`, `[FromQuery(Name = "snake_case")]`):
   - **Request**: `Application/Interfaces/Request/<Verb><Action>Request.cs` (inherit `ClaimRequestBase` / `PaginationRequestBase` / `PaginationClaimRequestBase` as needed).
   - **Response**: `Application/Interfaces/Response/<Verb><Action>Response.cs` (wrapped in `ResponseApiSucess` or `ResponsePaginationBase<{Verb}{Action}Response>` / `ResponseApiError` in `[ProducesResponseType]`):
     - Data/paginated: parameterless constructor + `public <Verb><Action>Response(<Domain>View view)` mapping properties.
     - Status/confirmation: `[JsonPropertyName("code")] public int Code { get; set; }`, `[JsonPropertyName("message")] public string Message { get; set; }`, parameterless + `public <Verb><Action>Response(System.Enum enumValue) { Code = Convert.ToInt32(enumValue); Message = enumValue.GetDescription(); }`.
4. **Service Interface & Stub**:
   - Create/update `Application/Interfaces/Services/I<Context>Service.cs` (or `IPublic<Context>Service` / `IPrivate<Context>Service`) with `Task<IActionResult> <MethodName>(<Verb><Action>Request request);`.
   - Create/update `Application/Services/Base/<Context>Service.cs` (`public class <Context>Service : Controller, I<Context>Service`) throwing `new NotImplementedException();`.
5. **Controller** (`<ApiProject>/Controllers/<Scope>/v1/<Context>Controller.cs`):

   ```csharp
   namespace <ApiProject>.Controllers.<Scope>;

   [ApiController]
   [Route("api/<scope_lower>/v1/[controller]")]
   public class <Context>Controller : Controller
   {
       private readonly I<Context>Service _<context>Service;
       private readonly JsonWebTokenService _jsonWebTokenService;

       public <Context>Controller(I<Context>Service <context>Service, JsonWebTokenService jsonWebTokenService)
       {
           _<context>Service = <context>Service;
           _jsonWebTokenService = jsonWebTokenService;
       }

       [HttpPost("<subroute>")]
       [Authorize]
       [ProducesResponseType(typeof(ResponseApiSucess), StatusCodes.Status201Created)]
       [ProducesResponseType(typeof(ResponseApiError), StatusCodes.Status400BadRequest)]
       public async Task<IActionResult> <MethodName>([FromHeader] string authorization, [FromBody] <Verb><Action>Request request)
       {
           request.SetEmail(await _jsonWebTokenService.GetClaimValue(authorization, "email"));
           return await _<context>Service.<MethodName>(request);
       }
   }
   ```

6. **DI & Build**: Register `services.AddScoped<I<Context>Service, <Context>Service>();` in `Startup.cs` (`ConfigureServices`), then run `dotnet build`.
7. **Next Steps**: Implement logic in [dotnet-gen-service](../dotnet-gen-service/SKILL.md), then tests in [dotnet-gen-test](../dotnet-gen-test/SKILL.md).
