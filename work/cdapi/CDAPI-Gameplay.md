# CDAPI 1.5.0 para Windows 1.14.1 EUA

Ative um núcleo CDAPI no perfil modificado do Mod Manager. A 1.4 aceita as extensões V1 da 1.3. Mods V2 exportam CdApiDescribeV2 e usam cdapi_gameplay.h. Declare a versão inteira positiva do pacote e a lista de dependências obrigatórias. Os limites de versão são inclusivos e o máximo zero é aberto. Para aceitar um mod legado sem versão declarada use ambos os limites zero. A versão do serviço continua independente da versão do pacote.

A CDAPI descobre as DLLs e valida seus descritores antes de chamar ready. Cada dependência precisa ter iniciado com sucesso. Dependência ausente, incompatível, circular ou com falha impede a inicialização dos dependentes. Outros mods continuam. DLLs são nativas do processo; o carregador trata erros retornados e falhas de carregamento do Windows. Serviços e operações de jogo estão disponíveis durante os callbacks após a inicialização.

Em um módulo V2, converta o ponteiro do host para CdApiHostV2 durante o callback. As operações de jogo exigem Hector ativo fora de menus, cenas e carregamentos. inventory copia os seis equipamentos e as entradas ocupadas das nove bolsas do port. change_item opera sobre IDs originais dessas bolsas. A quantidade assinada indica adição ou remoção. A API verifica quantidade disponível e o limite do próprio item. equip recebe o índice do slot do menu e um item que o jogador possui, troca o equipamento e devolve o anterior. item_unlocked consulta o valor da flag nativa associada à ficha do item quando disponível. CDAPI_NOT_FOUND indica ausência dessa flag.

room_entered recebe a primeira sala jogável e as mudanças observadas de mapa e sala. Os IDs anteriores são -1 na primeira entrada. evolution_rule acrescenta uma condição à escolha nativa de evolução. A origem e o destino devem formar uma rota nativa conhecida. A máscara seleciona as famílias de cristais e a quantidade define a soma mínima. Uma regra adicional por forma de origem é aceita por sessão; em conflito a primeira permanece. Quando a condição adicional é satisfeita ela tem prioridade, e as regras originais continuam disponíveis para as demais situações.

## Registros e encontros

Para esvaziar um slot use `equip(slot, 0)`. O item anterior volta à bolsa. Um slot já vazio retorna sucesso. Se a bolsa não comportar a peça devolvida, a operação informa falta de capacidade antes de mudar o equipamento.

Use `register_type` durante o jogo com uma chave que comece pelo ID do seu módulo seguido de dois-pontos. Para inimigos e chefes, esta versão aceita números de 256 a 287 e a ficha de esqueleto como modelo. Para Innocent Devils, aceita números de 61 a 92 e formas nativas de 1 a 58 que tenham ficha disponível. A nova ficha herda os recursos e o construtor do modelo. O registro vale pela sessão. Para formas que o jogador pode gravar, use o descritor persistente abaixo.

`spawn_enemy` usa coordenadas do mundo, os recursos já carregados na sala e os PV definidos pela ficha. A criação devolve um identificador de instância exclusivo da sessão. O módulo que criou a instância pode ler seus PV, ajustar o dano recebido de 0 a 1000 por cento e solicitar a remoção. O jogo executa a remoção durante sua atualização. A barra nativa admite uma arena ativa. Os eventos de início, derrota e saída usam a interface pública de arena já existente.

`read_hit` copia um registro de dano observado no cálculo de impacto do jogo. Passe zero para iniciar a leitura e depois a última sequência recebida. São retidos 32 registros. Uma lacuna na sequência indica perda de registros. Os campos incluem tipo de inimigo, mapa, sala e PV antes e depois. A instância vale zero para atores que o carregador de extensões não criou.

## Habilidades dos Innocent Devils

Declare as habilidades na tabela `abilities` do descritor V2. Os nomes são locais ao mod. O passivo recebe uma entrada e uma saída quando muda o parceiro ativo ou sua forma. A habilidade ativa é chamada por `cast` e exige a forma invocada e corações suficientes. A CDAPI debita o custo nativo antes de chamar o efeito. O mod decide qual ação de jogo dispara a chamada.

### Formas gravadas e comandos pelo controle

O descritor opcional `CdApiDevilModuleV2` contém o descritor V2 como primeiro campo. Exporte `CdApiDescribeV2`, devolva `&mod.module` e defina `callbacks.size` como `sizeof(mod)`. Declare a chave completa, o ID de forma (61 a 92) e a forma original usada como modelo (1 a 58 com ficha disponível). Mantenha a chave e os IDs nas atualizações do mod. A CDAPI registra a identidade na inicialização e monta a ficha quando o jogo a solicita, inclusive durante uma carga a frio. O slot continua sendo gravado pelo jogo em C2Save.dat. Carregue a partida com os mesmos mods que definem seus conteúdos.

Para cada comando, indique o índice em `abilities`, um ID exclusivo de 128 a 159, a habilidade original que fornece o ícone, o nome de exibição e a descrição em ASCII. `CdApiReadDevilSkillV1` consulta o tipo e o custo pelo ID do comando. A CDAPI acrescenta o comando ao primeiro dos 12 espaços livres da forma. Um repertório cheio conserva as habilidades aprendidas. O jogo grava o repertório e a seleção. A tela de pausa em Innocent Devil → Ability mostra o ícone, o nome, o custo e a descrição do comando. O nome da forma e seu retrato usam a apresentação do modelo nativo. Cada descritor declara uma forma e até 12 comandos. Uma colisão de ID entre módulos aparece no log e impede a inicialização do segundo módulo.

Em `examples/devil_menu.cpp`, a forma 38 pode evoluir para 62 com dois cristais da primeira família. A forma 62 aprende Alquimia (128). Segure LT e use o direcional horizontal para selecionar Alquimia. Use LT + Y para ativar. O ícone vem de Chain Punch. A habilidade consome sete corações e tenta adicionar uma Potion pelo inventário da CDAPI.

## Regiões e marcos

`map_rooms` enumera as salas da região usando a tabela da tela de mapa. Com o buffer vazio e capacidade zero, retorna a quantidade necessária. `progress` lê as flags gravadas dos modos Trevor e Crazy e do bônus Moai. `progress_changed` informa o valor anterior e o atual quando uma dessas flags muda em jogo. O port também possui opções que podem liberar um bônus por configuração externa.

## Teste reproduzível

O arquivo `examples/gameplay.cpp` é a sonda usada por `test_gameplay.py` no projeto, em um perfil descartável. O teste usa equipamentos nativos, registra uma forma e um chefe, provoca uma mudança de flag e fornece dois cristais de teste. Para usar a API em outro mod, bastam os cabeçalhos do SDK e a DLL do próprio mod.
