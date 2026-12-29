"""Local terminal helpers for secure first-authority bootstrap."""
from __future__ import annotations

import argparse
from getpass import getpass

from services.authentication import issue_bootstrap_authority_code, recover_authority_password
from services.database import init_db


def main() -> None:
    parser = argparse.ArgumentParser(description='Campus WasteWise authorization code tools')
    parser.add_argument('command', choices=['bootstrap-authority','recover-authority'])
    parser.add_argument('--username', help='Existing active Authority username for local recovery')
    args = parser.parse_args()
    init_db()
    if args.command == 'bootstrap-authority':
        try:
            code = issue_bootstrap_authority_code()
        except PermissionError as exc:
            parser.error(str(exc))
        print('One-time College Authority registration code (copy it now):')
        print(code)
    elif args.command == 'recover-authority':
        if not args.username:
            parser.error('recover-authority requires --username for an existing Authority account.')
        phrase=f'RECOVER {args.username}'
        if input(f'This changes the existing Authority password in the local database. Type "{phrase}" to continue: ') != phrase:
            parser.error('Recovery confirmation did not match.')
        password=getpass('New password (12+ characters): ')
        confirmation=getpass('Confirm new password: ')
        try:
            recover_authority_password(args.username,password,confirmation)
        except (PermissionError,ValueError) as exc:
            parser.error(str(exc))
        print('Existing Authority account recovered successfully. The existing account and records were preserved.')


if __name__ == '__main__':
    main()
