# Construção da ISO

A ISO x86_64 do Savana Lion é gerada no GitHub Actions pelo workflow
`.github/workflows/build-iso.yml`.

## Execução

- Manual: GitHub → Actions → **Construir Savana Lion (ISO)** → Run workflow.
- Automática: alterações em `build/`, `overlay/`, `ui/`, `plymouth/`,
  `assets/` ou `grub/`.

O pipeline executa `01-base.sh` e `02-iso.sh` em Ubuntu 24.04, valida o
SHA-256 e publica `savana-lion.iso` e `savana-lion.iso.sha256` como artefato
por 14 dias. Tags no formato `v*` também publicam os arquivos em uma Release.

A primeira execução pode demorar bastante porque o sistema base baixa e instala
o Ubuntu 24.04, kernel, ambiente gráfico e Wine. O artefato só será considerado
válido depois que o job terminar com sucesso e o checksum for conferido.
