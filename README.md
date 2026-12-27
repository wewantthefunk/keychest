# Keychest API client guide

This file is the contract for applications that call the Keychest HTTP API. Use it to generate clients, wrappers, CI jobs, and service integrations. Human CLI and operator notes live in `README.operator.md`.

Keychest is a self-hosted secret store. The API runs in Docker. Clients talk JSON over HTTP. There are no cookies, bearer tokens, or API keys in headers. Credentials go in the JSON body.

## How an agent should use this file

1. Read **Base URL**, **Protocol**, and **Auth model** before writing any request.
2. Follow **Call order** for first-time setup. Do not invent extra endpoints.
3. Copy field names exactly. Every mutating or secret-reading call is `POST` with a JSON body, including reads.
4. Treat `access_key_secret`, `master_password`, and returned `secret` values as credentials. Persist them only in the caller's secret store. Never log them.
5. Branch on HTTP status first, then parse JSON. Success bodies and error bodies have different shapes.
6. Confirm the live contract with `GET /health`, `GET /version`, `GET /readme`, `GET /readme.html`, and `GET /openapi.json` before generating a client.

## Start the API

From the repository root:

```bash
cp .env.example .env
docker compose up -d --build
```

The container always listens on port `8080`. The host port is `KEYCHEST_API_PORT` in the project `.env`. The sample default is `8080`. This checkout currently publishes `8281`.

```bash
curl -s "http://127.0.0.1:${KEYCHEST_API_PORT:-8080}/health"
curl -s "http://127.0.0.1:${KEYCHEST_API_PORT:-8080}/version"
```

Expected:

```json
{"status":"ok"}
{"version":"0.1.1"}
```

Persistent state is on the host under `./data`, mounted at `/data` in the API container:

| Path | Meaning |
| --- | --- |
| `data/master.key` | Master-password check value. Created by the first successful `/setup`. |
| `data/accounts/<access_key_id>.json` | Account record. Stores a hash, not the access key secret. |
| `data/accounts/<access_key_id>/<name>.secret` | Live secret, encrypted with the account credentials. |
| `data/backups/master/<access_key_id>/<name>.secret` | Backup secret, encrypted with the master password. |

## Base URL

| Caller | Base URL |
| --- | --- |
| Process on the API host | `http://127.0.0.1:<KEYCHEST_API_PORT>` |
| Process in another container on the same machine | `http://host.docker.internal:<KEYCHEST_API_PORT>` |
| Default sample port | `8080` |
| This checkout | `8281` |

Do not hard-code `8080` if the project `.env` sets another port. Inside a container, `localhost` is that container, not the API host.

Machine-readable schema:

- `GET /openapi.json`
- `GET /docs`

## Protocol

- Request bodies are JSON objects.
- Send `Content-Type: application/json`.
- Send `Accept: application/json`.
- Success responses are JSON objects, except `GET /readme`, which returns the Markdown text of this file, and `GET /readme.html`, which returns the HTML rendering of this file.
- Application errors are JSON objects of the form `{"detail":"<message>"}`.
- FastAPI request-validation failures use HTTP `422` and a `detail` array, not a string.
- There is no pagination, filtering, or list-secrets endpoint.
- There is no update-in-place endpoint other than storing the same secret name again.
- Reads that need credentials use `POST`, not `GET` or query parameters.

Minimal request:

```bash
curl -s -X POST "$BASE_URL/secret/get" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{
    "access_key_id":"...",
    "access_key_secret":"...",
    "name":"db-password"
  }'
```

## Auth model

Two credential pairs exist. They are not interchangeable.

| Credential | Used for | Notes |
| --- | --- | --- |
| `master_password` | Setup, account creation, backup, backup read, nuke, backup-nuke | Checked against `master.key`. Never stored in plaintext. |
| `access_key_id` + `access_key_secret` | Store and retrieve live secrets; also required to create a backup | Secret is returned once by `/account` and is not stored in plaintext. |

Rules for generated clients:

- `/secret` and `/secret/get` need account credentials only. They do not take the master password.
- `/backup` needs the master password **and** account credentials.
- `/backup/get`, `/nuke`, and `/backup-nuke` need the master password and `access_key_id`. They do not take `access_key_secret`.
- After `/nuke`, live secrets are gone, but master-encrypted backups remain until `/backup-nuke`.
- Compromising `access_key_secret` does not decrypt backups. Recover those with `/backup/get` and the master password.
- A wrong master password or wrong account secret returns HTTP `401` with `{"detail":"unauthorized"}`.

## Field constraints

| Field | Constraint |
| --- | --- |
| `master_password` | Non-empty string. On first `/setup` only, it must also pass the strength rules below. |
| `access_key_id` | Server-generated. Clients must send the exact value returned by `/account`. Pattern used by the server: `^[A-Za-z0-9_-]{1,128}$`. |
| `access_key_secret` | Server-generated. Clients must send the exact value returned by `/account`. |
| `name` | Secret name. `^[A-Za-z0-9._-]{1,128}$`. |
| `secret` | Non-empty string. Stored encrypted. Returned in plaintext by `/secret/get` and `/backup/get`. |

First-time master password strength, enforced only when `master.key` does not exist:

- at least 14 characters
- at least 3 uppercase letters
- at least 3 lowercase letters
- at least 3 numbers
- at least 3 special symbols from `!@#$%^&*()-_=+,.<>?/[]{};:`
- quotes and backslash do not count as special symbols

A weak first password returns HTTP `400` and does not create `master.key`. Later `/setup` calls only check that the password matches the existing master key.

## Call order

Typical application bootstrap:

1. `GET /health` to confirm the API is reachable.
2. `POST /setup` with the master password.
   - `201 {"status":"created"}` means this call initialized the store.
   - `200 {"status":"authorized"}` means the store already existed and the password matched.
3. `POST /account` with the master password. Save both returned values immediately. The secret cannot be retrieved later.
4. `POST /secret` to store values under that account.
5. `POST /secret/get` to read them back with the account credentials.

Optional recovery path:

1. `POST /backup` while the account credentials still work.
2. If the account credentials are later compromised, `POST /nuke`.
3. Recover values with `POST /backup/get` and the master password.
4. Delete leftover backups with `POST /backup-nuke` only when they are no longer needed.

## Endpoint catalog

All paths below are relative to the base URL.

### `GET /health`

No body. No credentials.

Success `200`:

```json
{"status":"ok"}
```

Use this as the basic reachability check from applications, probes, and CI. It does not require `/setup` or a master password.

### `GET /version`

No body.

Success `200`:

```json
{"version":"0.1.1"}
```

Use this as a compatibility check. The current API version is `0.1.1`.

### `GET /readme`

No body. No credentials.

Success `200` returns this file as Markdown text, not JSON.

Use this when an application or coding agent needs the live API client contract from the running service.

### `GET /readme.html`

No body. No credentials.

Success `200` returns this file rendered as HTML.

Use this to read the API client contract in a browser.

### `POST /setup`

Create the master key, or verify an existing one.

Request:

```json
{"master_password":"AAAbbb111!!!xx"}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `201` | `{"status":"created"}` | `master.key` did not exist and was created. |
| `200` | `{"status":"authorized"}` | `master.key` existed and the password matched. The file is not rewritten. |
| `400` | `{"detail":"password must contain ..."}` | First-time password failed the strength rules. |
| `401` | `{"detail":"unauthorized"}` | `master.key` exists and the password is wrong. |
| `422` | validation error | `master_password` missing or empty. |
| `500` | `{"detail":"..."}` | Master key file could not be created or read. |

Client rule: treat both `200` and `201` as success. Do not call `/setup` on every secret read.

### `POST /account`

Create an account. Requires a working master password.

Request:

```json
{"master_password":"AAAbbb111!!!xx"}
```

Success `201`:

```json
{
  "access_key_id":"...",
  "access_key_secret":"..."
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `201` | credentials object | Account created. Persist both fields now. |
| `400` | `{"detail":"master key is not set up"}` | Call `/setup` first. |
| `401` | `{"detail":"unauthorized"}` | Wrong master password. |
| `422` | validation error | Missing or empty `master_password`. |
| `500` | `{"detail":"..."}` | Account could not be allocated or stored. |

Client rule: `access_key_secret` is shown once. If the caller loses it, the live secrets for that account cannot be read with `/secret/get`. Recovery then depends on an earlier `/backup`.

### `POST /secret`

Store or replace one live secret.

Request:

```json
{
  "access_key_id":"...",
  "access_key_secret":"...",
  "name":"db-password",
  "secret":"super-secret-value"
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `201` | `{"status":"created","name":"db-password"}` | New name stored. |
| `200` | `{"status":"updated","name":"db-password"}` | Existing name replaced. |
| `400` | `{"detail":"secret name must be 1-128 characters of letters, numbers, '.', '_' or '-'"}` | Invalid `name`. |
| `401` | `{"detail":"unauthorized"}` | Unknown account, bad secret, or invalid access key id. |
| `422` | validation error | Missing or empty required field. |

Client rule: storing the same `name` again is an upsert. There is no separate update endpoint.

### `POST /secret/get`

Return one live secret.

Request:

```json
{
  "access_key_id":"...",
  "access_key_secret":"...",
  "name":"db-password"
}
```

Success `200`:

```json
{"secret":"super-secret-value"}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `200` | `{"secret":"..."}` | Decrypted value. |
| `400` | `{"detail":"..."}` | Invalid name or unreadable secret file. |
| `401` | `{"detail":"unauthorized"}` | Bad account credentials. |
| `404` | `{"detail":"secret not found"}` | Account authenticated, but that name is not stored. |
| `422` | validation error | Missing or empty required field. |

Client rule: a `404` means the credentials worked and the name is absent. A `401` means the credentials failed. Do not treat those the same.

### `POST /backup`

Re-encrypt every live secret under an account with the master password.

Request:

```json
{
  "master_password":"AAAbbb111!!!xx",
  "access_key_id":"...",
  "access_key_secret":"..."
}
```

Success `200`:

```json
{
  "status":"backed_up",
  "access_key_id":"...",
  "count":1,
  "names":["db-password"]
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `200` | backup summary | Backup written. `count` may be `0` if the account has no secrets. The response does not include secret values. |
| `400` | `{"detail":"master key is not set up"}` or another message | Master key missing, or a stored secret could not be backed up. |
| `401` | `{"detail":"unauthorized"}` | Wrong master password or wrong account credentials. |
| `422` | validation error | Missing or empty required field. |

Client rule: backups are namespaced by `access_key_id`. Two accounts can back up the same secret name without overwriting each other. Re-running `/backup` replaces that account's backup files for the names that currently exist.

### `POST /backup/get`

Decrypt one backup secret with the master password.

Request, unique name:

```json
{
  "master_password":"AAAbbb111!!!xx",
  "name":"db-password"
}
```

Request, when more than one account backed up the same name:

```json
{
  "master_password":"AAAbbb111!!!xx",
  "name":"db-password",
  "access_key_id":"..."
}
```

Success `200`:

```json
{
  "name":"db-password",
  "access_key_id":"...",
  "secret":"super-secret-value"
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `200` | name, access key id, and secret | Decrypted backup value. |
| `400` | `{"detail":"master key is not set up"}` | Call `/setup` first. |
| `400` | `{"detail":"multiple backup secrets share this name; provide access_key_id"}` | Name is ambiguous. Retry with `access_key_id`. |
| `400` | `{"detail":"secret name must be ..."}` | Invalid `name`. |
| `401` | `{"detail":"unauthorized"}` | Wrong master password. |
| `404` | `{"detail":"backup secret not found"}` | No matching backup file. |
| `422` | validation error | Missing or empty required field. |

Client rule: omit `access_key_id` only when the name is unique across backups. After `/nuke`, this endpoint still works if the backup files remain. It does not need the live account or `access_key_secret`.

### `POST /nuke`

Delete an account and its live secrets. Leave backups in place.

Request:

```json
{
  "master_password":"AAAbbb111!!!xx",
  "access_key_id":"..."
}
```

Success `200`:

```json
{
  "status":"nuked",
  "access_key_id":"...",
  "secrets":1
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `200` | nuke summary | Account record and live secrets deleted. `secrets` is the number of live secret files removed. |
| `400` | `{"detail":"master key is not set up"}` | Call `/setup` first. |
| `400` | `{"detail":"invalid access key id"}` | `access_key_id` failed validation. |
| `401` | `{"detail":"unauthorized"}` | Wrong master password. Nothing is deleted. |
| `404` | `{"detail":"account not found"}` | No account record and no live secrets directory. Leftover backups alone do not count as an account. |
| `422` | validation error | Missing or empty required field. |

Client rule: this is destructive. Do not call it in health checks or sample code against a real store. After success, `/secret/get` for that account fails, and `/backup/get` can still recover backed-up values.

### `POST /backup-nuke`

Delete backup files for one access key id. Leave the live account and live secrets in place.

Request:

```json
{
  "master_password":"AAAbbb111!!!xx",
  "access_key_id":"..."
}
```

Success `200`:

```json
{
  "status":"backup_nuked",
  "access_key_id":"...",
  "backups":1
}
```

| Status | Body | Meaning |
| --- | --- | --- |
| `200` | backup-nuke summary | `data/backups/master/<access_key_id>/` deleted. `backups` is the number of backup secret files removed. |
| `400` | `{"detail":"master key is not set up"}` | Call `/setup` first. |
| `400` | `{"detail":"invalid access key id"}` | `access_key_id` failed validation. |
| `401` | `{"detail":"unauthorized"}` | Wrong master password. Nothing is deleted. |
| `404` | `{"detail":"backup not found"}` | No backup directory for that access key id. |
| `422` | validation error | Missing or empty required field. |

Client rule: this still works after `/nuke`, because it does not need the live account. It is destructive. Do not use it as a cleanup step unless the caller intends to discard the backups.

## Status handling for generated clients

Use this decision table in every client:

| Status | Client action |
| --- | --- |
| `200` or `201` | Parse the documented success body. `/setup` and `/secret` use both codes. |
| `400` | Show or return `detail`. Usually setup, validation, or ambiguous backup name. |
| `401` | Credentials failed. Do not retry with the same secret material in logs. |
| `404` | The authenticated target name or account was not found. |
| `422` | The request JSON did not match the schema. Fix the client. |
| `500` | Server-side storage or crypto failure. Do not assume the write succeeded. |
| connection error | API is down, wrong host, or wrong port. Check `KEYCHEST_API_PORT` and `/health`. |

## Suggested client interface

A generated library can expose these operations and nothing else:

```text
health() -> {status}                                 # ok
version() -> {version}
readme() -> markdown text
readme_html() -> HTML text
setup(master_password) -> {status}                  # created | authorized
create_account(master_password) -> {access_key_id, access_key_secret}
put_secret(access_key_id, access_key_secret, name, secret) -> {status, name}
get_secret(access_key_id, access_key_secret, name) -> {secret}
backup(master_password, access_key_id, access_key_secret) -> {status, access_key_id, count, names}
get_backup(master_password, name, access_key_id?) -> {name, access_key_id, secret}
nuke(master_password, access_key_id) -> {status, access_key_id, secrets}
backup_nuke(master_password, access_key_id) -> {status, access_key_id, backups}
```

Implementation requirements:

- One shared HTTP helper that posts JSON and returns `(status_code, body)`.
- Configurable `base_url`. Default from environment, for example `KEYCHEST_API_URL`.
- Timeouts. Backup and decrypt can take longer than a version check because they derive keys with PBKDF2.
- No automatic retry of `401`, `404`, `/nuke`, or `/backup-nuke`.
- No printing of passwords, access secrets, or retrieved secret values unless the caller asked for that output.
- Map `401` to an unauthorized error, `404` to a not-found error, and other non-success statuses to a request error that includes `detail`.

## Example application flow

```bash
BASE_URL=http://127.0.0.1:8281
MASTER='AAAbbb111!!!xx'

curl -s "$BASE_URL/health"
curl -s "$BASE_URL/version"

curl -s -X POST "$BASE_URL/setup" \
  -H "Content-Type: application/json" \
  -d "{\"master_password\":\"$MASTER\"}"

# Save access_key_id and access_key_secret from this response.
curl -s -X POST "$BASE_URL/account" \
  -H "Content-Type: application/json" \
  -d "{\"master_password\":\"$MASTER\"}"

curl -s -X POST "$BASE_URL/secret" \
  -H "Content-Type: application/json" \
  -d '{
    "access_key_id":"...",
    "access_key_secret":"...",
    "name":"db-password",
    "secret":"super-secret-value"
  }'

curl -s -X POST "$BASE_URL/secret/get" \
  -H "Content-Type: application/json" \
  -d '{
    "access_key_id":"...",
    "access_key_secret":"...",
    "name":"db-password"
  }'
```

Replace `8281` with the host port from the project `.env`.

## What not to generate

- Do not add `Authorization` headers. The API does not read them.
- Do not send secrets in query strings or URL paths.
- Do not use `GET /secret/get` or `GET /backup/get`. Those paths are `POST` only.
- Do not assume `/account` can be called before `/setup`.
- Do not assume `access_key_secret` can be fetched again.
- Do not delete backups as part of `/nuke` recovery. Recovery is `/backup/get`.
- Do not invent list, rotate, or rename endpoints. They do not exist in API `0.1.1`.
- Do not point a containerized client at `http://localhost:<port>` unless the API shares that container's network namespace.

## Source of truth

If this file and the running service disagree, trust the service:

1. `GET /health`
2. `GET /version`
3. `GET /readme`
4. `GET /readme.html`
5. `GET /openapi.json`
6. `api/app/main.py`

Operator setup, CLI commands, and local config are documented in `README.operator.md`.
