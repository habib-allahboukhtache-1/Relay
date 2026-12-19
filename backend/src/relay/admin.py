import argparse
import asyncio

from relay.db.session import AsyncSessionLocal, engine
from relay.domain.scopes import ALLOWED_SCOPES, Scope
from relay.schemas.api_keys import ApiKeyCreate
from relay.services.api_keys import ApiKeyService


async def _create_api_key(name: str, scopes: list[str]) -> None:
    async with AsyncSessionLocal() as session:
        key, secret = await ApiKeyService(session).create(
            ApiKeyCreate(name=name, scopes=[Scope(scope) for scope in scopes])
        )
    print(f"Created API key '{key.name}' ({key.key_prefix}...).")
    print("Store this secret now; it will not be shown again:")
    print(secret)
    await engine.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="relay-admin",
        description="Operator bootstrap commands for Relay.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser(
        "create-api-key", help="Create an API key directly in the database."
    )
    create.add_argument("--name", required=True, help="Human-readable key name.")
    create.add_argument(
        "--scope",
        action="append",
        dest="scopes",
        help="Repeatable scope. Defaults to every known scope for bootstrap.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "create-api-key":
        scopes = args.scopes or sorted(ALLOWED_SCOPES)
        asyncio.run(_create_api_key(args.name, scopes))


if __name__ == "__main__":
    main()
