# CDAPI 1.3 para o port americano 1.14.1

Importe e ative o pacote CDAPI Extensões v1.3 no gerenciador. Para reproduzir o exemplo, importe e ative também Exemplo Provedor e Exemplo Cliente. Inicie o perfil modificado e entre em jogo com Hector. A cada execução o cliente soma 7 ao seu contador. O diagnóstico fica em `logs/cdapi-extensions.log` no perfil. A 1.3 fornece Castlevania.dll e inclui as interfaces da 1.2. A combinação publicada anteriormente com CDMF exige outros hashes.

## Como distribuir uma extensão

Compile uma DLL nativa Windows x64 com o contrato C de `cdapi_extensions.h`. Exporte `CdApiDescribeV1` com nome C. Os exemplos incluem o cabeçalho freestanding do compilador do port. Para usar um compilador com biblioteca padrão, remova as duas linhas iniciais de configuração freestanding dos exemplos. No ZIP para o gerenciador, informe o nome do mod e `"game_version": "1.14.1"` em mod.json. Coloque a DLL em `assets/data/cdapi/<id>/module.dll` e os arquivos externos em `resources/` ao lado dela. Cada extensão nativa executa com as permissões do jogo.

O ID da pasta e o declarado pela DLL devem coincidir. IDs, nomes de operações e chaves aceitam de 1 a 63 caracteres ASCII minúsculos, algarismos, ponto, hífen e sublinhado. O primeiro e último caracteres devem ser diferentes de ponto. Nomes de dispositivos Windows são reservados. A distribuição usa um único nível para os nomes dos recursos. O caminho absoluto deve caber em 259 caracteres.

## Ciclo de vida e comunicação

O carregador descobre até 64 módulos na primeira atualização publicada. O descritor tem duração estática. Um retorno diferente de zero em `ready` desativa a extensão durante a sessão. Use `ready` para inicializar recursos próprios. Após todos os retornos, `frame` recebe a cópia do estado do jogo válida durante o callback. A ordem entre extensões é indefinida. Instalação e remoção passam a valer ao reabrir o jogo.

Cada mod pode publicar um serviço com várias operações. Declare uma versão inteira positiva e implemente `invoke`. O cliente consulta `service_version` e chama `call` com ID, versão exata, operação e buffers. O provedor recebe o ID do chamador. Defina no contrato de cada operação os tamanhos, a disposição e o significado dos bytes. A entrega é síncrona, até 64 KiB por buffer. Consuma a resposta apenas em caso de sucesso. Retornos distinguem serviço ausente, versão incompatível, chamada circular e recusa do provedor. O diagnóstico inclui a operação recusada e os dois participantes. Os serviços ficam disponíveis a partir de `frame`. Todas as chamadas do host devem ocorrer na thread do jogo dentro de um callback. Uma DLL nativa que causa uma violação de memória pode encerrar o processo.

## Recursos e dados

`read_resource` lê bytes distribuídos pelo próprio pacote, inclusive DAR. O consumidor interpreta seu formato. O carregamento de uma entidade ou textura no motor requer o adaptador correspondente. Use `read_data` e `write_data` para arquivos privados do mod em `hdd/cdapi/<id>/<chave>`. O escopo é o perfil do gerenciador e abrange todos os slots desse perfil. O Mod Manager preserva hdd durante a remontagem. Para as duas leituras, passe buffer nulo e capacidade zero para consultar o tamanho. Uma capacidade insuficiente devolve o tamanho necessário. São aceitos arquivos vazios e até 16 MiB por arquivo. A gravação substitui o valor após concluir o arquivo temporário na mesma pasta. Validação e migração do formato gravado cabem ao mod. Operações de arquivo são síncronas.

## Diagnóstico

Use `log` com nível INFO, WARN ou ERROR. A CDAPI anexa linhas ao arquivo de diagnóstico do perfil e ao canal de depuração do Windows. A linha identifica o módulo, a operação e o código de resultado. Em falhas do sistema pode incluir o código Win32. Os códigos estão nos dois cabeçalhos. Descoberta, inicialização e falhas recuperáveis do provedor também geram registros. O log continua acessível quando um pacote falha na inicialização.
