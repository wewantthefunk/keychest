# Keychest

Keychest stores passwords, API keys and other secrets on a computer you control. It has an HTTP API for programs and a `keychest` command for people. Both run in Docker.

- **Accounts.** Each account has its own access key and its own secrets.
- **Secrets.** Store, replace and read a secret by name.
- **Backups.** Copy an account's secrets into a second set, encrypted with the master password.
- **Recovery.** If an access key leaks, delete the account and its live secrets, then read the values from the backup.

## Why I built it

I wanted somewhere to store private keys and still be able to get at them. It was mostly a "can I do this?" project: I wanted to see what it would look like.

## Quick start

You need Docker with Compose, `make`, `curl` and Python 3.

```bash
git clone https://github.com/wewantthefunk/keychest.git
cd keychest
./setup.sh
export PATH="$PWD/bin:$PATH"
```

`setup.sh` builds the images, starts the API on port 8080, and creates `~/.keychest/.env` for the command. It then creates a master password and prints it once, so save it. To use another port, copy `.env.example` to `.env` and change `KEYCHEST_API_PORT` before running it.

Create an account, then store and read a secret:

```bash
keychest account '<master_password>'
keychest secret '<access_key_id>' '<access_key_secret>' db-password 'example-value'
keychest get '<access_key_id>' '<access_key_secret>' db-password
```

The first command prints the access key ID and secret that the others need. The access key secret is also shown only once.

## How secrets are protected

- **Live secrets** are encrypted with a key derived from the account's access key secret, using the access key ID as the salt.
- **Backups** are encrypted with a key derived from the master password and a random salt.
- Both keys are derived with PBKDF2-HMAC-SHA256 at 600,000 iterations. Encryption uses [Fernet](https://cryptography.io/en/latest/fernet/) from Python's `cryptography` package, which also detects changes to the encrypted data.
- **The master password is not stored.** `data/master.key` holds a salt and a short encrypted value used to check it.
- **The access key secret is not stored.** It is 32 random bytes, and the account file holds only a SHA-256 hash of it with the access key ID.
- Files holding accounts, secrets and the master key check are readable and writable only by their owner.

The code is in [`master_key.py`](api/app/master_key.py), [`accounts.py`](api/app/accounts.py), [`secrets.py`](api/app/secrets.py) and [`backup.py`](api/app/backup.py).

## Limits

- **It has not had an independent security review.**
- **No HTTPS.** Passwords and secrets travel in plain HTTP requests, and Docker publishes the port on every network interface. Use it on a trusted machine or network, or put an HTTPS proxy in front.
- **Run setup first.** Until a master password exists, anyone who can reach the API can set one.
- **The command takes secrets as arguments,** so they can appear in shell history and process lists.
- Secret names and access key IDs are not encrypted.
- There is no limit on sign-in attempts, no record of who read a secret, and no way to list secrets or change the master password.
- If you lose an access key secret, its live secrets can't be read. Only an earlier backup can recover them.
- If you lose the master password or `data/master.key`, the backups can't be read.

## Tests

```bash
pip install -r api/requirements.txt httpx
make test
```

The tests don't need Docker. Without the packages in the first line, the API tests are skipped.

## More

- [API guide](docs/API.md): every endpoint, for programs and AI coding agents. A running Keychest also serves it at `/readme` and `/readme.html`.
- [Operator guide](README.operator.md): configuration, every command, backups and deleting accounts

## License

MIT. See [LICENSE](LICENSE).
