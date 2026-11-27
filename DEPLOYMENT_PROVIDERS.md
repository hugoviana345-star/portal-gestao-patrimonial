# Hospedagem e banco de dados — Portal de Gestão Patrimonial

Este pacote preserva o backend FastAPI/SQLAlchemy e os módulos do Portal. O backend atual usa SQLAlchemy e suporta SQLite local e PostgreSQL remoto. Por isso, **Supabase e Neon são opções de banco PostgreSQL diretamente compatíveis**.

## Escolha recomendada

- **Supabase PostgreSQL**: opção 1 de banco remoto.
- **Neon PostgreSQL**: opção 2 de banco remoto.
- **Cloudflare**: pode hospedar o frontend estático em Cloudflare Pages e atuar como DNS/CDN. O backend FastAPI continua em um serviço que execute Python (por exemplo Render). O Portal atual não usa Cloudflare D1 como banco.

> Importante sobre D1: Cloudflare D1 não é PostgreSQL e não oferece uma conexão SQLAlchemy/psycopg que possa substituir `DATABASE_URL`. O código atual usa operações SQLAlchemy em todas as rotas (usuários, patrimônios, funcionários, transferências, itens e logs). Para usar D1 de verdade seria necessário reimplementar a camada de persistência e adaptar/testar todas essas operações por meio de uma API/Worker. Este ZIP não declara D1 integrado, para não arriscar os dados ou quebrar funcionalidades. O uso de D1 é uma etapa de desenvolvimento separada.

## 1. Configurar Supabase

1. Crie um projeto em https://supabase.com/.
2. Abra **Project Settings → Database → Connection string**.
3. Selecione URI e copie a conexão PostgreSQL. Para uma aplicação persistente como FastAPI, prefira conexão direta ou Session Pooler em modo de sessão, conforme a disponibilidade da sua rede.
4. Substitua usuário, senha, host e banco. Preserve `sslmode=require` se fornecido.
5. No Render, configure a variável `DATABASE_URL` com essa URI.
6. Configure também `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` e `CORS_ORIGINS`.
7. Publique/reinicie a API. O `Base.metadata.create_all()` cria as tabelas necessárias na primeira inicialização.
8. Confira `https://SUA-API/health`.

## 2. Configurar Neon

1. Crie um projeto em https://neon.com/.
2. No painel, abra **Connect** e copie a connection string PostgreSQL.
3. Use a URI completa, incluindo `sslmode=require`.
4. No Render, configure `DATABASE_URL` com essa URI.
5. Configure `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` e `CORS_ORIGINS`.
6. Publique/reinicie a API e confira `https://SUA-API/health`.

## 3. Publicar o frontend na Cloudflare Pages

O frontend é estático e pode ser publicado na Cloudflare Pages. O backend Python não é executado no Pages; mantenha-o no Render ou em outro serviço compatível com Python.

1. Envie a pasta do projeto para um repositório GitHub.
2. Na Cloudflare, abra **Workers & Pages → Create → Pages → Connect to Git**.
3. Escolha o repositório.
4. Configure a pasta de saída/publicação como `frontend`. Não há comando de build para este frontend estático.
5. Antes de publicar, edite `frontend/config.js` e troque `https://SEU-SERVICO.onrender.com` pela URL pública real da API.
6. Publique.
7. Copie o domínio `*.pages.dev` e adicione-o em `CORS_ORIGINS` no serviço da API, separado por vírgula se houver mais origens.
8. Reinicie a API para aplicar o CORS.

Também é possível manter o frontend no Netlify; Cloudflare Pages é uma alternativa, não uma exigência.

## 4. Importar os dados existentes

O arquivo `backend/legacy_patrimonio.db` é a base SQLite legada incluída no projeto.

Faça primeiro uma cópia de segurança do arquivo. Depois de configurar `DATABASE_URL` apontando para o banco remoto, execute no ambiente do backend, a partir da pasta `backend`:

```bash
pip install -r requirements.txt
python scripts/import_legacy.py
```

O importador foi preparado para copiar usuários, funcionários, patrimônios, transferências, itens e logs. As senhas legadas são convertidas para hash. Ele evita importar novamente uma tabela que já tenha registros. Execute apenas uma vez por banco de destino e confira os dados antes de liberar o sistema.

## 5. Variáveis de ambiente da API

| Variável | Para que serve |
|---|---|
| `DATABASE_URL` | URI PostgreSQL do Supabase ou Neon |
| `SECRET_KEY` | Chave secreta para assinar tokens de sessão |
| `ADMIN_USERNAME` | Usuário administrador inicial |
| `ADMIN_PASSWORD` | Senha inicial forte |
| `ADMIN_NAME` | Nome exibido para o administrador |
| `CORS_ORIGINS` | Domínios autorizados a chamar a API |

Não coloque senhas ou URLs privadas no GitHub nem em arquivos do frontend.

## 6. Funcionalidades preservadas

A adaptação de hospedagem não altera os módulos da aplicação: autenticação, painel, patrimônios, funcionários, transferências, cancelamento, geração de PDF, usuários, níveis de acesso e auditoria/logs continuam sendo atendidos pela mesma API FastAPI.

## 7. Execução local

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

O banco local SQLite continua sendo usado quando `DATABASE_URL` não estiver definido. Para produção, configure uma URI PostgreSQL no ambiente do serviço.
