"""
api/server.py — API REST do CIM Generator via FastAPI.

Expõe o pipeline como serviço HTTP, permitindo integração com outros sistemas,
interfaces web e automações.

Instalação: pip install fastapi uvicorn python-multipart
Execução  : uvicorn api.server:app --reload --port 8000
Docs      : http://localhost:8000/docs
"""

import asyncio
import json
import tempfile
import time
import uuid
from pathlib import Path
from typing import Optional

try:
    from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse, JSONResponse
    from pydantic import BaseModel
except ImportError:
    raise ImportError(
        "FastAPI não instalado. Execute: pip install fastapi uvicorn python-multipart"
    )

from config import LOGS_DIR, OUTPUT_DIR
from pipeline import run_pipeline
from utils.cache import cache_stats, clear_cache
from utils.logger import get_logger

logger = get_logger("api", LOGS_DIR)

app = FastAPI(
    title="CIM Generator API",
    description="Gerador automático de Confidential Information Memorandums para M&A.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Armazena status de jobs em memória (em produção, usar Redis/DB)
_jobs: dict[str, dict] = {}


# ── Schemas ───────────────────────────────────────────────────────────────────

class JobStatus(BaseModel):
    job_id: str
    status: str          # "pending" | "running" | "done" | "error"
    company_name: str = ""
    duration_seconds: float = 0.0
    output_files: dict[str, str] = {}
    warnings: list[str] = []
    error: str = ""
    created_at: float = 0.0


class CacheInfo(BaseModel):
    entries: int
    size_kb: float
    cache_dir: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["health"])
async def root():
    """Health check."""
    return {"status": "ok", "service": "CIM Generator API", "version": "2.0.0"}


@app.get("/health", tags=["health"])
async def health():
    return {"status": "healthy", "timestamp": time.time()}


@app.post("/generate", tags=["cim"], response_model=JobStatus)
async def generate_cim(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(..., description="Documentos da empresa (PDF, TXT, DOCX, XLSX, CSV)"),
    company_name: str = Form(default="", description="Nome da empresa (opcional — detectado automaticamente)"),
    formats: str = Form(default="md", description="Formatos de saída separados por vírgula: md,docx,pdf"),
    strategy: str = Form(default="full", description="Estratégia LLM: full ou section_by_section"),
    use_cache: bool = Form(default=True, description="Usar cache de extração"),
    skip_validation: bool = Form(default=False, description="Pular validação financeira"),
):
    """
    Recebe documentos e inicia geração assíncrona do CIM.
    Retorna um job_id para consultar o status via GET /jobs/{job_id}.
    """
    job_id = str(uuid.uuid4())
    output_formats = [f.strip() for f in formats.split(",") if f.strip()]

    # Salva uploads em diretório temporário
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"cim_{job_id}_"))
    saved_paths: list[Path] = []

    for upload in files:
        dest = tmp_dir / upload.filename
        content = await upload.read()
        dest.write_bytes(content)
        saved_paths.append(dest)
        logger.info(f"Upload recebido: {upload.filename} ({len(content):,} bytes)")

    _jobs[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "company_name": company_name,
        "duration_seconds": 0.0,
        "output_files": {},
        "warnings": [],
        "error": "",
        "created_at": time.time(),
    }

    # Dispara geração em background
    background_tasks.add_task(
        _run_pipeline_job,
        job_id=job_id,
        input_paths=saved_paths,
        company_name=company_name,
        output_formats=output_formats,
        strategy=strategy,
        use_cache=use_cache,
        skip_validation=skip_validation,
        tmp_dir=tmp_dir,
    )

    return JobStatus(**_jobs[job_id])


@app.get("/jobs/{job_id}", tags=["cim"], response_model=JobStatus)
async def get_job_status(job_id: str):
    """Consulta o status de um job de geração."""
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' não encontrado.")
    return JobStatus(**_jobs[job_id])


@app.get("/jobs/{job_id}/download/{format}", tags=["cim"])
async def download_report(job_id: str, format: str):
    """Faz download do relatório gerado em um formato específico."""
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="Job não encontrado.")

    job = _jobs[job_id]
    if job["status"] != "done":
        raise HTTPException(
            status_code=425,
            detail=f"Job ainda não concluído. Status: {job['status']}",
        )

    file_path = job["output_files"].get(format)
    if not file_path or not Path(file_path).exists():
        raise HTTPException(
            status_code=404,
            detail=f"Arquivo '{format}' não disponível para este job.",
        )

    media_types = {
        "md": "text/markdown",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
    }

    return FileResponse(
        path=file_path,
        media_type=media_types.get(format, "application/octet-stream"),
        filename=Path(file_path).name,
    )


@app.get("/jobs", tags=["cim"])
async def list_jobs(limit: int = 20):
    """Lista os jobs mais recentes."""
    jobs = sorted(_jobs.values(), key=lambda j: j["created_at"], reverse=True)
    return {"jobs": [JobStatus(**j) for j in jobs[:limit]], "total": len(_jobs)}


@app.delete("/jobs/{job_id}", tags=["cim"])
async def delete_job(job_id: str):
    """Remove um job e seus arquivos temporários."""
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="Job não encontrado.")
    del _jobs[job_id]
    return {"deleted": job_id}


@app.get("/cache", tags=["admin"], response_model=CacheInfo)
async def get_cache_info():
    """Retorna estatísticas do cache de extração."""
    return CacheInfo(**cache_stats())


@app.delete("/cache", tags=["admin"])
async def clear_extraction_cache(older_than_days: int = 30):
    """Limpa entradas de cache mais antigas que N dias."""
    removed = clear_cache(older_than_days)
    return {"removed_entries": removed, "older_than_days": older_than_days}


# ── Background task ───────────────────────────────────────────────────────────

async def _run_pipeline_job(
    job_id: str,
    input_paths: list[Path],
    company_name: str,
    output_formats: list[str],
    strategy: str,
    use_cache: bool,
    skip_validation: bool,
    tmp_dir: Path,
) -> None:
    """Executa o pipeline em background e atualiza o status do job."""
    _jobs[job_id]["status"] = "running"
    job_output_dir = OUTPUT_DIR / job_id
    job_output_dir.mkdir(parents=True, exist_ok=True)

    try:
        # Executa pipeline em thread separada (não bloqueia o event loop)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: run_pipeline(
                input_paths=input_paths,
                company_name=company_name,
                output_formats=output_formats,
                output_dir=job_output_dir,
                base_name=f"cim_{job_id[:8]}",
                llm_strategy=strategy,
                use_cache=use_cache,
                skip_financial_validation=skip_validation,
            ),
        )

        if "error" in result:
            raise RuntimeError(result["error"])

        _jobs[job_id].update(
            {
                "status": "done",
                "company_name": result.get("company_name", company_name),
                "duration_seconds": result["duration_seconds"],
                "output_files": {
                    fmt: str(path)
                    for fmt, path in result["exported_files"].items()
                },
                "warnings": result["report"].warnings,
            }
        )
        logger.info(f"Job {job_id[:8]} concluído em {result['duration_seconds']:.1f}s")

    except Exception as e:
        logger.error(f"Job {job_id[:8]} falhou: {e}")
        _jobs[job_id].update({"status": "error", "error": str(e)})

    finally:
        # Limpa arquivos de upload temporários
        try:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


# ── Execução direta ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.server:app", host="0.0.0.0", port=8000, reload=True)
