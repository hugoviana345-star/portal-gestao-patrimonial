import os
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr
from fastapi import UploadFile, File, Form
from datetime import datetime, timedelta
from typing import Optional
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
import jwt
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from sqlalchemy import select, func, or_, inspect, text
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import User, Employee, Asset, Transfer, TransferItem, AuditLog, Student, EmailLog

Base.metadata.create_all(bind=engine)
# Migração incremental para bancos já existentes, sem apagar os dados atuais.
with engine.begin() as conn:
    cols = {c["name"] for c in inspect(engine).get_columns("transferencias")}
    if "email_destinatario" not in cols:
        conn.execute(text("ALTER TABLE transferencias ADD COLUMN email_destinatario VARCHAR(160) DEFAULT ''"))
    if "data_devolucao_prevista" not in cols:
        conn.execute(text("ALTER TABLE transferencias ADD COLUMN data_devolucao_prevista VARCHAR(30) DEFAULT ''"))
app = FastAPI(title="Portal de Gestão Patrimonial SENAC", version="1.0.0")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
password_hash = PasswordHash.recommended()
SECRET = os.getenv("SECRET_KEY", "change-this-secret-before-production")
ALGORITHM = "HS256"

class LoginData(BaseModel):
    usuario: str
    senha: str

class UserData(BaseModel):
    nome: str
    usuario: str
    senha: Optional[str] = None
    nivel: str = "Operador"
    ativo: bool = True

class EmployeeData(BaseModel):
    nome: str
    cpf: str = ""
    email: str = ""
    telefone: str = ""
    setor: str = ""
    cargo: str = ""

class StudentData(BaseModel):
    nome: str
    email: str
    matricula: str = ""
    curso: str = ""
    turma: str = ""
    ativo: bool = True

class AssetData(BaseModel):
    numero_patrimonio: str
    descricao: str
    categoria: str = "Outros Ativos de TI"
    marca: str = ""
    modelo: str = ""
    numero_serie: str = ""
    valor: float = 0
    data_aquisicao: str = ""
    localizacao_atual: str = ""
    responsavel: str = ""
    estado: str = "Bom estado de uso"
    status: str = "Em guarda"

class ItemData(BaseModel):
    patrimonio: str = ""
    descricao: str
    condicao: str = "Bom estado de uso"

class TransferData(BaseModel):
    origem: str
    destino: str
    tipo: str
    observacao: str = ""
    responsavel: str = ""
    email_destinatario: str = ""
    data_devolucao_prevista: str = ""
    itens: list[ItemData] = Field(min_length=1)

def log(db, username, action, origin="-", destination="-"):
    db.add(AuditLog(usuario=username, data_hora=datetime.now().strftime("%d/%m/%Y %H:%M:%S"), acao=action, origem=origin, destino=destination))

def current_user(authorization: Optional[str] = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sessão expirada. Entre novamente.")
    try:
        payload = jwt.decode(authorization[7:], SECRET, algorithms=[ALGORITHM])
        user = db.get(User, int(payload["sub"]))
    except Exception:
        raise HTTPException(401, "Token inválido.")
    if not user or not user.ativo:
        raise HTTPException(401, "Usuário inativo ou não encontrado.")
    return user

def admin(user=Depends(current_user)):
    if user.nivel != "Administrador":
        raise HTTPException(403, "Acesso restrito ao administrador.")
    return user

def gestor_ou_admin(user=Depends(current_user)):
    if user.nivel not in ("Administrador", "Gestor"):
        raise HTTPException(403, "Acesso permitido somente para Gestor ou Administrador.")
    return user

def user_dict(u):
    return {"id":u.id,"nome":u.nome,"usuario":u.usuario,"nivel":u.nivel,"ativo":u.ativo}

def asset_dict(a):
    return {k:getattr(a,k) for k in ["id","numero_patrimonio","descricao","categoria","marca","modelo","numero_serie","valor","data_aquisicao","localizacao_atual","responsavel","estado","status"]}

def employee_dict(e):
    return {k:getattr(e,k) for k in ["id","nome","cpf","email","telefone","setor","cargo"]}

def transfer_dict(t):
    return {"id":t.id,"protocolo":t.protocolo,"origem":t.origem,"destino":t.destino,"tipo":t.tipo,"observacao":t.observacao,"responsavel":t.responsavel,"data_transferencia":t.data_transferencia,"status":t.status,"email_destinatario":t.email_destinatario,"data_devolucao_prevista":t.data_devolucao_prevista,"itens":[{"id":i.id,"patrimonio":i.patrimonio,"descricao":i.descricao,"condicao":i.condicao} for i in t.itens]}

@app.get("/health")
def health():
    return {"status":"ok","service":"portal-api"}

@app.post("/api/auth/login")
def login(data: LoginData, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.usuario == data.usuario))
    if not user or not user.ativo or not password_hash.verify(data.senha, user.senha):
        raise HTTPException(401, "Usuário ou senha incorretos.")
    token = jwt.encode({"sub":str(user.id),"exp":datetime.utcnow()+timedelta(hours=10)}, SECRET, algorithm=ALGORITHM)
    log(db, user.usuario, "Login no sistema")
    db.commit()
    return {"access_token":token,"user":user_dict(user)}

@app.get("/api/me")
def me(user=Depends(current_user)):
    return user_dict(user)

@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user=Depends(current_user)):
    count = lambda model, *criteria: db.scalar(select(func.count()).select_from(model).where(*criteria)) or 0
    logs = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(6)).all() if user.nivel in ("Administrador", "Gestor") else []
    today=datetime.now().strftime("%Y-%m-%d")
    loans=db.scalars(select(Transfer).where(Transfer.tipo=="Empréstimo",Transfer.status.notin_(["Cancelada","Devolvido"]),Transfer.data_devolucao_prevista!="")).all()
    overdue=[transfer_dict(x) for x in loans if x.data_devolucao_prevista < today]
    upcoming=[transfer_dict(x) for x in loans if today <= x.data_devolucao_prevista <= (datetime.now()+timedelta(days=3)).strftime("%Y-%m-%d")]
    return {"total_patrimonios":count(Asset),"pat_em_uso":count(Asset,Asset.status=="Em uso"),"pat_manutencao":count(Asset,Asset.status=="Em manutenção"),"pat_em_guarda":count(Asset,Asset.status=="Em guarda"),"trans_realizadas":count(Transfer,Transfer.status!="Cancelada"),"trans_canceladas":count(Transfer,Transfer.status=="Cancelada"),"total_usuarios":count(User),"total_clientes":count(Employee),"emprestimos_atrasados":overdue,"emprestimos_vencendo":upcoming,"logs_recentes":[{"data_hora":x.data_hora,"usuario":x.usuario,"acao":x.acao} for x in logs]}

@app.get("/api/assets")
def assets(search: str="", status: str="", category: str="", db: Session=Depends(get_db), user=Depends(current_user)):
    q=select(Asset)
    if search:
        term=f"%{search}%"; q=q.where(or_(Asset.numero_patrimonio.ilike(term),Asset.descricao.ilike(term),Asset.marca.ilike(term),Asset.modelo.ilike(term),Asset.responsavel.ilike(term),Asset.localizacao_atual.ilike(term)))
    if status: q=q.where(Asset.status==status)
    if category: q=q.where(Asset.categoria==category)
    return [asset_dict(x) for x in db.scalars(q.order_by(Asset.id.desc())).all()]

@app.post("/api/assets")
def create_asset(data: AssetData, db: Session=Depends(get_db), user=Depends(current_user)):
    if db.scalar(select(Asset).where(Asset.numero_patrimonio==data.numero_patrimonio)): raise HTTPException(409,"Número patrimonial já cadastrado.")
    item=Asset(**data.model_dump()); db.add(item); log(db,user.usuario,"Cadastro de patrimônio",destination=data.localizacao_atual); db.commit(); db.refresh(item); return asset_dict(item)

@app.put("/api/assets/{item_id}")
def update_asset(item_id:int,data:AssetData,db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    item=db.get(Asset,item_id)
    if not item: raise HTTPException(404,"Patrimônio não encontrado.")
    duplicate=db.scalar(select(Asset).where(Asset.numero_patrimonio==data.numero_patrimonio,Asset.id!=item_id))
    if duplicate: raise HTTPException(409,"Número patrimonial já utilizado.")
    for k,v in data.model_dump(exclude_unset=True).items(): setattr(item,k,v)
    log(db,user.usuario,"Edição de patrimônio",destination=item.localizacao_atual); db.commit(); db.refresh(item); return asset_dict(item)

@app.delete("/api/assets/{item_id}")
def delete_asset(item_id:int,db:Session=Depends(get_db),user=Depends(admin)):
    item=db.get(Asset,item_id)
    if not item: raise HTTPException(404,"Patrimônio não encontrado.")
    db.delete(item); log(db,user.usuario,"Exclusão de patrimônio"); db.commit(); return {"ok":True}

@app.get("/api/employees")
def employees(db:Session=Depends(get_db),user=Depends(current_user)):
    return [employee_dict(x) for x in db.scalars(select(Employee).order_by(Employee.nome)).all()]

@app.post("/api/employees")
def create_employee(data:EmployeeData,db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    item=Employee(**data.model_dump()); db.add(item); log(db,user.usuario,"Cadastro de funcionário"); db.commit(); db.refresh(item); return employee_dict(item)

@app.put("/api/employees/{item_id}")
def update_employee(item_id:int,data:EmployeeData,db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    item=db.get(Employee,item_id)
    if not item: raise HTTPException(404,"Funcionário não encontrado.")
    for k,v in data.model_dump(exclude_unset=True).items(): setattr(item,k,v)
    log(db,user.usuario,"Edição de funcionário"); db.commit(); db.refresh(item); return employee_dict(item)

@app.delete("/api/employees/{item_id}")
def delete_employee(item_id:int,db:Session=Depends(get_db),user=Depends(admin)):
    item=db.get(Employee,item_id)
    if not item: raise HTTPException(404,"Funcionário não encontrado.")
    db.delete(item); log(db,user.usuario,"Exclusão de funcionário"); db.commit(); return {"ok":True}

@app.get("/api/students")
def students(db:Session=Depends(get_db),user=Depends(current_user)):
    return [{"id":x.id,"nome":x.nome,"email":x.email,"matricula":x.matricula,"curso":x.curso,"turma":x.turma,"ativo":x.ativo} for x in db.scalars(select(Student).order_by(Student.nome)).all()]

@app.post("/api/students")
def create_student(data:StudentData,db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    if not data.nome.strip() or not data.email.strip(): raise HTTPException(400,"Informe nome completo e e-mail.")
    if db.scalar(select(Student).where(Student.email==data.email)): raise HTTPException(409,"Já existe estudante com este e-mail.")
    item=Student(**data.model_dump()); db.add(item); log(db,user.usuario,"Cadastro de estudante"); db.commit(); db.refresh(item)
    return {"id":item.id,"nome":item.nome,"email":item.email,"matricula":item.matricula,"curso":item.curso,"turma":item.turma,"ativo":item.ativo}

@app.put("/api/students/{item_id}")
def update_student(item_id:int,data:StudentData,db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    item=db.get(Student,item_id)
    if not item: raise HTTPException(404,"Estudante não encontrado.")
    duplicate=db.scalar(select(Student).where(Student.email==data.email,Student.id!=item_id))
    if duplicate: raise HTTPException(409,"Este e-mail já está cadastrado.")
    for k,v in data.model_dump().items(): setattr(item,k,v)
    log(db,user.usuario,"Edição de estudante"); db.commit(); db.refresh(item)
    return {"id":item.id,"nome":item.nome,"email":item.email,"matricula":item.matricula,"curso":item.curso,"turma":item.turma,"ativo":item.ativo}

@app.delete("/api/students/{item_id}")
def delete_student(item_id:int,db:Session=Depends(get_db),user=Depends(admin)):
    item=db.get(Student,item_id)
    if not item: raise HTTPException(404,"Estudante não encontrado.")
    db.delete(item); log(db,user.usuario,"Exclusão de estudante"); db.commit(); return {"ok":True}

@app.get("/api/emails")
def email_history(db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    rows=db.scalars(select(EmailLog).order_by(EmailLog.id.desc()).limit(200)).all()
    return [{"id":x.id,"destinatarios":x.destinatarios,"assunto":x.assunto,"anexos":x.anexos,"enviado_por":x.enviado_por,"data_hora":x.data_hora,"status":x.status} for x in rows]

@app.post("/api/emails")
async def send_email(destinatarios:str=Form(...),assunto:str=Form(...),mensagem:str=Form(...),arquivos:list[UploadFile]=File(default=[]),db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    import json
    try: recipients=json.loads(destinatarios)
    except Exception: raise HTTPException(400,"Lista de destinatários inválida.")
    if not isinstance(recipients,list) or not recipients: raise HTTPException(400,"Selecione pelo menos um destinatário.")
    # Resolve ids de estudantes/funcionários e aceita endereços digitados manualmente.
    emails=[]; names=[]
    for item in recipients:
        if isinstance(item,dict) and item.get("tipo")=="estudante":
            person=db.get(Student,int(item.get("id",0)))
            if person and person.ativo: emails.append(person.email); names.append(person.nome)
        elif isinstance(item,dict) and item.get("tipo")=="funcionario":
            person=db.get(Employee,int(item.get("id",0)))
            if person and person.email: emails.append(person.email); names.append(person.nome)
        elif isinstance(item,dict) and item.get("tipo")=="manual":
            addr=str(item.get("email", "")).strip(); name=str(item.get("nome",addr)).strip()
            if addr: emails.append(addr); names.append(name)
    emails=list(dict.fromkeys(e for e in emails if parseaddr(e)[1]==e and "@" in e))
    if not emails: raise HTTPException(400,"Nenhum destinatário válido ou ativo foi encontrado.")
    if len(assunto.strip())==0 or len(assunto)>240: raise HTTPException(400,"Informe um assunto válido (até 240 caracteres).")
    if not mensagem.strip(): raise HTTPException(400,"Escreva a mensagem do e-mail.")
    host=os.getenv("SMTP_HOST"); port=int(os.getenv("SMTP_PORT","587")); sender=os.getenv("SMTP_USER"); password=os.getenv("SMTP_PASSWORD")
    if not all([host,sender,password]): raise HTTPException(503,"Envio de e-mail não configurado. Configure as variáveis SMTP no backend.")
    msg=EmailMessage(); msg["Subject"]=assunto.strip(); msg["From"]=os.getenv("SMTP_FROM",sender); msg["To"]=sender; msg["Bcc"]=", ".join(emails); msg.set_content(mensagem)
    total=0; filenames=[]
    for f in arquivos:
        if not f.filename: continue
        content=await f.read(); total+=len(content)
        if len(content)>10*1024*1024 or total>20*1024*1024: raise HTTPException(413,"Anexos limitados a 10 MB por arquivo e 20 MB no total.")
        import mimetypes
        ctype=mimetypes.guess_type(f.filename)[0] or "application/octet-stream"
        maintype,subtype=ctype.split("/",1); msg.add_attachment(content,maintype=maintype,subtype=subtype,filename=os.path.basename(f.filename)); filenames.append(os.path.basename(f.filename))
    try:
        with smtplib.SMTP(host,port,timeout=30) as server:
            server.starttls(); server.login(sender,password); server.send_message(msg)
    except Exception as exc:
        raise HTTPException(502,f"Falha ao enviar pelo Gmail: {exc}")
    log(db,user.usuario,f"E-mail enviado para {len(emails)} destinatário(s)",destination=", ".join(emails[:5]))
    db.add(EmailLog(destinatarios=", ".join(emails),assunto=assunto.strip(),mensagem=mensagem,anexos=", ".join(filenames),enviado_por=user.usuario,data_hora=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),status="Enviado")); db.commit()
    return {"ok":True,"message":f"E-mail enviado para {len(emails)} destinatário(s)."}

@app.get("/api/transfers")
def transfers(search:str="",status:str="",db:Session=Depends(get_db),user=Depends(current_user)):
    q=select(Transfer)
    if search:
        term=f"%{search}%"; q=q.where(or_(Transfer.protocolo.ilike(term),Transfer.origem.ilike(term),Transfer.destino.ilike(term),Transfer.responsavel.ilike(term)))
    if status: q=q.where(Transfer.status==status)
    return [transfer_dict(x) for x in db.scalars(q.order_by(Transfer.id.desc())).all()]

@app.post("/api/transfers")
def create_transfer(data:TransferData,db:Session=Depends(get_db),user=Depends(current_user)):
    year=datetime.now().year; count=db.scalar(select(func.count()).select_from(Transfer).where(Transfer.protocolo.like(f"{year}-%"))) or 0
    protocol=f"{year}-{count+1:04d}"
    transfer=Transfer(protocolo=protocol,origem=data.origem,destino=data.destino,tipo=data.tipo,observacao=data.observacao,responsavel=data.responsavel,email_destinatario=data.email_destinatario,data_devolucao_prevista=data.data_devolucao_prevista,data_transferencia=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),status="Concluída")
    for idx,entry in enumerate(data.itens,1):
        transfer.itens.append(TransferItem(numero_item=idx,patrimonio=entry.patrimonio,descricao=entry.descricao,condicao=entry.condicao))
        if entry.patrimonio:
            asset=db.scalar(select(Asset).where(Asset.numero_patrimonio==entry.patrimonio))
            if asset:
                asset.localizacao_atual=data.destino; asset.responsavel=data.responsavel
                asset.status={"Guarda":"Em guarda","Manutenção":"Em manutenção","Empréstimo":"Emprestado","Definitiva":"Em uso"}.get(data.tipo,"Em uso")
    db.add(transfer); log(db,user.usuario,f"Transferência {protocol}",data.origem,data.destino); db.commit(); db.refresh(transfer); return transfer_dict(transfer)

@app.post("/api/transfers/{item_id}/return")
def return_transfer(item_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    transfer=db.get(Transfer,item_id)
    if not transfer: raise HTTPException(404,"Empréstimo não encontrado.")
    if transfer.tipo != "Empréstimo": raise HTTPException(400,"Esta movimentação não é um empréstimo.")
    if transfer.status == "Devolvido": raise HTTPException(400,"Este empréstimo já foi devolvido.")
    transfer.status="Devolvido"
    for entry in transfer.itens:
        if entry.patrimonio:
            asset=db.scalar(select(Asset).where(Asset.numero_patrimonio==entry.patrimonio))
            if asset: asset.status="Em guarda"
    log(db,user.usuario,f"Devolução registrada: {transfer.protocolo}")
    db.commit()
    return {"ok":True,"message":"Devolução registrada."}

@app.post("/api/transfers/{item_id}/cancel")
def cancel_transfer(item_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    transfer=db.get(Transfer,item_id)
    if not transfer: raise HTTPException(404,"Transferência não encontrada.")
    transfer.status="Cancelada"
    for entry in transfer.itens:
        if entry.patrimonio:
            asset=db.scalar(select(Asset).where(Asset.numero_patrimonio==entry.patrimonio))
            if asset: asset.status="Em guarda"
    log(db,user.usuario,f"Cancelamento da transferência {transfer.protocolo}"); db.commit(); return {"ok":True}

@app.post("/api/transfers/{item_id}/email")
def email_transfer(item_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    transfer=db.get(Transfer,item_id)
    if not transfer: raise HTTPException(404,"Empréstimo não encontrado.")
    if transfer.tipo != "Empréstimo": raise HTTPException(400,"O envio de e-mail está disponível para empréstimos.")
    if not transfer.email_destinatario: raise HTTPException(400,"Cadastre o e-mail da pessoa no empréstimo.")
    host=os.getenv("SMTP_HOST"); port=int(os.getenv("SMTP_PORT","587")); sender=os.getenv("SMTP_USER"); password=os.getenv("SMTP_PASSWORD")
    if not all([host,sender,password]): raise HTTPException(503,"Envio de e-mail ainda não configurado. Configure SMTP no backend para ativar esta função.")
    msg=EmailMessage(); msg["Subject"]=f"Confirmação de empréstimo - {transfer.protocolo}"; msg["From"]=os.getenv("SMTP_FROM",sender); msg["To"]=transfer.email_destinatario
    due=transfer.data_devolucao_prevista or "não informada"
    msg.set_content(f"Olá, {transfer.responsavel or transfer.destino}!\n\nSeu empréstimo foi registrado no Portal de Gestão Patrimonial SENAC.\nProtocolo: {transfer.protocolo}\nEquipamento(s): {', '.join(i.descricao for i in transfer.itens)}\nData prevista para devolução: {due}\n\nEm caso de dúvidas, entre em contato com o setor responsável.")
    try:
        with smtplib.SMTP(host,port,timeout=20) as server:
            server.starttls(); server.login(sender,password); server.send_message(msg)
    except Exception as exc:
        raise HTTPException(502,f"Não foi possível enviar o e-mail: {exc}")
    log(db,user.usuario,f"E-mail de empréstimo enviado: {transfer.protocolo}",destination=transfer.email_destinatario); db.commit()
    return {"ok":True,"message":"E-mail enviado com sucesso."}

@app.get("/api/assets/{item_id}/history")
def asset_history(item_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    asset=db.get(Asset,item_id)
    if not asset: raise HTTPException(404,"Patrimônio não encontrado.")
    rows=db.scalars(select(Transfer).join(TransferItem).where(TransferItem.patrimonio==asset.numero_patrimonio).order_by(Transfer.id.desc())).unique().all()
    return [{"protocolo":t.protocolo,"tipo":t.tipo,"origem":t.origem,"destino":t.destino,"responsavel":t.responsavel,"data":t.data_transferencia,"status":t.status,"devolucao":t.data_devolucao_prevista} for t in rows]

@app.get("/api/reports/assets.xlsx")
def report_assets_xlsx(db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    wb=Workbook(); ws=wb.active; ws.title="Patrimônios"; ws.append(["Número patrimonial","Descrição","Categoria","Marca","Modelo","Data de aquisição","Condição","Responsável","Status"])
    for a in db.scalars(select(Asset).order_by(Asset.numero_patrimonio)).all(): ws.append([a.numero_patrimonio,a.descricao,a.categoria,a.marca,a.modelo,a.data_aquisicao,a.estado,a.responsavel,a.status])
    for col in ws.columns:
        letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(c.value or "")) for c in col)+2,14),42)
    out=BytesIO(); wb.save(out); out.seek(0)
    return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=relatorio_patrimonios.xlsx"})

@app.get("/api/reports/transfers.xlsx")
def report_transfers_xlsx(db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    wb=Workbook(); ws=wb.active; ws.title="Movimentações"; ws.append(["Protocolo","Tipo","Origem","Destino","Responsável","E-mail","Data","Devolução prevista","Status","Itens"])
    for t in db.scalars(select(Transfer).order_by(Transfer.id.desc())).all(): ws.append([t.protocolo,t.tipo,t.origem,t.destino,t.responsavel,t.email_destinatario,t.data_transferencia,t.data_devolucao_prevista,t.status,", ".join(i.descricao for i in t.itens)])
    for col in ws.columns:
        letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(c.value or "")) for c in col)+2,14),42)
    out=BytesIO(); wb.save(out); out.seek(0)
    return StreamingResponse(out,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=relatorio_movimentacoes.xlsx"})

@app.get("/api/users")
def users(db:Session=Depends(get_db),user=Depends(admin)):
    return [user_dict(x) for x in db.scalars(select(User).order_by(User.id)).all()]

@app.post("/api/users")
def create_user(data:UserData,db:Session=Depends(get_db),user=Depends(admin)):
    if not data.senha: raise HTTPException(400,"Informe uma senha.")
    if db.scalar(select(User).where(User.usuario==data.usuario)): raise HTTPException(409,"Usuário já cadastrado.")
    item=User(nome=data.nome,usuario=data.usuario,senha=password_hash.hash(data.senha),nivel=data.nivel,ativo=data.ativo); db.add(item); log(db,user.usuario,"Cadastro de usuário"); db.commit(); db.refresh(item); return user_dict(item)

@app.put("/api/users/{item_id}")
def update_user(item_id:int,data:UserData,db:Session=Depends(get_db),user=Depends(admin)):
    item=db.get(User,item_id)
    if not item: raise HTTPException(404,"Usuário não encontrado.")
    item.nome=data.nome; item.usuario=data.usuario; item.nivel=data.nivel; item.ativo=data.ativo
    if data.senha: item.senha=password_hash.hash(data.senha)
    log(db,user.usuario,"Edição de usuário"); db.commit(); db.refresh(item); return user_dict(item)

@app.delete("/api/users/{item_id}")
def delete_user(item_id:int,db:Session=Depends(get_db),user=Depends(admin)):
    if item_id==user.id: raise HTTPException(400,"Não é possível excluir o próprio usuário.")
    item=db.get(User,item_id)
    if not item: raise HTTPException(404,"Usuário não encontrado.")
    db.delete(item); log(db,user.usuario,"Exclusão de usuário"); db.commit(); return {"ok":True}

@app.get("/api/logs")
def logs(db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    return [{"id":x.id,"data_hora":x.data_hora,"usuario":x.usuario,"acao":x.acao,"origem":x.origem,"destino":x.destino} for x in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(300)).all()]

@app.delete("/api/logs")
def clear_logs(db:Session=Depends(get_db),user=Depends(admin)):
    db.query(AuditLog).delete(synchronize_session=False)
    log(db,user.usuario,"Apagou o histórico de auditoria")
    db.commit()
    return {"ok":True,"message":"Histórico apagado. A ação administrativa foi registrada."}

@app.on_event("startup")
def bootstrap_admin():
    username=os.getenv("ADMIN_USERNAME")
    password=os.getenv("ADMIN_PASSWORD")
    if not username or not password:
        return
    from .database import SessionLocal
    db=SessionLocal()
    try:
        existing=db.scalar(select(User).where(User.usuario==username))
        if not existing:
            db.add(User(nome=os.getenv("ADMIN_NAME","Administrador"),usuario=username,senha=password_hash.hash(password),nivel="Administrador",ativo=True))
            db.commit()
    finally:
        db.close()

@app.get("/api/reports/assets.pdf")
def report_assets_pdf(db:Session=Depends(get_db),user=Depends(gestor_ou_admin)):
    buffer=BytesIO(); pdf=canvas.Canvas(buffer,pagesize=A4); width,height=A4; y=height-48
    pdf.setFillColorRGB(0.02,0.30,0.17); pdf.setFont("Helvetica-Bold",16); pdf.drawString(42,y,"SENAC | RELATÓRIO DE PATRIMÔNIOS"); y-=30
    pdf.setFillColorRGB(0.12,0.16,0.13); pdf.setFont("Helvetica",8)
    for a in db.scalars(select(Asset).order_by(Asset.numero_patrimonio)).all():
        if y<55: pdf.showPage(); y=height-45; pdf.setFont("Helvetica",8)
        line=f"{a.numero_patrimonio} | {a.descricao} | {a.categoria} | {a.status} | Resp.: {a.responsavel}"
        pdf.drawString(42,y,line[:125]); y-=15
    pdf.save(); buffer.seek(0)
    return StreamingResponse(buffer,media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=relatorio_patrimonios.pdf"})

@app.get("/api/transfers/{item_id}/pdf")
def transfer_pdf(item_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    transfer=db.get(Transfer,item_id)
    if not transfer: raise HTTPException(404,"Transferência não encontrada.")
    buffer=BytesIO(); pdf=canvas.Canvas(buffer,pagesize=A4); width,height=A4; y=height-55
    pdf.setFillColorRGB(0.02,0.30,0.17); pdf.setFont("Helvetica-Bold",18); pdf.drawString(48,y,"SENAC | PROTOCOLO DE MOVIMENTAÇÃO"); y-=38
    pdf.setFillColorRGB(0.12,0.16,0.13); pdf.setFont("Helvetica",10)
    details=[("Protocolo",transfer.protocolo),("Data",transfer.data_transferencia),("Tipo",transfer.tipo),("Origem",transfer.origem),("Destino",transfer.destino),("Responsável",transfer.responsavel),("Status",transfer.status),("Observações",transfer.observacao or "—")]
    for label,value in details:
        pdf.setFont("Helvetica-Bold",9); pdf.drawString(48,y,f"{label}:"); pdf.setFont("Helvetica",9); pdf.drawString(145,y,str(value)[:95]); y-=20
    y-=12; pdf.setFont("Helvetica-Bold",11); pdf.drawString(48,y,"ITENS MOVIMENTADOS"); y-=23
    for idx,item in enumerate(transfer.itens,1):
        if y<75: pdf.showPage(); y=height-55
        pdf.setFont("Helvetica-Bold",9); pdf.drawString(52,y,f"{idx}. {item.descricao[:80]}"); y-=15
        pdf.setFont("Helvetica",9); pdf.drawString(68,y,f"Patrimônio: {item.patrimonio or 'Não informado'} | Condição: {item.condicao}"); y-=22
    pdf.setFont("Helvetica",8); pdf.drawString(48,38,"Documento gerado pelo Portal de Gestão Patrimonial SENAC."); pdf.save(); buffer.seek(0)
    return StreamingResponse(buffer,media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="Protocolo_{transfer.protocolo}.pdf"'})
