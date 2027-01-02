import os
from pathlib import Path

import markdown as markdown_lib
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from app.accounts import AccountError, create_account
from app.backup import (
    BackupAuthError,
    BackupError,
    backup_account_secrets,
    nuke_backup_secrets,
    retrieve_backup_secret,
)
from app.master_key import (
    MasterKeyError,
    create_master_key,
    master_key_path,
    verify_master_key,
)
from app.nuke import NukeError, nuke_account
from app.password import password_strength_message
from app.secrets import SecretAuthError, SecretError, retrieve_secret, store_secret

VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"

app = FastAPI(title="Keychest API")


class SetupRequest(BaseModel):
    master_password: str = Field(min_length=1)


class AccountRequest(BaseModel):
    master_password: str = Field(min_length=1)


class SecretRequest(BaseModel):
    access_key_id: str = Field(min_length=1)
    access_key_secret: str = Field(min_length=1)
    name: str = Field(min_length=1)
    secret: str = Field(min_length=1)


class SecretRetrieveRequest(BaseModel):
    access_key_id: str = Field(min_length=1)
    access_key_secret: str = Field(min_length=1)
    name: str = Field(min_length=1)


class BackupRequest(BaseModel):
    master_password: str = Field(min_length=1)
    access_key_id: str = Field(min_length=1)
    access_key_secret: str = Field(min_length=1)


class BackupRetrieveRequest(BaseModel):
    master_password: str = Field(min_length=1)
    name: str = Field(min_length=1)
    access_key_id: str | None = None


class NukeRequest(BaseModel):
    master_password: str = Field(min_length=1)
    access_key_id: str = Field(min_length=1)


class BackupNukeRequest(BaseModel):
    master_password: str = Field(min_length=1)
    access_key_id: str = Field(min_length=1)


def read_version() -> str:
    return VERSION_FILE.read_text(encoding="utf-8").strip()


def readme_path() -> Path:
    override = os.environ.get("KEYCHEST_README_FILE")
    if override:
        return Path(override)
    candidates = (
        VERSION_FILE.parent / "docs" / "API.md",
        VERSION_FILE.parent.parent / "docs" / "API.md",
    )
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def read_readme() -> str:
    path = readme_path()
    if not path.is_file():
        raise HTTPException(status_code=500, detail="docs/API.md not found")
    return path.read_text(encoding="utf-8")


def render_readme_html(markdown_text: str) -> str:
    body = markdown_lib.markdown(
        markdown_text,
        extensions=["fenced_code", "tables", "sane_lists"],
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Keychest API client guide</title>
  <style>
    body {{
      font-family: sans-serif;
      line-height: 1.5;
      max-width: 52rem;
      margin: 2rem auto;
      padding: 0 1rem;
    }}
    pre {{
      overflow-x: auto;
      background: #f4f4f4;
      padding: 0.75rem;
    }}
    code {{
      font-family: ui-monospace, monospace;
    }}
    table {{
      border-collapse: collapse;
    }}
    th, td {{
      border: 1px solid #ccc;
      padding: 0.35rem 0.6rem;
      text-align: left;
    }}
  </style>
</head>
<body>
{body}
</body>
</html>
"""


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": read_version()}


@app.get("/readme", response_class=PlainTextResponse)
def readme() -> str:
    return read_readme()


@app.get("/readme.html", response_class=HTMLResponse)
def readme_html() -> str:
    return render_readme_html(read_readme())


@app.post("/setup")
def setup(payload: SetupRequest, response: Response) -> dict[str, str]:
    path = master_key_path()

    if not path.exists():
        strength_error = password_strength_message(payload.master_password)
        if strength_error:
            raise HTTPException(status_code=400, detail=strength_error)
        try:
            create_master_key(path, payload.master_password)
        except MasterKeyError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        response.status_code = 201
        return {"status": "created"}

    try:
        authorized = verify_master_key(path, payload.master_password)
    except MasterKeyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if authorized:
        return {"status": "authorized"}

    raise HTTPException(status_code=401, detail="unauthorized")


def require_master_password(master_password: str) -> None:
    path = master_key_path()
    if not path.is_file():
        raise HTTPException(status_code=400, detail="master key is not set up")

    try:
        authorized = verify_master_key(path, master_password)
    except MasterKeyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not authorized:
        raise HTTPException(status_code=401, detail="unauthorized")


@app.post("/account")
def create_account_endpoint(
    payload: AccountRequest, response: Response
) -> dict[str, str]:
    require_master_password(payload.master_password)
    try:
        credentials = create_account()
    except AccountError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    response.status_code = 201
    return credentials


@app.post("/secret")
def store_secret_endpoint(payload: SecretRequest, response: Response) -> dict[str, str]:
    try:
        _, created = store_secret(
            payload.access_key_id,
            payload.access_key_secret,
            payload.name,
            payload.secret,
        )
    except SecretAuthError as exc:
        raise HTTPException(status_code=401, detail="unauthorized") from exc
    except SecretError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response.status_code = 201 if created else 200
    return {"status": "created" if created else "updated", "name": payload.name}


@app.post("/secret/get")
def retrieve_secret_endpoint(payload: SecretRetrieveRequest) -> dict[str, str]:
    try:
        value = retrieve_secret(
            payload.access_key_id,
            payload.access_key_secret,
            payload.name,
        )
    except SecretAuthError as exc:
        raise HTTPException(status_code=401, detail="unauthorized") from exc
    except SecretError as exc:
        if str(exc) == "secret not found":
            raise HTTPException(status_code=404, detail="secret not found") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"secret": value}


@app.post("/backup")
def backup_secrets_endpoint(payload: BackupRequest) -> dict[str, str | int | list[str]]:
    require_master_password(payload.master_password)
    try:
        names = backup_account_secrets(
            payload.master_password,
            payload.access_key_id,
            payload.access_key_secret,
        )
    except SecretAuthError as exc:
        raise HTTPException(status_code=401, detail="unauthorized") from exc
    except (SecretError, BackupError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "backed_up",
        "access_key_id": payload.access_key_id,
        "count": len(names),
        "names": names,
    }


@app.post("/backup/get")
def retrieve_backup_secret_endpoint(payload: BackupRetrieveRequest) -> dict[str, str]:
    require_master_password(payload.master_password)
    try:
        return retrieve_backup_secret(
            payload.master_password,
            payload.name,
            payload.access_key_id,
        )
    except BackupAuthError as exc:
        raise HTTPException(status_code=401, detail="unauthorized") from exc
    except (SecretError, BackupError) as exc:
        if str(exc) == "backup secret not found":
            raise HTTPException(
                status_code=404, detail="backup secret not found"
            ) from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/nuke")
def nuke_account_endpoint(payload: NukeRequest) -> dict[str, str | int]:
    require_master_password(payload.master_password)
    try:
        return nuke_account(payload.access_key_id)
    except NukeError as exc:
        if str(exc) == "account not found":
            raise HTTPException(status_code=404, detail="account not found") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/backup-nuke")
def nuke_backup_endpoint(payload: BackupNukeRequest) -> dict[str, str | int]:
    require_master_password(payload.master_password)
    try:
        return nuke_backup_secrets(payload.access_key_id)
    except BackupError as exc:
        if str(exc) == "backup not found":
            raise HTTPException(status_code=404, detail="backup not found") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc
