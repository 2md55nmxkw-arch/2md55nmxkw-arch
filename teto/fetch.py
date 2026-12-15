"""Refresh only aggregate contribution counts and Teto's public issue tally and avatars."""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

from lib import LOGIN, avatar_file, fetch_avatar, load_json, prune_avatars, save_json, top_feeder

QUERY = """
query($login: String!) { user(login: $login) {
  contributionsCollection { contributionCalendar { weeks { contributionDays { date contributionCount } } } }
} }"""


ISSUES = """
query($owner: String!, $name: String!, $after: String) { repository(owner: $owner, name: $name) {
  issues(first: 100, after: $after, orderBy: { field: CREATED_AT, direction: ASC }) {
    pageInfo { hasNextPage endCursor } nodes { title author { login } } }
} }"""


def post(token, query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "teto-readme"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"GraphQL error: {out['errors']}")
    return out["data"]


def gql(token, login):
    return post(token, QUERY, {"login": login})["user"]


def feeders(token, owner, name):
    """{login: baguettes} from every issue titled exactly "teto|feed", oldest first, so the first
    person to reach a count stays ahead of a later tie. None if the history can't be read."""
    counts, after = {}, None
    try:
        for _ in range(50):  # 5000 issues is plenty
            page = post(token, ISSUES, {"owner": owner, "name": name, "after": after})["repository"]["issues"]
            for issue in page["nodes"]:
                login = (issue.get("author") or {}).get("login") or ""
                if issue["title"].strip() == "teto|feed" and re.fullmatch(LOGIN, login):
                    key = next((k for k in counts if k.lower() == login.lower()), login)
                    counts[key] = counts.get(key, 0) + 1
            if not page["pageInfo"]["hasNextPage"]:
                return counts
            after = page["pageInfo"]["endCursor"]
    except (Exception, SystemExit) as e:  # the README still builds; the old tally stays
        print(f"feeders: {e}")
    return None


def main():
    cfg = load_json("config.json")
    # No repository metadata. A failed refresh must clear yesterday's numbers.
    data = {}
    try:
        user = gql(os.environ["GITHUB_TOKEN"], cfg["owner"])
        calendar = user["contributionsCollection"]["contributionCalendar"]
        days = [d for w in calendar["weeks"] for d in w["contributionDays"]][-84:]
        today = dt.datetime.now(dt.timezone.utc).date()
        dates = [(today - dt.timedelta(days=i)).isoformat() for i in range(83, -1, -1)]
        if [d["date"] for d in days] == dates:
            counts = [d["contributionCount"] for d in days]
            if any(type(n) is not int or n < 0 for n in counts):
                raise ValueError("Invalid daily count")
            data = {"through": dates[-1],
                    "week_contributions": sum(counts[-7:]), "activity": counts}
    except (Exception, SystemExit) as exc:
        print(f"Activity unavailable ({type(exc).__name__})")
    if not data:
        print("::warning::Omitting activity because no current calendar was returned.")
    save_json("data.json", data)

    if "--activity-only" in sys.argv:
        return

    state = load_json("state.json") or {}
    tally = feeders(os.environ["GITHUB_TOKEN"], cfg["owner"], cfg["repo"])
    if tally is not None and tally != state.get("feeders"):
        state["feeders"] = tally
        save_json("state.json", state)
        print("feeders", tally)

    top = top_feeder(state)
    faces = [g["user"] for g in state.get("guests", [])] + ([top[0]] if top else [])
    for login in faces:
        if not avatar_file(login):
            fetch_avatar(login)
    prune_avatars(faces)


if __name__ == "__main__":
    main()
