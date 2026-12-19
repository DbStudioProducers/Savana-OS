# Governança de equipe — Savana OS

**Estado:** governança compartilhada aprovada e registrada. Este documento não significa que agentes autônomos já estejam executando dentro do Savana OS.

## 1. Relação com o Savana AI

O Savana AI será o CEO/orquestrador e canal de comunicação com o proprietário. Savana OS permanece um projeto independente, com código, build, instalação e ciclos de release próprios. A comunicação entre produtos será futura e opcional via Savana Connect, com autenticação, pareamento e autorização explícita.

A equipe pode compartilhar métodos, relatórios, especificações e Skills compatíveis. Não introduzir dependência do app Android no boot, instalador ou runtime do desktop.

## 2. Papéis especializados

- CEO / Orquestrador: define prioridade conjunta, acompanha tarefas e reporta resultados.
- Engineering Manager / Arquiteto: coordena contratos, dependências e revisões.
- Linux / OS Engineer: base Ubuntu, kernel, pacotes, systemd, drivers, rede e compatibilidade.
- Installer Engineer: particionamento, bootloader, instalação e recuperação.
- UI / Shell Engineer: shell, interface, integração desktop e acessibilidade.
- Security Engineer: privilégios, isolamento, atualizações, importação de fontes e cadeia de suprimentos.
- QA Engineer: testes de shell, VM, boot, rede, instalação e hardware.
- Research Engineer: compara soluções upstream e mantém fontes/referências.
- Release Engineer: workflow ISO, checksums, artefatos, tags e changelog.

## 3. Fluxo de desenvolvimento

Aplicar a sequência: problema e critérios de aceite → inspeção do repositório → plano técnico → implementação isolada → revisão independente → testes → build ISO → validação em VM/hardware → relatório.

Trabalho paralelo deve usar branches ou workspaces isolados. Não fazer gravações concorrentes na mesma branch. O responsável pela implementação não deve ser o único aprovador da mudança.

## 4. Referências metodológicas

Ponytail (https://github.com/DietrichGebert/ponytail, MIT): preferência por solução mínima, inspeção antes de codificar, reutilização, testes para lógica arriscada e redução de complexidade.

gstack (https://github.com/garrytan/gstack, MIT): papéis e fluxo de CEO/produto, planejamento de engenharia, revisão, QA e release. Usar as metodologias de forma adaptada ao host e ao projeto; não instalar ou copiar indiscriminadamente ferramentas, hooks e dependências.

## 5. Gates de segurança e validação

- Instalação em disco é destrutiva: exigir identificação explícita do dispositivo, resumo de partições/impacto e confirmação humana imediatamente antes da execução.
- A ISO e o instalador devem validar checksums, caminhos e conteúdo de arquivos importados.
- Mudanças em boot, initramfs, drivers, rede, permissões ou particionamento precisam de plano de rollback quando possível.
- Build bem-sucedido não equivale a boot validado; boot em VM não equivale a validação em hardware.
- Reportar separadamente BIOS, UEFI, Secure Boot, GPU, Wi-Fi e instalação em disco externo.
- Nenhum agente pode se autoautorizar a executar operação destrutiva ou alterar suas próprias permissões.

## 6. Estado e prioridades preservadas

- O workflow oficial atual constrói ISO x86_64 em Ubuntu 24.04.
- O README do projeto registra boot e instalação BIOS testados em VM; UEFI/dual boot ainda carecem de validação em hardware real.
- A conectividade Wi-Fi foi resolvida manualmente no ambiente do usuário, mas a automação da configuração continua sendo uma área a verificar.
- O usuário está experimentando instalar o sistema no mesmo pendrive de 64 GB após particioná-lo. Nenhum agente deve modificar ou presumir o conteúdo desse dispositivo sem instrução explícita.
- O nome Savana Lion ainda aparece em README e workflow. A identidade/nomenclatura final não deve ser alterada por iniciativa técnica.

## 7. Evolução futura

A equipe distribuída poderá ser coordenada pelo Savana AI por meio do Savana Connect, mas apenas depois de implementar identidade de dispositivo, pareamento explícito, canal criptografado, autorização por tarefa, limites de recursos, logs auditáveis e cancelamento. Até lá, a coordenação é feita pelo fluxo de desenvolvimento e GitHub.
