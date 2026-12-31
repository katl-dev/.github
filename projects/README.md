# Katl project

Apply the `feature` label to an open tracking issue in katl, extensions or extension-template. Use sub-issues for work in scope and GitHub's blocked-by relationships for prerequisites. A milestone beginning with `Planned:` also contributes its issues to scope. Release milestones never expand scope.

The [project summary](https://github.com/orgs/katl-dev/projects/1) reports closed scope issues separately from open prerequisites. The ranking counts each dependent once per feature, including indirect dependents. A shared prerequisite can appear under multiple tracking issues. Completed prerequisites remain in Done while linked to a tracked feature. They count toward scope only if they also belong to it. Reopening a prerequisite restores its blocking role on open dependency paths. The summary flags active issues whose GitHub issue timestamp is more than seven days old. A linked PR may have moved more recently.

Open [Features](https://github.com/orgs/katl-dev/projects/1/views/17) and choose **Delivery for** in the filter bar. For Chrony, use `delivery-for:katl-1943`. Add `status:Ready` for unclaimed work or `status:Blocked` for waiting work. Use `blocks-feature:katl-1943` for open prerequisites.

Ready includes unblocked, unclaimed issues in the current release or any tracked feature. Feature membership leaves release scope unchanged. Assign an issue or set Active role when work starts. A blocking issue or a linked PR can give it a more specific status. Close the root issue or remove its label to stop tracking it. GitHub may close an issue moved to Done, so complete work in its repository.

The Katl project workflow is scheduled every ten minutes and can also run on manual dispatch. Only main can use the project-sync environment. The job uses the organization’s shared `katl-bot` credentials (`KATL_AUTOMATION_CLIENT_ID` and `KATL_AUTOMATION_PRIVATE_KEY`). The installation token reads issues and PRs in the three source repositories and writes organization projects. Queue labels are maintained separately.

Run `python3 -m unittest discover -s projects` for offline checks. Running the sync script itself writes to the live project.
