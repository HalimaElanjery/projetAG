"""Configuration PostgreSQL partagée sans chargement de modèles IA."""
import os

DB = dict(
    host=os.getenv("PGHOST", "localhost"),
    port=int(os.getenv("PGPORT", "5432")),
    user=os.getenv("PGUSER", "rag"),
    password=os.getenv("PGPASSWORD", "rag"),
    database=os.getenv("PGDATABASE", "ragdb"),
)
