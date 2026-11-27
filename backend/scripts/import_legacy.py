
import argparse
import sqlite3
import sys
from pathlib import Path

# Permite executar tanto por "python scripts/import_legacy.py" quanto como módulo.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pwdlib import PasswordHash
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import (
    User,
    Employee,
    Asset,
    Transfer,
    TransferItem,
    AuditLog,
    Student,
    EmailLog,
)

PASSWORD_HASH = PasswordHash.recommended()


def parse_args():
    default_source = Path(__file__).resolve().parents[1] / "portal_local.db"
    parser = argparse.ArgumentParser(
        description="Migra os registros do SQLite local para o PostgreSQL do Portal."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=default_source,
        help=f"Banco SQLite de origem (padrão: {default_source})",
    )
    return parser.parse_args()


def table_rows(connection, table):
    try:
        return connection.execute(f'SELECT * FROM "{table}"').fetchall()
    except sqlite3.OperationalError:
        return []


def value(row, key, default=None):
    return row[key] if key in row.keys() and row[key] is not None else default


def already_exists(db, model, row, unique_fields=()):
    if db.get(model, value(row, "id")) is not None:
        return True
    for field in unique_fields:
        field_value = value(row, field)
        if field_value not in (None, ""):
            found = db.scalar(select(model.id).where(getattr(model, field) == field_value).limit(1))
            if found is not None:
                return True
    return False


def import_rows(db, source, table, model, fields, unique_fields=(), transforms=None):
    imported = 0
    skipped = 0
    transforms = transforms or {}

    for row in table_rows(source, table):
        if already_exists(db, model, row, unique_fields):
            skipped += 1
            continue

        data = {field: value(row, field) for field in fields}
        for field, transform in transforms.items():
            if field in data:
                data[field] = transform(data[field])

        db.add(model(**data))
        db.flush()
        imported += 1

    return imported, skipped


def main():
    args = parse_args()
    source_path = args.source.expanduser().resolve()

    if engine.dialect.name != "postgresql":
        raise SystemExit(
            "ERRO: DATABASE_URL não está apontando para PostgreSQL. "
            "Configure a conexão do Supabase antes de executar a migração."
        )
    if not source_path.is_file():
        raise SystemExit(f"ERRO: banco SQLite de origem não encontrado: {source_path}")

    print(f"Origem: {source_path}")
    print("Destino: PostgreSQL configurado em DATABASE_URL")
    print("Os registros existentes no destino não serão sobrescritos.")

    Base.metadata.create_all(bind=engine)
    source = sqlite3.connect(str(source_path))
    source.row_factory = sqlite3.Row
    db = SessionLocal()

    totals = {}
    try:
        totals["usuarios"] = import_rows(
            db, source, "usuarios", User,
            ["id", "nome", "usuario", "senha", "nivel", "ativo"],
            unique_fields=("usuario",),
            transforms={
                "ativo": lambda item: bool(item),
                "senha": lambda item: item if str(item or "").startswith(("$argon2", "$2")) else PASSWORD_HASH.hash(str(item or "")),
            },
        )
        totals["clientes"] = import_rows(
            db, source, "clientes", Employee,
            ["id", "nome", "cpf", "email", "telefone", "setor", "cargo"],
        )
        totals["patrimonios"] = import_rows(
            db, source, "patrimonios", Asset,
            ["id", "numero_patrimonio", "descricao", "categoria", "marca", "modelo",
             "numero_serie", "valor", "data_aquisicao", "localizacao_atual", "responsavel",
             "estado", "status"],
            unique_fields=("numero_patrimonio",),
        )
        totals["transferencias"] = import_rows(
            db, source, "transferencias", Transfer,
            ["id", "protocolo", "origem", "destino", "tipo", "observacao", "responsavel",
             "data_transferencia", "status", "email_destinatario", "data_devolucao_prevista"],
            unique_fields=("protocolo",),
        )
        totals["itens"] = import_rows(
            db, source, "itens", TransferItem,
            ["id", "transferencia_id", "numero_item", "patrimonio", "descricao", "condicao"],
        )
        totals["logs"] = import_rows(
            db, source, "logs", AuditLog,
            ["id", "usuario", "data_hora", "acao", "origem", "destino"],
        )
        totals["estudantes"] = import_rows(
            db, source, "estudantes", Student,
            ["id", "nome", "email", "matricula", "curso", "turma", "ativo"],
            transforms={"ativo": lambda item: bool(item)},
        )
        totals["emails_enviados"] = import_rows(
            db, source, "emails_enviados", EmailLog,
            ["id", "destinatarios", "assunto", "mensagem", "anexos", "enviado_por", "data_hora", "status"],
        )

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        source.close()

    print("\nMigração concluída.")
    print("Tabela              Importados   Já existentes")
    for table, (imported, skipped) in totals.items():
        print(f"{table:<20} {imported:<12} {skipped}")
    print("\nConfira os dados no Portal antes de voltar a utilizá-lo em produção.")


if __name__ == "__main__":
    main()
