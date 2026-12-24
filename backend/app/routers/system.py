import sys

from fastapi import APIRouter, Body, HTTPException

from app.core import config, guard, runtime, window_flags
from app.services import window_store

router = APIRouter(tags=["system"])
CLAIMED = "The window key of this engine run was already given to a window. Use that window, or restart FormMark and open the address it prints."


@router.post("/window/key")
def window_key() -> dict:
    key = guard.page_token()
    if key is None:
        raise HTTPException(status_code=409, detail=CLAIMED)
    return {"key": key, "header": guard.HEADER}


@router.get("/window/flags")
def flags() -> dict:
    return window_flags.read()


@router.put("/window/flags")
def set_flags(body: dict = Body(...)) -> dict:
    return window_flags.write(body)


@router.put("/window/store")
def keep_store(entries: dict = Body(..., embed=True)) -> dict:
    try:
        return {"kept": window_store.write(config.data_dir(), entries)}
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc))


@router.get("/health")
def health() -> dict:
    return {"ok": True, "app": config.APP_ID, "version": config.VERSION, "started": int(runtime.STARTED), "restart": runtime.code_changed(), "data": config.data_mark()}


@router.get("/capabilities")
def capabilities() -> dict:
    return {
        "version": config.VERSION,
        "platform": sys.platform,
        "dataDir": str(config.data_dir()),
        "dataDirSource": config.data_dir_source(),
        "desktop": config.is_desktop(),
    }
