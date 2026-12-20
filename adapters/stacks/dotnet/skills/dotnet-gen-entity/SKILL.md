---
name: dotnet-gen-entity
description: "Use quando precisar gerar ou atualizar Entity .NET, View/DTO opcional de leitura, configuração de DbContext/SGBD e camada de acesso a dados (EF Core ou Dapper) alinhados às convenções do projeto."
---

# .NET Entity, View e Acesso a Dados (`dotnet-gen-entity`)

## Diretrizes

1. **Descoberta interativa antes de gerar código**: confirme **ferramenta de migration e versão/revisão alvo** (EF Core Migrations por padrão, DbUp/FluentMigrator/Flyway, ou Alembic apenas se o host adotar), **nome da tabela e schema**, **conexão com banco**, **SGBD**, **estratégia de acesso a dados** (EF Core-first, Dapper-first ou híbrida), **isolamento multitenant e filtros globais configurados no `DbContext`** (`HasQueryFilter` em `OnModelCreating` / `IEntityTypeConfiguration<T>`, ex.: `TenantId`/`CompanyId` da empresa do usuário autenticado ou outras restrições de escopo), **convenção de soft-delete/auditoria** (se houver) e **se o projeto usa Views dedicadas / JOINs**. Quando não houver migrations, peça a estrutura SQL/DDL ao usuário. Isso evita gerar mapeamentos, nomes de colunas ou filtros incompatíveis com o banco real.
2. **Modelos de leitura / Views alinhados ao host (opcional)**: não exponha Entities cruas diretamente nos contratos da API — mapeie para Response DTOs, projeções `.Select(...)` em LINQ ou para uma `<Name>View` quando o host adotar Views dedicadas. Crie `<Name>View`, `public <Name>View(<Name>Entity entity)` ou `[JsonIgnore] public int Records { get; set; }` somente quando o host usar esse padrão de View ou paginação Dapper com `COUNT(*) OVER()`, mantendo a API desacoplada da persistência sem criar abstrações ociosas. Em listas de grande volume em que a interface só precisa saber se há próxima página (`hasNextPage`), a paginação por cursor buscando `pageSize + 1` linhas dispensa `COUNT(*) OVER()` e a propriedade `Records`.
3. **Acesso a dados com EF Core e Dapper (incluindo consistência de leitura e atomicidade híbrida)**: siga a convenção do projeto host (EF Core-first, Dapper-first ou híbrida). No **EF Core ORM** (`<ReadDbContext>` para leituras tolerantes a consistência eventual, `<WriteDbContext>` para escritas e leituras críticas de consistência), são válidos projeções `.Select(...)`, `.Include()` (com `.AsNoTracking()` em leituras para evitar overhead de tracking e `.AsSplitQuery()` quando múltiplos `.Include()` de coleção arriscarem explosão cartesiana), LINQ `.Join()`, predicados `OR` (`||`) e `ExecuteUpdateAsync`/`ExecuteDeleteAsync`. Use **Dapper SQL parametrizado** (`DynamicParameters`, evitando concatenação de strings ou interpolação não parametrizada para prevenir SQL Injection; `= ANY(@ids)` no PostgreSQL ou `IN @ids` no SQL Server/MySQL) como complemento opcional em estratégias híbridas ou para consultas analíticas complexas, CTEs e funções de janela (`COUNT(*) OVER()`). Execute leituras Dapper tolerantes a consistência eventual em `_readDbContext.Database.GetDbConnection()` (`QueryAsync<{Name}View>`) e escritas/exclusões em `_writeDbContext.Database.GetDbConnection()` (`ExecuteAsync`). **Leituras críticas de consistência na fonte primária:** quando o host separar réplica (`<ReadDbContext>`) e primária (`<WriteDbContext>`), direcione para `<WriteDbContext>` (tanto em EF Core com `.AsNoTracking()` quanto em Dapper via `_writeDbContext.Database.GetDbConnection()`) qualquer leitura sensível a atraso de replicação assíncrona — como revogação de permissão, bloqueio de conta, token/sessão revogada ou *read-your-writes* imediato. Quando uma operação de negócio combinar escritas via **EF Core e Dapper** e precisar ser **atômica**, compartilhe explicitamente a mesma conexão e a mesma transação local de `<WriteDbContext>`: inicie com `await using var tx = await _writeDbContext.Database.BeginTransactionAsync(ct);`, obtenha `var conn = _writeDbContext.Database.GetDbConnection();`, passe `transaction: tx.GetDbTransaction()` (de `Microsoft.EntityFrameworkCore.Storage`) nas chamadas Dapper, envolva o bloco em `_writeDbContext.Database.CreateExecutionStrategy().ExecuteAsync(...)` quando o host habilitar `EnableRetryOnFailure()`, valide o número de linhas afetadas retornado por `ExecuteAsync` antes do commit quando ambas as escritas forem obrigatórias (um `UPDATE`/`DELETE` com 0 linhas afetadas não lança exceção no SGBD e confirmaria a primeira escrita isolada), e chame `await tx.CommitAsync(ct)` somente ao final.
   - *Opções de replace (convenção C#)*: `<WriteDbContext>` / `<ReadDbContext>` -> `OriginDbContext` / `ReplicaDbContext`, `AppWriteDbContext` / `AppReadDbContext`, ou um único `AppDbContext`; campos `_writeDbContext` / `_readDbContext` -> `_originDatabase` / `_replicaDatabase`, `_primaryDbContext` / `_readOnlyDbContext`, ou `_dbContext`.
4. **Isolamento multitenant e filtros globais (`HasQueryFilter` vs. Dapper)**: antes de escrever qualquer SQL direto com Dapper, inspecione `OnModelCreating` e as classes `IEntityTypeConfiguration<T>` do `DbContext` para identificar filtros globais (`HasQueryFilter`) e restrições de acesso/multitenancy (ex.: `TenantId`/`CompanyId` da empresa do usuário autenticado, além de soft-delete). Consultas SQL executadas via Dapper **não herdam** `HasQueryFilter` do EF Core, **mesmo utilizando `_readDbContext.Database.GetDbConnection()` ou `_writeDbContext.Database.GetDbConnection()`** do próprio `DbContext`. Uma query pode estar corretamente parametrizada (`DynamicParameters`) contra SQL Injection e ainda assim retornar ou modificar dados de outra empresa — inclusive a **contagem** (`COUNT(*)` / `COUNT(*) OVER()`) de uma paginação pode revelar a existência de registros fora do escopo permitido. Preserve explicitamente as restrições de acesso/escopo (sempre obtidas do contexto autenticado do host, nunca confiando em parâmetros enviados pelo cliente sem validação) em todas as operações Dapper/SQL direto:
   - **Leituras (`SELECT`)**: aplique o predicado de tenant/escopo no `WHERE` da tabela principal.
   - **Junções (`JOIN`)**: aplique o filtro de escopo tanto na tabela principal quanto nas tabelas relacionadas sujeitas a `HasQueryFilter` ou restrição por empresa.
   - **Contagens (`COUNT(*)`, `COUNT(*) OVER()`, `QueryMultipleAsync`)**: replique os mesmos filtros de escopo/tenant para que o total não exponha registros de outra empresa.
   - **Atualizações (`UPDATE`) e exclusões (`DELETE` ou soft-delete)**: restrinja sempre pelo escopo/tenant autenticado junto da chave do registro, evitando mutações cross-tenant.
5. **Soft-delete e colunas de auditoria alinhados ao host**: aplique filtros de soft-delete (`active = true`, `deleted_at IS NULL` ou `HasQueryFilter(...)` no EF Core) e colunas de auditoria apenas quando a tabela alvo e o schema do host adotarem esse padrão, a menos que a regra de negócio peça explicitamente registros inativos/sem filtro. Isso evita consultas quebrando em tabelas que não possuem essas colunas.
6. **Proteção de segredos e arquivos de ambiente (agente vs. código)**: para o **agente**, não leia nem edite `.env*`, `appsettings.*.local.json` nem `secrets.json` (inspecione apenas `.env.example` ou `appsettings.Example.json` para descobrir os nomes das chaves); para o **código**, carregue connection strings e segredos via `IConfiguration` / `IOptions<T>`, variáveis de ambiente ou `dotnet user-secrets` (sem `DotNetEnv` nem valores hardcoded).

---

## Fluxo de execução

1. **Descobrir e inspecionar migrations**: leia o histórico de migrations do host em ordem cronológica para a tabela alvo e eventuais alterações posteriores (`ALTER TABLE`):
   - **EF Core Migrations (padrão .NET)**: inspecione `Migrations/` (`<Timestamp>_<Name>.cs` — `Up()`/`Down()`) e `<DbContext>ModelSnapshot.cs` em ordem cronológica.
   - **DbUp / FluentMigrator / Flyway (ou scripts SQL)**: inspecione o diretório de migrations do host (ex.: `Migrations/`, `Scripts/`, `db/migration/`) por ordem de versão/cronológica procurando o `CREATE TABLE` e os `ALTER TABLE` subsequentes da tabela.
   - **Alembic (opcional, apenas se o host adotar)**: leia a revisão alvo em `<Service>/alembic/versions/` e percorra as revisões seguintes em ordem cronológica para capturar alterações na mesma tabela.
   - Caso não existam migrations, utilize a estrutura SQL/DDL informada pelo usuário.
2. **Referência de mapeamento de tipos (C# ↔ SGBD):**
   Declare `TypeName` em `[Column("snake_case", TypeName = "...")]` **somente** quando precisar sobrescrever o padrão do provedor EF Core e sempre no dialeto real do SGBD do host:

   | Tipo C# | PostgreSQL (`Npgsql`) | SQL Server (`SqlServer`) |
   |---|---|---|
   | `int` | `integer` (identity via `ValueGeneratedOnAdd()`) | `int` (`IDENTITY(1,1)`) |
   | `long` | `bigint` (identity via `ValueGeneratedOnAdd()`) | `bigint` (`IDENTITY(1,1)`) |
   | `Guid` | `uuid` | `uniqueidentifier` |
   | `string` | `varchar(n)` / `text` | `nvarchar(n)` / `nvarchar(max)` |
   | `bool` | `boolean` | `bit` |
   | `decimal` | `numeric(18,2)` (ou `numeric(p,s)`) | `decimal(18,2)` (ou `decimal(p,s)`) |
   | `DateTimeOffset` / `DateTime` (UTC) | `timestamptz` | `datetimeoffset` / `datetime2` |
   | `byte[]` | `bytea` (dados binários; não use para `xmin`) | `varbinary(n)` / `varbinary(max)` (binário) ou `rowversion` / `timestamp` (concorrência / versão de 8 bytes; configure `[Timestamp]` ou `.IsRowVersion()` no EF Core) |
   | `uint` (concorrência / versão no PostgreSQL) | `xid` — coluna de sistema `xmin` (configure `.IsRowVersion()` ou `[Timestamp]` no EF Core) | — (use `byte[]` com `rowversion` / `timestamp` acima) |
   | `string?` / `JsonDocument` | `jsonb` | `nvarchar(max)` (`json` no SQL Server 2025+) |

   > Preserve sempre o tipo físico do esquema por provedor:
   > - **PostgreSQL (`Npgsql`)**: `bytea` mapeia para `byte[]`; já a coluna de sistema `xmin` usada em concorrência otimista tem tipo `xid` e deve ser mapeada como `uint` com `.IsRowVersion()` (ou `[Timestamp]`) no EF Core — nunca como `byte[]`, que falha com `InvalidCastException`.
   > - **SQL Server (`SqlServer`)**: `timestamp` é sinônimo de `rowversion` (binário de 8 bytes mapeado para `byte[]` com `[Timestamp]` ou `.IsRowVersion()` no EF Core, nunca `DateTime`), e colunas `datetime2`/`datetime` nunca devem receber `TypeName = "TIMESTAMP"` (ex.: `CreatedAt datetime2` gera `DateTime` e `Version rowversion` gera `byte[]` com configuração de versão no EF Core).

3. **Criar Entity** (`Application/Data/Entities/<Name>Entity.cs`):
   Inclua XML `<summary>` na classe e em cada propriedade, `[Table("<table>", Schema = "<schema>")]`, `[Key]`, `[JsonPropertyName("snake_case")]`, `[Column("snake_case")]` (adicionando `TypeName = "<SQL_TYPE>"` no dialeto do SGBD apenas quando necessário — como `uuid`/`jsonb`/`numeric(18,2)` no PostgreSQL ou `rowversion`/`datetime2` no SQL Server, preservando o tipo físico do esquema e usando `.IsRowVersion()` ou `[Timestamp]` em `uint` para `xmin` (`xid`) no PostgreSQL ou em `byte[]` para `rowversion`/`timestamp` no SQL Server) e as propriedades de auditoria/soft-delete que existirem na tabela e no schema do host (ex.: `Active`, `CreatedAt`, `UpdatedAt`, `DeletedAt`).
4. **Criar View (opcional — quando o host usar Views dedicadas / modelos de leitura Dapper)** (`Application/Data/Views/<Name>View.cs`):
   Inclua propriedades de auditoria/soft-delete (`Active`, `CreatedAt`, `UpdatedAt`) somente quando presentes na tabela, e `[JsonIgnore] public int Records { get; set; }` somente ao usar paginação por janela `COUNT(*) OVER()`:

   ```csharp
   public class <Name>View
   {
       public <Name>View() { }
       public <Name>View(<Name>Entity entity)
       {
           Id = entity.Id; Name = entity.Name;
           // Mapeie campos de auditoria/soft-delete se existirem na entity (ex.: Active, CreatedAt, UpdatedAt)
       }
       [JsonPropertyName("id")] public int Id { get; set; }
       [JsonPropertyName("name")] public string Name { get; set; }
       // Inclua campos de auditoria/soft-delete apenas se presentes no schema do host
       // Inclua [JsonIgnore] public int Records { get; set; } apenas ao usar paginação COUNT(*) OVER()
   }
   ```

5. **Configurar DbContext e SGBD**:
   - Adicione `public DbSet<{Name}Entity> <Name> { get; set; }` no DbContext base (herdado por `<WriteDbContext>` e `<ReadDbContext>`, ex.: `OriginDbContext` / `ReplicaDbContext`, ou um único `AppDbContext`).
   - Verifique os filtros globais (`HasQueryFilter`) já configurados no `DbContext` (`OnModelCreating` / `IEntityTypeConfiguration<T>`, como multitenancy por `TenantId`/`CompanyId`, escopo de acesso e soft-delete) e aplique-os também à nova Entity quando a tabela fizer parte desse modelo.
   - Para novas conexões no minimal hosting moderno (.NET 8+, `Program.cs`): carregue connection strings via `IConfiguration` (`builder.Configuration.GetConnectionString("<ConnectionName>")`) / `IOptions<T>` e `dotnet user-secrets` em desenvolvimento (documentando a chave em `appsettings.Example.json` / `.env.example`, sem usar `DotNetEnv.Env.GetString(...)`), e registre `builder.Services.AddDbContext<{ContextClass}>(options => ...)` (`UseNpgsql`, `UseSqlServer`, `UseMySql` ou o provedor do host) em `Program.cs`.
6. **Criar/Atualizar Model ou Repository** (`Application/Models/<Name>Model.cs` ou `Application/Repositories/<Name>Repository.cs` usando **composição** com `<WriteDbContext>` e `<ReadDbContext>` injetados no construtor como `_writeDbContext` / `_readDbContext`, ex. `_originDatabase` / `_replicaDatabase` — sem herdar de `<Name>Entity` para não misturar modelo de domínio com acesso a dados), e registre `builder.Services.AddScoped<{Name}Model>()` (ou `AddScoped<I{Name}Repository, {Name}Repository>()`) em `Program.cs`:

   ```csharp
   public class <Name>Model
   {
       private readonly <WriteDbContext> _writeDbContext;
       private readonly <ReadDbContext> _readDbContext;

       public <Name>Model(<WriteDbContext> writeDbContext, <ReadDbContext> readDbContext)
       {
           _writeDbContext = writeDbContext;
           _readDbContext = readDbContext;
       }

       // EF Core ORM — use .AsNoTracking() em leituras; .Include() (com .AsSplitQuery() para múltiplas coleções),
       // LINQ .Join(), projeções .Select(...) e predicados OR (||) são válidos:
       public async Task<List<{Name}Entity>> GetPendingByUserAsync(int userId, int cancelledStatusId, List<int> ids)
           => await _readDbContext.<Name>
               .AsNoTracking()
               .Where(x => x.UserId == userId && x.TransactionStatusId != cancelledStatusId && ids.Contains(x.Id))
               // Adicione filtro de soft-delete (ex.: && x.Active) quando a tabela adotar soft-delete sem QueryFilter global
               .ToListAsync();

       // Desativação em lote opcional com EF Core e critérios agrupados AND/OR
       // (apenas para tabelas que adotem soft-delete com `Active`; se o schema usar outro campo, ex. `DeletedAt` ou status, adapte o filtro, os `SetProperty` e o nome do método):
       public async Task<int> DeactivateByGroupedCriteriaAsync(int userId, int typeA, int[] list1, int typeB, int[] list2)
           => await _writeDbContext.<Name>
               .Where(x => x.UserId == userId
                   && x.Active
                   && ((x.TypeId == typeA && list1.Contains(x.RefId)) || (x.TypeId == typeB && list2.Contains(x.RefId))))
               .ExecuteUpdateAsync(s => s
                   .SetProperty(x => x.Active, false)
                   .SetProperty(x => x.UpdatedAt, DateTime.UtcNow));

       // Escrita atômica combinando EF Core + Dapper (compartilhando conexão e transação local):
       // Requer `using Microsoft.EntityFrameworkCore.Storage;` para `tx.GetDbTransaction()`.
       // Se o host habilitar `EnableRetryOnFailure()`, envolva a operação em `_writeDbContext.Database.CreateExecutionStrategy().ExecuteAsync(...)`.
       // Sempre confira o retorno de `ExecuteAsync` antes do `CommitAsync`: um `UPDATE`/`DELETE` que afeta 0 linhas
       // (ex.: `auditRefId` inexistente) é tratado como sucesso pelo PostgreSQL/SQL Server e confirmaria a inserção isolada.
       public async Task SaveWithDapperFollowUpAsync({Name}Entity entity, int auditRefId, CancellationToken ct = default)
       {
           await using var tx = await _writeDbContext.Database.BeginTransactionAsync(ct);
           _writeDbContext.<Name>.Add(entity);
           await _writeDbContext.SaveChangesAsync(ct);

           var conn = _writeDbContext.Database.GetDbConnection();
           var affected = await conn.ExecuteAsync(
               new CommandDefinition(
                   "UPDATE <schema>.<other_table> SET last_ref_id = @entityId WHERE id = @auditRefId",
                   new { entityId = entity.Id, auditRefId },
                   transaction: tx.GetDbTransaction(),
                   cancellationToken: ct));

           if (affected != 1)
           {
               await tx.RollbackAsync(ct);
               throw new InvalidOperationException(
                   $"Expected 1 updated row in <other_table> for id {auditRefId}, but got {affected}.");
           }

           await tx.CommitAsync(ct);
       }

       // Dapper SQL parametrizado opcional — para relatórios complexos, CTEs, paginação por janela (COUNT(*) OVER()) ou hosts Dapper-first/híbridos:
       // ATENÇÃO (multitenant / HasQueryFilter): Dapper NÃO herda HasQueryFilter do EF Core, mesmo usando Database.GetDbConnection() do DbContext.
       // Em projetos multitenant ou com filtros globais de acesso, replique explicitamente o filtro de tenant/empresa (do contexto autenticado)
       // na tabela principal, nas tabelas do JOIN, na contagem (COUNT(*) OVER() e countSql) e também em eventuais UPDATE/DELETE diretos via Dapper.
       // Aplique filtros de soft-delete (ex.: active = true) apenas em tabelas que realmente possuam essa coluna.
       // Sintaxe de paginação: PostgreSQL/MySQL/SQLite usam `LIMIT @limit OFFSET @offset`;
       // no SQL Server use `OFFSET @offset ROWS FETCH NEXT @limit ROWS ONLY`.
       // Custo de `COUNT(*) OVER()` e paginação por cursor: em consultas de grande volume, meça o custo de `COUNT(*) OVER()`
       // no plano de execução; quando a interface precisar apenas saber se há próxima página, prefira paginação por cursor
       // buscando `pageSize + 1` linhas (evitando a contagem completa).
       // Limitação de `COUNT(*) OVER()`: se `page` ultrapassar a última página (`offset > 0`), `items` vem vazio e `FirstOrDefault()?.Records ?? 0`
       // devolveria 0 mesmo havendo registros ativos no filtro. Se o contrato expuser o total filtrado, execute `COUNT(*)` com os mesmos
       // `FROM`/`JOIN`/`WHERE` e parâmetros quando `items.Count == 0 && offset > 0` (ou retorne o total em um resultado separado com `QueryMultipleAsync`),
       // aplicando curto-circuito apenas para pular queries extras de enriquecimento quando a página estiver vazia.
       public async Task<(List<{Name}View>, int)> GetPaginatedWithJoinAsync(int page, int pageSize, int userId)
       {
           var safePage = Math.Max(1, page);
           var safePageSize = Math.Clamp(pageSize, 1, 100);
           // Aritmética em `long` evita overflow de `int` com `page` alto (que pode virar 0 ou `OFFSET` negativo).
           long offset = (safePage - 1L) * safePageSize;
           DynamicParameters p = new();
           p.Add("userId", userId); p.Add("limit", safePageSize); p.Add("offset", offset);
           const string sql = @"
               SELECT t.id AS Id, t.name AS Name,
                      COUNT(*) OVER() AS Records
               FROM <schema>.<table> t
               INNER JOIN <other_schema>.<other_table> o ON t.other_id = o.id
               WHERE t.user_id = @userId
               ORDER BY t.id LIMIT @limit OFFSET @offset";
           var conn = _readDbContext.Database.GetDbConnection();
           var items = (await conn.QueryAsync<{Name}View>(sql, p)).ToList();
           if (items.Count > 0)
               return (items, items[0].Records);
           if (offset == 0)
               return (items, 0);

           const string countSql = @"
               SELECT COUNT(*)
               FROM <schema>.<table> t
               INNER JOIN <other_schema>.<other_table> o ON t.other_id = o.id
               WHERE t.user_id = @userId";
           var total = await conn.ExecuteScalarAsync<int>(countSql, p);
           return (items, total);
       }

       // Paginação por cursor (keyset) com `pageSize + 1` linhas — evita `COUNT(*)` completo quando a UI só precisa de `HasNextPage`:
       // Omitir `AND t.id > @afterId` quando `!afterId.HasValue` favorece o uso do índice e evita erro 42P18 no PostgreSQL (Npgsql)
       // com `int?` nulo em `(@afterId IS NULL OR ...)` sem `DbType.Int32` explícito.
       // Sintaxe de limite: PostgreSQL/MySQL/SQLite usam `LIMIT @takePlusOne`;
       // no SQL Server use `SELECT TOP (@takePlusOne) ...` (sem `LIMIT`).
       public async Task<(List<{Name}View> Items, bool HasNextPage)> GetByCursorAsync(int? afterId, int pageSize, int userId)
       {
           var safePageSize = Math.Clamp(pageSize, 1, 100);
           DynamicParameters p = new();
           p.Add("userId", userId);
           p.Add("takePlusOne", safePageSize + 1);
           if (afterId.HasValue)
               p.Add("afterId", afterId.Value);

           var sql = afterId.HasValue
               ? @"
               SELECT t.id AS Id, t.name AS Name
               FROM <schema>.<table> t
               WHERE t.user_id = @userId
                 AND t.id > @afterId
               ORDER BY t.id LIMIT @takePlusOne"
               : @"
               SELECT t.id AS Id, t.name AS Name
               FROM <schema>.<table> t
               WHERE t.user_id = @userId
               ORDER BY t.id LIMIT @takePlusOne";
           var conn = _readDbContext.Database.GetDbConnection();
           var rows = (await conn.QueryAsync<{Name}View>(sql, p)).ToList();
           var hasNextPage = rows.Count > safePageSize;
           var items = hasNextPage ? rows.Take(safePageSize).ToList() : rows;
           return (items, hasNextPage);
       }
   }
   ```

7. **Verificar**: execute `<BUILD_CMD>` (confirmado em `.claude/PROJECT_REFERENCE.md`, ex.: `dotnet build`) para confirmar que Entity, View, `DbContext` e Model/Repository compilam sem erros.
