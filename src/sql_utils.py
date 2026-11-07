"""Utilitaires d'exécution SQL partagés par les chargeurs."""
from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine


def run_sql_file(engine: Engine, path: Path) -> None:
    """Exécute un fichier SQL en ignorant les commentaires de ligne."""
    sql = "\n".join(
        line for line in path.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("--")
    )
    statements = [statement.strip() for statement in sql.split(";") if statement.strip()]
    with engine.begin() as connection:
        for statement in statements:
            if re.match(r"(?i)^(CREATE DATABASE|USE)\b", statement):
                continue
            connection.execute(text(statement))
