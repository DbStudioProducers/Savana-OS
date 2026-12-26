# Diretriz comum — Autonomia do Ecossistema Savana

**Status:** diretriz arquitetural aprovada pelo proprietário em 26/12/2026.  
**Escopo:** aplicável a todos os projetos Savana. Este documento complementa os contratos e planos específicos de cada repositório; não substitui seus threat models, especificações técnicas ou critérios de aceite.

## 1. Objetivo

Construir o ecossistema Savana como uma plataforma própria, modular, privada, interoperável e operacionalmente autônoma. Seus componentes devem poder ser desenvolvidos, implantados, atualizados, auditados, recuperados e operados sob controle do proprietário, sem dependência obrigatória de um fornecedor, serviço público de nuvem, sistema operacional hospedeiro ou produto de terceiros para exercer as funções essenciais que lhes cabem.

"Autônomo" significa controle arquitetural e operacional, capacidade de funcionamento local/offline quando aplicável, portabilidade e ausência de dependências externas obrigatórias. **Não** significa operação irrestrita, autoalteração sem revisão, autoridade independente do proprietário ou promessa de que o sistema já funciona em produção.

## 2. Autoridade e governança

1. O proprietário humano é a autoridade máxima e soberana.
2. Savana AI é a autoridade central de software e raiz operacional de comando, subordinada diretamente ao proprietário e limitada às permissões e políticas autenticadas por ele.
3. Savana QG e Savana Defense são subordinados à Savana AI, com autonomia tática/operacional estritamente delegada. Não podem contrariar o proprietário, a AI, revogações ou políticas superiores.
4. Cada dispositivo, serviço e componente deve validar identidade, escopo, integridade, validade e autorização localmente. Estar conectado não concede confiança nem privilégio.
5. Nenhuma instrução gerada por IA, agente, worker ou serviço pode contornar assinatura de pacotes, consentimento do proprietário, autorização, isolamento ou controles de segurança.
6. Ações irreversíveis, destrutivas, de alto impacto ou que ampliem privilégios exigem autorização explícita e verificável do proprietário.

## 3. Arquitetura modular e contratos

- Cada projeto mantém responsabilidade delimitada, API/contrato versionado e fronteiras de confiança explícitas.
- Comunicação entre componentes ocorre somente por interfaces documentadas, autenticadas, autorizadas, auditáveis e com proteção contra replay.
- Transporte criptografado não equivale a autorização. Assinatura válida autentica a mensagem, mas não concede por si só permissão para executar a operação.
- Componentes devem ser substituíveis por adapters sem contaminar o núcleo portátil com dependências específicas de um fornecedor ou sistema operacional.
- Mudanças incompatíveis exigem versionamento, migração documentada e testes de interoperabilidade.
- Integrações já autorizadas devem seguir contratos específicos; nenhuma integração adicional ou compartilhamento de dados é presumido por este documento.

## 4. Operação local, continuidade e conectividade

- Funções essenciais de segurança local devem continuar operando com política last-known-good quando AI, QG, Cloud ou internet estiverem indisponíveis.
- A rede Savana Connect deve suportar operação em rede privada/local dedicada, sem exigir internet pública para a comunicação local.
- Falhas de autenticação, integridade, assinatura, revogação ou política devem resultar em negação segura (fail-closed) para a operação afetada, sem desabilitar desnecessariamente funções locais não relacionadas.
- QG, Cloud ou qualquer servidor central não deve ser ponto único de falha para proteção local.
- Recuperação de conectividade deve reconciliar estado, revogações e sequências de forma segura, sem aceitar comandos expirados ou replay.
- O sistema deve limitar recursos, concorrência, filas e workers para impedir exaustão de CPU, memória, armazenamento ou rede.

## 5. Independência tecnológica e portabilidade

- Núcleos de protocolo, política, identidade, autorização, manifestos e lógica de negócio devem evitar dependência direta de APIs exclusivas de Linux, Windows, macOS, Android ou de um provedor de nuvem.
- Recursos nativos serão acessados por adapters explícitos e testáveis.
- Dependências externas são permitidas quando tecnicamente justificadas, auditáveis, fixadas por versão/hash quando aplicável, substituíveis e cobertas por plano de atualização/contingência.
- Nenhum segredo, chave privada ou dado classificado como sensível pode ser enviado a serviços externos sem autorização e política específica.
- Infraestrutura hospedada em provedor poderá ser usada como meio de execução, mas arquitetura, dados, chaves, automação e capacidade de migração devem permanecer sob controle do proprietário. Evitar lock-in e manter plano de exportação, backup e restauração.
- Savana OS atual (base Ubuntu/Linux) é a linha de transição e não deve ser descrito como kernel independente. Savana Native é uma linha futura separada, com kernel e userland próprios, desenvolvida em etapas e validada primeiro em emulador. Não interromper a linha atual para uma reescrita especulativa.

## 6. Segurança, privacidade e cadeia de suprimentos

- Identidade criptográfica única por dispositivo/serviço; armazenamento seguro de chaves conforme capacidades da plataforma.
- Princípio de menor privilégio, negação por padrão, separação de funções, revogação e auditoria.
- Manifestos e artefatos devem ser assinados e verificados antes de instalação/execução; hashes e proveniência devem ser validados.
- Atualizações devem prever verificação, staged rollout, health checks, rollback e recuperação.
- Telemetria deve ser minimizada, classificada e retida pelo menor período necessário. Segredos, chaves privadas e conteúdo privado não devem aparecer em logs.
- Firewall, antivírus e controles nativos devem coexistir sem conflito; não desativar proteção existente sem política aprovada.
- Inspeção de tráfego criptografado deve ocorrer por telemetria autorizada de endpoint e metadados necessários, não por quebra indevida de criptografia.

## 7. Desenvolvimento e validação

- Desenvolver em branches de trabalho e PRs; não fazer commits diretamente em `main`.
- Cada alteração deve incluir testes proporcionais ao risco, documentação, análise de regressão e evidência reproduzível.
- Priorizar testes unitários, integração, property/fuzz, concorrência, replay, clock skew, revogação, reconnect, migração de rede, falhas de disco e exaustão de recursos.
- Validar progressivamente: revisão estática/CI, ambiente de laboratório, máquina virtual, hardware real e produção autorizada.
- Declarar o estado com precisão: especificado, implementado, CI aprovado, laboratório aprovado, hardware real aprovado ou produção aprovada. CI verde não prova implantação nem segurança em produção.
- Não marcar PR como pronto, fazer merge, publicar release ou ativar recursos privilegiados sem os critérios de aceite e autorização aplicáveis.

## 8. Responsabilidade de cada projeto

| Projeto | Responsabilidade dentro da autonomia |
|---|---|
| **Savana AI** | Interface soberana de comando de software; coordena agentes e serviços conforme ordens autenticadas do proprietário, permissões, políticas e trilhas de auditoria. |
| **Savana QG** | Centro de comando subordinado à AI; coordenação e visão operacional delegadas, sem autoridade superior e sem ser ponto único de falha. |
| **Savana Defense** | Proteção local e coordenada, detecção, contenção seletiva, auditoria e recuperação; mantém defesa local quando serviços centrais estão indisponíveis. |
| **Savana Connect** | Transporte e conectividade privada autenticada/criptografada; identidade e proteção contra replay; não concede autoridade por estar conectado. |
| **Savana Installer** | Implantação, verificação, enrollment autorizado, atualização, reparo, rollback e recuperação; nunca instala ou eleva privilégios silenciosamente. |
| **Savana Cloud** | Armazenamento e serviços de dados sob controle do proprietário, com classificação, autorização independente, portabilidade e sem receber segredos/dados sensíveis fora de política explícita. |
| **Savana OS** | Plataforma desktop atual de transição e base para a futura linha Savana Native; mantém fronteiras portáveis para que os componentes possam migrar sem dependência do kernel atual. |

## 9. Sequência de execução

1. Consolidar contratos portáveis, modelo de identidade, autorização, auditoria e classificação de dados.
2. Concluir e testar os núcleos existentes de Installer, Connect, Defense/QG e AI sem declarar integrações ainda não comprovadas.
3. Construir adapters de plataforma com testes de compatibilidade e segurança.
4. Definir implantação privada e portátil de Cloud/serviços centrais, com backup, recuperação e migração.
5. Estabilizar Savana OS atual em paralelo, sem bloquear o desenvolvimento da linha Native.
6. Desenvolver Savana Native em repositório e ciclo próprios: boot em emulador, kernel mínimo, memória, interrupções, scheduler, IPC, VFS, segurança, drivers, userland e só então portabilidade dos serviços Savana.
7. Integrar os componentes por etapas, com testes ponta a ponta, autorização do proprietário e critérios verificáveis de rollback.

## 10. Regra de interpretação

Em caso de conflito, prevalecem a autoridade do proprietário, a política de segurança mais restritiva e os contratos versionados específicos. Este documento orienta a direção comum; não autoriza por si só acesso a dados, implantação em dispositivos, integração de serviços, hospedagem, mudanças destrutivas ou execução de comandos privilegiados.
