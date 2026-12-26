# Savana OS — plano mestre de evolução

**Status:** plano de engenharia inicial, baseado na inspeção do repositório em 2026-12-26.  
**Base inspecionada:** `main` em `611bb900f4b7de5ea7d1f663455509f4b4042029`.  
**Objetivo:** evoluir o Savana OS para um desktop Linux completo, confiável e simples de usar, cobrindo as capacidades essenciais encontradas no Windows 11 sem copiar sua implementação, identidade visual ou componentes proprietários.

## 1. Princípios e limites

1. O Savana OS deve funcionar offline e sem Savana AI, Savana Connect ou Savana Cloud.
2. Integrações externas são opcionais, autenticadas, versionadas e autorizadas pelo usuário.
3. Preferir componentes Linux maduros e protocolos padronizados a reimplementar serviços de sistema.
4. Interface, serviços e operações privilegiadas devem ter contratos claros; UI não executa comandos privilegiados arbitrários.
5. Preservar identidade visual e nomenclatura existentes até decisão do proprietário.
6. Nunca declarar suporte universal. Compatibilidade é registrada por hardware, driver, firmware e versão.
7. Build verde não significa instalação, boot ou funcionamento físico validados.
8. Operações destrutivas exigem identificação inequívoca do disco e confirmação humana imediatamente antes da execução.

## 2. Diagnóstico da base atual

### Componentes identificados no repositório

- Base Ubuntu 24.04 x86_64 criada por debootstrap.
- Kernel Linux, initramfs-tools, systemd, udev e NetworkManager.
- Sessão gráfica Wayland com Cage e shell Savana próprio.
- UI principal em `ui/index.html`, servida pelo executável `savana-shell`.
- Ponte local `savana_bridge.py` para operações e consultas do sistema.
- Utilitário `savana_display.py` para informações/configurações de tela.
- Instalador `savana-install`, com particionamento GPT, cópia do sistema, chroot, initramfs e GRUB.
- Navegador baseado em WebKitGTK.
- Painel de Controle, inventário de hardware e recursos de gerenciamento descritos no PR #5.
- Workflows de verificação estática/testes e geração de ISO.
- Testes automatizados existentes para navegador, tela, operações de arquivos, segurança do instalador e inventário.

### Limitações já documentadas

- O navegador não oferece paridade integral com Google Chrome, sincronização Google ou Chrome Web Store.
- A aceleração gráfica é limitada; a documentação atual declara renderização por software.
- A instalação BIOS foi testada em VM; UEFI/dual boot ainda precisam de validação física.
- A compatibilidade de hardware depende de drivers, firmware, cabos, protocolos e testes por dispositivo.
- PR #5 está aberto em rascunho e depende de PR #3; não integrar ignorando a dependência.
- A branch do PR #5 está atrás de `main`; novas mudanças devem partir da `main` atual e os diffs precisam ser reconciliados.

## 3. Arquitetura-alvo

### Camadas

1. **Savana Desktop / Shell** — janelas, painel, menu, launcher, notificações, pesquisa, áreas de trabalho e acessibilidade.
2. **Aplicativos do sistema** — Explorador de Arquivos, Configurações, Gerenciador de Tarefas, Gerenciador de Dispositivos, Segurança, Atualizações, Backup e Loja.
3. **System Services** — APIs locais estáveis para hardware, tela, áudio, rede, energia, armazenamento, usuários, pacotes, logs e atualizações.
4. **Privileged Operations Gateway** — operações administrativas explícitas, validação de argumentos, autorização por ação, auditoria e retorno estruturado. Nunca aceitar shell arbitrário vindo da UI.
5. **Linux platform** — systemd, udev, NetworkManager, PipeWire, UDisks2, polkit, DRM/KMS, Mesa, kernel e drivers.
6. **Base e distribuição** — pacotes, initramfs, bootloader, instalador, recuperação, atualização atômica quando viável e geração de ISO.

### Contratos transversais

- API local versionada, com esquemas de entrada/saída e erros estáveis.
- Identificação de dispositivos por propriedades estáveis quando disponíveis; não depender somente de nomes como `/dev/sda`.
- Privilégio mínimo via polkit ou mecanismo equivalente.
- Logs estruturados com timestamps, componente, severidade e correlation ID.
- Configuração persistente validada e com backup/rollback.
- Operações longas com estado, progresso, cancelamento seguro e resultado final.
- Testes unitários para lógica e testes de integração para serviços reais.

## 4. Plano de execução e critérios de aceite

### Fase 0 — Auditoria, inventário e dívida técnica

- Mapear todos os arquivos, módulos, serviços, dependências, permissões e fluxos de execução.
- Documentar o ciclo de boot, sessão gráfica, rede, áudio, armazenamento, instalador e build.
- Mapear UI → bridge → serviços do sistema → permissões.
- Identificar duplicações, comandos shell frágeis, caminhos hardcoded e estados não persistidos.
- Reconciliar PRs abertos com a branch principal atual.
- Produzir matriz: existente / parcial / ausente / quebrado / não testado.

**Aceite:** mapa técnico revisado, riscos priorizados e nenhum comportamento declarado como funcional sem evidência.

### Fase 1 — Instalação, boot e recuperação (bloqueador de release)

- Corrigir e testar o instalador em VM com disco virtual descartável.
- Verificar origem Live read-only versus destino gravável.
- Garantir cópia correta do kernel e módulos correspondentes.
- Gerar initramfs no chroot de destino, verificar existência, tamanho e módulos necessários; falhar com log completo e sem declarar sucesso se ausente.
- Gerar fstab por UUID, instalar GRUB no modo de firmware correto e validar configuração.
- Testar BIOS e UEFI separadamente, primeiro em VM e depois em hardware.
- Criar diagnóstico e recuperação de boot.

**Aceite:** instalação limpa e primeiro boot repetíveis em VM BIOS e UEFI; teste físico documentado. Nenhum sucesso baseado apenas em `update-initramfs` retornar código zero.

### Fase 2 — Estabilidade da sessão gráfica e hardware

- Tratar falhas do Cage/wlroots sem loop opaco de reinício.
- Registrar código de saída, causa e logs de sessão.
- Melhorar detecção EDID e modos de monitor; validar antes de aplicar e reverter se falhar.
- Testar Intel i915, AMD e NVIDIA conforme hardware disponível.
- Verificar aceleração, fallback por software e consumo de memória.
- Validar teclado, mouse, touchpad, USB, HDMI/DisplayPort e suspensão/retomada.

**Aceite:** mudar resolução não reinicia o computador nem deixa a sessão inutilizável; falhas gráficas são recuperáveis e diagnosticáveis.

### Fase 3 — Desktop e experiência do usuário

- Menu Iniciar/launcher, barra de tarefas, janelas e alternância.
- Múltiplas áreas de trabalho e organização de janelas.
- Central de notificações, pesquisa e atalhos.
- Temas, escala, fontes, papel de parede e acessibilidade.
- Persistência de preferências por usuário.

**Aceite:** operações essenciais disponíveis por interface, teclado e tecnologias assistivas suportadas.

### Fase 4 — Arquivos, dispositivos e configurações

- Explorador com abas, busca, operações de arquivos, lixeira, volumes e permissões.
- Painel de Controle com telas, áudio, rede, energia, idioma, contas e aplicativos.
- Gerenciador de Dispositivos com inventário, driver, estado e logs.
- Gerenciador de Tarefas com processos, serviços e recursos em tempo real.
- Impressoras, scanners, Bluetooth, Android/iOS e mídia removível conforme protocolos suportados.

**Aceite:** operações comuns funcionam, mostram erros úteis e respeitam permissões; não apenas telas demonstrativas.

### Fase 5 — Segurança e privacidade

- Firewall com estado e regras explicáveis.
- Atualizações de segurança e política de reinicialização.
- Proteção antimalware baseada em ferramentas mantidas e assinaturas verificadas.
- Contas, sessões, polkit e controle de privilégios.
- Criptografia de disco/arquivos com recuperação de chaves pelo usuário.
- Auditoria, integridade e proteção da cadeia de suprimentos.

**Aceite:** modelo de ameaças documentado, testes negativos e nenhum componente com privilégio amplo sem justificativa.

### Fase 6 — Aplicativos, produtividade e compatibilidade

- Loja/catálogo com fontes confiáveis, assinatura/verificação e rollback.
- Suporte a pacotes nativos e Flatpak com permissões visíveis.
- Navegador WebKit aprimorado ou avaliação documentada de alternativa Chromium.
- Wine para aplicativos Windows com matriz de compatibilidade, sem prometer execução universal.
- Captura de tela, multimídia, ferramentas de produtividade e desenvolvimento.

**Aceite:** instalação, atualização e remoção são rastreáveis, reversíveis quando possível e não quebram dependências do sistema.

### Fase 7 — Atualização, backup e recuperação

- Atualização transacional ou estratégia segura de rollback.
- Backup/restauração de dados e configurações.
- Recuperação de boot, logs e diagnóstico offline.
- Verificação de espaço, energia e integridade antes de atualizar.

**Aceite:** testes de interrupção, rollback e restauração concluídos em VM.

### Fase 8 — Diferenciais Savana e release

- Integrações opcionais com Savana AI, Connect e Cloud por contratos autenticados.
- Loja e serviços próprios somente após segurança, governança e manutenção definidas.
- Documentação, acessibilidade, internacionalização e matriz de hardware.
- ISO assinada quando a infraestrutura de assinatura estiver pronta; checksums e SBOM.
- Testes de instalação/upgrade e publicação de notas de versão.

**Aceite:** checklist de release aprovado, artefato reproduzível, integridade verificada e limitações publicadas.

## 5. Matriz mínima de QA

| Área | Testes obrigatórios |
|---|---|
| Build | sintaxe, testes unitários, dependências, ISO e checksum |
| Boot | BIOS, UEFI, Secure Boot (suporte ou limitação explícita), recuperação |
| Instalador | disco vazio, disco com partições, disco em uso, mídia Live protegida, falhas no meio do processo |
| Tela | EDID válido/inválido, resolução suportada/não suportada, múltiplos monitores, rollback |
| Rede | Wi-Fi, Ethernet, reconexão, DNS, credenciais inválidas, suspensão |
| Áudio | saída, entrada, volume, troca de dispositivo, PipeWire |
| Arquivos | permissões, volumes, cópia interrompida, nomes Unicode, espaço insuficiente |
| Segurança | usuário sem privilégio, entrada malformada, autorização negada, logs sem segredos |
| Atualização | interrupção, rollback, pouco espaço, assinatura inválida |
| Aplicativos | instalar, atualizar, remover, dependência quebrada |

## 6. Ordem imediata de trabalho

1. Concluir inventário da branch `main` e reconciliar PRs.
2. Auditar o instalador atual e escrever testes de regressão para initramfs/chroot/GRUB.
3. Construir uma ISO de teste e instalar em VM descartável UEFI e BIOS.
4. Corrigir sessão gráfica/EDID e adicionar diagnóstico de falha.
5. Somente depois ampliar as funcionalidades de desktop e aplicativos.

## 7. Regras de comunicação

Cada entrega informa: branch, commit, arquivos alterados, testes realmente executados, resultado do workflow, evidência de comportamento, riscos restantes e instruções de teste físico. Não afirmar que um módulo está concluído sem satisfazer seus critérios de aceite.
