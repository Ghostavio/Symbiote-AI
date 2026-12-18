---
name: dotnet-gen-service
description: "Performant .NET Service implementation with simple, flat built-in FluentValidation request validators, EnumErrosApi numeric ID + message returns, strict <Verb><Action>Response adherence, and Cache-Aside/Model orchestration."
---

# .NET Service Implementation (`dotnet-gen-service`)

## Hard Rules
1. **Structured Enum ID + Message (`ApiMessageItem`)**: Every handled error or status return **must** expose `{ code: (int)enumValue, message: enumValue.GetDescription() }`.
2. **Strict `<Verb><Action>Response` Contract Adherence**: Always return `<Verb><Action>Response` inside `ResponseApiSucess` (or `ResponsePaginationBase<{Verb}{Action}Response>`). Never return anonymous objects (`new { ... }`), raw Entities, or uncontracted primitives.
3. **Enum-Driven Business Rules**: Map every validation/error/status scenario in `Application/Interfaces/Enum/EnumErrosApi.cs` (`#region <MethodName>`, `<ENDPOINT>_<SERVICE>_<HTTP_STATUS>_<ERROR_NAME>`, XML `<summary>`, `[Description("...")]`). Never renumber existing enum values.
4. **Performance & Layering**: Fail fast with FluentValidation before I/O; keep all data access inside Models (`*Replica` for reads, `*Origin` for writes; never direct `DbContext`/SQL in Services), restricting EF Core ORM to simple single-table `&&`-only operations (including simple `IN`) and delegating `JOIN`s, `COUNT(*) OVER()`, and complex `SELECT`/`UPDATE`/`DELETE` with `AND`/`OR` predicates to parameterized Dapper SQL (via [dotnet-gen-entity](../dotnet-gen-entity/SKILL.md)); use Redis Cache-Aside for hot reference data; avoid N+1; short-circuit empty paginated sets; use `await` end-to-end (never `.Result`, `.Wait()`, or `Task.Run`).
5. **Simple, Flat FluentValidation Request Validators**: Keep `Interfaces/Validator/<Verb><Action>ValidatorAsync.cs` flat and easy to read/edit. Chain only simple built-in FluentValidation rules directly on `RuleFor(x => x.<PropOrGetter>)` (`.NotEmpty()`, `.NotNull()`, `.EmailAddress()`, `.MinimumLength()`, `.MaximumLength()`, `.Length()`, `.GreaterThan()`, `.GreaterThanOrEqualTo()`, `.LessThan()`, `.LessThanOrEqualTo()`, `.InclusiveBetween()`, `.ExclusiveBetween()`, `.Matches()`, `.IsInEnum()`), each bound with `.WithErrorCode(((int)EnumErrosApi.<ENUM>).ToString())` and `.WithMessage(EnumErrosApi.<ENUM>.GetDescription())`. **Forbidden** in validators: nested `When(..., () => { ... })` blocks, whole-object `RuleFor(x => x)` with helper predicates (e.g., `.Must(HasAtLeastOneUpdatableField)`), and custom `.Must(x => ...)` lambdas reimplementing basic checks (e.g., `!string.IsNullOrWhiteSpace(x)`, `x!.Trim().Length > 1 && x.Trim().Length < 100`, `x!.Length <= 255`). Built-in format/length validators already skip `null` by default (and `.NotEmpty()` already rejects `null`, `""`, and whitespace); cross-field or business-state checks (e.g., "at least one updatable field" in `PATCH`) belong in the **Service**, not the Validator.
6. **Zero `.env` Reads**: Never read `.env*` or `mcp_secrets.env`; never hardcode secrets.

---

## Execution Protocol

1. **Inspect Components & Rules**: Read `I<Context>Service.cs`, `<Context>Service.cs`, `Response/<Verb><Action>Response.cs` (create via [dotnet-gen-controller](../dotnet-gen-controller/SKILL.md) if missing), `Request/<Verb><Action>Request.cs`, `EnumErrosApi.cs`, `EnumExtensions.cs`, Models, Cache services, and `Startup.cs`. Clarify ambiguous business rules or HTTP statuses first.
2. **Define `EnumErrosApi` Members**: Add XML `<summary>` + `[Description("...")]` under `#region <MethodName>`.
3. **Complement Lower Layers & Sibling Skills**:
   - Missing Entity/View/`DbSet`/Model query -> invoke [dotnet-gen-entity](../dotnet-gen-entity/SKILL.md).
   - **Validator** (`Interfaces/Validator/<Verb><Action>ValidatorAsync.cs`): keep rules flat using built-in FluentValidation checks bound to `(int)Enum` via `.WithErrorCode(...).WithMessage(...)`, and map failures to `List<ApiMessageItem>` (`ResponseApiError`):
     ```csharp
     RuleFor(x => x.GetEmail())
         .NotEmpty()
             .WithErrorCode(((int)EnumErrosApi.<ENUM_EMPTY>).ToString())
             .WithMessage(EnumErrosApi.<ENUM_EMPTY>.GetDescription())
         .EmailAddress()
             .WithErrorCode(((int)EnumErrosApi.<ENUM_INVALID>).ToString())
             .WithMessage(EnumErrosApi.<ENUM_INVALID>.GetDescription());

     // AVOID: When(..., () => { RuleFor(...); }), RuleFor(x => x).Must(HasAtLeastOneUpdatableField),
     // or custom .Must(x => !string.IsNullOrWhiteSpace(x) / x!.Length <= 255). Put cross-field checks in the Service.

     if (!validatorResult.IsValid)
     {
         var errors = validatorResult.Errors
             .Select(e => new ApiMessageItem(int.TryParse(e.ErrorCode, out var c) ? c : 0, e.ErrorMessage)).ToList();
         return BadRequest(new ResponseApiError(errors));
     }
     ```
     *(Confirm with the user if migrating legacy shared `ResponseApiError` passing `List<string>`.)*
   - **Cache-Aside & Helpers**: Extract private helpers (`Get<Entity>WithCacheAsync`) or `Application/Helper/` utilities; register new Models/Helpers in `Startup.cs`.
4. **Implement Return Contracts**:
   - Status/confirmation: `return StatusCode(201, new ResponseApiSucess(new <Verb><Action>Response(EnumErrosApi.<SUCCESS>)));`
   - Single item: `return Ok(new ResponseApiSucess(new <Verb><Action>Response(view)));`
   - Paginated (short-circuit when empty): `return Ok(new ResponseApiSucess(new ResponsePaginationBase<{Verb}{Action}Response>(request.Page, request.PageSize, records, items.Select(x => new <Verb><Action>Response(x)).ToList())));`
5. **Build & Test Handoff**: Run `dotnet build`, then proceed to [dotnet-gen-test](../dotnet-gen-test/SKILL.md).
