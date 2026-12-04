# Segurança e LGPD

Este documento registra como o projeto trata credenciais, dados pessoais e o ambiente de execução, e o que ainda precisa ser feito antes de usar com dados reais.

## Situação atual: pontos de atenção

Antes de qualquer outra coisa, três pontos precisam de decisão:

1. **A allowlist de LGPD não está ativa.** Em `config/config.yaml`, `exportacao.aplicar_allowlist` está como `false`. Com isso, o `Orçamentos.csv` exporta **todas as 31 colunas**, incluindo cliente, telefone, CPF/CNPJ e dados de integrador. O comentário no próprio arquivo diz que essas colunas devem ficar fora do que vai ao Power BI. Para cumprir o que está descrito, é preciso mudar para `true` e confirmar a lista de colunas com a empresa.
2. **Chave Fernet de exemplo no repositório.** O `.env.example` traz um valor de `FERNET_KEY` real, e o repositório é público. Esse valor deve ser considerado exposto. Gere uma chave nova para qualquer ambiente e substitua o valor do exemplo por um marcador, como `troque-por-uma-chave`.
3. **Credenciais padrão do Airflow e do Postgres.** O `docker-compose.yaml` usa `airflow`/`airflow` para o usuário da interface, para o banco e para o Postgres, e um segredo JWT padrão. Valem apenas para desenvolvimento local.

O ID da planilha também aparece no `.env.example`. Não é uma senha, mas identifica o documento da empresa. Considere trocá-lo por um marcador no modelo.

## Credenciais e segredos

| Item | Onde fica | Regra |
|---|---|---|
| Chave da conta de serviço | `secrets/service_account.json` | Nunca versionar. A pasta é ignorada pelo Git e montada somente para leitura nos containers. |
| Arquivo `.env` | Raiz do projeto | Nunca versionar. Está no `.gitignore`. |
| Modelo de variáveis | `.env.example` | Versionado. Deve conter só marcadores, sem valores reais. |

O `.gitignore` também bloqueia padrões comuns de chave, como `*service_account*.json`, `*credentials*.json`, `*.pem` e `*.key`.

### Permissões da conta de serviço

A extração usa o escopo `spreadsheets.readonly`. A conta de serviço precisa de acesso **somente leitura** à planilha. Não conceda permissão de edição: o pipeline não grava na planilha.

## Dados pessoais

### Onde os dados ficam

| Pasta | Conteúdo | Observação |
|---|---|---|
| `data/raw/` | Cópia fiel da planilha | Pode conter dados pessoais. Fica só na máquina local. |
| `data/processed/` | `Orçamentos.csv`, lido pelo sistema web | Pode conter dados pessoais enquanto a allowlist estiver desligada. |
| `data/history/` | Um snapshot por dia | Mesmo conteúdo do processed, acumulado. |
| `data/logs/` | `validacao.json` | Registra nomes de colunas e contagens, não valores. |

Todas essas pastas estão no `.gitignore`, mas isso só impede o envio ao Git. Quem tem acesso à máquina tem acesso aos dados.

### Avisos no log

A transformação registra um aviso com os nomes das colunas que parecem pessoais (padrões como `cpf`, `cnpj`, `telefone` e `cliente`). O aviso mostra só os nomes, nunca os valores. Esse aviso não substitui a allowlist: ele apenas sinaliza.

### Como ativar a allowlist

Em `config/config.yaml`:

```yaml
exportacao:
  aplicar_allowlist: true
```

Com o valor `true`, só saem as colunas listadas em `colunas_autorizadas.orcamentos`. A lista atual também inclui colunas de consultores (`Integrador Consultor` e `Distribuidor Consultor`), que o próprio arquivo marca como "CONFIRMAR com a empresa". Confirme essa lista antes de ativar.

Se nenhuma coluna autorizada existir na planilha, a transformação para com erro. Se só algumas faltarem, o pipeline segue e registra um aviso com as colunas ausentes.

## Ambiente de execução

- **Isolamento:** o Docker Compose sobe Airflow, Postgres e Redis em containers separados da máquina. Só as portas `8080` (interface) e `5555` (Flower, opcional) são publicadas.
- **Imagem:** o `Dockerfile` instala as dependências como usuário `airflow`, não como root.
- **Acesso:** o Postgres e o Redis não são publicados fora da rede do Compose.
- **Escrita atômica:** todos os arquivos são gravados em temporário e renomeados, para que ninguém leia um arquivo pela metade.

## Antes de usar com dados reais

Checklist mínimo:

- [ ] Ativar `aplicar_allowlist` e confirmar a lista de colunas com a empresa.
- [ ] Substituir a `FERNET_KEY` do exemplo e gerar uma chave nova para o ambiente.
- [ ] Trocar as senhas padrão do Airflow (`_AIRFLOW_WWW_USER_PASSWORD`) e do Postgres.
- [ ] Trocar `AIRFLOW__API_AUTH__JWT_SECRET` por um valor forte.
- [ ] Remover os valores reais do `.env.example`.
- [ ] Confirmar que a conta de serviço tem só leitura na planilha.
- [ ] Restringir o acesso à pasta `data/` ao usuário responsável pelo pipeline.
- [ ] Confirmar com a empresa a política de retenção de `data/history/`.
- [ ] Decidir se o repositório deve continuar público, já que ele expõe a estrutura e os nomes das colunas.

## Reportar um problema de segurança

Se você encontrar uma credencial ou um dado pessoal exposto no repositório, não o copie para issues ou mensagens. Avise o responsável pelo projeto e, se o valor estiver no Git, considere-o comprometido: troque-o e reescreva o histórico, se necessário.