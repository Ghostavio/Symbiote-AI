---
name: dotnet-gen-test
description: "xUnit controller and service tests covering 100% of handled returns, requiring a ready controller/service (no NotImplementedException) and ITestOutputHelper payload logging."
---

# .NET Test Generator (`dotnet-gen-test`)

## Hard Rules
1. **Controller & Readiness Pre-Flight Gate**: Always require the **Controller name** and verify the Controller, target endpoint, and concrete Service method exist and **do not** throw `NotImplementedException`. If missing/unimplemented, **STOP** and instruct the user to finish [dotnet-gen-controller](../dotnet-gen-controller/SKILL.md) / [dotnet-gen-service](../dotnet-gen-service/SKILL.md) first.
2. **100% Handled Return Coverage (Keep Tests Simple)**: Write 1 simple, direct `[Fact]` per built-in FluentValidation rule (`400`)—avoiding over-engineered helpers or redundant permutations—1 `[Fact]` per `EnumErrosApi` business error branch (`400`/`401`/`403`/`404`/`409`/etc.), and 1 `[Fact]` per success branch (empty list, populated data, filters, DB mutations).
3. **Mandatory `ITestOutputHelper` Logging**: Every `[Fact]` **must** print serialized response content (Enum `code` + `message` or data payload) and `[PASS]`/`[FAIL]` status via `ITestOutputHelper`.
4. **Zero `.env` Reads**: Never read `.env*` or `mcp_secrets.env`; never put real credentials in fixtures.

---

## Execution Protocol

1. **Pre-Flight Check**: Ask for Controller name if omitted; locate `<ApiProject>/Controllers/.../<ControllerName>.cs`, `I<Context>Service.cs`, `<Context>Service.cs`, and Validators. Enforce hard stop if any stub throws `NotImplementedException`.
2. **Enumerate Coverage Matrix**: List every FluentValidation branch, `EnumErrosApi` return path, and success branch.
3. **Test Infrastructure**:
   - **Request Builders** (`<TestsProject>/Build/Request/<Verb><Action>RequestBuilder.cs`): inherit Request DTO, populate defaults with `Bogus.Faker("pt_BR")`, expose `.With<Prop>(...)` and `.WithInvalid<Prop>(...)`.
   - **Entity Fakers** (`<TestsProject>/Mocks/Fakers/<Entity>Faker.cs`): static `Bogus.Faker<TEntity>`.
   - **In-Memory SQLite**: reuse `AccountsServiceTestBase` / `UsersServiceTestBase` / `DbContextMockFactory` (`ATTACH DATABASE ':memory:' AS <schema>`). For new tables, add `CREATE TABLE IF NOT EXISTS <schema>.<table> (...)` and `INSERT OR REPLACE INTO <schema>.<table> SELECT * FROM main.<table>;` sync so Dapper `JOIN`s see EF Core inserts.
4. **Controller Unit Tests** (`<TestsProject>/API/<Service>/<Scope>/<Context>Controller<Scope>Test.cs`):
   Mock `I<Context>Service` with `NSubstitute`, pass `new JsonWebTokenService(null!)`, assert with `FluentAssertions` (`result.Should().BeSameAs(expected)`, `await _mockService.Received(1).<MethodName>(request)`), and log via `_output.WriteLine(...)`.
5. **Service/Endpoint Tests** (`<TestsProject>/API/<Service>/<Scope>/<EndpointMethod>Test.cs`):
   Group into `#region BadRequest Errors`, `#region NotFound Errors` (plus other HTTP codes), and `#region Success`. Include `LogTestResult`:
   ```csharp
   protected void LogTestResult(string scenario, IActionResult result, bool passed)
   {
       var obj = result as ObjectResult;
       var status = obj?.StatusCode ?? (result as StatusCodeResult)?.StatusCode;
       var json = JsonSerializer.Serialize(obj?.Value, new JsonSerializerOptions { WriteIndented = true });
       Output.WriteLine($"[{(passed ? "PASS" : "FAIL")}] {scenario} | StatusCode={status}\nContent: {json}");
   }
   ```
   Assert `ResponseApiError.Messages` contains expected `(int)EnumErrosApi.<ENUM>` and `.GetDescription()`, then call `LogTestResult(nameof(<TestMethod>), result, passed: true);`.
6. **Execute & Verify**:
   ```bash
   dotnet test --filter "FullyQualifiedName~<TestClassName>" --logger "console;verbosity=detailed"
   dotnet test
   ```
   Confirm zero failures, zero skips, and visible printed payloads + `[PASS]` for every test.
