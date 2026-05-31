"""Verify Tableau Cloud connection."""
from __future__ import annotations


def main() -> None:
    import tableauserverclient as TSC  # type: ignore[import-untyped]

    from agentic_bi.config import get_settings

    settings = get_settings()
    auth = TSC.PersonalAccessTokenAuth(
        token_name=settings.tableau_token_name,
        personal_access_token=settings.tableau_token_secret,
        site_id=settings.tableau_site_id,
    )
    server = TSC.Server(settings.tableau_server_url, use_server_version=True)
    with server.auth.sign_in(auth):
        projects, _ = server.projects.get()
        print(f"Connected to {settings.tableau_server_url}")
        print(f"Projects found: {len(projects)}")
        for p in projects[:5]:
            print(f"  - {p.name} (id={p.id})")


if __name__ == "__main__":
    main()
