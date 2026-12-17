---
name: spec-builder
description: "Use quando o usuário quiser criar uma nova especificação de feature para o projeto a partir do template padrão."
---

# Spec Builder — Construtor de Especificações

Guia o usuário na criação de um documento de especificação completo para novas features do projeto, seguindo o template padrão e coletando informações seção por seção através de diálogo colaborativo.

## Documentos de Referencia

- **Template:** `templates/spec-template.md` — estrutura base que será preenchida
- **Spec de exemplo:** um spec completo já existente no projeto (quando houver) — serve de referência de nível de detalhe
- **Workflow:** `docs/workflow.md` — processo de desenvolvimento que o spec alimenta
- **Referência técnica:** `.claude/PROJECT_REFERENCE.md` ou a referência indicada pelo projeto. Use `templates/project-reference.template.md` como modelo quando a referência ainda não existir.

## Regras da especificação

- Gere o spec final só depois de passar por todas as etapas que se aplicam ao tipo de projeto e à feature (ver a tabela abaixo).
- Pule uma etapa só quando ela não se aplicar ou quando o usuário a dispensar, e registre no spec a seção omitida e o motivo.
- Para uma mudança pequena e de baixo risco, sugira o Fluxo Express do `start-workflow` em vez de um spec completo.
- Faça no máximo uma pergunta por mensagem.
- Não comece a implementar: esta skill produz só o documento de especificação.
- Não leve a spec para o plano antes da revisão fria (Etapa 13), que mostra o que falta no texto para quem não acompanhou a conversa. Ela só fica de fora numa mudança pequena, e a spec registra que foi pulada.

## Checklist

Use os passos abaixo como checklist local e complete-os em ordem, pulando os que não se aplicam:

1. **Preparar contexto**: ler o template, a referência técnica e o spec de exemplo (quando houver)
2. **Entender o escopo**: tipo de projeto, partes da feature, público, camadas incluídas e vínculo com um item do board, quando aplicável
3. **Definir navegação** *(interface com navegação)*: onde a feature aparece, fluxo entre telas, rotas, breadcrumbs
4. **Detalhar cada parte**: telas, endpoints, comandos ou funções públicas, conforme o tipo de projeto
5. **Definir componentes reutilizáveis** *(interface)*: componentes compartilhados entre telas
6. **Definir regras transversais**: logging e, em interface, cores, responsividade, acessibilidade e teclado
7. **Definir permissões** *(quando houver controle de acesso)*: modelo de permissões do projeto
8. **Definir dados de exemplo** *(quando o projeto usa mocks, fixtures ou exemplos de contrato)*: JSONs por endpoint, comportamento de carregamento
9. **Definir tratamento de erros**: códigos de erro e comportamento para quem consome a feature
10. **Definir testes**: unitários, de integração e E2E esperados
11. **Revisar spec completo**: apresentar resumo e validar com o usuário
12. **Salvar**: gerar o arquivo .md na pasta docs do módulo
13. **Revisão fria**: um leitor sem o histórico da conversa lê só o arquivo da spec; corrigir a spec ou registrar as perguntas em aberto, e o usuário decide
14. **Commitar e encerrar**: commitar a spec e indicar os próximos passos

### Etapas por tipo de projeto

| Tipo de projeto | Etapas que costumam se aplicar | Etapas que costumam ficar de fora |
| --- | --- | --- |
| Interface (web, mobile ou desktop) | Todas | Nenhuma |
| API ou serviço | 1, 2, 4 (endpoints), 6 (logging), 7, 8, 9, 10, 11, 12, 13, 14 | 3 e 5 |
| CLI | 1, 2, 4 (comandos), 6 (logging), 9, 10, 11, 12, 13, 14 | 3, 5, 7 e 8, salvo se o CLI tiver controle de acesso ou fixtures |
| Biblioteca | 1, 2, 4 (funções e tipos públicos), 9, 10, 11, 12, 13, 14 | 3, 5, 6, 7 e 8 |

Confirme com o usuário as etapas que serão puladas antes de seguir.

## Fluxo do Processo

```
Preparar contexto
       |
       v
Entender o escopo (tipo de projeto, partes, camadas)
       |
       v
Definir navegação (interface com navegação)
       |
       v
Detalhar Parte 1 --> Detalhar Parte 2 --> ... Parte N
(tela, endpoint, comando ou função pública)
       |
       v
Componentes reutilizáveis (interface)
       |
       v
Regras transversais (logging; em interface, cores, responsividade, teclado)
       |
       v
Permissões (quando houver controle de acesso)
       |
       v
Dados de exemplo (quando houver mocks ou fixtures)
       |
       v
Tratamento de erros
       |
       v
Testes
       |
       v
Revisão final com usuário
       |
       v
Salvar spec em docs/
       |
       v
Revisão fria (leitor sem o histórico da conversa)
       |
       v
Commitar e encerrar
```

## O Processo

### Etapa 1: Preparar Contexto

Antes de fazer qualquer pergunta, leia silenciosamente:
1. O template em `templates/spec-template.md`
2. A referência técnica do projeto, incluindo a seção **Board e Fluxo de Trabalho**, quando houver
3. Se o projeto já tiver um spec completo, as primeiras 100 linhas dele, para relembrar o nível de detalhe esperado

NÃO exiba o conteúdo destes arquivos ao usuário. Apenas use como contexto interno.

### Etapa 2: Entender o Escopo

Faça UMA pergunta por vez. Comece com:

> Vamos construir a especificação da sua nova feature. Para começar, me conte:
> **Qual é a feature que você quer especificar?** Descreva em 1-2 frases o que ela faz.

Depois, continue com perguntas individuais:

- **Qual o tipo de projeto?** Use o tipo registrado na referência do projeto, quando houver, e confirme.
  - (a) Interface (web, mobile ou desktop)
  - (b) API ou serviço
  - (c) CLI
  - (d) Biblioteca
  - (e) Outro: descreva
- **Quais partes compõem a feature?** Liste as telas, endpoints, comandos ou funções públicas, conforme o tipo.
- **Qual o público-alvo?** (ex.: pessoas usuárias finais, equipe interna, outros sistemas que consomem a API)
- **Quais camadas a entrega inclui?**
  - (a) Só a interface, com dados de exemplo e endpoints como referência
  - (b) Interface e backend
  - (c) Só backend ou API
  - (d) Outro: descreva
- **Existe algum módulo existente** no projeto que serve de referência ou que será integrado?
- **Existem documentos de referência** (reuniões, protótipos, layouts)? Se sim, compartilhe os links.
- **Vínculo com o board, quando aplicável:** consulte a referência do projeto. Se o board estiver indefinido, confirme qual usar antes de propor um vínculo. Quando o projeto trabalhar sem board, siga com a documentação local sem pedir um ID.
  - **Vincular item existente:** aceite ID, chave ou URL e confirme o item no tracker configurado. Se o conector estiver indisponível, peça a referência manual e indique que ela ainda precisa de verificação.
  - **Criar item:** somente a pedido do usuário, use [create-work-item](create-work-item.md) com os tipos, campos e vínculos do board. Solicite um item pai apenas quando o fluxo exigir.
  - **Adiar ou seguir sem vínculo:** registre a escolha e continue a especificação.
  - Registre o tracker, a referência do item e a URL, quando conhecida, nos metadados do spec. Use o item como pai somente quando o board e o fluxo do time definirem esse vínculo. O registro de horas é configurado separadamente.

### Etapa 3: Definir Navegação

Aplica-se a interfaces com navegação. Para API, CLI ou biblioteca, pule esta etapa e registre a omissão.

- **Onde a feature aparece na navegação do app (menu, abas ou links)?**
  - (a) Nova seção no menu — qual o nome?
  - (b) Dentro de uma seção existente — qual?
  - (c) Não aparece no menu (acessada de outro lugar)
- Para cada item de menu: **nome, ícone e rota**
- **Alguma tela não possui item no menu?** (ex: tela de detalhes acessada via botão)
- **Qual o fluxo entre as telas?** Vou montar um diagrama ASCII para você validar.
- **Quais telas possuem breadcrumb?** Qual o texto de cada nível?

### Etapa 4: Detalhar Cada Parte

Para API ou serviço, detalhe cada endpoint: método e rota, entrada (parâmetros e corpo, com tipo, obrigatoriedade e validação), saída (formato e exemplo), códigos de status, regras de negócio e compatibilidade com versões anteriores.

Para CLI, detalhe cada comando: sintaxe, argumentos e flags, saída (texto ou formato estruturado), códigos de saída e efeitos em arquivos ou serviços.

Para biblioteca, detalhe cada função ou tipo público: assinatura, comportamento, erros lançados e compatibilidade com versões anteriores.

Para interface, passe por estas subperguntas em CADA tela (uma por vez):

**Layout:**
- Qual o título e subtítulo da tela?
- Quais são as áreas/seções principais? (ex: formulário no topo, resultados embaixo)
- A tela possui abas? Quantas e quais?

**Formulários:**
- Quais campos de formulário existem? Para cada campo, vou perguntar:
  - Nome e placeholder
  - Tipo (texto, email, select, date, textarea, checkbox, etc.)
  - Máscara (CPF, CNPJ, celular, CEP, etc.)
  - Validações (obrigatório, formato, tamanho)
- Oferecer opções de máscara quando aplicável:
  - (a) CPF: `000.000.000-00`
  - (b) CNPJ: `00.000.000/0000-00`
  - (c) CPF/CNPJ dinâmico (baseado no número de caracteres)
  - (d) Celular: `(00) 00000-0000`
  - (e) CEP: `00000-000`
  - (f) Moeda: `R$ 0.000,00`
  - (g) Outra — descreva

**Botões:**
- Quais botões existem na tela? Para cada um: nome, ícone, ação, cor.
- Algum botão é condicional (visível apenas com permissão ou estado)?

**Exibição de dados:**
- Como os dados são exibidos?
  - (a) Tabela
  - (b) Lista
  - (c) Cards
  - (d) Outro: descreva
- A paginação é local ou no servidor?
- Quais campos/colunas são exibidos em cada item?
- Existe ordenação? Qual o padrão?

**Estados:**
- Além dos estados padrão (inicial, carregando, com dados, vazio, erro), existe algum estado especial?

**Modais:**
- A tela abre algum modal/dialog? Para cada modal:
  - Quando é aberto (qual ação/botão)
  - Quais campos possui
  - Qual o fluxo (passos)
  - Existe aviso/warning no modal?

### Etapa 5: Componentes Reutilizáveis

Aplica-se a interfaces.

- **Existe algum componente usado em múltiplos contextos?** (ex: carrossel, card de status)
- Para cada componente reutilizável:
  - Onde é usado (listar contextos)
  - Comportamento (quantidade de itens visíveis, navegação, contador)
  - Responsividade (adaptações para telas menores)

### Etapa 6: Regras Transversais

- **Logging:** Quais ações geram log? O log é automático pelo backend ou precisa de implementação na interface ou no cliente?

As perguntas abaixo se aplicam a interfaces:

- **Cores:**
  - Quais status/estados usam cores diferenciadas? (montar tabela de mapeamento)
  - Existe regra de fallback para status não mapeados?
  - Considerar dark mode?
- **Responsividade:**
  - (a) Desktop-first
  - (b) Mobile-first
  - (c) Ambos
  - Qual o breakpoint mínimo? (ex: 960px para tela dividida)
- **Navegação por teclado:**
  - A feature terá atalhos de teclado?
  - Quais teclas para quais ações?
  - Exibir indicadores visuais (elemento `<kbd>`)?

### Etapa 7: Permissões

Aplica-se quando a feature tem controle de acesso. Siga o modelo de permissões registrado na referência do projeto. Sem modelo registrado, proponha um e valide com o usuário.

- **Quem acessa a feature?** Qual a permissão básica de acesso?
- **Quais partes ou ações exigem permissão própria?** (ex.: uma aba, um endpoint de escrita, um comando destrutivo) Listar.
- **Como o projeto nomeia papéis ou escopos?** Proponha nomes seguindo o padrão registrado (ex.: `[módulo]-[contexto]-[ação]`). Validar.
- **O projeto agrupa permissões?** (ex.: grupos do provedor de identidade, perfis) Se sim, proponha os grupos e perfis típicos. Validar.

### Etapa 8: Dados de Exemplo

Aplica-se quando o projeto usa mocks, fixtures ou exemplos de contrato. Para cada endpoint/contexto:
- **Qual a rota e método HTTP?**
- **Qual o formato do JSON de resposta?** (vou propor um exemplo baseado nos campos já definidos)
- **Quando os dados são carregados?** (ex.: ao abrir a tela, sob demanda) *(interface)*
- **Qual o tipo de paginação?** (local ou no servidor, e o tamanho da página)

### Etapa 9: Tratamento de Erros

- **Para API ou interface: as ações da feature usam respostas síncronas (200) ou assíncronas (202)?** Para CLI, quais códigos de saída cada falha usa?
  - Para cada ação, definir o status esperado e o motivo
- **Existe algum tratamento de erro específico** além do padrão? (ex: dialog especial para 404)
- Confirmar uso dos handlers de erro e de mensagens que o projeto já tem (se houver)

### Etapa 10: Testes

- **Testes unitários:** Confirmar a cobertura esperada (ex.: componentes, serviços, regras de negócio, handlers e validações)
- **Testes de integração ou E2E:** Quais fluxos devem ser cobertos?
  - Listar os fluxos principais
  - Definir prioridade (crítico, importante, nice-to-have)

### Etapa 11: Revisão Final

Apresentar um **resumo estruturado** do spec completo (não o documento final, mas uma visão geral) para o usuário validar:

> Aqui está o resumo do spec que vamos gerar:
>
> **Feature:** [nome]
> **Tipo de projeto:** [interface, API, CLI, biblioteca ou outro]
> **Item no board:** [tracker, ID/chave ou URL, "vínculo adiado" ou "sem vínculo"]
> **Partes:** [telas, endpoints, comandos ou funções]
> **Navegação:** [fluxo resumido, quando houver]
> **Permissões:** [quantidade total, quando houver]
> **Endpoints:** [quantidade total, quando houver]
> **Modais:** [lista, quando houver]
> **Componentes reutilizáveis:** [lista, quando houver]
> **Seções omitidas:** [lista e motivo, ou "nenhuma"]
>
> Posso gerar o documento completo? Ou quer ajustar algo?

Se o usuário pedir ajustes, voltar para a etapa relevante e refazer.

### Etapa 12: Salvar

1. Gerar o spec completo preenchendo as seções do template que se aplicam com TODAS as informações coletadas
2. Salvar em: `<src>/modules/[nome-do-modulo]/docs/spec-[nome-da-feature].md` (ou caminho de módulos definido em `.claude/PROJECT_REFERENCE.md`)
   - Se o diretório `docs/` não existir no módulo, criar
   - Se o módulo ainda não existir, salvar em `docs/specs/spec-[nome-da-feature].md`
3. Preencha os campos **Revisão fria** e **Perguntas em aberto** do template na etapa seguinte. O commit fica para a Etapa 14.

### Etapa 13: Revisão fria

Quem escreveu a spec conhece a conversa e, sem perceber, preenche com ela o que o texto não diz. Na revisão fria, um leitor sem o histórico da conversa lê só o arquivo salvo e devolve o que entendeu e onde travou.

**Quando pular:** o passo é proporcional ao tamanho da mudança. Numa mudança pequena, ele pode ficar de fora: escreva no campo **Revisão fria** da spec que ela foi pulada e por quê, e siga para a Etapa 14.

**Quem lê:**

- Onde a ferramenta de IA tem subagentes (ver a [tabela de subagentes da matriz de ferramentas](../ai-tools-matrix.md#convenções-equivalentes--sub-agents--sub-tasks)), o leitor é um subagente. Passe a ele só o caminho da spec e o pedido abaixo, sem nada da conversa, nem um resumo dela. Com a medição de tokens ativada, acrescente a [solicitação de consumo](../docs/workflow.md#74-registro-de-tokens), que não vem da conversa.
- Onde a ferramenta não tem subagentes, ou quando não fica claro que o subagente começa sem o histórico desta conversa, mostre o pedido abaixo, pronto para copiar, e peça ao usuário que abra uma sessão nova da ferramenta, na pasta do projeto, cole nela o pedido e traga a resposta para esta sessão.
- Não faça a leitura nesta sessão, nem quando a regra geral da ferramenta manda executar na sessão principal o que seria de um subagente: aqui o histórico da conversa já está carregado, e a leitura deixa de ser fria.

**O pedido**, no idioma do projeto:

```text
Leia só o arquivo <caminho da spec>. Não abra outros arquivos, não peça
mais contexto e não altere o arquivo. O que a spec não explica conta
como lacuna.

Responda em quatro partes e cite o trecho da spec em cada item:
1. O que será construído: o que você entendeu, em poucas frases.
2. Lacunas: onde você teria de adivinhar, e um palpite errado mudaria o
   resultado. Diga as leituras possíveis.
3. Critérios de aceite que não dá para testar: o critério e o que falta
   para ele virar um teste.
4. Contradições: os trechos que dizem coisas diferentes sobre o mesmo
   ponto.

Se uma parte não tiver nada, escreva "nada".
```

**Depois da leitura:**

1. Compare a parte 1 com o que o usuário pediu. Uma diferença ali também é uma lacuna da spec.
2. Para cada lacuna, critério que não dá para testar ou contradição: se a resposta já está na conversa, corrija a spec. Se não está, registre a pergunta na seção **Perguntas em aberto** da spec.
3. Mostre ao usuário as correções e faça as perguntas em aberto, uma por mensagem. O usuário decide cada uma: a resposta entra na spec e a pergunta sai da seção, ou a pergunta fica em aberto para depois.
4. Escreva no campo **Revisão fria** da spec a data e quem leu (subagente ou sessão nova).

### Etapa 14: Commitar e Encerrar

1. Commitar conforme a [política de automação](../templates/project-reference.template.md#política-de-automação) da referência do projeto (no padrão do kit, depois da confirmação do usuário), com mensagem no idioma configurado para o projeto (padrão `pt-BR`, ex.: `docs: adicionar especificação da feature [nome]`)

> Spec salvo em `[caminho]`. Revise o documento e me avise se quiser fazer ajustes.
> Quando estiver satisfeito, você pode usar o workflow de desenvolvimento (`/brainstorming` ou prompt direto) para iniciar a implementação.

Opcional: quem preferir um fluxo de spec com subagentes dedicados (requisitos, design e tarefas) pode instalar à parte a extensão Kiro for Claude Code (https://github.com/notdp/kiro-for-cc). Ela não vem no kit e tem licença própria (AGPL-3.0). O fluxo acima funciona sem ela.

## Princípios

- **Uma pergunta por vez:** não sobrecarregue o usuário com múltiplas perguntas
- **Oferecer opções:** use multiple choice sempre que possível (a, b, c, d)
- **Propor e validar:** proponha respostas quando tiver contexto suficiente, deixe o usuário corrigir
- **Nível de detalhe do spec de referência:** quando houver spec de exemplo no projeto, o documento gerado deve ter o mesmo nível de detalhe dele; sem spec de exemplo, preencha as seções de `templates/spec-template.md` que se aplicam ao tipo de projeto e registre as omitidas em **Seções omitidas**
- **Sem suposições silenciosas:** se algo não ficou claro, pergunte. Não preencha com suposições
- **Idioma do projeto:** conduza as perguntas, instruções e o documento final no idioma configurado em `.claude/PROJECT_REFERENCE.md` (ou `AGENTS.md`), usando português brasileiro (`pt-BR`) como padrão na ausência de configuração
- **Tabelas formatadas:** usar tabelas markdown para campos, roles, mocks, etc.
- **Exemplos concretos:** incluir exemplos reais nos JSONs de mock e nas descrições

## Dicas para o Facilitador

- Se o usuário fornecer um documento de requisitos/protótipo, leia-o antes de começar as perguntas e adapte o fluxo (pule perguntas já respondidas, foque nas lacunas)
- Se a feature for muito grande (muitas telas, endpoints ou comandos), sugira decompor em sub-features com specs separados
- Se o usuário não souber responder algo (ex: "não sei quais permissões"), proponha uma estrutura padrão baseada no spec de referência (quando houver) ou em `templates/spec-template.md` e pergunte se faz sentido
- Ao detalhar campos de formulário, pergunte sobre máscaras (ex.: CPF, CNPJ, celular, CEP, moeda) quando o projeto lidar com esses dados
- Para cores de status, sempre inclua uma cor de fallback para status não mapeados
- Para paginação, sempre clarifique se ela é local ou no servidor
