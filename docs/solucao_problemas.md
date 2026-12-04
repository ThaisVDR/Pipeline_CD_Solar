# Solução de problemas

Este guia reúne os erros mais prováveis, com a causa e a ação para cada um. Os textos entre aspas são as mensagens que aparecem no log do Airflow ou no terminal.

Antes de começar, abra o log da tarefa que falhou na interface do Airflow. A última linha de erro costuma indicar a causa.

## Problemas de instalação

### O Docker não sobe os containers ou o `airflow-init` falha

- **Causa comum:** memória insuficiente. O Airflow precisa de pelo menos 4 GB para o Docker.
- **Ação:** aumente a memória do Docker Desktop (Settings → Resources) e rode `docker compose up airflow-init` de novo.

### Aviso sobre `AIRFLOW_UID`

- **Mensagem:** `WARNING!!!: AIRFLOW_UID not set!`
- **Causa:** a variável não está no `.env`.
- **Ação:** no Windows e no macOS, mantenha `AIRFLOW_UID=50000` no `.env` e ignore o aviso. No Linux, use o valor de `id -u`.

### Erros de permissão na pasta `data/` ou `logs/` (Linux)

- **Causa:** os arquivos foram criados por outro usuário, normalmente o root.
- **Ação:** ajuste o dono das pastas para o `AIRFLOW_UID` do `.env`, por exemplo com `sudo chown -R <seu_uid>:0 data logs`.

### A imagem `pipeline-airflow:1.0` não é encontrada

- **Mensagem:** erro do Docker ao tentar baixar `pipeline-airflow:1.0` (algo como `pull access denied`).
- **Causa:** a imagem nunca foi construída localmente. Ela não existe em nenhum registro público, então o Docker não consegue baixá-la.
- **Ação:** rode `docker build -t pipeline-airflow:1.0 .` na raiz do projeto.

### O build da imagem falha ao baixar os constraints

- **Causa:** o `Dockerfile` baixa o arquivo de constraints do Airflow pelo `raw.githubusercontent.com`. Sem internet, ou com o GitHub bloqueado, o build para.
- **Ação:** verifique a conexão e tente de novo.

## A DAG não aparece na interface

- **Causa:** o Airflow ainda não leu o arquivo, ou há um erro de importação.
- **Ação:** aguarde alguns segundos e atualize a página. Se a DAG continuar sem aparecer, confira o erro em **Import Errors** na interface. Para testar se o ambiente está funcionando, ative e dispare `hello_airflow`.

## Erros na extração

### `GOOGLE_SHEETS_SPREADSHEET_ID não definido no .env`

- **Causa:** a variável está vazia ou ausente.
- **Ação:** preencha o ID da planilha no `.env` e reinicie os containers com `docker compose up -d`.

### `Chave não encontrada em secrets/service_account.json`

- **Causa:** o arquivo da conta de serviço não está na pasta `secrets/`, ou tem outro nome.
- **Ação:** salve o JSON como `secrets/service_account.json`. A pasta é montada nos containers, então não é preciso reconstruir a imagem.

### Erro de permissão da API do Google (403 ou `PERMISSION_DENIED`)

- **Causa:** a planilha não foi compartilhada com o e-mail da conta de serviço, ou a API do Google Sheets não está habilitada no projeto Google Cloud.
- **Ação:** compartilhe a planilha com o campo `client_email` do JSON, com permissão de Leitor. Se o erro continuar, peça ao responsável pela conta Google para habilitar a Google Sheets API.

### `WorksheetNotFound`: aba não encontrada

- **Causa:** o nome da aba pedido não existe na planilha. Pode ter sido renomeado, apagado ou ter acento ou espaço diferente.
- **Ação:** confira o nome exato da aba no Google Sheets, incluindo acentos, maiúsculas e espaços no fim. Compare com `SHEET_ORCAMENTOS` no `.env` (ou `abas.orcamentos` no `config.yaml`), que é o nome usado hoje. Se a variável estiver no `.env`, ela prevalece sobre o `config.yaml`.

> **Nota:** o `.env.example` traz outras duas variáveis de aba, `SHEET_STATUS` e `SHEET_INDICES`. A versão atual do código não as lê. Se elas estiverem no seu `.env`, ignore-as.

### `Aba Orçamentos veio vazia: abortando para não apagar dados bons.`

- **Causa:** a aba existe, mas não tem linhas com código na primeira coluna. Pode ser a planilha errada, uma aba recém-criada ou uma exportação com problema.
- **Ação:** confira a aba no Google Sheets. Enquanto ela estiver vazia, o pipeline continua mantendo o último `Orçamentos.csv` válido.

## Erros na validação

Os erros da validação aparecem na tarefa `validar` e também em `data/logs/validacao.json`.

### `Colunas obrigatórias ausentes: [...] (a planilha mudou?)`

- **Causa:** alguma das colunas `codigo`, `data_criacao`, `valor` ou `status` não existe mais, ou foi renomeada. O nome é comparado depois de normalizado: acentos e maiúsculas não importam, mas o texto precisa ser o mesmo.
- **Ação:** restaure o nome da coluna na planilha ou ajuste o código, se a mudança for intencional.

### `Nenhuma linha de dados.`

- **Causa:** a aba tem cabeçalho, mas nenhuma linha de dados.
- **Ação:** verifique se a aba certa foi lida (veja o problema de `WorksheetNotFound` acima) e se a exportação do CRM trouxe dados.

### `<coluna>: N% dos valores ilegíveis (formato mudou?)`

- **Causa:** mais de 20% das linhas de `data_criacao` ou `valor` não puderam ser lidas como data ou número. É o gate de qualidade funcionando: a carga é interrompida.
- **Ação:** veja no `orcamentos.csv` em `data/raw/` quais valores estão fora do padrão. Os formatos aceitos são datas no padrão brasileiro e valores como `R$ 1.234,56`. Corrija a exportação ou a planilha e rode de novo.

### Avisos (não param o pipeline)

- **Códigos duplicados:** a última ocorrência é mantida. Se os duplicados forem indesejados, corrija a origem.
- **Valores vazios ou ilegíveis (até 20%):** o registro segue com o campo vazio.
- **Status não previstos:** o status não está em `status_validos` do `config.yaml`. Adicione-o à lista se for um status legítimo.

## Erros na transformação

### `Duas colunas da planilha têm o mesmo nome após normalizar.`

- **Causa:** duas colunas, como `Preço` e `Preco`, viram o mesmo nome interno.
- **Ação:** renomeie uma delas na planilha para um nome que não se confunda com a outra.

### `Allowlist vazia ou sem correspondência: nada a exportar.`

- **Causa:** `aplicar_allowlist` está como `true`, mas nenhuma coluna de `colunas_autorizadas` existe na planilha.
- **Ação:** confira os nomes das colunas na planilha e na lista do `config.yaml`. Os nomes são comparados depois de normalizados.

## Erros na exportação

### `Arquivo tratado não encontrado: Orçamentos.csv`

- **Causa:** o arquivo esperado não está em `data/processed/`. A transformação grava e a exportação lê o mesmo nome (`arquivos_saida.orcamentos`), então isso indica que a transformação não terminou, que o `config.yaml` mudou entre as tarefas ou que a pasta `data/` montada não é a esperada.
- **Ação:** confira o log da transformação e o nome em `config.yaml`, depois dispare a DAG de novo.

## Problemas de resultado

### O sistema web mostra dados antigos

- **Causa mais provável:** a última execução falhou, e o `Orçamentos.csv` é o do último dia válido. Esse comportamento é esperado.
- **Ação:** confira `data/processed/status_pipeline.csv` para ver a data da última atualização, depois o log da falha mais recente.

### A execução terminou com sucesso, mas os dados parecem incompletos

- **Causa:** a execução pode ter ocorrido antes de a planilha estar completa, ou a aba lida pode não ser a certa.
- **Ação:** confira o número de linhas em `status_pipeline.csv` e em `validacao.json`, e compare com a planilha.

### Colunas pessoais aparecem no `Orçamentos.csv`

- **Causa:** `exportacao.aplicar_allowlist` está como `false`. É o estado atual do projeto.
- **Ação:** veja a seção de allowlist em [seguranca.md](seguranca.md).

## Quando pedir ajuda

Se nenhum item acima resolver, reúna estas informações antes de abrir uma issue:

- A mensagem de erro completa (a última linha do log e a que a antecede).
- A tarefa que falhou e a data da execução.
- O conteúdo de `data/logs/validacao.json`, se a falha foi na validação.
- A versão do projeto (commit) e a versão do Docker.

**Não envie** o arquivo `.env`, a chave da conta de serviço, nem os arquivos de `data/`, que podem conter dados pessoais.