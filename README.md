# Ferramentas para Castlevania Curse of Darkness

Código-fonte para o port Windows x64 americano 1.15.0. Este repositório reúne ferramentas que compartilham código e usam a mesma estrutura de pastas. O jogo, os compiladores do port, os mods e as DLLs compiladas ficam fora do repositório.

| Componente | Código | Função |
| --- | --- | --- |
| Gerenciador | [Interface e biblioteca](work/mod-manager/) | Importar pacotes, verificar conflitos e manter perfis separados |
| CDAPI 1.5.0 | [API e SDK](work/cdapi/) | Consultar o estado do jogo, registrar serviços e desenvolver extensões |
| CDMF | [Catálogo](work/cdmf/) e [integração](outputs/CDMF/) | Registrar conteúdo, comandos e eventos |
| Animation Gallery | [Editor](outputs/Gallery/) | Catalogar, visualizar e editar animações |
| Squeletion Got New Bones | [Mapeamento](outputs/Gallery/squeletion.py) e [ponte para Blender](outputs/Squeletion/ponte.py) | Adaptar animações de esqueletos humanoides |

## Créditos

Estas ferramentas independentes foram desenvolvidas para a [versão 1.15.0 do CastlevaniaCOD-PC](https://github.com/jmafort/CastlevaniaCOD-PC/releases/tag/v1.15.0), com foco na edição americana para Windows.

- [jmafort e colaboradores](https://github.com/jmafort/CastlevaniaCOD-PC) mantêm a versão do port usada no desenvolvimento e nos testes.
- [Pazzi7054](https://github.com/Pazzi7054/CastlevaniaCOD-PC) criou o port para PC que deu origem a essa versão.
- [TGP482](https://github.com/TGP482/XboxXBERecomp) criou o Xbox XBE Recomp, o recompilador e ambiente de execução usados pelo port.
- A Konami é a responsável pelo jogo original *Castlevania: Curse of Darkness*.

Este projeto de fãs é independente da Konami e dos projetos citados. Para usar as ferramentas, você precisa da sua própria cópia do jogo. Mantenha a DLL recompilada, os arquivos gerados a partir do jogo e os dados do disco apenas no seu computador. Consulte os [créditos e as condições de distribuição do port](https://github.com/jmafort/CastlevaniaCOD-PC#legal).

## Requisitos

- Windows x64, PowerShell 7 e compilador C# do .NET Framework 4.x em Framework64.
- Python com Tk, NumPy, SciPy e Pillow. A verificação local usou Python 3.15.
- Uma instalação própria e limpa do port americano 1.15.0, com os dados extraídos em `assets` e uma compilação completa. A pasta indicada por COD_BUILD_115 deve conter Castlevania.exe, Castlevania.dll, version.txt, os dados e o diretório compiler. São necessários clang.exe, lld-link.exe, Castlevania.lib e as unidades .cpp e .obj em compiler/work/Castlevania.
- Blender para importar arquivos pelo New Bones. Se a detecção automática falhar, defina SGNB_BLENDER com o caminho de blender.exe.
- Espaço para uma cópia dos dados. A base e os perfis ficam no mesmo volume NTFS.

## Compilar

Abra o PowerShell 7 na raiz, ajuste a pasta local e execute os comandos abaixo. COD_PORT_115 aponta para a pasta que contém o executável. COD_BUILD_115 pode apontar para outra cópia compilada e limpa.

~~~powershell
py -m venv .venv
$env:COD_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $env:COD_PYTHON -m pip install -r .\requirements.txt
$env:COD_BUILD_115 = 'E:\Jogos\CastlevaniaCOD-PC'
$env:COD_PORT_115 = $env:COD_BUILD_115
.\build.ps1
~~~

O script compila o Gerenciador, a CDAPI independente, o núcleo combinado e os componentes da Gallery. No fim, verificar.py compara os hashes dos binários e testa uma associação de ossos. Se um hash divergir, confira os arquivos de entrada e o compilador. Para compilar só o Gerenciador, execute `.\work\mod-manager\build.ps1`.

## Primeira execução

1. Na mesma sessão do PowerShell, execute `& '.\outputs\Gerenciador de Mods Castlevania.exe'`. A biblioteca começa vazia. Se necessário, selecione Castlevania.exe.
2. Para preparar a base da Gallery sem iniciar o jogo, execute `& $env:COD_PYTHON .\work\mod-manager\manager.py prepare clean`. Aguarde a cópia inicial.
3. Abra a Animation Gallery pelo Gerenciador ou pelos arquivos CMD de outputs. Em **Criar / importar**, abra **New Bones** para mapear os ossos de uma animação.
4. Guarde seus projetos em outputs/Projetos. As configurações e os perfis ficam em work/mod-manager/state. Essas pastas são locais.

## Escopo desta edição

Os núcleos compilados ficam em work/cdapi/package-extensions-1.15.0 e work/cdapi/package-extensions-cdmf-1.15.0. A Gallery produz localmente pacotes de integração em outputs/CDMF. A verificação dos hashes depende da versão indicada.

O editor IK da Fase 2 é opcional e específico para os pacotes externos Áurea e Vigília. Ele requer ambos importados no Gerenciador e a execução local de outputs/CDMF/Fase2/converter.py para gerar as variantes. A Gallery e o New Bones funcionam de forma independente desse editor. As referências de compatibilidade no código não incluem os pacotes. O movimento específico de ICHIAMA e os exemplos de mods ficaram fora desta edição.

A documentação do SDK em work/cdapi descreve também versões anteriores e exemplos externos. Para esta edição, siga a compilação acima. O alvo verificado é a versão 1.15.0.

## Antes de compartilhar

Revise os arquivos preparados para commit. O .gitignore restringe os novos arquivos aos nomes listados e às pastas necessárias. Para acrescentar outro arquivo, revise o conteúdo e adicione uma regra explícita. Mantenha dados do jogo, perfis, projetos pessoais e arquivos compilados fora do repositório.
