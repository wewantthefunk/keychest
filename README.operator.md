# Keychest

Self-hosted key storage and retrieval. The API runs in Docker. The `keychest` CLI also runs in Docker and is invoked from the host as `keychest`.

API client contract for applications and coding agents: [`docs/API.md`](docs/API.md).

## Quick start

From a fresh clone, run the API setup script:

```bash
./setup.sh
```

That copies `.env.example` to `.env` if needed, creates `~/.keychest` if needed, copies `examples/keychest.env` to `~/.keychest/.env` if needed, runs `make build` and `make api-up`, then creates the master password with `/setup` if `data/master.key` does not exist. Save the generated password; it is printed once. The copied CLI config uses the same port as `KEYCHEST_API_PORT`.

The same steps can be run by hand. Copy the API port file, then start the API:

```bash
cp .env.example .env
docker compose up -d --build
```

`KEYCHEST_API_PORT` in the project `.env` is the host port published by the API container. The default is `8080`. If you change it, use the same port in the CLI `api_url`.

Build the CLI image:

```bash
docker build -t keychest-cli:latest ./cli
```

Create a local config file (outside the container) and put the host wrapper on your `PATH`:

```bash
mkdir -p ~/.keychest
cp examples/keychest.env ~/.keychest/.env
export PATH="$PWD/bin:$PATH"
```

Show help:

```bash
keychest --help
keychest help
keychest --h
keychest -h
```

The same four help options work on every subcommand:

```bash
keychest setup --help
keychest setup help
keychest setup --h
keychest setup -h
```

Check versions:

```bash
keychest version
```

Use another profile:

```bash
keychest --profile staging version
```

## Config file

The CLI reads `~/.keychest/.env` by default. That file stays on the host and is mounted into the CLI container at `/etc/keychest/.env`.

Profiles use the same header style as AWS credentials:

```ini
[default]
api_url = http://host.docker.internal:8080

[staging]
api_url = http://host.docker.internal:8080
```

`host.docker.internal` is required when the API is published on the host and the CLI runs in Docker. Inside the CLI container, `localhost` is the container itself. The port in `api_url` must match `KEYCHEST_API_PORT`.

Override the config path with `KEYCHEST_CONFIG`. Override the active profile with `--profile` or `KEYCHEST_PROFILE`.

## Master key setup

The API stores `data/master.key` on the host and mounts `./data` into the container at `/data`. The file holds an encrypted check value, not the master password.

Create the master key, or unlock with an existing one:

```bash
keychest setup 'change-me'
keychest setup generate
```

`keychest setup generate` creates a strong password, uses it for initial setup, and prints the generated password.

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/setup" \
  -H "Content-Type: application/json" \
  -d '{"master_password":"change-me"}'
```

- If `master.key` does not exist, `/setup` creates it and returns HTTP 201 with `{"status":"created"}`.
- Initial creation requires a strong password: at least 14 characters, with at least 3 uppercase letters, 3 lowercase letters, 3 numbers, and 3 special symbols from `!@#$%^&*()-_=+,.<>?/[]{};:`. A weak password returns HTTP 400 and does not create `master.key`.
- If `master.key` exists and the password is correct, `/setup` leaves the file unchanged and returns HTTP 200 with `{"status":"authorized"}`.
- If the password is wrong, `/setup` returns HTTP 401.
- `keychest setup <password>` prints `created` or `authorized` on success, and `unauthorized` on failure.
- `keychest setup generate` prints `created` and then the generated master password.

## Create an account

After the master key is set up, create an account with the master password:

```bash
keychest account 'change-me'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/account" \
  -H "Content-Type: application/json" \
  -d '{"master_password":"change-me"}'
```

A successful call returns HTTP 201 with a random `access_key_id` and `access_key_secret`. The access key id is the salt for later encryption, and the access key secret is the password used with that salt. The secret is returned once and is not stored in plaintext. Account records live in `data/accounts/`.

- If the master password is wrong, `/account` returns HTTP 401.
- If `master.key` does not exist, `/account` returns HTTP 400.
- `keychest account <password>` prints the access key id and secret on success.

## Store a secret

Store an encrypted secret under an account:

```bash
keychest secret '<access_key_id>' '<access_key_secret>' 'db-password' 'super-secret-value'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/secret" \
  -H "Content-Type: application/json" \
  -d '{
    "access_key_id":"...",
    "access_key_secret":"...",
    "name":"db-password",
    "secret":"super-secret-value"
  }'
```

The API checks the access key id and secret, encrypts the secret with a key derived from those credentials, and writes `data/accounts/<access_key_id>/<name>.secret`. The stored file does not contain the plaintext secret.

- A new secret returns HTTP 201 with `{"status":"created","name":"..."}`.
- Storing the same name again replaces the file and returns HTTP 200 with `{"status":"updated","name":"..."}`.
- Invalid credentials return HTTP 401.
- Secret names may use letters, numbers, `.`, `_`, and `-`.
- `keychest secret <access_key_id> <access_key_secret> <name> <secret>` prints `created` or `updated` on success.

## Return a secret

Retrieve a stored secret:

```bash
keychest get '<access_key_id>' '<access_key_secret>' 'db-password'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/secret/get" \
  -H "Content-Type: application/json" \
  -d '{
    "access_key_id":"...",
    "access_key_secret":"...",
    "name":"db-password"
  }'
```

- Valid credentials return HTTP 200 with `{"secret":"..."}`.
- Invalid credentials return HTTP 401 with `{"detail":"unauthorized"}`.
- A missing secret name returns HTTP 404.
- `keychest get <access_key_id> <access_key_secret> <name>` prints the secret value on success, or `unauthorized` on failure.

## Back up account secrets

Back up every secret under an account with the master password:

```bash
keychest backup '<master_password>' '<access_key_id>' '<access_key_secret>'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/backup" \
  -H "Content-Type: application/json" \
  -d '{
    "master_password":"...",
    "access_key_id":"...",
    "access_key_secret":"..."
  }'
```

The API checks the master password and the account credentials, decrypts each secret with the access key, and writes a new master-encrypted file at `data/backups/master/<access_key_id>/<name>.secret`. Secrets from different accounts can share a name without overwriting each other.

- Success returns HTTP 200 with the backed-up secret names and count.
- A wrong master password or access secret returns HTTP 401.
- `keychest backup <master_password> <access_key_id> <access_key_secret>` prints `backed_up`, the count, and the secret names on success.

## Decrypt a backup secret

Decrypt a backed-up secret with the master password:

```bash
keychest backup-get '<master_password>' 'db-password'
keychest backup-get '<master_password>' 'db-password' '<access_key_id>'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/backup/get" \
  -H "Content-Type: application/json" \
  -d '{
    "master_password":"...",
    "name":"db-password"
  }'
```

If more than one account backed up the same secret name, also pass `access_key_id`.

- Valid master password returns HTTP 200 with the decrypted secret.
- A wrong master password returns HTTP 401.
- A missing backup returns HTTP 404.
- `keychest backup-get <master_password> <name> [access_key_id]` prints the decrypted secret on success.

## Nuke an account

If an access key id and secret are compromised, delete the account and its live encrypted secrets with the master password:

```bash
keychest nuke '<master_password>' '<access_key_id>'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/nuke" \
  -H "Content-Type: application/json" \
  -d '{
    "master_password":"...",
    "access_key_id":"..."
  }'
```

`/nuke` checks the master password, then deletes the account record and the encrypted secrets under `data/accounts/<access_key_id>/`. Backup files under `data/backups/master/<access_key_id>/` are left in place because they are encrypted with the master password. The access key secret is not required.

- Success returns HTTP 200 with `{"status":"nuked","access_key_id":"...","secrets":N}`.
- A wrong master password returns HTTP 401.
- A missing account returns HTTP 404.
- If `master.key` does not exist, `/nuke` returns HTTP 400.
- `keychest nuke <master_password> <access_key_id>` prints `nuked` and the deleted secret count on success, or `unauthorized` on failure.

## Nuke backup secrets

Delete the master-encrypted backup files for an access key id:

```bash
keychest backup-nuke '<master_password>' '<access_key_id>'
```

The same call is available directly:

```bash
curl -s -X POST "http://127.0.0.1:8281/backup-nuke" \
  -H "Content-Type: application/json" \
  -d '{
    "master_password":"...",
    "access_key_id":"..."
  }'
```

`/backup-nuke` checks the master password, then deletes `data/backups/master/<access_key_id>/`. Live account records and secrets are left in place. The access key secret is not required, so this still works after `/nuke`.

- Success returns HTTP 200 with `{"status":"backup_nuked","access_key_id":"...","backups":N}`.
- A wrong master password returns HTTP 401.
- A missing backup directory returns HTTP 404.
- If `master.key` does not exist, `/backup-nuke` returns HTTP 400.
- `keychest backup-nuke <master_password> <access_key_id>` prints `backup_nuked` and the deleted backup count on success, or `unauthorized` on failure.

## Layout

- `api/` — FastAPI service
- `cli/` — `keychest` CLI
- `bin/keychest` — host wrapper that runs the CLI container
- `examples/keychest.env` — sample CLI profile config
- `.env.example` — sample API host port config
- `data/master.key` — encrypted master-key check value, created by `/setup`
- `data/accounts/` — account records keyed by access key id
- `data/accounts/<access_key_id>/<name>.secret` — encrypted stored secrets
- `data/backups/master/<access_key_id>/<name>.secret` — master-encrypted account backups
