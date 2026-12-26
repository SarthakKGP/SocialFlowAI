"""Prepare the local dashboard without printing its password."""

import secrets

from backend.dashboard import PASSWORD_FILE


def main():
    try:
        with PASSWORD_FILE.open("x", encoding="utf-8") as file:
            file.write(f"DASHBOARD_PASSWORD={secrets.token_urlsafe(32)}\n")
    except FileExistsError:
        pass


if __name__ == "__main__":
    main()
