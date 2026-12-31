# Katl project

Apply the `feature` label to an open tracking issue in katl, extensions or extension-template. Use sub-issues for work in scope and GitHub's blocked-by relationships for prerequisites. A milestone beginning with `Planned:` also contributes its issues to scope. Release milestones never expand scope.

The [project summary](https://github.com/orgs/katl-dev/projects/1) reports closed scope issues separately from open prerequisites. The ranking counts each dependent once per feature, including indirect dependents. A shared prerequisite can appear under multiple tracking issues. The summary flags active issues whose GitHub issue timestamp is more than seven days old. A linked PR may have moved more recently.

Use [Features](https://github.com/orgs/katl-dev/projects/1/views/14), [Feature blockers](https://github.com/orgs/katl-dev/projects/1/views/15), [Available work](https://github.com/orgs/katl-dev/projects/1/views/16) and [Feature delivery](https://github.com/orgs/katl-dev/projects/1/views/17). Filter by the repository and issue number, for example `delivery-for:katl-1943`. Close the root issue or remove its label to stop tracking it. GitHub may close an issue moved to Done, so complete work in its repository.

The Katl project workflow reconciles every ten minutes and on manual dispatch. Only main can use the project-sync environment. It holds PROJECT_CLIENT_ID and PROJECT_PRIVATE_KEY for the private GitHub App. The installation token reads issues and PRs in the three source repositories and writes organization projects. Queue labels are maintained separately.

Run `python3 -m unittest discover -s projects` for offline checks. Running the sync script itself writes to the live project.
