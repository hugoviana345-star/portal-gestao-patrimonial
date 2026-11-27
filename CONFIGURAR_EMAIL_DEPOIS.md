# Configuração de e-mail (quando desejar ativar)

O Portal já possui o campo de e-mail no empréstimo e a ação **E-mail** no histórico.
O envio permanece desativado até configurar um provedor SMTP.

No ambiente do backend, configure:
- SMTP_HOST: servidor SMTP do provedor
- SMTP_PORT: normalmente 587 para STARTTLS
- SMTP_USER: conta de envio
- SMTP_PASSWORD: senha de aplicativo/token SMTP
- SMTP_FROM: remetente exibido

Não coloque senhas SMTP no frontend nem publique esses dados no GitHub.
Depois de configurar as variáveis no ambiente do backend, reinicie a API.

Os alertas de vencimento e atraso aparecem na Visão geral. São alertas internos
do Portal; lembretes automáticos por e-mail exigirão uma rotina agendada no servidor.
