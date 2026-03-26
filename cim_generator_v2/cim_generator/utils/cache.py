"""
utils/cache.py — Cache de extração baseado em hash SHA-256.

Evita re-processar arquivos já extraídos. O cache é armazenado em disco
como JSON no diretório .cim_cache/ relativo ao projeto.
Invalidação: qualquer mudança no arquivo (hash muda) invalida o cache.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional

from config import BASE_DIR, LOGS_DIR
from utils.logger import get_logger

logger = get_logger("cache", LOGS_DIR)

CACHE_DIR = BASE_DIR / ".cim_cache"
CACHE_VERSION = "1"  # incrementar para invalidar todo o cache ao mudar estrutura


def _cache_path(file_hash: str) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    return CACHE_DIR / f"{file_hash}.json"


def file_hash(path: Path) -> str:
    """Calcula SHA-256 do arquivo. Rápido para arquivos < 100 MB."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha.update(chunk)
    return sha.hexdigest()


def get_cached(path: Path) -> Optional[dict[str, Any]]:
    """
    Retorna o conteúdo cacheado de um arquivo, ou None se não existir
    ou estiver desatualizado.
    """
    try:
        h = file_hash(path)
        cache_file = _cache_path(h)

        if not cache_file.exists():
            return None

        data = json.loads(cache_file.read_text(encoding="utf-8"))

        if data.get("cache_version") != CACHE_VERSION:
            logger.debug(f"Cache desatualizado (versão antiga): {path.name}")
            cache_file.unlink(missing_ok=True)
            return None

        logger.info(f"Cache HIT: {path.name} (hash={h[:8]}…)")
        return data["payload"]

    except Exception as e:
        logger.debug(f"Cache miss/erro para {path}: {e}")
        return None


def set_cached(path: Path, payload: dict[str, Any]) -> None:
    """Salva o resultado de extração no cache."""
    try:
        h = file_hash(path)
        cache_file = _cache_path(h)

        data = {
            "cache_version": CACHE_VERSION,
            "source_file": str(path),
            "cached_at": time.time(),
            "payload": payload,
        }
        cache_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.debug(f"Cache SET: {path.name} (hash={h[:8]}…)")

    except Exception as e:
        logger.warning(f"Falha ao salvar cache para {path}: {e}")


def clear_cache(older_than_days: int = 30) -> int:
    """Remove entradas de cache mais antigas que N dias. Retorna quantidade removida."""
    if not CACHE_DIR.exists():
        return 0

    removed = 0
    cutoff = time.time() - (older_than_days * 86400)

    for cache_file in CACHE_DIR.glob("*.json"):
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if data.get("cached_at", 0) < cutoff:
                cache_file.unlink()
                removed += 1
        except Exception:
            cache_file.unlink(missing_ok=True)
            removed += 1

    logger.info(f"Cache limpo: {removed} entradas removidas (>{older_than_days} dias).")
    return removed


def cache_stats() -> dict[str, Any]:
    """Retorna estatísticas do cache em disco."""
    if not CACHE_DIR.exists():
        return {"entries": 0, "size_kb": 0}

    files = list(CACHE_DIR.glob("*.json"))
    total_size = sum(f.stat().st_size for f in files)

    return {
        "entries": len(files),
        "size_kb": round(total_size / 1024, 1),
        "cache_dir": str(CACHE_DIR),
    }
