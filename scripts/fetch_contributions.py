#!/usr/bin/env python3
"""Fetch GitHub contribution-calendar data and featured repositories."""

import json
import os
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER = os.getenv("PROFILE_USER", "chandan0069")
OUT = Path(__file__).resolve().parent.parent / "data" / "contributions.json"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
    recent: repositories(first: 4, privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false,
                         orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { name description url stargazerCount primaryLanguage { name } }
    }
    pinnedItems(first: 6, types: REPOSITORY) {
      nodes { ... on Repository {
        name description url stargazerCount
        primaryLanguage { name }
      } }
    }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def github_token() -> str:
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token:
        return token
    try:
        return subprocess.check_output(
            ["gh", "auth", "token"], text=True, stderr=subprocess.PIPE
        ).strip()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise SystemExit(
            "GitHub authentication required: set GITHUB_TOKEN or run `gh auth login`."
        ) from exc


def main() -> None:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=364)
    body = json.dumps({
        "query": QUERY,
        "variables": {
            "login": USER,
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    }).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"bearer {github_token()}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        result = json.load(response)

    if result.get("errors"):
        raise SystemExit(f"GitHub GraphQL error: {result['errors']}")
    user = result.get("data", {}).get("user")
    if user is None:
        raise SystemExit(f"GitHub user not found: {USER}")

    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [
        {"date": day["date"], "count": day["contributionCount"]}
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]
    # Pinned repositories may be unavailable to the Actions token.
    repos = [repo for repo in user["pinnedItems"]["nodes"] if repo]
    if not repos:
        repos = user["recent"]["nodes"]
    repos = [
        {
            "name": repo["name"],
            "description": repo["description"] or "",
            "url": repo["url"],
            "stars": repo["stargazerCount"],
            "language": (repo["primaryLanguage"] or {}).get("name", ""),
        }
        for repo in repos
    ]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "username": USER,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_contributions": calendar["totalContributions"],
        "public_repos": user["repositories"]["totalCount"],
        "days": days,
        "repos": repos,
    }, indent=1))
    print(
        f"Fetched {len(days)} days, {calendar['totalContributions']} contributions, "
        f"{len(repos)} featured repositories for {USER}."
    )


if __name__ == "__main__":
    main()
