# Savana OS — operações locais

**Papel:** desktop Linux do ecossistema. O sistema deve continuar utilizável offline e sem AI, Connect ou Cloud.

## Autoridade e limites
- O OS fornece recursos locais e adaptadores; não é autoridade de comando do ecossistema.
- A interface chama APIs locais tipadas. Não expor shell genérico ou execução arbitrária remota.
- Operações de disco/boot são destrutivas: identificar o dispositivo por propriedades estáveis, verificar mídia live e destino, mostrar resumo e exigir confirmação imediatamente antes da execução.
- Não usar /dev/sdX como identidade permanente do disco.
- O repositório está público; não adicionar segredos, chaves, tokens, dados privados ou telemetria sensível.

## Ordem de inicialização
1. Kernel/initramfs e serviços base.
2. Sessão gráfica/shell e serviços locais.
3. Defense local, se instalado, com política offline.
4. Adaptador local read-only do ecossistema.
5. Connect somente quando houver identidade e sessão autenticada.
6. AI/Cloud são opcionais; sua ausência não deve impedir desktop ou recuperação.

## Adaptador Savana
O adaptador atual fornece apenas consultas locais de status do sistema, rede, armazenamento e inventário de hardware. Exige principal autenticado e escopos; rejeita operações mutáveis e shell. É uma biblioteca local, não um listener Connect e não autoriza comandos remotos.

## Build e validação
- Testes: python3 -m pytest -q
- Sintaxe shell: bash -n build/01-base.sh build/02-iso.sh overlay/usr/local/sbin/savana-install
- ISO: executar o workflow GitHub Actions Construir Savana Lion (ISO); conferir artefato e SHA-256.
- Testar BIOS e UEFI separadamente em VM descartável. Teste físico é necessário para declarar suporte de hardware.
- README atual registra BIOS testado em VM, UEFI/dual boot ainda pendentes e Secure Boot não assinado.

## Instalação — somente laboratório
A instalação apaga o disco de destino. Não executar sem aprovação explícita, identificação inequívoca do disco, backup e confirmação imediatamente antes da operação. Nunca usar o pendrive Live como destino.

## Contrato global
Consultar o [Manual Operacional do Ecossistema Savana](https://github.com/DbStudioProducers/Savana-AI/blob/feature/ecosystem-integration-contract-20261226/docs/ECOSYSTEM_OPERATIONS_MANUAL.md). O OS não altera a autoridade AI/QG/Defense e não pode ignorar o gate local.
