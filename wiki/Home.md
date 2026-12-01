Este Wiki explica, para quem usa o Symbiote-AI, cada parte do processo do kit. Os agentes de IA seguem os processos canônicos, que ficam na pasta [`processes/`](https://github.com/Ghostavio/Symbiote-AI/tree/main/processes). As páginas daqui contam o mesmo de forma curta e apontam para eles.

## De onde vêm as páginas

Cada página é um arquivo da pasta [`wiki/`](https://github.com/Ghostavio/Symbiote-AI/tree/main/wiki) do repositório, com o mesmo nome. Quando essa pasta muda na `main`, um workflow do GitHub Actions confere as páginas e copia os arquivos para cá, sem mudar nada. Uma edição feita direto no Wiki é apagada na publicação seguinte.

## Como propor uma mudança

1. Edite o arquivo da página em [`wiki/`](https://github.com/Ghostavio/Symbiote-AI/tree/main/wiki) e abra um PR, como em qualquer mudança do kit. O [guia de contribuição](https://github.com/Ghostavio/Symbiote-AI/blob/main/CONTRIBUTING.md#wiki) explica o caminho.
2. Nos links, use o endereço completo. Para outra página, `https://github.com/Ghostavio/Symbiote-AI/wiki/Escolher-o-fluxo`. Para um arquivo do kit, `https://github.com/Ghostavio/Symbiote-AI/blob/main/processes/start-workflow.md`. Para uma pasta, troque `blob` por `tree`. O arquivo vem para o Wiki como está, e um link relativo não funcionaria aqui.
3. Uma página nova entra na barra lateral, em `_Sidebar.md`, e na lista abaixo.
4. Antes do PR, rode os testes do kit. Eles conferem os nomes das páginas, a barra lateral e os endereços `https://github.com/Ghostavio/Symbiote-AI/` de página, arquivo ou pasta, e reprovam link relativo, até dentro de bloco de código.

## Páginas

- [Escolher o fluxo](https://github.com/Ghostavio/Symbiote-AI/wiki/Escolher-o-fluxo): o que o `start-workflow` pergunta, quais são os fluxos e quando usar cada um.
