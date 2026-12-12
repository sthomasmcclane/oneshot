import os
import logging
import requests

DEFAULT_REPOS = "sthomasmcclane/Hypewriter,sthomasmcclane/spinneret"


def pick_next_issue(issues):
    """
    Given a list of open GitHub issues (already filtered to exclude PRs),
    returns the issue labeled 'next' if present, otherwise the lowest-numbered open issue.
    """
    if not issues:
        return None

    for issue in issues:
        labels = [lbl.get("name", "").lower() for lbl in issue.get("labels", [])]
        if "next" in labels:
            return issue

    return min(issues, key=lambda item: item.get("number", 0))


def get_repo_next_issue(repo, token=None):
    """Fetches the next open issue for a single 'owner/repo' string."""
    url = f"https://api.github.com/repos/{repo}/issues"
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        resp = requests.get(
            url,
            headers=headers,
            params={"state": "open", "per_page": 50, "sort": "created", "direction": "asc"},
            timeout=10,
        )
        if resp.status_code in (401, 403, 404):
            return {"repo": repo, "error": "Private repo (set GITHUB_TOKEN in .env)"}
        resp.raise_for_status()

        # GitHub's /issues endpoint also returns pull requests; exclude them
        issues = [i for i in resp.json() if "pull_request" not in i]
        picked = pick_next_issue(issues)
        if not picked:
            return {"repo": repo, "issue": None}

        return {
            "repo": repo,
            "issue": {
                "number": picked["number"],
                "title": picked["title"],
                "url": picked.get("html_url", ""),
                "labeled_next": any(
                    lbl.get("name", "").lower() == "next"
                    for lbl in picked.get("labels", [])
                ),
            },
        }
    except Exception as e:
        logging.error(f"GitHub fetch error for {repo}: {e}")
        return {"repo": repo, "error": str(e)}


def get_active_projects_summary():
    """Returns a formatted summary of the next issue for each configured active repo."""
    repos_raw = os.getenv("GITHUB_REPOS", DEFAULT_REPOS)
    token = os.getenv("GITHUB_TOKEN")
    repos = [r.strip() for r in repos_raw.split(",") if r.strip()]

    lines = []
    for repo in repos:
        short_name = repo.split("/")[-1]
        res = get_repo_next_issue(repo, token=token)
        if res.get("error"):
            lines.append(f"• {short_name}: {res['error']}")
        elif not res.get("issue"):
            lines.append(f"• {short_name}: No open issues")
        else:
            iss = res["issue"]
            tag = " [next]" if iss["labeled_next"] else ""
            lines.append(f"• {short_name} (#{iss['number']}{tag}): {iss['title']}")

    return "\n".join(lines) if lines else "No GitHub repos configured."
