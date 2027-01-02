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
3. Abra o app **Instalar Savana** (Launchpad), escolha o disco de destino, o usuário, a senha e o nome da máquina. **Não escolha o mesmo pendrive usado para iniciar a sessão live**: o instalador bloqueia o dispositivo de inicialização para evitar apagar o sistema em execução.
4. O disco instalado inicia em computadores BIOS e UEFI. Mínimo recomendado: 16 GB.

Ou pelo terminal, sem colocar a senha em variável de ambiente ou no histórico do shell:

```bash
sudo -v
read -r -s -p "Senha do usuário Savana: " INSTALL_PASS
printf '\n'
printf '%s\n' "$INSTALL_PASS" | sudo -n savana-install --password-stdin --disk /dev/sdX --user nome --host maquina
unset INSTALL_PASS
```

O instalador exige identificação física do disco (serial ou WWN), revalida major/minor, tamanho e identidade antes das etapas destrutivas e aborta se o dispositivo mudar. A instalação requer disco inteiro interno, sem partições montadas ou em uso como swap.

## Recursos atuais do sistema

- **Arquivos / Meu Computador:** navegação no sistema de arquivos real, criação, renomeação, cópia, movimentação, busca, lixeira recuperável e acesso a partições montáveis. Exclusões permanentes exigem confirmação.
- **Navegador:** WebKitGTK 4.1, abas, histórico, favoritos, downloads em `~/Downloads`, solicitação de permissões e seletor nativo de arquivos para uploads. Navegação web limitada a HTTP/HTTPS; links `mailto:` e `tel:` usam o aplicativo padrão.
- **Tela:** detecção de modos anunciados pelo monitor, seleção de resolução/frequência em X11 ou Wayland, reversão em caso de falha e restauração da última configuração válida na inicialização.
- **Rede:** NetworkManager, varredura de redes Wi-Fi e conexão com redes abertas/WPA-Personal (WPA2-PSK e WPA3-SAE); credenciais são passadas por arquivo temporário restrito, sem expor a senha nos argumentos do processo. Autenticação empresarial 802.1X/EAP e WEP ainda não são suportadas.
- **Sistema:** Painel de Controle, Gerenciador de Dispositivos e Gerenciador de Tarefas; encerramento limitado a processos do usuário atual, com proteção do compositor e de componentes essenciais da sessão.

As verificações de código e **30 testes automatizados** cobrem os módulos de arquivos, navegador, rede, inventário de hardware, processos e tela. A integração gráfica, upload/download em sites reais, troca de resolução em diferentes GPUs/monitores e o ISO completo ainda exigem validação em máquina virtual e hardware físico.

## Requisitos e limites
- Desative o **Secure Boot** na BIOS/UEFI (o carregador não é assinado).
- A política de aceleração do WebKit está em ON_DEMAND; o uso efetivo depende do driver e da sessão gráfica, com renderização por software como fallback.
- Estado dos testes: boot da ISO e instalação em modo BIOS foram testados em máquina virtual.
  A instalação em UEFI e o modo duplo (BIOS + UEFI) ainda precisam ser validados em equipamento real.

## Estrutura
- `build/01-base.sh` cria o sistema base; `build/02-iso.sh` aplica os arquivos do projeto e gera a ISO.
- `overlay/` arquivos copiados para o sistema (shell gráfico, ponte com o sistema, instalador, sessão).
- `ui/index.html` interface do Savana; `plymouth/` tela de inicialização; `assets/` logos.
- `.github/workflows/build-iso.yml` construção automática no GitHub Actions.

## Integração entre sistemas

A branch de integração adiciona um adaptador local somente de leitura para status do sistema, rede, armazenamento e inventário de hardware. Ele exige principal autenticado e escopos explícitos, limita validade/tamanho de resposta e rejeita operações mutáveis ou execução de shell. Ainda não é um listener, não está conectado ao Savana Connect e não concede autoridade remota.

Consulte [Contrato de Integração do Ecossistema Savana](docs/INTEGRATION_CONTRACT.md) para os envelopes, delegação de autoridade, fluxos entre serviços e critérios de aceitação.

## Operação e integração

- [Operações locais do Savana OS](docs/OPERATIONS.md)
- [Manual operacional canônico do ecossistema](https://github.com/DbStudioProducers/Savana-AI/blob/feature/ecosystem-integration-contract-20261226/docs/ECOSYSTEM_OPERATIONS_MANUAL.md)
