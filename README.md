# Savana Lion

Sistema operacional baseado em Linux (Ubuntu 24.04) com interface própria inspirada no macOS,
Wine para programas Windows (32 e 64 bits), navegador próprio e instalador.

## Gerar a ISO pelo GitHub (sem partes, arquivo completo)

1. Crie um repositório no GitHub (público recomendado: minutos de build ilimitados e gratuitos).
2. Envie **todo o conteúdo desta pasta** para o repositório, inclusive a pasta oculta `.github`
   (arraste os arquivos na página "Add file > Upload files", ou use `git push`).
3. Abra a aba **Actions** > **Construir Savana Lion (ISO)** > **Run workflow**.
4. Aguarde (de 30 a 90 minutos). Ao terminar, baixe a ISO em **Artifacts** (`savana-lion-iso`).
5. Para publicar em **Releases**: crie uma tag (ex.: `v1.0`) e a ISO é anexada sozinha.

A ISO final tem cerca de 1,4 GB. Confira a integridade com o arquivo `savana-lion.iso.sha256`.

## Usar em um pendrive ou HD externo

### A) Rodar direto do pendrive (modo live, não salva nada)
Grave a ISO no pendrive com **Rufus** (escolha o modo **imagem DD**), **balenaEtcher**
ou, no Linux, `sudo dd if=savana-lion.iso of=/dev/sdX bs=4M status=progress`.
A imagem é híbrida e inicia em computadores BIOS (legado) e UEFI.

### B) Instalar o Savana em um pendrive ou HD externo (fica salvo e portátil)
1. Inicie o computador (ou uma máquina virtual) pelo pendrive de instalação do item A.
2. Conecte o pendrive ou HD externo de destino (**todo o conteúdo dele será apagado**).
3. Abra o app **Instalar Savana** (Launchpad), escolha o disco de destino, o usuário, a senha e o nome da máquina.
4. O disco instalado inicia em computadores BIOS e UEFI. Mínimo recomendado: 16 GB.

Ou pelo terminal: `SAVANA_PASS=senha sudo -E savana-install --disk /dev/sdX --user nome --host maquina`

## Painel de Controle e compatibilidade de dispositivos

O Painel de Controle permite selecionar resolução e frequência de monitores, escolher fonte e papel de parede, consultar pacotes instalados e solicitar a desinstalação, além de inventariar USB, PCI, discos, rede, áudio, saídas de vídeo e dispositivos móveis detectados.

A imagem inclui firmware Linux, PipeWire, ferramentas de áudio, MTP/GVFS para Android e utilitários para dispositivos iOS. A disponibilidade real depende do chipset, firmware, permissões, cabo, modo USB e suporte do fabricante; não existe garantia de compatibilidade universal automática.

## Navegador Savana

O navegador utiliza WebKitGTK nativo e oferece abas, navegação, favoritos, histórico local, cookies persistentes e downloads na pasta Downloads. A renderização usa aceleração gráfica sob demanda e tem fallback por software para hardware incompatível.

Esta versão ainda não oferece sincronização de conta Google, Chrome Web Store/extensões do Chrome ou equivalência integral com todos os recursos proprietários do Google Chrome.

## Instalação em HDD/SSD

O instalador prepara partições GPT, EFI e BIOS Boot, instala GRUB para BIOS/UEFI e gera um initramfs novo no disco instalado. Também impede a seleção do disco que contém a raiz, /boot, EFI ou a mídia live em uso. O destino é apagado e deve ter pelo menos 16 GB.

Antes de declarar a instalação concluída, ainda é necessário validar o primeiro boot em máquinas virtuais BIOS/UEFI e em computadores físicos com HDD/SSD.

## Requisitos e limites
- Desative o **Secure Boot** na BIOS/UEFI (o carregador não é assinado).
- A interface usa renderização por software: funciona em qualquer placa de vídeo, mas sem aceleração 3D.
- Estado dos testes: boot da ISO e instalação em modo BIOS foram testados em máquina virtual.
  A instalação em UEFI e o modo duplo (BIOS + UEFI) ainda precisam ser validados em equipamento real.

## Estrutura
- `build/01-base.sh` cria o sistema base; `build/02-iso.sh` aplica os arquivos do projeto e gera a ISO.
- `overlay/` arquivos copiados para o sistema (shell gráfico, ponte com o sistema, instalador, sessão).
- `ui/index.html` interface do Savana; `plymouth/` tela de inicialização; `assets/` logos.
- `.github/workflows/build-iso.yml` construção automática no GitHub Actions.
