# Portal de Gestão Patrimonial SENAC

Aplicação web baseada no sistema desktop original. A interface é hospedada no Netlify e a API Python no Render. O banco recomendado para produção é PostgreSQL (Neon ou Render PostgreSQL).

## Estrutura

- `frontend/`: interface web responsiva, pronta para publicação no Netlify.
- `backend/app/`: API, autenticação, regras de negócio e modelos de dados.
- `backend/legacy_patrimonio.db`: cópia do banco SQLite da versão organizada original.
- `backend/scripts/import_legacy.py`: importa os cadastros antigos para PostgreSQL e converte as senhas para hash.
- `netlify.toml`: configuração de publicação do frontend.
- `backend/render.yaml`: configuração inicial do serviço no Render.

## Opções de banco e hospedagem

Consulte `DEPLOYMENT_PROVIDERS.md` para os passos específicos de Supabase, Neon e Cloudflare Pages. O backend atual suporta diretamente PostgreSQL (Supabase/Neon). Cloudflare Pages hospeda o frontend estático; Cloudflare D1 ainda exige uma adaptação de persistência separada e não está declarado como integrado.

## Publicar o backend no Render

1. Crie um banco PostgreSQL no Neon ou Render.
2. Crie um Web Service no Render apontando para este repositório e defina `Root Directory` como `backend`.
3. Build Command: `pip install -r requirements.txt`.
4. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
5. Configure as variáveis:
   - `DATABASE_URL`: conexão PostgreSQL do banco.
   - `SECRET_KEY`: uma chave longa e aleatória.
   - `ADMIN_USERNAME`: usuário inicial de administrador, se o banco estiver vazio.
   - `ADMIN_PASSWORD`: senha forte do administrador inicial, se o banco estiver vazio.
   - `CORS_ORIGINS`: domínio do site Netlify, por exemplo `https://seu-portal.netlify.app`.
6. Depois que o serviço iniciar, confira `https://SEU-SERVICO.onrender.com/health`.

## Importar os dados antigos

Depois de configurar `DATABASE_URL`, execute no ambiente do backend, uma única vez:

```bash
python scripts/import_legacy.py
```

O script importa usuários, funcionários, patrimônios, transferências, itens e logs. As senhas em texto da base antiga são convertidas para hash. Após a importação, entre com os usuários e senhas que já existiam no banco SQLite antigo. Se o banco de destino já tiver registros, o script não duplica aquela tabela.

Se preferir começar com um banco vazio, não execute a importação e defina `ADMIN_USERNAME` e `ADMIN_PASSWORD` no Render para criar o primeiro administrador.

## Publicar o frontend no Netlify

1. Crie um site no Netlify conectado ao repositório.
2. Defina `Base directory` como vazio (raiz do repositório).
3. Defina `Publish directory` como `frontend`.
4. Abra `frontend/config.js` e substitua `https://SEU-SERVICO.onrender.com` pela URL real da API.
5. Publique o site.
6. Copie o domínio Netlify e coloque-o em `CORS_ORIGINS` no Render. Se houver mais de um domínio, separe por vírgula.

## Execução local

Backend:

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend: abra `frontend/index.html` com uma extensão de servidor local (por exemplo Live Server) e configure `frontend/config.js` para `http://127.0.0.1:8000`.

## Módulos disponíveis

- Autenticação e sessão por token.
- Visão geral com indicadores e atividades recentes.
- Cadastro, edição, consulta e exclusão administrativa de patrimônios.
- Transferências com atualização da localização e status do ativo.
- Histórico, cancelamento e exportação de protocolo em PDF.
- Cadastro e manutenção de funcionários/responsáveis.
- Gestão de usuários e níveis de acesso.
- Auditoria e logs.

A pesquisa global foi removida da navegação e da interface.

## Segurança

Não publique `DATABASE_URL`, `SECRET_KEY` ou senhas no GitHub. Cadastre essas informações somente nas variáveis de ambiente do Render. Troque as senhas antigas após a primeira entrada. O usuário inicial por variáveis de ambiente só é criado quando ainda não existe uma conta com aquele nome.
