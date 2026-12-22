---
name: timesync
description: "Use quando o usuário precisar registrar horas em uma ou mais ferramentas de controle de tempo configuradas no projeto — seja para o dia atual ou para múltiplos dias passados."
---

# Timesync — Sincronização de Horas em Ferramentas de Controle de Tempo

Registra horas de trabalho em **uma ou mais** ferramentas de controle de tempo configuradas no projeto (ex.: **7pace Timetracker**, **Clockify**, **Toggl Track**, **Harvest**), seguindo regras operacionais descobertas empiricamente para evitar relatórios distorcidos.

---

## Provedores: adaptadores prontos, exemplos e candidatos

Leia os provedores configurados no projeto antes de sincronizar. Um projeto pode usar **exatamente um** provedor ou **vários ao mesmo tempo**, quando precisa registrar as mesmas horas em mais de uma ferramenta.

| Provedor | Status no kit | Adaptador / referência | Instruções específicas do provedor |
| --- | --- | --- | --- |
| **7pace Timetracker** | **Pronto (enviado no kit)** | `scripts/sync-7pace.sh` | [`processes/setup-7pace.md`](setup-7pace.md) e [`scripts/README.md`](../scripts/README.md) |
| **Clockify** | **Pronto (enviado no kit)** | `.claude/integrations/timetracking/sync-clockify.sh` | [`.claude/integrations/timetracking/README.md`](../.claude/integrations/timetracking/README.md) |
| **7pace + Clockify (duplo)** | **Pronto (enviado no kit)** | `.claude/integrations/timetracking/sync.sh` | [`.claude/integrations/timetracking/README.md`](../.claude/integrations/timetracking/README.md) |
| **Toggl Track** | **Exemplo documentado** | Molde em `GUIA-DE-EXPANSAO.md` (Receita B) | [`GUIA-DE-EXPANSAO.md`](../GUIA-DE-EXPANSAO.md) e [`processes/integrar.md`](integrar.md) |
| **Harvest** | **Exemplo documentado** | Molde em `GUIA-DE-EXPANSAO.md` (Receita B) | [`GUIA-DE-EXPANSAO.md`](../GUIA-DE-EXPANSAO.md) e [`processes/integrar.md`](integrar.md) |
| **Tempo Timesheets for Jira** | **Candidato (não implementado)** | [Atlassian Marketplace — Tempo Timesheets](https://marketplace.atlassian.com/apps/6572/timesheets-by-tempo-jira-time-tracking?hosting=cloud&tab=overview) | Listado como adaptador candidato para times Jira até o kit implementar e verificar a integração |

### Como adicionar outro provedor

1. Crie um adaptador executável (ex.: `scripts/sync-<provedor>.sh`) seguindo o contrato comum do kit:
   - Flags: `--description`, `--start` (ISO 8601), `--end` (ISO 8601), `[--work-item-id]`, `[--activity-type]`, `[--dry-run]`.
   - Credenciais lidas **apenas** de variáveis de ambiente / secret manager (nunca hardcoded ou coladas no chat).
   - Retornar código de saída diferente de zero em qualquer erro HTTP ou de validação, e suportar `--dry-run` sem enviar requisições.
2. Documente setup, variáveis de ambiente e regras específicas (ex.: fuso horário, formato de descrição, IDs obrigatórios) num documento próprio do provedor.
3. Se o time sincroniza em **mais de um provedor**, componha os adaptadores num wrapper (como `.claude/integrations/timetracking/sync.sh`) — ver [`GUIA-DE-EXPANSAO.md`](../GUIA-DE-EXPANSAO.md) (Receita B) e [`processes/integrar.md`](integrar.md).

---

## Passo 0 — Identificar provedores configurados e o work item container

Antes de qualquer sincronização:

1. **Descobrir provedores ativos no projeto:** leia a seção **Registro de Horas** de `.claude/PROJECT_REFERENCE.md` e a linha de registro de horas em **Integrações por Capacidade**. Complete com a memória/contexto da ferramenta de IA e com os scripts/env vars configurados para identificar **qual(is)** ferramenta(s) de controle de tempo estão ativas (um único provedor ou múltiplos). Confirme com o usuário se houver dúvida.
2. **Ler a configuração de horas do projeto:** na mesma seção, leia a jornada diária, os intervalos, o nome e a duração dos rituais recorrentes, os tipos de atividade e se as horas são faturáveis. O kit não presume nenhum desses valores. Se algum faltar e afetar o lançamento, pergunte ao usuário e ofereça registrá-lo na referência do projeto.
3. **Work item container (quando algum provedor vincula horas ao tracker):** rituais recorrentes, reuniões e atividades sem item específico precisam ser lançados num work item container, um item que o time reserva para isso. Esse ID varia por equipe/projeto e **não** é hardcoded nesta skill:
   - Consulte o mecanismo de memória/contexto da ferramenta de IA (`AGENTS.md`, auto-memory, `.cursor/rules/`, etc.) por um `<DAILY_WI>` já registrado e confirme com o usuário.
   - Se não houver registro, pergunte qual é o ID do container e ofereça salvá-lo para futuras sessões.

---

## Regras gerais (independentes de provedor)

### 1. Jornada configurada do projeto

Alinhe o total diário à jornada registrada na referência do projeto. Se o projeto não registra jornada, não presuma uma: confira os totais com o usuário. Exemplo de registro: 8h por dia útil, com 15 min de ritual diário lançados em `<DAILY_WI>`.

### 2. Sessões individuais, nunca consolidadas

**NUNCA** crie uma única entrada "consolidada" somando vários dias em um único registro:
- Uma entrada com `start` único e duração acumulada (ex.: 31h) é alocada integralmente ao primeiro dia na maioria das ferramentas, distorcendo relatórios diários.
- **Sempre** registre **uma entrada por sessão** conforme a tabela de sessões / diário de implementação.

### 3. Convenção de descrição por provedor

Respeite como cada provedor representa vínculo com o tracker:
- **Provedores com vínculo nativo a work item** (ex.: 7pace, Tempo/Jira): use apenas o nome da atividade, **sem prefixo `{ID}:`** (ex.: `Setup e Infraestrutura`).
- **Provedores sem vínculo nativo ao tracker** (ex.: Clockify, Toggl, Harvest): inclua o prefixo `{WorkItemId}: ` quando houver item vinculado (ex.: `1234: Setup e Infraestrutura`), exceto atividades genéricas como `Daily`.
- **Rituais recorrentes:** use o nome registrado na referência do projeto (ex.: `Daily`), sem prefixo de work item. No wrapper 7pace + Clockify, a descrição `Daily` é a única que sai sem prefixo no Clockify. Se o time usar outro nome, avise o usuário e não sincronize esse ritual pelo wrapper até que ele seja ajustado.

### 4. Fuso horário consistente

`--start` e `--end` são timestamps ISO 8601 com fuso explícito. `Z` significa UTC; para indicar horário local, use o offset válido naquela data (por exemplo, `-03:00`). Os scripts calculam a duração pelo instante representado e normalizam os instantes para UTC (`Z`) ao enviar aos provedores, sem inferir o fuso do computador nem aplicar conversões fixas. Em regiões com horário de verão, informe o offset vigente na data da sessão.

### 5. Tipos de atividade e horas faturáveis

Use os tipos de atividade registrados na referência do projeto. No 7pace, os nomes aceitos por `--activity-type` ficam no bloco de Activity Type IDs de `scripts/sync-7pace.sh` e precisam ser mapeados para os IDs do seu tenant (`<7PACE_ACTIVITY_ID_*>`). Um nome fora dessa lista cai no ID de `Desenvolvimento`, sem aviso. Confira o tipo e o ID no `--dry-run`. Se o ID selecionado estiver vazio, contiver espaços ou ainda trouxer um marcador, o script interrompe o envio antes de chamar o 7pace. No fluxo com os dois provedores, o Clockify também fica pendente.

O adaptador do Clockify envia todos os lançamentos como faturáveis (`billable: true`). Se um tipo de atividade do projeto não estiver nessa lista, ou se o projeto não faturar essas horas, avise o usuário e não sincronize até o adaptador ser ajustado. Ajustar o adaptador muda um script. Faça isso só a pedido do usuário, fora da sincronização.

### 6. Segredos fora da conversa com a IA

Nunca peça nem cole tokens no chat. Use variáveis de ambiente carregadas via Keychain / 1Password / Bitwarden / arquivo local ignorado pelo git (ver instruções de setup de cada provedor).

### 7. Política de automação

Registrar horas e apagar lançamentos seguem a [política de automação](../templates/project-reference.template.md#política-de-automação) da referência do projeto. No padrão do kit, cada envio real espera a confirmação do usuário: mostre o resultado do `--dry-run` e envie só com um sim. Se a prévia do Clockify avisar que o projeto não foi conferido, mostre o aviso junto: o envio real pode mandar outro projeto, ou nem enviar. Apagar um lançamento fica com o usuário, que o apaga no próprio provedor. Um valor diferente só vale quando o projeto o registrou.

---

## Fluxo

### Passo 1 — Ter a fonte de verdade

A lista de sessões deve vir do diário de implementação ou de uma tabela consolidada de sessões do projeto:

| Data | Start Time | End Time | Duração | WI | Activity Type |
| --- | --- | --- | --- | --- | --- |
| 2026-01-14 | 14:00 | 16:00 | 2h 00min | #1235 | Desenvolvimento |

Confira se cada dia útil fecha na jornada configurada, descontando os intervalos registrados.

### Passo 2 — Sincronizar nos provedores configurados

Execute o adaptador correspondente aos provedores ativos do projeto. Antes do envio real, rode o `--dry-run` e siga a regra 7 (política de automação). Os exemplos abaixo mostram os adaptadores que vêm no kit. Para uma fase do workflow, a descrição costuma ser o nome da fase no diário (ex.: `FASE 1: Camada de domínio`). Para outro provedor, use o adaptador criado conforme a seção **Como adicionar outro provedor**. A descrição entra por arquivo, nunca no texto do comando:

1. Crie uma pasta temporária fora do repositório. O comando mostra o caminho, que substitui `<pasta>` nos passos seguintes:
   ```bash
   mktemp -d
   ```
   Se a ferramenta de edição não consegue gravar na pasta que o `mktemp -d` criou, pare e peça à pessoa para liberar a gravação nessa pasta. Nunca grave o texto pelo shell.
2. Com a ferramenta de edição de arquivos (não pelo shell), grave na pasta a descrição do lançamento em `descricao.txt`, numa linha só e na convenção do provedor (regra 3), como `Setup e Infraestrutura` ou `1234: Setup e Infraestrutura`. Para a sessão seguinte, grave a nova descrição no mesmo arquivo.
3. Rode o adaptador. O comando só roda se o arquivo existe e tem texto. Se ele para sem chamar o adaptador, falta o arquivo ou ele está sem texto.

   **Exemplo — 1 provedor (7pace):**
   ```bash
   grep -q '[^[:space:]]' "<pasta>/descricao.txt" && scripts/sync-7pace.sh \
     --description "$(cat "<pasta>/descricao.txt")" \
     --start "2026-01-14T10:00:00-03:00" \
     --end "2026-01-14T10:30:00-03:00" \
     --work-item-id 1234 \
     --activity-type "Desenvolvimento"
   ```

   **Exemplo — 1 provedor (Clockify):**
   ```bash
   grep -q '[^[:space:]]' "<pasta>/descricao.txt" && .claude/integrations/timetracking/sync-clockify.sh \
     --description "$(cat "<pasta>/descricao.txt")" \
     --start "2026-01-14T10:00:00-03:00" \
     --end "2026-01-14T10:30:00-03:00"
   ```

   **Exemplo — múltiplos provedores (wrapper 7pace + Clockify):**
   ```bash
   grep -q '[^[:space:]]' "<pasta>/descricao.txt" && .claude/integrations/timetracking/sync.sh \
     --description "$(cat "<pasta>/descricao.txt")" \
     --start "2026-01-14T10:00:00-03:00" \
     --end "2026-01-14T10:30:00-03:00" \
     --work-item-id 1234 \
     --activity-type "Desenvolvimento"
   ```
4. Se uma sincronização falhar parcialmente, reenvie apenas ao provedor pendente, antes da limpeza. Se o `descricao.txt` já tem a descrição de outra sessão, grave nele de novo, com a ferramenta de edição de arquivos, a descrição da sessão original. No wrapper 7pace + Clockify, rode o comando com os outros argumentos da sessão original e acrescente `--provider 7pace` ou `--provider clockify`. Para outras combinações, rode o adaptador do provedor pendente, do mesmo jeito. Se um timeout, erro de rede ou resposta inconclusiva deixar o resultado incerto, consulte e reconcilie os lançamentos existentes antes de tentar novamente.
5. Ao terminar os lançamentos e as retomadas, mesmo se um envio falhou, apague o arquivo e a pasta num comando à parte. Troque `<pasta>` só pelo caminho que o `mktemp -d` mostrou; sem ele, não rode a limpeza:
   ```bash
   rm -f "<pasta>/descricao.txt" && rmdir "<pasta>"
   ```

> Para lotes grandes, prefira um script de lote dedicado para a API do provedor (com dry-run e conferência de status HTTP) em vez de disparar dezenas de chamadas manuais sem verificação.

### Passo 3 — Validar distribuição diária

Após sincronizar, confira em cada provedor configurado se os dias úteis fecham no total esperado. Exemplo para um projeto que registrou jornada de 8h, ritual diário de 15 min às 09:30 e intervalo das 12:00 às 13:00:

```text
Daily (09:30-09:45)             15min
Produtivo manhã (09:00-09:30)    0h 30min
Produtivo manhã (09:45-12:00)    2h 15min
Produtivo tarde (13:00-18:00)    5h 00min
                               ─────────
                                 8h 00min ✓
```

Se algum dia ultrapassar a jornada esperada, **não assuma automaticamente que houve entrada consolidada** — horas extras legítimas ou lançamentos sobrepostos também podem explicar o total. Inspecione os lançamentos existentes no provedor e confirme com o usuário qual registro (se algum) está incorreto. **Apagar um lançamento segue a linha de apagar da política de automação** (no padrão do kit, só o usuário apaga), e recriar segue a de registrar horas (regra 7).

---

## Anti-padrões

- **Entrada consolidada multi-dia:** nunca agrupe vários dias em um único lançamento.
- **Misturar convenções entre provedores:** não envie prefixo `{ID}:` em provedores que já vinculam `workItemId` nativamente, nem omita `{ID}:` quando o provedor depende do texto para rastreabilidade.
- **Usar para rituais recorrentes um nome diferente do registrado no projeto** ou prefixá-los com ID de work item.
- **Ignorar falha silenciosa ou duplicar lançamento em falha parcial:** sempre confira o exit code de cada adaptador antes de tentar novamente.

---

## Checklist de sincronização

Antes de considerar concluído:

- [ ] Todos os provedores configurados no projeto foram sincronizados (1 ou N)
- [ ] Cada envio e cada lançamento apagado seguiram a política de automação (regra 7)
- [ ] Cada dia útil fecha na jornada configurada do projeto
- [ ] Nenhuma entrada consolidada ultrapassa um dia
- [ ] Convenções de descrição, fuso horário, projeto/activity type e faturável de cada provedor foram respeitadas
- [ ] Todos os work items referenciados existem no tracker (quando aplicável)

---

## Referências específicas por provedor

- **7pace Timetracker:** [`processes/setup-7pace.md`](setup-7pace.md) · [`scripts/README.md`](../scripts/README.md) · `scripts/sync-7pace.sh`
- **Clockify e wrapper multi-provedor:** [`.claude/integrations/timetracking/README.md`](../.claude/integrations/timetracking/README.md)
- **Adicionar novos provedores (Toggl Track, Harvest, Tempo Timesheets for Jira, etc.):** [`GUIA-DE-EXPANSAO.md`](../GUIA-DE-EXPANSAO.md) (Receita B) · [`processes/integrar.md`](integrar.md)
