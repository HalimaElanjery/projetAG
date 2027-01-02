"""Chargement facultatif d'un module d'intégration approuvé par l'administrateur."""
import importlib
import os
from functools import lru_cache


@lru_cache(maxsize=1)
def load_adapters():
    name = os.getenv("MAINT_ADAPTER_MODULE", "")
    if name:
        importlib.import_module(name)
