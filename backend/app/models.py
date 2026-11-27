from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from .database import Base

class User(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    usuario: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    senha: Mapped[str] = mapped_column(String(255))
    nivel: Mapped[str] = mapped_column(String(40), default="Operador")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

class Employee(Base):
    __tablename__ = "clientes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(160))
    cpf: Mapped[str] = mapped_column(String(30), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    telefone: Mapped[str] = mapped_column(String(40), default="")
    setor: Mapped[str] = mapped_column(String(100), default="")
    cargo: Mapped[str] = mapped_column(String(100), default="")

class Asset(Base):
    __tablename__ = "patrimonios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero_patrimonio: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    descricao: Mapped[str] = mapped_column(String(240))
    categoria: Mapped[str] = mapped_column(String(120), default="Outros Ativos de TI")
    marca: Mapped[str] = mapped_column(String(100), default="")
    modelo: Mapped[str] = mapped_column(String(120), default="")
    numero_serie: Mapped[str] = mapped_column(String(120), default="")
    valor: Mapped[float] = mapped_column(Float, default=0)
    data_aquisicao: Mapped[str] = mapped_column(String(30), default="")
    localizacao_atual: Mapped[str] = mapped_column(String(180), default="")
    responsavel: Mapped[str] = mapped_column(String(160), default="")
    estado: Mapped[str] = mapped_column(String(80), default="Bom estado de uso")
    status: Mapped[str] = mapped_column(String(60), default="Em guarda")

class Transfer(Base):
    __tablename__ = "transferencias"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    protocolo: Mapped[str] = mapped_column(String(40), unique=True)
    origem: Mapped[str] = mapped_column(String(180))
    destino: Mapped[str] = mapped_column(String(180))
    tipo: Mapped[str] = mapped_column(String(60))
    observacao: Mapped[str] = mapped_column(Text, default="")
    responsavel: Mapped[str] = mapped_column(String(160), default="")
    data_transferencia: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default="Concluída")
    email_destinatario: Mapped[str] = mapped_column(String(160), default="")
    data_devolucao_prevista: Mapped[str] = mapped_column(String(30), default="")
    itens: Mapped[list["TransferItem"]] = relationship(cascade="all, delete-orphan", back_populates="transferencia")

class TransferItem(Base):
    __tablename__ = "itens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transferencia_id: Mapped[int] = mapped_column(ForeignKey("transferencias.id", ondelete="CASCADE"))
    numero_item: Mapped[int] = mapped_column(Integer)
    patrimonio: Mapped[str] = mapped_column(String(80), default="")
    descricao: Mapped[str] = mapped_column(String(240))
    condicao: Mapped[str] = mapped_column(String(100))
    transferencia: Mapped[Transfer] = relationship(back_populates="itens")

class AuditLog(Base):
    __tablename__ = "logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario: Mapped[str] = mapped_column(String(120))
    data_hora: Mapped[str] = mapped_column(String(40))
    acao: Mapped[str] = mapped_column(String(240))
    origem: Mapped[str] = mapped_column(String(180), default="-")
    destino: Mapped[str] = mapped_column(String(180), default="-")


class Student(Base):
    __tablename__ = "estudantes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(160), index=True)
    email: Mapped[str] = mapped_column(String(160), index=True)
    matricula: Mapped[str] = mapped_column(String(60), default="")
    curso: Mapped[str] = mapped_column(String(120), default="")
    turma: Mapped[str] = mapped_column(String(80), default="")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

class EmailLog(Base):
    __tablename__ = "emails_enviados"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    destinatarios: Mapped[str] = mapped_column(Text)
    assunto: Mapped[str] = mapped_column(String(240))
    mensagem: Mapped[str] = mapped_column(Text)
    anexos: Mapped[str] = mapped_column(Text, default="")
    enviado_por: Mapped[str] = mapped_column(String(120))
    data_hora: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="Enviado")
