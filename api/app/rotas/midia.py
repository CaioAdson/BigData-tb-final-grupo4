"""Imagens extraidas das questoes (midia): servidas a partir de /data/midia-<ano>/."""
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(prefix="/api/midia", tags=["Mídia"])
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "/data")).resolve()


@router.get("/{ano}/{nome_arquivo}", summary="Imagem extraída de uma questão",
            response_class=FileResponse)
async def buscar_midia(ano: int, nome_arquivo: str):
    pasta = (MEDIA_ROOT / f"midia-{ano}").resolve()
    arquivo = (pasta / nome_arquivo).resolve()
    # impede path traversal: o arquivo precisa estar dentro da pasta do ano
    if pasta not in arquivo.parents or not arquivo.is_file():
        raise HTTPException(status_code=404, detail="Mídia não encontrada")
    return FileResponse(arquivo)