"""Reconcile the Katl organization project from GitHub issue and PR state."""

import json
import random
import re
import subprocess
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

project = "PVT_kwDOEZx_As4Bxvdy"
repos = ["katl", "extensions", "extension-template"]
today = datetime.now(UTC).date()


def gql(query, **variables):
    for attempt in range(4):
        p = subprocess.run(
            ["gh", "api", "graphql", "--input", "-"],
            input=json.dumps({"query": query, "variables": variables}),
            text=True,
            capture_output=True,
            check=False,
            timeout=100,
        )
        if p.returncode == 0:
            result = json.loads(p.stdout)
            if not result.get("errors"):
                return result["data"]
        message = (p.stderr or p.stdout)[:600]
        # Adding a parent can automatically add its children before the next batch.
        if "addProjectV2ItemById" in query and "Content already exists" in message:
            result = json.loads(p.stdout)
            if result.get("data") and all(
                "Content already exists" in e["message"]
                for e in result.get("errors", [])
            ):
                return result["data"]
        if (
            not re.search(
                "timeout|timed out|50[0234]|temporary|connection reset|EOF",
                message,
                re.IGNORECASE,
            )
            or attempt == 3
        ):
            raise RuntimeError(message)
        time.sleep(random.uniform(1, 3) * 2**attempt)


def pages(path, query, **variables):
    cursor = None
    while True:
        data = gql(
            "query($cursor:String){"
            + query.replace("PAGES", "pageInfo{hasNextPage endCursor}")
            + "}",
            cursor=cursor,
            **variables,
        )
        for key in path.split("."):
            data = data[key]
        yield from data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return
        cursor = data["pageInfo"]["endCursor"]


def sources():
    items = {}
    for repo in repos:
        for kind, fields in [
            (
                "issues",
                "blockedBy(first:100){pageInfo{hasNextPage} nodes{id number closed repository{nameWithOwner}}} blocking(first:50){nodes{id closed}} closedByPullRequestsReferences(first:20){nodes{id closed}} assignees(first:1){totalCount}",
            ),
            (
                "pullRequests",
                "isDraft autoMergeRequest{enabledAt} mergeQueueEntry{id} reviewDecision",
            ),
        ]:
            q = (
                'repository(owner:"katl-dev",name:"'
                + repo
                + '"){'
                + kind
                + "(states:OPEN,first:80,after:$cursor){PAGES nodes{id number createdAt labels(first:50){nodes{name}} title updatedAt milestone{id title} "
                + fields
                + "}}}"
            )
            for node in pages("repository." + kind, q):
                if kind == "issues" and node["blockedBy"]["pageInfo"]["hasNextPage"]:
                    node["blockedBy"]["nodes"] = list(
                        pages(
                            "node.blockedBy",
                            'node(id:"'
                            + node["id"]
                            + '"){...on Issue{blockedBy(first:100,after:$cursor){PAGES nodes{id number closed repository{nameWithOwner}}}}}',
                        )
                    )
                items[node["id"]] = dict(node, repo=repo)
    scope = "(" + " OR ".join("repo:katl-dev/" + r for r in repos) + ")"
    q = (
        'search(type:ISSUE_ADVANCED,query:"'
        + scope
        + " is:pr is:merged merged:>="
        + str(today - timedelta(days=6))
        + '",first:80,after:$cursor){PAGES nodes{...on PullRequest{id number mergedAt repository{name}}}}'
    )
    for node in pages("search", q):
        if node.get("mergedAt") and node["repository"]["name"] in repos:
            items.setdefault(node["id"], dict(node, repo=node["repository"]["name"]))
    return items


def inventory():
    fields = """nodes{id isArchived content{...on Issue{id closed closedAt repository{nameWithOwner}} ...on PullRequest{id closed closedAt repository{nameWithOwner}}} fieldValues(first:50){nodes{
      ...on ProjectV2ItemFieldMultiSelectValue{field{...on ProjectV2FieldCommon{name}} options{name}}
      ...on ProjectV2ItemFieldSingleSelectValue{field{...on ProjectV2FieldCommon{name}} name}
      ...on ProjectV2ItemFieldTextValue{field{...on ProjectV2FieldCommon{name}} text}
      ...on ProjectV2ItemFieldNumberValue{field{...on ProjectV2FieldCommon{name}} number}
      ...on ProjectV2ItemFieldDateValue{field{...on ProjectV2FieldCommon{name}} date}
    }}}"""
    data = pages(
        "node.items",
        'node(id:"'
        + project
        + '"){...on ProjectV2{items(first:70,after:$cursor){PAGES '
        + fields
        + "}}}",
    )
    return {
        i["content"]["id"]: i
        for i in data
        if i.get("content") and i["content"].get("id")
    }


def batch(ops):
    for start in range(0, len(ops), 15):
        opset = ops[start : start + 15]
        gql("mutation {" + " ".join(f"m{j}:{op}" for j, op in enumerate(opset)) + "}")
        if start + 15 < len(ops):
            time.sleep(1.1)


def add(items, existing):
    missing = [k for k in items if k not in existing]
    print("Adding", len(missing), "of", len(items), "items", flush=True)
    batch(
        [
            f'addProjectV2ItemById(input:{{projectId:"{project}", contentId:"{k}"}}){{item{{id}}}}'
            for k in missing
        ]
    )


def current(item):
    return {
        v["field"]["name"]: sorted(o["name"] for o in v["options"])
        if "options" in v
        else next(v[k] for k in ["text", "number", "date", "name"] if k in v)
        for v in item["fieldValues"]["nodes"]
        if v.get("field")
    }


def release():
    data = gql(
        '{repository(owner:"katl-dev",name:"katl"){milestones(first:100,states:OPEN){nodes{title}}}}'
    )
    versions = [
        m["title"]
        for m in data["repository"]["milestones"]["nodes"]
        if re.fullmatch(r"v\d+\.\d+\.\d+", m["title"])
    ]
    return max(
        versions,
        key=lambda v: tuple(map(int, v[1:].split("."))),
        default="next-release",
    )


def pr_state(pr):
    labels = {v["name"] for v in pr["labels"]["nodes"]}
    hold = next((l[8:] for l in labels if l.startswith("blocked/")), None)
    if hold:
        waiting = {
            "maintainer": "Maintainer",
            "dependency": "Dependency",
            "review": "Review",
            "checks": "CI",
            "gate": "Infrastructure",
            "enqueue": "Queue",
            "ejected": "Queue",
        }.get(hold, "Agent")
        return ("In review" if hold == "review" else "Blocked", waiting)
    if pr["mergeQueueEntry"] or pr["autoMergeRequest"] or "automerge" in labels:
        return "Merging", "Queue"
    if pr["isDraft"]:
        return "In progress", "Agent"
    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        return "Blocked", "Agent"
    return "In review", "Review"


def desired(i, items, old, version):
    result = dict.fromkeys(
        ["Waiting on", "Blocking count", "Immediately unblocks", "Blocked by", "Focus"]
    )
    if i.get("mergedAt"):
        # GitHub handles completion. Never write Done, which can close issues.
        result["Focus"] = "Recently merged"
        return result
    is_issue = "blockedBy" in i
    scoped = i["repo"] == "katl" and (i["milestone"] or {}).get("title") == version
    active = old.get("Active role")
    if is_issue:
        prs = [
            items[ref["id"]]
            for ref in i["closedByPullRequestsReferences"]["nodes"]
            if not ref["closed"]
            and ref["id"] in items
            and not items[ref["id"]].get("mergedAt")
        ]
        blocked = [b for b in i["blockedBy"]["nodes"] if not b["closed"]]
        blocking = [b["id"] for b in i["blocking"]["nodes"] if not b["closed"]]
        if blocking:
            result["Blocking count"] = len(blocking)
            # Count only dependents for which this is the last open prerequisite.
            result["Immediately unblocks"] = sum(
                [x["id"] for x in items[k]["blockedBy"]["nodes"] if not x["closed"]]
                == [i["id"]]
                for k in blocking
                if k in items
            )
        if blocked:
            refs = [
                (
                    ""
                    if b["repository"]["nameWithOwner"] == "katl-dev/" + i["repo"]
                    else b["repository"]["nameWithOwner"]
                )
                + "#"
                + str(b["number"])
                for b in blocked
            ]
            result["Blocked by"] = ", ".join(sorted(refs))
            state, wait = "Blocked", "Dependency"
        elif prs:
            state, wait = min(
                map(pr_state, prs),
                key=lambda p: ["Blocked", "In progress", "In review", "Merging"].index(
                    p[0]
                ),
            )
        elif active or i["assignees"]["totalCount"]:
            state, wait = "In progress", None
        else:
            state, wait = ("Ready" if scoped else "Backlog"), None
    else:
        prs = [i]
        state, wait = pr_state(i)
    result["Status"] = state
    result["Waiting on"] = wait
    if scoped and is_issue:
        result["Focus"] = "Release"
    elif prs or active or state == "In progress":
        result["Focus"] = "Active"
    if not old.get("Started") and (prs or active or state == "In progress"):
        result["Started"] = min((p["createdAt"][:10] for p in prs), default=str(today))
    return result


@dataclass
class Feature:
    name: str
    root: str
    scope: set
    impact: Counter


def children(node):
    return pages(
        "node.subIssues",
        'node(id:"'
        + node
        + '"){...on Issue{subIssues(first:100,after:$cursor){PAGES nodes{id subIssues{totalCount} repository{nameWithOwner}}}}}',
    )


def scope_of(issue):
    scope = {issue["id"]}
    pending = [issue["id"]]
    while pending:
        for child in children(pending.pop()):
            if child["repository"]["nameWithOwner"] not in {
                "katl-dev/" + repo for repo in repos
            }:
                raise ValueError("Feature sub-issue outside the tracked repositories")
            if child["id"] not in scope and child["subIssues"]["totalCount"]:
                pending.append(child["id"])
            scope.add(child["id"])
    # Planned milestones name one deliverable. A release milestone spans
    # independent features and must never pull the entire release into one.
    milestone = issue["milestone"]
    if milestone and milestone["title"].startswith("Planned:"):
        scope.update(
            n["id"]
            for n in pages(
                "node.issues",
                'node(id:"'
                + milestone["id"]
                + '"){...on Milestone{issues(first:100,after:$cursor){PAGES nodes{id}}}}',
            )
        )
    return scope


def features(items):
    for key, issue in items.items():
        if "blockedBy" not in issue or not any(
            label["name"] == "feature" for label in issue["labels"]["nodes"]
        ):
            continue
        scope = scope_of(issue)
        reachable = set()
        for node in scope & items.keys():
            reachable.update(prerequisites(node, items))
        impact = Counter()
        for node in (scope | reachable) & items.keys():
            impact.update(prerequisites(node, items))
        yield Feature(f"{issue['repo']}-{issue['number']}", key, scope, impact)


def memberships(features):
    result = {}
    for f in features:
        for k in f.scope | f.impact.keys():
            entry = result.setdefault(k, {})
            for field, include in [
                ("Delivery for", True),
                ("Scope of", k in f.scope),
                ("Blocks feature", k in f.impact),
            ]:
                if include:
                    entry.setdefault(field, []).append(f.name)
    return result


feature_fields = ("Delivery for", "Scope of", "Blocks feature")


def ensure_options(fields, names):
    for name in feature_fields:
        field = fields.get(name)
        options = field["multiSelectOptions"] if field else []
        missing = names - {o["name"] for o in options}
        if not missing:
            continue
        options = options + [
            {"name": n, "description": "Tracking issue " + n, "color": "BLUE"}
            for n in sorted(missing)
        ]
        if field:
            action = "update"
            params = {"fieldId": field["id"], "multiSelectOptions": options}
        else:
            action = "create"
            params = {
                "projectId": project,
                "name": name,
                "dataType": "MULTI_SELECT",
                "multiSelectOptions": options,
            }
        mutation = action + "ProjectV2Field"
        fields[name] = gql(
            "mutation($i:"
            + mutation[0].upper()
            + mutation[1:]
            + "Input!){"
            + mutation
            + "(input:$i){projectV2Field{...on ProjectV2MultiSelectField{id name dataType multiSelectOptions{id name color description}}}}}",
            i=params,
        )[mutation]["projectV2Field"]


def feature_report(f, items, existing, version):
    def link(k):
        issue = items[k]
        ref = f"{issue['repo']}#{issue['number']}"
        return f"[{ref}](https://github.com/katl-dev/{issue['repo']}/issues/{issue['number']})"

    ranked = sorted(
        f.impact, key=lambda k: (-f.impact[k], items[k]["repo"], items[k]["number"])
    )
    leaders = " · ".join(f"{link(k)} ({f.impact[k]})" for k in ranked[:5])
    candidates = ranked + sorted((f.scope & items.keys()) - f.impact.keys())
    available = []
    stale = []
    for k in candidates:
        state = desired(items[k], items, current(existing[k]), version)["Status"]
        if state in ("Backlog", "Ready"):
            available.append(link(k))
        elif state in ("In progress", "In review", "Merging") and items[k]["updatedAt"][
            :10
        ] < str(today - timedelta(days=7)):
            stale.append(link(k))
    closed = sum(existing[k]["content"]["closed"] for k in f.scope)
    title = re.sub(r"[^\w ,./:()-]", "", items[f.root]["title"])[:100]
    return f"""### {link(f.root)} · {title}

**{closed}/{len(f.scope)} issues closed** · **{len(ranked)} open prerequisites** · Filter by `delivery-for:{f.name}`

**Most dependents**  {leaders or "None"}

**Unblocked and unclaimed**  {" · ".join(available[:10]) or "None"}

**Active issues unchanged for over seven days**  {" · ".join(stale[:10]) or "None"}"""


def prerequisites(start, items):
    seen = {start}
    pending = [start]
    while pending:
        for issue in items[pending.pop()]["blockedBy"]["nodes"]:
            key = issue["id"]
            if not issue["closed"] and key not in seen and key in items:
                seen.add(key)
                pending.append(key)
    return seen - {start}


def changes(items, existing, version, tracked):
    data = gql(
        '{node(id:"'
        + project
        + '"){...on ProjectV2{fields(first:50){nodes{...on ProjectV2FieldCommon{id name dataType} ...on ProjectV2SingleSelectField{options{id name}} ...on ProjectV2MultiSelectField{multiSelectOptions{id name color description}}}}}}}'
    )
    fields = {f["name"]: f for f in data["node"]["fields"]["nodes"] if f}
    ensure_options(fields, {f.name for f in tracked})
    membership = memberships(tracked)
    ops = []
    stats = Counter()
    for k, item in existing.items():
        old = current(item)
        member = k in membership
        if k not in items and not member and not old.get("Delivery for"):
            continue
        if item["isArchived"] and (member or k in items):
            ops.append(
                'unarchiveProjectV2Item(input:{{projectId:"{}",itemId:"{}"}}){{clientMutationId}}'.format(
                    project, item["id"]
                )
            )
        new = {}
        if k in items:
            new = desired(items[k], items, old, version)
            stats[new.get("Status", "Merged")] += 1
        if member or old.get("Delivery for"):
            for field in feature_fields:
                new[field] = sorted(membership.get(k, {}).get(field, [])) or None
            if k not in items and item["content"]["closed"]:
                for name in (
                    "Blocked by",
                    "Waiting on",
                    "Blocking count",
                    "Immediately unblocks",
                ):
                    new[name] = None
        for name, value in new.items():
            if value == old.get(name):
                continue
            f = fields[name]
            args = 'projectId:"{}",itemId:"{}",fieldId:"{}"'.format(
                project,
                item["id"],
                f["id"],
            )
            if value is None:
                ops.append(
                    "clearProjectV2ItemFieldValue(input:{"
                    + args
                    + "}){clientMutationId}"
                )
            else:
                key = f["dataType"].lower()
                if key == "multi_select":
                    key = "multiSelectOptionIds"
                    value = [
                        o["id"] for o in f["multiSelectOptions"] if o["name"] in value
                    ]
                if key == "single_select":
                    key = "singleSelectOptionId"
                    value = next(o["id"] for o in f["options"] if o["name"] == value)
                ops.append(
                    "updateProjectV2ItemFieldValue(input:{"
                    + args
                    + ",value:{"
                    + key
                    + ":"
                    + json.dumps(value)
                    + "}}){clientMutationId}"
                )
    for k, it in existing.items():
        content = it["content"]
        if content["repository"]["nameWithOwner"] not in [
            "katl-dev/" + r for r in repos
        ]:
            continue
        if k in items or it["isArchived"] or not content["closed"]:
            continue
        if k not in membership and content["closedAt"][:10] < str(
            today - timedelta(days=6)
        ):
            ops.append(
                'archiveProjectV2Item(input:{{projectId:"{}",itemId:"{}"}}){{clientMutationId}}'.format(
                    project, it["id"]
                )
            )
        elif current(it).get("Focus"):
            ops.append(
                'clearProjectV2ItemFieldValue(input:{{projectId:"{}",itemId:"{}",fieldId:"{}"}}){{clientMutationId}}'.format(
                    project, it["id"], fields["Focus"]["id"]
                )
            )
    print(version, stats, "changes", len(ops), flush=True)
    return ops


def summary(items, existing, version, tracked):
    base = "https://github.com/orgs/katl-dev/projects/1/views/"
    priority, activity, waiting, merges = Counter(), Counter(), Counter(), Counter()
    tops = []
    for k, i in items.items():
        if i.get("mergedAt"):
            merges[i["mergedAt"][:10]] += 1
            continue
        d = desired(i, items, current(existing[k]), version)
        if d["Focus"] == "Release":
            priority[
                next(
                    (
                        l["name"][10:].upper()
                        for l in i["labels"]["nodes"]
                        if l["name"].startswith("priority: ")
                    ),
                    "Unspecified",
                )
            ] += 1
        if d["Status"] == "Blocked":
            waiting[d["Waiting on"]] += 1
        if "blockedBy" not in i:
            activity[d["Status"]] += 1
        if d["Blocking count"] and not d["Blocked by"]:
            tops.append(
                (d["Immediately unblocks"], d["Blocking count"], i["repo"], i["number"])
            )

    def chart(rows):
        high = max([n for _, n in rows] + [1])
        return (
            "\n".join(
                f"| {name} | {'▰' * round(12 * n / high)} | {n} |" for name, n in rows
            )
            or "| None | | 0 |"
        )

    top = " · ".join(
        f"[{repo}#{number}](https://github.com/katl-dev/{repo}/issues/{number}) frees {free}"
        for free, _, repo, number in sorted(tops, reverse=True)[:3]
        if free
    )
    start = "<!-- katl-summary -->"
    end = "<!-- /katl-summary -->"
    reports = "\n\n".join(feature_report(f, items, existing, version) for f in tracked)
    report = f"""{start}
## [Katl delivery]({base}1) · {today} UTC

[Needs me]({base}2) · [Bottlenecks]({base}4) · [Blocked]({base}5) · [Initiatives]({base}7)

**Most direct impact**  {top or "No recorded last prerequisites."}

| [{version} open issues]({base}3) | Relative count | {priority.total()} |
| --- | --- | ---: |
{chart(sorted(priority.items()))}

| [Open pull requests]({base}6) | Relative count | {activity.total()} |
| --- | --- | ---: |
{chart(activity.most_common())}

| [Blocked issues and PRs]({base}5) | Relative count | {waiting.total()} |
| --- | --- | ---: |
{chart(waiting.most_common())}

| [Merged PRs by day, UTC]({base}8) | Relative count | {merges.total()} |
| --- | --- | ---: |
{chart([(str(today - timedelta(days=n)), merges[str(today - timedelta(days=n))]) for n in range(6, -1, -1)])}

## Features

[Tracking issues]({base}14) · [Blockers]({base}15) · [Available work]({base}16) · [Delivery]({base}17)

Scope includes the tracking issue, nested sub-issues and its Planned milestone where applicable. Rankings count distinct open dependents within the feature, including indirect dependents. Shared work appears in every relevant feature.

{reports}
{end}"""
    old = (
        gql('{node(id:"' + project + '"){...on ProjectV2{readme}}}')["node"]["readme"]
        or ""
    )
    if start in old and end in old:
        new = old.split(start, 1)[0] + report + old.split(end, 1)[1]
    elif not old:
        new = (
            report
            + """

### Reading the project

Overview shows the release and active work. Needs me collects explicit maintainer holds, release blockers and journey gaps. Delivery follows the queue labels. Recently shipped covers seven UTC dates. The release is the latest open version milestone in Katl, falling back to next-release.

Bottlenecks ranks open prerequisites by how many issues in the three linked repositories would lose their last recorded blocker. Blocking count includes all open direct dependents. Blocked by lists the outstanding issue numbers. Open the issue's Relationships panel to follow the chain. Parent issues track scope independently of dependencies.

Use Active role to record work before a PR exists and clear it at hand-off or when work stops. Started records the first observed claim or PR creation date. Status, Focus, Waiting on and dependency fields are calculated. An unassigned issue without a claim or linked PR has no visible activity. Ready means dependency-free within release scope.

The maintainer's user timer refreshes the project every ten minutes while the host is running. Closed items age out after seven UTC dates. GitHub's built-in workflow can close an issue if you move it to Done, so close work through the repository."""
        )
    else:
        return
    new = new.replace(
        "The maintainer's user timer refreshes the project every ten minutes while the host is running. Closed items age out after seven UTC dates.",
        "GitHub Actions schedules a refresh every ten minutes. Closed issues in active feature scope remain visible. Other closed items age out after seven UTC dates.",
    )
    if new != old:
        gql(
            "mutation($i:UpdateProjectV2Input!){updateProjectV2(input:$i){clientMutationId}}",
            i={"projectId": project, "readme": new},
        )


def main():
    items = sources()
    existing = inventory()
    tracked = sorted(features(items), key=lambda f: f.name)
    required = set(items) | memberships(tracked).keys()
    if required - set(existing):
        add(required, existing)
        existing = inventory()
    version = release()
    ops = changes(items, existing, version, tracked)
    batch(ops)
    summary(items, existing, version, tracked)


if __name__ == "__main__":
    main()
