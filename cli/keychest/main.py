from __future__ import annotations

import argparse
import sys

from keychest.account import AccountError, call_account
from keychest.backup import BackupError, call_backup, call_backup_get, call_backup_nuke
from keychest.config import ConfigError, load_profile
from keychest.nuke import NukeError, call_nuke
from keychest.password import generate_password
from keychest.secret import SecretError, call_secret, call_secret_get
from keychest.setup import SetupError, call_setup
from keychest.version import VersionError, fetch_api_version, read_cli_version

HELP_OPTIONS = ("-h", "--h", "--help")
COMMANDS = {
    "version",
    "setup",
    "account",
    "secret",
    "get",
    "backup",
    "backup-get",
    "nuke",
    "backup-nuke",
    "help",
}


def add_help_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        *HELP_OPTIONS,
        action="help",
        default=argparse.SUPPRESS,
        help="show this help message and exit",
    )
    parser.epilog = "help options: -h, --h, --help, help"


def normalize_help_argv(argv: list[str]) -> list[str]:
    args = list(argv)
    index = 0
    while index < len(args):
        token = args[index]
        if token == "--profile":
            index += 2
            continue
        if token.startswith("--profile="):
            index += 1
            continue
        break

    if (
        index < len(args)
        and args[index] in COMMANDS
        and index + 2 == len(args)
        and args[index + 1] == "help"
    ):
        args[index + 1] = "--help"
    return args


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="keychest",
        description="Keychest CLI",
        add_help=False,
    )
    add_help_flags(parser)
    parser.add_argument(
        "--profile",
        help="config profile to use (default: KEYCHEST_PROFILE or 'default')",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    version_parser = subparsers.add_parser(
        "version",
        help="show CLI and API versions",
        add_help=False,
    )
    add_help_flags(version_parser)

    setup_parser = subparsers.add_parser(
        "setup",
        help="create or unlock the master key",
        add_help=False,
    )
    add_help_flags(setup_parser)
    setup_parser.add_argument(
        "password",
        help="master password, or 'generate' to create a strong password",
    )

    account_parser = subparsers.add_parser(
        "account",
        help="create an account",
        add_help=False,
    )
    add_help_flags(account_parser)
    account_parser.add_argument("password", help="master password")

    secret_parser = subparsers.add_parser(
        "secret", help="store a secret", add_help=False
    )
    add_help_flags(secret_parser)
    secret_parser.add_argument("access_key_id", help="account access key id")
    secret_parser.add_argument("access_key_secret", help="account access key secret")
    secret_parser.add_argument("name", help="secret name")
    secret_parser.add_argument("secret", help="secret value to store")

    get_parser = subparsers.add_parser(
        "get", help="return a stored secret", add_help=False
    )
    add_help_flags(get_parser)
    get_parser.add_argument("access_key_id", help="account access key id")
    get_parser.add_argument("access_key_secret", help="account access key secret")
    get_parser.add_argument("name", help="secret name")

    backup_parser = subparsers.add_parser(
        "backup",
        help="back up all secrets under an account",
        add_help=False,
    )
    add_help_flags(backup_parser)
    backup_parser.add_argument("password", help="master password")
    backup_parser.add_argument("access_key_id", help="account access key id")
    backup_parser.add_argument("access_key_secret", help="account access key secret")

    backup_get_parser = subparsers.add_parser(
        "backup-get",
        help="decrypt a backed-up secret with the master password",
        add_help=False,
    )
    add_help_flags(backup_get_parser)
    backup_get_parser.add_argument("password", help="master password")
    backup_get_parser.add_argument("name", help="backed-up secret name")
    backup_get_parser.add_argument(
        "access_key_id",
        nargs="?",
        help="access key id, required when more than one backup shares the name",
    )

    nuke_parser = subparsers.add_parser(
        "nuke",
        help="delete an account and its live secrets",
        add_help=False,
    )
    add_help_flags(nuke_parser)
    nuke_parser.add_argument("password", help="master password")
    nuke_parser.add_argument("access_key_id", help="account access key id")

    backup_nuke_parser = subparsers.add_parser(
        "backup-nuke",
        help="delete backup secrets for an access key id",
        add_help=False,
    )
    add_help_flags(backup_nuke_parser)
    backup_nuke_parser.add_argument("password", help="master password")
    backup_nuke_parser.add_argument("access_key_id", help="account access key id")

    help_parser = subparsers.add_parser(
        "help",
        help="show this help message",
        add_help=False,
    )
    add_help_flags(help_parser)
    help_parser.add_argument(
        "topic",
        nargs="?",
        help="command to describe",
    )
    parser.keychest_subparsers = subparsers
    return parser


def cmd_help(parser: argparse.ArgumentParser, topic: str | None) -> int:
    if not topic:
        parser.print_help()
        return 0

    command_parser = parser.keychest_subparsers.choices.get(topic)
    if command_parser is None:
        print(f"unknown command: {topic}", file=sys.stderr)
        return 2

    command_parser.print_help()
    return 0


def cmd_version(profile: str | None) -> int:
    try:
        cli_version = read_cli_version()
    except VersionError as exc:
        print(f"cli: unavailable ({exc})", file=sys.stderr)
        return 1

    print(f"cli  {cli_version}", flush=True)

    try:
        settings = load_profile(profile)
        api_version = fetch_api_version(settings["api_url"])
    except (ConfigError, VersionError) as exc:
        print(f"api  unavailable ({exc})")
        return 1

    print(f"api  {api_version}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    try:
        args = parser.parse_args(normalize_help_argv(argv))
    except SystemExit as exc:
        code = exc.code
        return 0 if code is None else int(code)

    if args.command == "help":
        return cmd_help(parser, args.topic)

    if args.command == "version":
        return cmd_version(args.profile)

    if args.command == "setup":
        return cmd_setup(args.profile, args.password)

    if args.command == "account":
        return cmd_account(args.profile, args.password)

    if args.command == "secret":
        return cmd_secret(
            args.profile,
            args.access_key_id,
            args.access_key_secret,
            args.name,
            args.secret,
        )

    if args.command == "get":
        return cmd_get(
            args.profile,
            args.access_key_id,
            args.access_key_secret,
            args.name,
        )

    if args.command == "backup":
        return cmd_backup(
            args.profile,
            args.password,
            args.access_key_id,
            args.access_key_secret,
        )

    if args.command == "backup-get":
        return cmd_backup_get(
            args.profile,
            args.password,
            args.name,
            args.access_key_id,
        )

    if args.command == "nuke":
        return cmd_nuke(
            args.profile,
            args.password,
            args.access_key_id,
        )

    if args.command == "backup-nuke":
        return cmd_backup_nuke(
            args.profile,
            args.password,
            args.access_key_id,
        )

    parser.error(f"unknown command: {args.command}")
    return 2


def cmd_setup(profile: str | None, password: str) -> int:
    generated = password == "generate"
    if generated:
        password = generate_password()

    try:
        settings = load_profile(profile)
        status_code, payload = call_setup(settings["api_url"], password)
    except (ConfigError, SetupError) as exc:
        print(f"setup unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 201:
        print(payload.get("status", "created"))
        if generated:
            print(password)
        return 0

    if status_code == 200:
        print(payload.get("status", "authorized"))
        if generated:
            print(password)
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code == 400:
        detail = payload.get("detail", "password does not meet strength requirements")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"setup failed ({detail})", file=sys.stderr)
    return 1


def cmd_account(profile: str | None, password: str) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_account(settings["api_url"], password)
    except (ConfigError, AccountError) as exc:
        print(f"account unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 201:
        access_key_id = payload.get("access_key_id")
        access_key_secret = payload.get("access_key_secret")
        if not access_key_id or not access_key_secret:
            print("account failed (API did not return credentials)", file=sys.stderr)
            return 1
        print(f"access_key_id  {access_key_id}")
        print(f"access_key_secret  {access_key_secret}")
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code == 400:
        detail = payload.get("detail", "master key is not set up")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"account failed ({detail})", file=sys.stderr)
    return 1


def cmd_secret(
    profile: str | None,
    access_key_id: str,
    access_key_secret: str,
    name: str,
    secret: str,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_secret(
            settings["api_url"],
            access_key_id,
            access_key_secret,
            name,
            secret,
        )
    except (ConfigError, SecretError) as exc:
        print(f"secret unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code in {200, 201}:
        print(payload.get("status", "created" if status_code == 201 else "updated"))
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code == 400:
        detail = payload.get("detail", "invalid secret request")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"secret failed ({detail})", file=sys.stderr)
    return 1


def cmd_get(
    profile: str | None,
    access_key_id: str,
    access_key_secret: str,
    name: str,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_secret_get(
            settings["api_url"],
            access_key_id,
            access_key_secret,
            name,
        )
    except (ConfigError, SecretError) as exc:
        print(f"get unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 200:
        secret = payload.get("secret")
        if secret is None:
            print("get failed (API did not return a secret)", file=sys.stderr)
            return 1
        print(secret)
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code in {400, 404}:
        detail = payload.get("detail", "secret not found")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"get failed ({detail})", file=sys.stderr)
    return 1


def cmd_backup(
    profile: str | None,
    password: str,
    access_key_id: str,
    access_key_secret: str,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_backup(
            settings["api_url"],
            password,
            access_key_id,
            access_key_secret,
        )
    except (ConfigError, BackupError) as exc:
        print(f"backup unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 200:
        print(payload.get("status", "backed_up"))
        print(f"count  {payload.get('count', 0)}")
        for name in payload.get("names", []):
            print(name)
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code == 400:
        detail = payload.get("detail", "invalid backup request")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"backup failed ({detail})", file=sys.stderr)
    return 1


def cmd_backup_get(
    profile: str | None,
    password: str,
    name: str,
    access_key_id: str | None,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_backup_get(
            settings["api_url"],
            password,
            name,
            access_key_id,
        )
    except (ConfigError, BackupError) as exc:
        print(f"backup-get unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 200:
        secret = payload.get("secret")
        if secret is None:
            print("backup-get failed (API did not return a secret)", file=sys.stderr)
            return 1
        print(secret)
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code in {400, 404}:
        detail = payload.get("detail", "backup secret not found")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"backup-get failed ({detail})", file=sys.stderr)
    return 1


def cmd_nuke(
    profile: str | None,
    password: str,
    access_key_id: str,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_nuke(
            settings["api_url"],
            password,
            access_key_id,
        )
    except (ConfigError, NukeError) as exc:
        print(f"nuke unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 200:
        print(payload.get("status", "nuked"))
        print(f"secrets  {payload.get('secrets', 0)}")
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code in {400, 404}:
        detail = payload.get("detail", "account not found")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"nuke failed ({detail})", file=sys.stderr)
    return 1


def cmd_backup_nuke(
    profile: str | None,
    password: str,
    access_key_id: str,
) -> int:
    try:
        settings = load_profile(profile)
        status_code, payload = call_backup_nuke(
            settings["api_url"],
            password,
            access_key_id,
        )
    except (ConfigError, BackupError) as exc:
        print(f"backup-nuke unavailable ({exc})", file=sys.stderr)
        return 1

    if status_code == 200:
        print(payload.get("status", "backup_nuked"))
        print(f"backups  {payload.get('backups', 0)}")
        return 0

    if status_code == 401:
        print("unauthorized", file=sys.stderr)
        return 1

    if status_code in {400, 404}:
        detail = payload.get("detail", "backup not found")
        print(detail, file=sys.stderr)
        return 1

    detail = payload.get("detail", f"HTTP {status_code}")
    print(f"backup-nuke failed ({detail})", file=sys.stderr)
    return 1
