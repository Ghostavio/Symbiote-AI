# Especificacao: [Nome da Feature]

<!-- Preencha os metadados abaixo. Exemplo:
> **Fonte:** Reunião de alinhamento - DD/MM/AAAA (link para documento/transcrição)
> **Participantes:** Nome Completo (Papel), Nome Completo (Papel)
> **Status:** Rascunho | Em revisão | Pronto para implementação
> **Referência técnica do projeto:** [`project-reference.template.md`](project-reference.template.md)
> **Item no board:** [tracker e ID/chave ou URL do item vinculado]
> **Tipo de projeto:** Interface | API ou serviço | CLI | Biblioteca | Outro
> **Seções omitidas:** 1.1, 2, 3, 4.2 a 4.4 e 8 (API sem interface)
> **Revisão fria:** DD/MM/AAAA, por um subagente | Pulada: mudança pequena

Mantenha só as seções que se aplicam ao tipo de projeto. As marcadas com *(interface)* ou *(quando houver ...)* são opcionais. Ao remover uma, registre-a em **Seções omitidas** com o motivo.
-->

> **Fonte:** [link ou descrição da origem dos requisitos]
> **Participantes:** [lista de participantes com papéis]
> **Status:** Rascunho
> **Referência técnica do projeto:** [`project-reference.template.md`](project-reference.template.md)
> **Item no board:** [tracker e ID/chave ou URL do item vinculado, "vínculo adiado" ou "sem vínculo"]
> **Tipo de projeto:** [interface, API ou serviço, CLI, biblioteca ou outro]
> **Seções omitidas:** [seções removidas e motivo, ou "nenhuma"]
> **Revisão fria:** [data e leitor (subagente ou sessão nova), ou "pulada" e o motivo; ver a Etapa 13 do `spec-builder`]

---

## Perguntas em aberto

<!-- Perguntas que a revisão fria levantou e que o usuário ainda não decidiu. Cite o trecho da spec em cada uma. Quando o usuário responde, a resposta entra na spec e a pergunta sai daqui. -->

- [pergunta e trecho da spec, ou "nenhuma"]

---

## 1. Visao Geral da Feature

<!-- Descreva o escopo da feature em 2-3 parágrafos. Inclua:
- O que a feature faz (capacidade adicionada ao app)
- Quantas partes compõem a feature (telas, endpoints, comandos ou funções públicas) e seus nomes
- Quais camadas o escopo inclui (só interface, interface e backend, só backend ou API, outro)
- Qualquer decisão de escopo importante (ex: "só a interface, com endpoints como referência para mocks")

Exemplo:
> **Escopo desta implementação:** Este documento especifica só a **interface**. Nenhuma implementação de backend faz parte deste escopo.

A feature **[Nome]** adiciona ao projeto a capacidade de [descrição]. É composta por **N** partes principais:
1. **[Tela ou endpoint A]**: descrição curta
2. **[Tela ou endpoint B]**: descrição curta
-->

> **Escopo desta implementação:** [camadas incluídas: só interface / interface e backend / só backend ou API / outro]

A feature **[Nome da Feature]** adiciona ao projeto a capacidade de [descrição da capacidade]. É composta por **[N]** partes principais (telas, endpoints, comandos ou funções públicas):

1. **[Nome da parte 1]** -- [descrição curta]
2. **[Nome da parte 2]** -- [descrição curta]

### 1.1 Navegacao *(interface com navegação)*

<!-- Descreva onde a feature aparece na navegação do app (menu lateral, abas ou links). Para API, CLI ou biblioteca, remova esta subseção e o Fluxo de Navegacao. Inclua:
- Nome da nova seção (se aplicável) ou seção existente
- Itens de menu com ícone, rota e descrição
- Se alguma tela NÃO possui item no menu (ex: acessada via botão em outra tela)

Exemplo: A tela de Detalhes não possui item próprio no menu — é acessada exclusivamente via botão "Visualizar" nos resultados da busca.
-->

Nova seção **[NOME DA SEÇÃO]** na navegação com o(s) item(ns):

| Item | Icone | Rota | Descricao |
| ---- | ----- | ---- | --------- |
|      |       |      |           |

### Fluxo de Navegacao

<!-- Descreva o fluxo entre as telas usando um diagrama ASCII. Inclua:
- Ponto de entrada (sidebar ou outra tela)
- Cada tela com sua rota
- Ações que levam de uma tela para outra
- Breadcrumbs de cada tela

Exemplo:
```
Sidebar: PEDIDOS > Buscar
        |
        v
[Tela: Busca de Pedidos]  (/orders)
        |
        v  (clica "Visualizar" em um resultado)
[Tela: Detalhes do Pedido]  (/orders/:id)
   Breadcrumb: PEDIDOS > DETALHES DO PEDIDO
```
-->

```
[Diagrama de fluxo aqui]
```

---

## 2. Tela: [Nome da Tela] *(interface)*

<!-- REPITA esta seção inteira (2.x) para CADA tela da feature.
Cada tela deve conter as subseções abaixo que se aplicam.
Para API ou serviço, CLI ou biblioteca, use a seção 2B no lugar desta. -->

### 2.1 Layout Geral

<!-- Descreva os elementos visuais fixos da tela:
- Título exibido no topo
- Subtítulo (se houver)
- Ícone representativo
- Se possui breadcrumb ou não
- Áreas principais da tela (ex: "área superior sempre visível + área inferior com abas")
-->

- **Título:** "[Título da tela]"
- **Subtítulo:** "[Subtítulo ou descrição curta]"
- **Icone:** [nome do ícone]
- **Breadcrumb:** [breadcrumb ou "Sem breadcrumb (tela raiz)"]

### 2.2 Formularios e Campos

<!-- Liste TODOS os campos de formulário da tela em tabela. Inclua:
- Nome do campo e placeholder
- Tipo do campo (texto, email, select, date, textarea, etc.)
- Máscara (se aplicável): ex: `000.000.000-00` para CPF
- Validações: obrigatório, formato, tamanho mínimo/máximo
- Regra de máscara dinâmica (ex: CPF ou CNPJ baseado no número de caracteres)

Se a tela não possui formulário, remova esta subseção.
-->

| Campo | Placeholder | Tipo | Mascara | Validacao |
| ----- | ----------- | ---- | ------- | --------- |
|       |             |      |         |           |

### 2.3 Botoes e Acoes

<!-- Liste todos os botões da tela com:
- Nome do botão
- Ícone (se houver)
- Ação executada ao clicar
- Condições de visibilidade (ex: "visível apenas se o usuário possui role X")
- Cor ou estilo (se relevante: vermelho para destrutiva, verde para positiva, etc.)
-->

| Botao | Icone | Acao | Condicao de visibilidade |
| ----- | ----- | ---- | ------------------------ |
|       |       |      |                          |

### 2.4 Regras de Negocio

<!-- Descreva as regras de negócio ESPECÍFICAS desta tela:
- Regras de busca/filtro (ex: "busca por número do pedido retorna 1 resultado, por email do cliente pode retornar múltiplos")
- Regras de validação antes de submeter
- Regras de exibição condicional (ex: "campo X só aparece quando Y está preenchido")
- Formato de envio para API (ex: "apenas números, sem máscara")
- Comportamento ao pressionar Enter
- Qualquer decisão de produto documentada

Exemplo: "Mesmo com 1 resultado, o usuário deve visualizar o card e clicar 'Visualizar' — serve como confirmação para evitar acessar dados errados por digitação incorreta."
-->

- [Regra 1]
- [Regra 2]

### 2.5 Exibicao de Resultados / Dados

<!-- Descreva COMO os dados são exibidos na tela:
- Formato: tabela, carrossel de cards, lista, cards estáticos, etc.
- Campos exibidos em cada item (com exemplos concretos)
- Componente utilizado (ex: carrossel reutilizável, tabela com paginação)
- Regras de paginação (local no frontend vs. server-side)
- Regras de ordenação

Para cards, use uma tabela detalhada:
| Elemento | Descrição | Exemplo |
| -------- | --------- | ------- |

Para tabelas, descreva as colunas:
| Coluna | Descrição | Tipo de dado | Exemplo |
| ------ | --------- | ------------ | ------- |
-->

| Elemento | Descricao | Exemplo |
| -------- | --------- | ------- |
|          |           |         |

### 2.6 Estados da Tela

<!-- Liste TODOS os estados possíveis da tela. Estados comuns:
- Inicial (antes de qualquer interação)
- Carregando (spinner/loading)
- Com resultados/dados
- Sem resultados (empty state com mensagem)
- Erro (mensagem de erro)
- Não carregado (para abas que carregam sob demanda)

Para cada estado, descreva o que é exibido visualmente.
-->

| Estado | Descricao |
| ------ | --------- |
|        |           |

### 2.7 Dialogs e Modais

<!-- Descreva todos os modais/dialogs que podem ser abertos a partir desta tela:
- Quando é aberto (qual botão/ação)
- Campos do modal (tabela com tipo, obrigatório/opcional)
- Fluxo do modal (passos: 1. exibe aviso, 2. preenche campos, 3. confirma, 4. feedback)
- Comportamento de sucesso e erro
- Avisos/warnings exibidos no modal

Se a tela não possui modais, remova esta subseção.
-->

#### Modal: [Nome do Modal]

**Trigger:** [quando é aberto]

| Campo | Tipo | Obrigatorio | Descricao |
| ----- | ---- | ----------- | --------- |
|       |      |             |           |

**Fluxo:**
1. [passo 1]
2. [passo 2]
3. [passo 3]

### 2.8 Subtelas / Telas Filhas

<!-- Descreva telas que são acessadas a partir desta tela (ex: telas de histórico acessadas a partir dos cards de resumo).
Para cada subtela, inclua:
- Rota
- Breadcrumb
- Layout e campos
- Filtros (se houver)
- Tabelas/dados exibidos

Se não houver subtelas, remova esta subseção.
-->

---

## 2B. Contrato: [Endpoint, Comando ou Função] *(API, CLI ou biblioteca)*

<!-- REPITA esta seção para CADA endpoint, comando ou função pública da feature.
Para interface, use a seção 2 no lugar desta. -->

- **Identificação:** [método e rota / sintaxe do comando / assinatura da função]
- **Regras de negócio:** [regras específicas desta parte]
- **Efeitos:** [o que muda em dados, arquivos ou serviços externos]
- **Compatibilidade:** [o que precisa continuar funcionando para quem já usa]

| Entrada | Tipo | Obrigatorio | Validacao |
| ------- | ---- | ----------- | --------- |
|         |      |             |           |

| Saida | Formato | Exemplo |
| ----- | ------- | ------- |
|       |         |         |

| Codigo (status HTTP ou codigo de saida) | Quando ocorre |
| --------------------------------------- | ------------- |
|                                         |               |

---

## 3. Componentes Reutilizaveis *(interface)*

<!-- Descreva componentes que serão compartilhados entre múltiplas telas ou contextos.
Para cada componente, inclua:
- Nome e propósito
- Contextos onde é utilizado (ex: "carrossel usado na busca e nas listas de itens relacionados")
- Comportamento detalhado (ex: quantidade de cards visíveis, setas de navegação, contador)
- Regras de responsividade (ex: "3 cards em telas normais, 2 em telas < 960px")
- Regras de paginação (local vs. server-side)

Exemplo: Carrossel horizontal reutilizável
- 3 cards por vez em telas normais, 2 em telas reduzidas
- Setas de navegação quando houver mais cards que o visível
- Contador: "EXIBINDO 3 DE 8"
- Paginação local no frontend (API chamada uma vez com page_size=100)
- Navegação por teclado: Tab entre cards, Enter para ação, setas para páginas
-->

### 3.1 [Nome do Componente]

**Uso:** [contextos onde é utilizado]

**Comportamento:**
- [regra 1]
- [regra 2]

---

## 4. Regras Gerais e Transversais

### 4.1 Logging (Auditoria)

<!-- Descreva a política de logging da feature:
- Quais ações geram log
- O que o log deve registrar (quem, o que, quando, sobre qual entidade)
- Se o log é gerado na interface ou no cliente, ou automaticamente pelo backend
- Quaisquer considerações de segurança

Exemplo: "Toda ação acionada por botão deve ser logada. O log é gerado automaticamente pelo backend ao acessar os endpoints."
-->

- [Política de logging]

### 4.2 Cores e Contraste *(interface)*

<!-- Descreva as regras de cores usadas na feature:
- Mapeamento de status para cores (tabela)
- Regras de fallback (ex: "qualquer status não mapeado = laranja")
- Considerações de dark mode
- Preferência por ícones outline vs. sólidos

Exemplo:
| Cor      | Status                    |
| -------- | ------------------------- |
| Verde    | ATIVO                     |
| Vermelho | INATIVO, BLOQUEADO        |
| Laranja  | Qualquer outro (fallback) |
-->

| Cor | Status / Uso |
| --- | ------------ |
|     |              |

### 4.3 Responsividade *(interface)*

<!-- Descreva a estratégia de responsividade:
- Desktop-first ou mobile-first
- Breakpoints relevantes (ex: 960px para tela dividida)
- Adaptações necessárias (ex: "carrossel mostra 2 cards ao invés de 3 em telas menores")
- Componentes globais que NÃO precisam de alteração (ex: sidebar, header)
-->

- [Estratégia de responsividade]

### 4.4 Navegacao por Teclado *(interface)*

<!-- Descreva atalhos de teclado e acessibilidade:
- Atalhos de abas (ex: tecla H para Histórico)
- Navegação em listas/carrosséis (Tab, Enter, setas)
- Condições (ex: "atalhos funcionam apenas quando nenhum input está em foco")
- Exibição visual dos atalhos (ex: elemento <kbd>)
- Instruções exibidas ao usuário sobre atalhos disponíveis

Exemplo:
| Tecla | Ação                      | Exibição visual           |
| ----- | ------------------------- | ------------------------- |
| H     | Ir para aba Histórico     | <kbd>H</kbd> Histórico    |
-->

| Tecla | Acao | Contexto |
| ----- | ---- | -------- |
|       |      |          |

---

## 5. Nivel de Acesso (Permissoes) *(quando houver controle de acesso)*

<!-- Descreva as permissões seguindo o modelo do projeto (referência do projeto).
Adapte as subseções abaixo ao modelo real e remova as que não se aplicam.
Um modelo comum usa 3 níveis:
- Nível 1: Acesso à feature (role básica, pré-requisito para todas as outras)
- Nível 2: Visualização de partes (sem role = parte oculta ou endpoint negado)
- Nível 3: Ações específicas (sem role = ação indisponível)

Inclua também, quando o projeto usar:
- Grupos do provedor de identidade / IdP (agrupamento de roles para provisionamento)
- Perfis sugeridos (ex.: somente leitura, padrão, supervisão, administração)
- Onde a permissão é verificada (rotas ou endpoints, partes da interface, comandos)
-->

### 5.1 Catalogo de Roles

#### Nivel 1 -- Acesso a feature

| Role | Descricao |
| ---- | --------- |
|      |           |

<!-- Exemplo: `order-management-view` — Acesso básico: busca + visualização de detalhes -->

#### Nivel 2 -- Visualizacao de abas/secoes

| Role | Aba/Secao que desbloqueia |
| ---- | ------------------------- |
|      |                           |

<!-- Sem a role *-view correspondente, a aba inteira é ocultada. -->

#### Nivel 3 -- Acoes

| Role | Acao |
| ---- | ---- |
|      |      |

### 5.2 Grupos (Provedor de Identidade / IdP)

<!-- Agrupe as roles em grupos para facilitar o provisionamento.
Tipos de grupo:
- Acesso total à aba (todas as roles da aba)
- Acesso limitado (apenas algumas roles)
- Somente leitura (apenas roles de visualização)
- Admin (todas as roles da feature)
-->

#### Grupos por aba (acesso total)

| Grupo | Inclui automaticamente |
| ----- | ---------------------- |
|       |                        |

#### Grupos por aba (acesso limitado)

| Grupo | Inclui automaticamente |
| ----- | ---------------------- |
|       |                        |

#### Grupos somente leitura

| Grupo | Inclui automaticamente |
| ----- | ---------------------- |
|       |                        |

#### Grupo admin

| Grupo | Inclui automaticamente |
| ----- | ---------------------- |
|       |                        |

### 5.3 Perfis Sugeridos

<!-- Defina perfis típicos com os grupos que cada um recebe.
Exemplo:
| Perfil                        | Grupos atribuídos | Total |
| ----------------------------- | ----------------- | ----- |
| Somente leitura               | read-only         | 1     |
| Padrão                        | view + history + payments + items-read-only | 4 |
| Supervisão                    | view + todas *-full | 6   |
| Administração                 | admin             | 1     |
-->

| Perfil | Grupos atribuidos | Total |
| ------ | ----------------- | ----- |
|        |                   |       |

### 5.4 Onde a Permissao e Verificada

<!-- Descreva como as permissões são verificadas no código, com o mecanismo da stack do projeto
(ex.: guard ou middleware de rota, política no endpoint, checagem no serviço de autorização).
Se houver adaptador de stack acoplado em `adapters/`, siga as convenções dele.
Inclua exemplos de código quando útil.
-->

- **Rotas ou endpoints:** [mecanismo do projeto e roles exigidas]
- **Partes da interface:** [como abas e botões ficam ocultos sem a role] *(interface)*
- **Servico de autorizacao:** [serviço ou função do projeto que verifica a role]

---

## 6. Tratamento de Erros

<!-- Descreva o padrão de tratamento de erros para TODAS as requisições da feature.
Use as tabelas abaixo como base e adapte conforme necessário.
-->

### 6.1 Respostas de Sucesso

| Status | Tipo | Comportamento para quem consome |
| ------ | ---- | ------------------------------- |
| `200`  | Sincrono | Acao confirmada. Exibe ou retorna os dados, ou uma confirmacao |
| `201`  | Sincrono | Recurso criado. Exibe ou retorna a confirmacao |
| `202`  | Assincrono | Acao aceita. Informa que o processamento continua, com mensagem adequada ao contexto |

<!-- Para CLI, troque os status HTTP pelos códigos de saída do comando. -->

<!-- Especifique quais ações da feature usam cada status:
| Ação                              | Status esperado | Motivo                           |
| --------------------------------- | --------------- | -------------------------------- |
| Atualização de cadastro           | 200             | Síncrono — imediato              |
| Exportação de relatório           | 202             | Assíncrono, gerado em segundo plano |
-->

### 6.2 Respostas de Erro

| Status | Comportamento |
| ------ | ------------- |
| `400` | Erro de validacao — exibe mensagem retornada pela API |
| `401` | Nao autenticado: segue o fluxo de autenticacao do projeto (ex.: redirecionar para login) |
| `403` | Nao autorizado: segue o tratamento de permissao do projeto |
| `404` | Recurso nao encontrado — mensagem informativa |
| `405`--`499` | Outros erros 4xx — exibe mensagem da API |
| `500+` | Erro interno — mensagem generica com orientacao para tentar novamente |

### 6.3 Regras Gerais

- Nunca silenciar erros: todo erro deve resultar em feedback a quem usa (mensagem na interface, corpo de erro da API ou saida do CLI)
- Mensagem da API tem prioridade sobre mensagem generica
- Acoes destrutivas exigem **confirmacao explicita** antes de executar
- Utilizar os utilitarios de tratamento de erro e de mensagens que o projeto ja tem

---

## 7. Dados de Exemplo (Mock) *(quando o projeto usa mocks, fixtures ou exemplos de contrato)*

<!-- Para CADA endpoint da feature, inclua:
- Método HTTP e rota
- JSON de exemplo da resposta
- Notas sobre o que é mockado vs. o que vem do backend
- Momento do carregamento (ao abrir tela, ao clicar em aba, sob demanda)

IMPORTANTE: Estes JSONs são dados de exemplo para guiar o desenvolvimento.
Não representam o contrato final com a API.
-->

### 7.1 [Nome do Endpoint / Contexto]

#### [METODO] `/rota/do/endpoint`

```json
{
  "exemplo": "dados"
}
```

<!-- Repita para cada endpoint. Agrupe por tela ou contexto (ex: "Mock da Busca", "Mock dos Detalhes", "Mock da Aba X"). -->

### 7.2 Comportamento de Carregamento

<!-- Descreva QUANDO cada dado é carregado:
| Contexto | Momento do carregamento | Estado inicial |
| -------- | ----------------------- | -------------- |
| Header   | Ao abrir a tela         | Loading > dados |
| Aba X    | Ao clicar na aba        | Loading > dados |
| Valor sensível | Ao clicar em visualizar | Oculto > Loading > valor |
-->

| Contexto | Momento do carregamento | Estado inicial |
| -------- | ----------------------- | -------------- |
|          |                         |                |

### 7.3 Paginacao

<!-- Diferencie claramente os dois tipos de paginação usados:
| Componente | Paginacao | page_size | Navegacao |
| ---------- | --------- | --------- | --------- |
| Carrossel  | Local no frontend | 100 | Setas navegam entre grupos de cards |
| Tabela     | Server-side | 10  | Paginador dispara nova requisição |
-->

| Componente | Paginacao | page_size | Navegacao |
| ---------- | --------- | --------- | --------- |
|            |           |           |           |

---

## 8. Componentes de UI Sugeridos *(interface)*

<!-- Liste os componentes do Design System / biblioteca de UI do projeto que devem ser usados.
Inclua componentes custom necessários (ex: carrossel, card de resumo).
Remova esta seção se a feature não possuir interface visual.
-->

| Padrão de UI | Uso | Componente no Design System / Biblioteca |
| ------------ | --- | ---------------------------------------- |
| Campo de texto / formulário | Entradas com validação | [PREENCHER] |
| Abas (Tabs) | Navegação entre seções | [PREENCHER] |
| Card | Agrupamento visual | [PREENCHER] |
| Badge / Chip | Status | [PREENCHER] |
| Tabela + Paginação | Listagens paginadas | [PREENCHER] |
| Select / Dropdown | Seleção de opções | [PREENCHER] |
| Tooltip | Ajuda contextual | [PREENCHER] |
| Ícones | Ações e navegação | [PREENCHER] |
| Modal / Dialog | Confirmações e formulários modais | [PREENCHER] |
| Botões | Ações primárias e secundárias | [PREENCHER] |
|  |  |  |

<!-- Adicione componentes customizados necessários:
| Componente custom | Uso | Notas |
-->

---

## 9. Testes

### 9.1 Testes Unitarios

<!-- Descreva a expectativa de cobertura de testes unitários:
- Quais componentes, serviços, use cases, mappers, guards ou handlers devem ser cobertos
- Framework/runner configurado no projeto (`.claude/PROJECT_REFERENCE.md` e adaptador ativo em `adapters/`)
- Regras especiais da stack (se houver)
-->

Todos os componentes, serviços, use cases, mappers e regras de negócio introduzidos por esta feature devem ter cobertura de testes unitários usando o runner configurado no projeto (`<TEST_CMD>`).

### 9.2 Testes E2E (quando aplicavel)

<!-- Descreva os fluxos E2E que devem ser cobertos:
- Fluxos principais (busca, navegação, ações críticas)
- Convenções (Page Object Model, data-testid, etc.)
- Se é uma introdução de E2E no projeto ou adição a suite existente
-->

Fluxos E2E a cobrir:
- [Fluxo 1]
- [Fluxo 2]

---

## 10. Referencia Visual *(quando houver)*

<!-- Inclua referências visuais (screenshots, mockups, wireframes).
Coloque os arquivos de imagem na mesma pasta docs/ do módulo.
IMPORTANTE: Em caso de discrepância entre imagens e texto do spec, o TEXTO tem precedência.
-->

Os layouts de referencia estao na mesma pasta `docs/` deste modulo:

1. **[Nome da tela]** -- `[<imagem-1.png>](<imagem-1.png>)`
   `![Descricao](<imagem-1.png>)`

> Os layouts sao referencia visual. As decisoes documentadas neste spec tem prioridade sobre detalhes visuais do prototipo.

---

## 11. Prompt para Desenvolvimento

<!-- OBRIGATÓRIO: Preencha as seções marcadas com [PREENCHER] abaixo.
As partes genéricas do prompt já estão incluídas — apenas complete as partes específicas da feature.
O resumo das telas e requisitos transversais deve ser um resumo conciso do spec, NÃO uma cópia integral.
-->

```
Preciso implementar a feature "[PREENCHER: Nome da Feature]" no projeto.

Documentos de referência:
- `[PREENCHER: caminho do módulo]/docs/spec-[PREENCHER].md`: especificação completa da feature (este documento)
- `.claude/PROJECT_REFERENCE.md` (ou `templates/project-reference.template.md`): referência técnica do projeto (arquitetura, padrões, stack, guia de implementação)

Leia ambos os documentos antes de prosseguir.

ESCOPO: [PREENCHER: escopo da implementação, o mesmo da seção 1 (camadas incluídas). Ex.: só a interface, com dados de mocks locais e os endpoints do spec só como referência.]

AMBIENTE DE DESENVOLVIMENTO: Durante a implementação o projeto estará rodando via `<DEV_CMD>` e disponível em <DEV_URL>, quando houver servidor local. Em interface, os agentes podem usar este endereço para verificação visual das telas implementadas se necessário.

ESFORÇO E MODELO: Use o padrão registrado pelo usuário ou pelo projeto e a escala low / medium / high / max do Passo 1.5 de `processes/start-workflow.md`. Sugira ajustes quando o risco ou a complexidade justificar.

WORKFLOW: Seguir o processo documentado em `docs/workflow.md`. Em resumo:

1. **Etapa de discovery (obrigatória, no agente principal):** Antes de qualquer produção de documentos, faça uma varredura do codebase para entender a arquitetura, padrões e convenções existentes. Ao final, produza um documento detalhado de discovery (`docs/discovery.md`) contendo:
   - Lista de arquivos essenciais do projeto com caminhos completos (pontos de entrada, rotas, serviços, um módulo de referência, etc.)
   - Trechos relevantes extraídos desses arquivos (ex: estrutura de rotas, padrão de um módulo existente, configuração de interceptors)
   - Padrões e convenções identificados que devem ser seguidos
   - Este documento será passado como referência para todos os subagentes subsequentes, evitando que cada um precise refazer a varredura.

2. **Delegação para subagentes:** Após o discovery, delegue a produção de documentos extensos (design, tasks, relatório final) para **subagentes dedicados**. O agente principal atua como **orquestrador**: define o escopo, delega a escrita passando no prompt os caminhos dos arquivos de referência (spec, discovery, referência do projeto) para o subagente ler, revisa o resultado e prossegue para a próxima etapa.

3. **Implementação paralela:** Na fase de implementação, utilizar subagentes em paralelo com worktree isolation para tarefas independentes, sempre passando o discovery como contexto.

4. **Code review:** Após cada fase, revise a entrega conforme o risco e com as verificações aplicáveis da stack. Use revisão independente quando fizer sentido e estiver disponível e autorizada. Aplique correções dentro do escopo autorizado.

5. **Testes E2E (quando houver interface e E2E):** Seguir o padrão POM (Page Object Model) com `data-testid` conforme documentado em `docs/e2e.md`.

[PREENCHER: Resumo conciso das partes da feature (telas, endpoints, comandos ou funções). Para cada parte, listar:
- Rota, comando ou assinatura
- Elementos principais (formulários, tabelas, cards, abas; ou entrada e saída)
- Ações disponíveis
- Regras de negócio críticas

Exemplo:
## Tela 1: Busca de Pedidos (/orders)
- Nova seção "PEDIDOS" no menu lateral com item "Buscar"
- Formulário com 3 campos: Número do pedido, CPF/CNPJ do cliente, Email
- Resultados em carrossel horizontal de cards
...]

## Requisitos transversais:
[PREENCHER: Listar requisitos que se aplicam a todas as partes, entre os que se aplicam ao projeto:
- Logging/auditoria
- Tratamento de erros
- Navegação por teclado
- Responsividade
- Dark mode
- Componentes reutilizáveis]

## Testes:
- Testes unitários (`<TEST_CMD>`) cobrindo todos os módulos, serviços, componentes e lógica introduzidos
- Testes E2E (`<E2E_CMD>`, quando aplicável) com Page Object Model e `data-testid`, cobrindo fluxos principais

## Referências visuais:
[PREENCHER: Descrever imagens de referência anexadas, se houver]

IMPORTANTE: Estas imagens são referências de BAIXA FIDELIDADE. Devem ser tratadas apenas como guia visual para layout e hierarquia de informações. Em caso de qualquer discrepância entre as imagens e o texto do documento de especificação, o TEXTO do documento tem precedência absoluta.

## Documentação do processo (OBRIGATÓRIO):
Todo o processo de implementação desta feature será documentado. Durante CADA estágio do processo (brainstorm, spec, design, tasks, implementação), você DEVE:
1. Documentar minuciosamente todas as decisões tomadas e suas justificativas
2. Registrar toda e qualquer descoberta sobre o codebase, padrões, limitações ou oportunidades
3. Anotar informações que possam ser úteis e/ou relevantes para futuras implementações similares
4. Registrar dificuldades encontradas, como foram resolvidas e o que poderia ter sido feito diferente
5. Documentar desvios do plano original e os motivos

Todos os documentos gerados durante o processo devem ser salvos na pasta `[PREENCHER: caminho do módulo]/docs/`, organizado em subpastas por estágio quando necessário (ex: `docs/brainstorm/`, `docs/design/`, `docs/tasks/`, etc.).

Ao final da implementação, gerar um **documento de relatório final** na pasta `docs/` contendo:
- Resumo do que foi implementado vs. o que foi especificado
- Decisões técnicas tomadas durante a implementação e suas justificativas
- Descobertas relevantes sobre o codebase
- Dificuldades encontradas e soluções adotadas
- Lições aprendidas para futuras implementações com AI
- Métricas: número de componentes criados, cobertura de testes e, quando habilitado, [total de tokens da tarefa](../docs/workflow.md#74-registro-de-tokens).

## Framework de follow-up pós-entrega:
Ao final, gerar também uma seção de follow-up no relatório contendo:
1. **Lista de itens pendentes** — edge cases não cobertos, funcionalidades parcialmente implementadas, TODOs no código
2. **Bugs conhecidos** — problemas identificados mas não corrigidos na entrega inicial, com severidade e contexto
3. **Melhorias sugeridas** — otimizações, refatorações ou melhorias de UX identificadas durante a implementação
4. **Dívida técnica** — atalhos tomados conscientemente que precisam ser endereçados
5. **Checklist de validação** — lista de verificações manuais a serem feitas antes de considerar a feature "pronta para produção"

Comece pelo brainstorm e depois siga o fluxo completo de spec > design > tasks > implementação.
```
