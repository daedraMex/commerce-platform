# Night factory — runbook

The night factory is an unattended runner on a dedicated Pop!_OS machine. It
runs every hour, around the clock, implements tickets marked agent-ready and
opens pull requests ready for review, and can address the owner's review
feedback on its own pull requests. All work stays within two caps: open pull
requests and daily ticket attempts. The decisions behind it are in
`docs/adr/0025-night-factory-unattended-agent-runner.md`.

- Code lives in `tools/factory/` (a small Python package run with `uv`).
- It is governed by the factory-only OpenCode config
  `tools/factory/opencode.factory.json`, read from `origin/main` and passed
  inline as `OPENCODE_CONFIG_CONTENT`, which outranks the repo's own
  `opencode.json` (left untouched for interactive use).
- It never pushes to `main`, never force-pushes, never approves and never merges
  directly. After opening a PR it marks it ready for review and enables
  auto-merge with the merge-commit method, so every factory PR needs the owner's
  GitHub approval before it can merge. If marking it ready or enabling
  auto-merge fails, the run still succeeds and the log says why; a PR that could
  not be marked ready stays a draft.
- A human signs twice: marking a ticket agent-ready, then approving the PR on
  GitHub; GitHub performs the auto-merge once the required checks pass.

## Prerequisites

- **git >= 2.46.** Pop!_OS 24.04 ships git 2.43, whose `safe.directory` does
  not support the `/srv/factory/worktrees/*` glob. Without the upgrade the glob
  silently does not match and git refuses a factory-owned worktree for
  `factory-agent` with "dubious ownership". Install the newer git from the
  git-core PPA, then confirm the version:
  ```bash
  sudo add-apt-repository ppa:git-core/ppa && sudo apt update && sudo apt install -y git
  git --version   # must be >= 2.46
  ```
  The factory also aborts at startup when it finds anything older.
- Python 3.12 (via uv), Node.js and OpenCode 1.19.5, installed in steps 4 and 5.

## Machine layout

The main clone and the worktrees live under `/srv/factory`, outside
`/home/factory` (which stays `700` so its secrets are out of the agent's reach):

```
/srv/factory/           # factory:factory
├── repo/               # clone of daedraMex/commerce-platform (the factory's git source)
└── worktrees/          # factory:factory-work, mode 2770; one worktree per ticket,
                        # flat dir names: branch nf/46-slug -> nf-46-slug, so the
                        # sudoers check-script and cleanup globs match; cleaned after 14 days

/home/factory/          # factory:factory, mode 700
├── factory/            # ~/factory
│   ├── logs/           # one log per ticket run, each check's full log per area and a failed
│   │                   # console check's Playwright report; cleaned after 14 days
│   ├── secrets.env     # chmod 600, see below
│   └── agent-auth.json # chmod 600; the validated keys each run's OpenCode home gets
├── state/              # mode 700 (FACTORY_STATE_DIR); pause marker and the append-only ledgers
│   ├── attempts.log    # mode 600; started + outcome lines (ok, stuck, failed, interrupted), never readable by factory-agent
│   ├── review-attempts.log  # mode 600; review ids already attempted, never readable by factory-agent
│   └── paused          # present only while the factory is paused
└── .config/xolo-bot/private-key.pem   # chmod 600, see below
```

## One-time machine setup

Run these once, as the admin user unless a step says `factory`.

1. **Install Pop!_OS on the dedicated machine.** Join it to the Tailscale
   tailnet so you can reach it over the private network.

2. **PostgreSQL 16 and Redis 7 as admin-managed services.** The factory runs
   the test suite, which needs both. Install them system-wide and make them
   reachable from the `factory` user (a dedicated test database and a local
   socket or a password the test settings can use). These are *not* production
   databases; they hold nothing but test data.

3. **Create two users and a shared worktree group.** The `factory` user runs the
   factory; the unprivileged `factory-agent` user is what OpenCode actually runs
   as, so the model can only reach its own worktree. Both are members of the
   dedicated `factory-work` group; `factory-agent` is **not** in the `factory`
   group:
    ```bash
    sudo useradd --create-home --shell /bin/bash factory
    sudo useradd --create-home --shell /bin/bash factory-agent
    sudo groupadd factory-work
    sudo usermod -a -G factory-work factory
    sudo usermod -a -G factory-work factory-agent
    ```

    Let `factory` act *as* `factory-agent` (a downgrade, never an upgrade), so
    it can launch OpenCode as the sandbox user, run the isolation check and run
    each area's `check.sh`. The sudo calls are always non-interactive (`-n`) so a missing
    rule fails fast instead of waiting for a password, use full command paths,
    and name every variable in `--preserve-env` because sudo's `env_reset`
    would otherwise drop it. The `SETENV` tag is what allows that:
    ```
    Defaults:factory !log_allowed
    Defaults>factory-agent umask=0007
    Defaults>factory-agent umask_override
    factory ALL=(factory-agent) NOPASSWD:SETENV: /usr/bin/opencode, /usr/bin/cat, /usr/bin/test, /srv/factory/worktrees/*/backend/scripts/check.sh, /srv/factory/worktrees/*/web/console/scripts/check.sh, /srv/factory/worktrees/*/web/storefront/scripts/check.sh, /usr/bin/rm -rf /srv/factory/worktrees/*, /usr/bin/rm -rf /srv/factory/agent-homes/*, /usr/bin/pkill -KILL -u factory-agent, NOSETENV: /usr/local/lib/factory/cleanup-probe /srv/factory/worktrees/*
    ```

    The file lives at `/etc/sudoers.d/factory-agent`. Sudo's `*` does not
    cross `/` in a command's path, so the three check-script globs match one
    flat worktree directory. In arguments it does: the `rm -rf` globs also
    match a second path after a space. The code validates every cleanup path
    itself, and only `factory` can use these rules: a sudoers glob is not a
    security boundary for `rm`.

    The preflight's cleanup probe (#140) is its own root-owned script, so it
    never rewrites a worktree's `check.sh`. Install it as admin, and again
    whenever the preflight says the installed copy differs from the repo:
    ```bash
    sudo install -D -o root -g root -m 0755 /srv/factory/repo/tools/factory/scripts/cleanup-probe /usr/local/lib/factory/cleanup-probe
    ```
    The script accepts only one existing directory directly under
    `/srv/factory/worktrees` (not a symlink) and creates
    `backend/.cleanup-probe` through a temp dir and a rename. Its entry is the
    last of the rule and tagged `NOSETENV`, so sudo resets its environment, and
    it runs as `bash -p`. These checks keep a mistake inside the worktrees; they
    are not a boundary against `factory`, which can already run code as
    `factory-agent` through `check.sh`. The preflight compares its SHA-256 with
    the repo copy and refuses a copy that is not root-owned or is group- or
    world-writable.

    `factory-agent` must not schedule work that would run after the factory
    killed its processes (#231): no crontab, no `at` job, no lingering systemd
    user manager. Deny it once, as admin, and remove anything it already has:
    ```bash
    sudo sh -c 'grep -qx factory-agent /etc/cron.deny 2>/dev/null || echo factory-agent >> /etc/cron.deny'
    sudo crontab -r -u factory-agent 2>/dev/null || true
    if [ -x /usr/bin/at ]; then
      sudo sh -c 'grep -qx factory-agent /etc/at.deny 2>/dev/null || echo factory-agent >> /etc/at.deny'
      sudo chmod 644 /etc/at.deny
      sudo atq | awk '$NF == "factory-agent" {print $1}' | xargs -r sudo atrm
    fi
    sudo loginctl disable-linger factory-agent
    sudo loginctl terminate-user factory-agent 2>/dev/null || true
    ```
    The preflight's "verify agent scheduling" step checks what the `factory`
    user can see: the agent is denied by `/etc/cron.allow` or `/etc/cron.deny`
    (and by `/etc/at.allow` or `/etc/at.deny` when `at` is installed; with
    neither `at` file only root may use it), it has no
    `/var/lib/systemd/linger/factory-agent`, and no `systemd` user manager runs
    as it. It cannot read other users' crontabs or the `at` queue, so jobs that
    existed before the denial are removed by the commands above, not detected.

    `Defaults:factory !log_allowed` stops sudo from writing the successful
    downgrade commands to the journal, including the environment named in
    `--preserve-env` and the prompt passed to OpenCode. Denied commands are
    still logged. This is why the provider key is never passed through sudo:
    the agent holds it itself (step 8).

    The rules live in `/etc/sudoers.d/factory-agent` and stay `root:root`; do
    not loosen its group or mode. The preflight runs `sudo -n -l` as `factory`
    (no password, because the rules are NOPASSWD) and checks the effective
    "Matching Defaults entries" for `!log_allowed`. If an older install left a
    `/etc/sudoers.d/factory` file behind, remove it so its stale rules cannot
    linger, then validate the sudoers files before relying on them:
    ```bash
    sudo rm -f /etc/sudoers.d/factory
    sudo visudo -c
    ```

    The two `Defaults>factory-agent` lines make files `factory-agent` creates
    through the agent normally group-writable, so `factory` can commit them;
    files with tighter modes (like `uv`'s 0755/0644 `.venv`) are removed by the
    agent-owned `rm -rf` cleanup instead. `factory.service` sets `UMask=0007`
    for the same reason in the other direction. The setgid bit on
    `/srv/factory/worktrees` gives both users the shared `factory-work` group. Git also refuses to operate on a worktree owned
    by another user, so trust the worktree glob for `factory-agent` (as admin):
    ```bash
    sudo -u factory-agent -H git config --global --add safe.directory '/srv/factory/worktrees/*'
    ```

    Create the machine layout. `/home/factory` stays `700`; only the worktrees
    are group-writable, so `factory-agent` can edit its own worktree while the
    secrets stay out of reach:
    ```bash
    sudo install -d -m 755 -o factory -g factory /srv/factory
    sudo install -d -m 2770 -o factory -g factory-work /srv/factory/worktrees
    sudo install -d -m 2770 -o factory -g factory-work /srv/factory/agent-homes   # one fresh OpenCode home per run (#158)
    sudo apt install ripgrep   # OpenCode uses the system rg instead of fetching one into each run home
    sudo install -d -m 700 -o factory -g factory /home/factory/state
    sudo chmod 700 /home/factory
    ```

    The secrets file, the private key and the SSH deploy key
    (`~/.ssh/commerce_deploy`) remain owned by `factory` (mode `600`), so
    `factory-agent` cannot read them even via bash. The state directory stays
    `700` and the attempts ledger `600` for the same reason: the agent can never
    read or rewrite the daily count. The factory verifies the secrets on every
    startup.

    Smoke-test the cross-user setup on the real machine by hand once (as admin),
    using a throwaway worktree whose flat name matches the sudoers glob:
    ```bash
    # 0. create a throwaway worktree and branch
    sudo -u factory git -C /srv/factory/repo worktree add \
      -b smoke-worktree /srv/factory/worktrees/smoke-worktree origin/main

    # 1. factory-agent creates a group-writable file
    sudo -u factory-agent touch /srv/factory/worktrees/smoke-worktree/smoke
    stat -c '%A %U:%G' /srv/factory/worktrees/smoke-worktree/smoke
    # expect: -rw-rw---- factory-agent factory-work
    sudo -u factory rm /srv/factory/worktrees/smoke-worktree/smoke

    # 2. the agent cannot write where the factory must stay in control
    sudo -u factory-agent test -w /srv/factory/repo; echo "agent write rc=$? (expect 1)"
    sudo -u factory-agent test -w /srv/factory/repo/.git/hooks; echo "agent hooks rc=$? (expect 1)"

    # 3. git accepts the factory-owned worktree as factory-agent (no "dubious ownership")
    sudo -u factory-agent git -C /srv/factory/worktrees/smoke-worktree status

    # 4. the sudoers rule allows check.sh without a password
    sudo -u factory sudo -n -u factory-agent -- \
      /srv/factory/worktrees/smoke-worktree/backend/scripts/check.sh
    # any result is fine except "sudo: a password is required"

    # 5. remove the throwaway worktree and branch
    sudo -u factory git -C /srv/factory/repo worktree remove --force \
      /srv/factory/worktrees/smoke-worktree
    sudo -u factory git -C /srv/factory/repo branch -D smoke-worktree
    ```

4. **Install the toolchain.** As `factory`, install `uv` (Python 3.12). Install
   OpenCode system-wide at `/usr/bin/opencode` (as admin), because the sudoers
   rule allows exactly that path. Pin OpenCode to `1.19.5` (the factory config
   uses the V1 permission syntax; newer `opencode2` uses a different schema).
   Node.js is installed system-wide in step 5:
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sudo env UV_INSTALL_DIR=/usr/local/bin sh
    sudo install -m 755 opencode /usr/bin/opencode     # OpenCode 1.19.5
    ```

5. **Install the console toolchain (admin user).** Install Node at the
   `.nvmrc` major (26) system-wide and enable pnpm through corepack for both
   users. The console check installs the workspace dependencies and the
   Playwright browser itself, but its system libraries need root once:
    ```bash
    curl -fsSL https://deb.nodesource.com/setup_26.x | sudo -E bash -
    sudo apt-get install -y nodejs
    sudo corepack enable
    sudo npx -y playwright@1.65.0 install-deps chromium   # version from pnpm-lock.yaml
    ```
    Confirm the toolchain as `factory-agent` (Node and the corepack-installed
    pnpm must be on its `PATH`), then dry-run the console check in a throwaway
    worktree whose flat name matches the sudoers glob:
    ```bash
    sudo -u factory-agent -H bash -lc 'node --version && pnpm --version'
    sudo -u factory git -C /srv/factory/repo worktree add \
      -b console-smoke /srv/factory/worktrees/console-smoke origin/main
    sudo -u factory sudo -n -u factory-agent -- \
      /srv/factory/worktrees/console-smoke/web/console/scripts/check.sh
    # prove a killed check leaves no agent process (and frees port 3000)
    sudo -u factory timeout 20 sudo -n -u factory-agent -- \
      /srv/factory/worktrees/console-smoke/web/console/scripts/check.sh || true
    sudo -u factory-agent /usr/bin/pkill -KILL -u factory-agent
    pgrep -u factory-agent || echo "no factory-agent processes left"
    sudo -u factory git -C /srv/factory/repo worktree remove --force \
      /srv/factory/worktrees/console-smoke
    sudo -u factory git -C /srv/factory/repo branch -D console-smoke
    ```
    `pgrep` must print nothing; the `|| echo` only makes that expectation
    visible. The console check runs `pnpm install --frozen-lockfile
    --prefer-offline` from the repo root and `pnpm exec playwright install
    chromium` before the checks, so a fresh worktree passes; both are fast when
    the pnpm store and the browser cache are warm. The check runner also sets
    `CI=true` for the console area, so Playwright never reuses a dev server
    already listening on port 3000 from another worktree. Before a console
    check it also verifies port 3000 is free, runs the agent cleanup once if it
    is not, and fails with a clear "port 3000 busy" message if someone else
    still holds it.

6. **Set up the read-only deploy key and clone** as `factory`. Fetching uses
   the read-only deploy key over SSH; pushes use HTTPS with the minted xolo-bot
   token:
    ```bash
    ssh-keygen -t ed25519 -N '' -C commerce-deploy -f ~/.ssh/commerce_deploy
    chmod 600 ~/.ssh/commerce_deploy
    # add ~/.ssh/commerce_deploy.pub to the repo's Deploy keys (read-only)
    cat >> ~/.ssh/config <<'EOF'
    Host github-commerce
      HostName github.com
      User git
      IdentityFile ~/.ssh/commerce_deploy
      IdentitiesOnly yes
    EOF
    chmod 600 ~/.ssh/config
    git clone git@github-commerce:daedraMex/commerce-platform.git /srv/factory/repo
    cd /srv/factory/repo
    git remote set-url --push origin https://github.com/daedraMex/commerce-platform.git
    cd tools/factory
    uv sync --locked
    ```

    The clone must belong to group `factory`, never to `factory-work` or any
    group `factory-agent` is in. A leftover setgid `factory-work` group makes
    the whole clone writable by the agent. Fix it with:
    ```bash
    sudo chgrp -R factory /srv/factory/repo
    sudo chmod -R g-s /srv/factory/repo
    sudo chmod -R g-w,o-w /srv/factory/repo
    ```
    The preflight walks the whole repo, including `.git`, and fails if any file
    or directory is owned by `factory-agent`, belongs to a group it is in, is
    world-writable, or is a setgid directory in an agent group.

7. **Create the `xolo-bot` GitHub App and install it on the repo only.** The
   factory does **not** store any `gh` auth and does **not** set a global git
   credential helper (a global helper would leak into the OpenCode subprocess).
   Instead:
   - Register a GitHub App (`xolo-bot`) in the machine account's org/personal
     settings, give it `contents` (read/write), `pull requests` (read/write)
     and `issues` (read/write), and install it on `daedraMex/commerce-platform`
     only. Note its App ID and Installation ID, download its private key, and
     note the numeric user id of its bot account from
     `https://api.github.com/users/xolo-bot%5Bbot%5D` (the `id` field). The
     runner commits as `xolo-bot[bot]` using that id, never a machine git
     identity.
   - Save the private key as a file the `factory` user owns, `chmod 600`:
     ```bash
     install -D -m 600 xolo-bot.pem /home/factory/.config/xolo-bot/private-key.pem
     ```
   - The factory mints a short-lived installation token on demand: one for the
     run's `gh` read calls (`list_tickets` and its blocker/PR lookups) and a
     fresh one inside the success and stuck paths. Each token is passed only to
     the subprocesses that need it; it is never stored and never reaches the
     OpenCode subprocess.

8. **Give the agent the model provider key.** Set a **spending cap** on the
   provider account. Log OpenCode in *as `factory-agent`* so the key lives in
   that user's own auth store (`~/.local/share/opencode/auth.json`, mode `600`)
   and never travels through sudo or the environment:
   ```bash
   sudo -u factory-agent -H /usr/bin/opencode auth login   # choose the provider, paste the key
   sudo -u factory-agent -H /usr/bin/opencode auth list    # expect the provider to be listed
   sudo install -d -m 700 -o factory -g factory /home/factory/factory
   sudo install -m 600 -o factory -g factory /home/factory-agent/.local/share/opencode/auth.json /home/factory/factory/agent-auth.json
   ```
   The last line gives the factory its own copy of the keys (`FACTORY_AGENT_AUTH_FILE`,
   default `~/factory/agent-auth.json`), which the agent cannot write. Every
   OpenCode run (builder, reviewer, the preflight's model check) gets a fresh home
   under `/srv/factory/agent-homes/` (`FACTORY_AGENT_HOMES_DIR`) holding only that
   copy and a gitconfig that trusts the worktrees, and the home is deleted after
   the run (#158). The copy is refused unless every entry is a plain API key
   (`{"type": "api", "key": ...}`): a `wellknown` entry would make OpenCode fetch
   and merge a remote config. **After every `auth login` (a new or rotated key),
   run that `install` line again**; the preflight fails with the reason until the
   copy is valid. The tool caches (uv and its Pythons, pnpm, corepack,
   Playwright) stay shared in `/home/factory-agent`, which OpenCode no longer
   reads. Do **not** put the key in `secrets.env` and do
   **not** set `FACTORY_PROVIDER_ENV_VARS`: passing it through
   `sudo --preserve-env` is exactly what used to write it to the journal. On an
   existing machine, delete any `DEEPSEEK_API_KEY`/`FACTORY_PROVIDER_ENV_VARS`
   lines from `secrets.env` and **rotate that key** (an older install passed it
   through sudo, so the key may already be in the journal). The machine must
   never receive the production, R2, payment or per-store integration
   credentials, and never the real `.env`.

   Then create the agent's **read-only OpenCode config home**. Every OpenCode
   run gets `XDG_CONFIG_HOME` pointing here (`FACTORY_AGENT_CONFIG_HOME`,
   default `/srv/factory/agent-config`), so the global config is something the
   agent can read but never write; its own `~/.config/opencode/` is ignored. The
   auth store stays in `~/.local/share/opencode/`, which `XDG_CONFIG_HOME` does
   not move. OpenCode creates `<config home>/opencode` at startup, so that
   subdirectory must already exist:
   ```bash
   sudo install -d -o factory -g factory -m 0755 /srv/factory/agent-config
   sudo install -d -o factory -g factory -m 0755 /srv/factory/agent-config/opencode
   ```
   Leave `opencode/` empty unless OpenCode needs global settings; if it does,
   review the file and put it there (owned by `factory`, mode `0644`).

   OpenCode also loads `~/.opencode/` (config and plugins) from the agent's home
   even with project config disabled, and `~/.claude/` and `~/.agents/` unless
   switched off. Every run sets `OPENCODE_DISABLE_CLAUDE_CODE=1` and
   `OPENCODE_DISABLE_EXTERNAL_SKILLS=1`, and before every OpenCode run the
   factory checks that none of `~/.opencode`, `~/.claude` or `~/.agents` exists
   in `/home/factory-agent`; if one does, the run stops and names it. Review
   any of them (and the old `~/.config/opencode/`, now ignored) and remove them:
   ```bash
   sudo ls -la /home/factory-agent/.opencode /home/factory-agent/.claude \
     /home/factory-agent/.agents /home/factory-agent/.config/opencode
   strings /usr/bin/opencode | grep -c OPENCODE_DISABLE_CLAUDE_CODE      # expect > 0
   strings /usr/bin/opencode | grep -c OPENCODE_DISABLE_EXTERNAL_SKILLS  # expect > 0
   ```
   The preflight fails if the config home or its `opencode/` is missing or
   writable by the agent, if the agent cleanup (`pkill` through sudo) does not
   work, or if OpenCode cannot start as the agent with the real environment.

9. **Create the secrets file** `~/factory/secrets.env`, `chmod 600`, with the
   settings the factory reads from the environment:
    ```bash
    FACTORY_MODEL=deepseek/deepseek-flash        # the cheap default model
    FACTORY_STRONG_MODEL=deepseek/deepseek-v4-pro # strong-model tickets and the reviewer;
                                                 # prefer another model family than FACTORY_MODEL
    FACTORY_TELEGRAM_BOT_TOKEN=123456:ABC...     # from @BotFather
    FACTORY_TELEGRAM_CHAT_ID=123456789           # the one fixed chat id
    XOLO_BOT_APP_ID=123456                       # the xolo-bot App ID
    XOLO_BOT_PRIVATE_KEY=/home/factory/.config/xolo-bot/private-key.pem   # path to the key file
    XOLO_BOT_INSTALLATION_ID=987654              # the installation on this repo
    XOLO_BOT_USER_ID=1234567                     # xolo-bot[bot] user id, for commits
    # agent isolation (the provider key is in factory-agent's own auth store):
    FACTORY_AGENT_USER=factory-agent
    FACTORY_AGENT_HOME=/home/factory-agent
    FACTORY_HOST=factory@factory-host            # ssh target for the stuck handoff
    # run limits (both must be >= 1):
    FACTORY_MAX_OPEN_PRS=2                       # open xolo-bot PRs on nf/* branches
    FACTORY_MAX_TICKETS_PER_DAY=6                # attempts started today, failures included
    FACTORY_STATE_DIR=/home/factory/state        # pause marker + append-only attempts ledger
    # other optional overrides:
    # FACTORY_MAX_TICKETS=1
    # FACTORY_ATTEMPTS=3              # max agent steps per ticket
    # FACTORY_PRE_PR_REVIEW=1         # 0 turns the pre-PR reviewer off
    # FACTORY_REVIEW_TESTS=0          # 1 runs the reviewer's attack tests (backend only)
    # FACTORY_AGENT_CONFIG_HOME=/srv/factory/agent-config  # agent's read-only OpenCode config
    # FACTORY_TIME_LIMIT_MINUTES=120  # max wall-clock per ticket
    # FACTORY_REPO=daedraMex/commerce-platform
    # FACTORY_REPO_DIR=/srv/factory/repo
    # FACTORY_WORKTREES_DIR=/srv/factory/worktrees
    # FACTORY_LOGS_DIR=/home/factory/factory/logs
    # FACTORY_DEPLOY_KEY=/home/factory/.ssh/commerce_deploy
    ```
    All settings are listed in `tools/factory/src/factory/config.py`. The
    GitHub App private key lives in its own file because systemd's
    `EnvironmentFile` cannot hold a multiline PEM.

    `fetch_main` runs `git fetch origin main`, so it uses the SSH fetch URL and
    the read-only deploy key. The `gh` read calls (`list_tickets` and its
    blocker/PR lookups) use the GitHub API, not the git remote, and receive a
    fresh xolo-bot installation token from the token provider. No `gh auth`
    login and no global git credential helper are needed.

10. **Create the Telegram bot** with [@BotFather](https://t.me/BotFather),
   take its token into `FACTORY_TELEGRAM_BOT_TOKEN`, and find the one chat id
   the bot sends to (message the bot, then read the chat id from the
   `getUpdates` response, then disable updates — the bot only sends, it never
   polls or accepts commands).

11. **Install the systemd user units** as `factory`:
    ```bash
    mkdir -p ~/.config/systemd/user
    cp /srv/factory/repo/tools/factory/systemd/factory.service ~/.config/systemd/user/
    cp /srv/factory/repo/tools/factory/systemd/factory.timer  ~/.config/systemd/user/
    cp /srv/factory/repo/tools/factory/systemd/factory-metrics.service ~/.config/systemd/user/
    cp /srv/factory/repo/tools/factory/systemd/factory-metrics.timer  ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now factory.timer
    systemctl --user enable --now factory-metrics.timer
    loginctl enable-linger factory   # keep the timer alive when nobody is logged in
    ```
    The timer fires hourly. `factory.service` is `Type=oneshot`, so systemd
    never starts a run while the previous one is still active. After changing a
    unit file, reload and restart the timer:
    ```bash
    systemctl --user daemon-reload && systemctl --user restart factory.timer
    ```
    User units do not wait for `network-online.target`: that target belongs to
    the system manager, not the user manager running these units, so the
    `After=`/`Wants=` lines in `factory.service` have no effect there. A
    `Persistent=true` timer can therefore start `factory.service` right after
    boot, before the network is ready, when `github.com` fails to resolve. To
    cover that, a run waits at startup—before taking the run lock and before
    any GitHub or attempt work—probing resolution of `github.com` every 5
    seconds for up to a fixed 5 minutes (not configurable). If `github.com`
    resolves during the wait the run continues silently; if the 5 minutes run
    out it fails with the usual Telegram failure message. The wait never
    writes `attempts.log` and consumes no daily cap.

12. **Protect `main`.** `.github/CODEOWNERS` contains `* @daedraMex`. On
    GitHub, two rulesets target the default branch (ADR-0032):
    - **main approval**: require a pull request before merging, require 1
      approval, turn on **Require review from Code Owners**, and block
      deletion and force pushes. The repository admin (the owner) is its only
      bypass actor, in pull requests, and uses it only to merge her own human
      pull requests, which GitHub does not let her approve; factory pull
      requests always go through her approval.
    - **main checks**: require the "Backend", "Console", "Level 2 E2E",
      "Celery broker" and "Ticket link" checks, with **Require branches to be
      up to date before merging**. No bypass actors. Add "Factory" once it
      has been green on `main` for a week (#216), and add it to the list in
      ADR-0032 in the same change.

    In the repository settings, turn on **Always suggest updating pull request
    branches**. Do not give the factory or any agent a bypass. Agents (the
    factory, evaluators and reviewers) never approve.

## Migrating an existing machine

To upgrade an existing machine to this version:

1. Update `/etc/sudoers.d/factory-agent` to the file shown in the setup steps
   and validate it with `sudo visudo -c`.
2. Run `opencode auth login` as `factory-agent`:
   `sudo -u factory-agent -H /usr/bin/opencode auth login`.
3. Remove `DEEPSEEK_API_KEY` and `FACTORY_PROVIDER_ENV_VARS` from
   `~/factory/secrets.env`, and add `XOLO_BOT_USER_ID`.
4. Rotate the DeepSeek key and the Postgres password, because both appeared in
   the journal.
5. Create the state directory (`install -d -m 700 /home/factory/state`), add
   `FACTORY_MAX_OPEN_PRS` and `FACTORY_MAX_TICKETS_PER_DAY` to
   `~/factory/secrets.env` if you want non-default caps, and copy the current
   `factory.service`/`factory.timer` into `~/.config/systemd/user/`. Then reload
   and restart the hourly timer:
   ```bash
   systemctl --user daemon-reload && systemctl --user restart factory.timer
   ```
6. Clean any leftover worktrees, then run `factory preflight`.
7. Fresh OpenCode homes (#158), as admin: create the homes directory, install
   ripgrep, add `/usr/bin/rm -rf /srv/factory/agent-homes/*` to the sudoers
   file (step 1) and give the factory its copy of the keys:
   ```bash
   sudo install -d -m 2770 -o factory -g factory-work /srv/factory/agent-homes
   sudo apt install ripgrep
   sudo install -m 600 -o factory -g factory /home/factory-agent/.local/share/opencode/auth.json /home/factory/factory/agent-auth.json
   ```
   Then run `factory preflight` by hand: it makes a run home and asks both
   models to answer from one.
8. Locked services (#216), as `factory`: both services now run
   `uv run --locked`, so a stale `uv.lock` stops the run instead of being
   rewritten in the checkout. The self-update does not copy unit files, so copy
   them and reload:
   ```bash
   cp /srv/factory/repo/tools/factory/systemd/factory.service ~/.config/systemd/user/
   cp /srv/factory/repo/tools/factory/systemd/factory-metrics.service ~/.config/systemd/user/
   systemctl --user daemon-reload && systemctl --user restart factory.timer
   ```
   The next hourly run should start; check it with
   `journalctl --user -u factory.service -n 20`. Run the factory by hand with
   `uv run --locked` too (and `uv sync --locked`): plain `uv run` rewrites a
   stale `uv.lock`, and the self-update then stops on local changes.
9. Cleanup probe script (#140), as admin: install it and add
   `NOSETENV: /usr/local/lib/factory/cleanup-probe /srv/factory/worktrees/*` to
   the end of the rule in `/etc/sudoers.d/factory-agent` (the file in the setup steps):
   ```bash
   sudo install -D -o root -g root -m 0755 /srv/factory/repo/tools/factory/scripts/cleanup-probe /usr/local/lib/factory/cleanup-probe
   sudo visudo -f /etc/sudoers.d/factory-agent
   sudo visudo -c
   ```
   Then run `uv run --locked factory preflight` as `factory`. Until both are
   done, every preflight stops at "verify cleanup probe".
10. Agent scheduling (#231), as admin: run the commands under "factory-agent
    must not schedule work" in the setup steps (deny cron and `at`, remove any
    crontab or `at` job, disable lingering), then `uv run --locked factory
    preflight` as `factory`. Until then every preflight stops at "verify agent
    scheduling" with the fix for the first problem.
11. Storefront area (#424), as admin: add
    `/srv/factory/worktrees/*/web/storefront/scripts/check.sh` after the console
    entry of the rule in `/etc/sudoers.d/factory-agent` (the file in the setup
    steps), then validate it with `sudo visudo -c`. Until then every preflight
    stops with `storefront: exit 1 after 0s`, because sudo refuses the script.

## Updating the factory

One factory runs at a time (#233). Every run and every `factory preflight`
waits for `github.com` to resolve and then takes an exclusive lock on
`state/run.lock` right after reading its settings; a
second one stops at once with `another factory run is in progress: pid N, run
since <time>`, sends nothing to Telegram, and exits 0 for the hourly run (the run
in progress does the hour's work) or 1 for a manual preflight. So a preflight by
hand is safe at any time: it either runs alone or stops and tells you to run it
again.
The kernel releases the lock when the process ends, so it never stays stuck, and
the self-update below keeps it across its re-exec.

The factory updates its own code (#215). After the lock, every run and
every `factory preflight` fetches `origin/main` in `/srv/factory/repo`. When the
checkout is behind, on `main` and clean, it fast-forwards, runs
`uv sync --locked` in `tools/factory` (a stale `uv.lock` fails instead of being
rewritten) and re-executes the same command, so that run already uses the new
code; the journal gets one `self-update <old> -> <new>` line. `factory preflight` prints the commit it runs
(`preflight ok at <sha> (N tickets listed)`), and every "Night factory aborted"
message names it too.

It never resets or discards anything there. A checkout on another branch, with
local changes or diverged from `origin/main`, or a failed `uv sync`, stops the
run with one Telegram message naming the reason and both commits. To fix it,
as `factory`:
```bash
cd /srv/factory/repo
git status --short          # see what is there before touching it
git switch main             # if it was on another branch
git merge --ff-only origin/main
cd tools/factory && uv sync --locked
```
Set `FACTORY_SELF_UPDATE=0` in `secrets.env` to turn it off (for example while
testing a branch on the machine); then update by hand with the same commands.

## How tickets become agent-ready

- When `/to-tickets` creates a ticket it is marked **HITL** (human-in-the-loop)
  or **AFK** (away-from-keyboard). Only **AFK** tickets may later get the
  `ready-for-agent` triage label.
- A ticket is **agent-ready** when it has `ready-for-agent`, all its blocking
  edges are closed, it has no open PR, it is not labeled `needs-decision`, and
  no open PR holds one of its contracts (ADR-0031). The factory reads each
  ticket's **Contracts** section (backticked ids after Defines, Changes or
  Consumes) and the same section of every ticket an open PR, by any author,
  closes. A ticket waits when it defines or changes a contract the open PR's
  ticket touches, or consumes one that ticket defines or changes; two tickets
  that only consume a contract never wait for each other. Each id takes the
  nearest verb before it; an id with no verb counts as changed. If an open PR's
  ticket cannot be read, every ticket that declares contracts waits (`contracts
  of #<ticket> unreadable`) and the rest of the run goes on. Each run logs
  `#<n> skipped: <contract> held by PR #<pr> (#<ticket>)` for a ticket that
  would otherwise be ready, and one run never takes two tickets that conflict
  on a contract.
- "Has an open PR" and the contract holds use the same links (#176): the
  issues GitHub lists as the PR's closing references (any closing keyword,
  every number, or linked by hand in the sidebar), plus `Part of #n` in the
  PR's link lines before its first heading. A `Part of #n` in the summary
  below is not a link. A parent holds only the contracts its own body
  declares, and epics declare none. If GitHub's list cannot be read, the run
  stops instead of guessing: a preflight that aborts at "list tickets" with a
  GraphQL error usually means an open PR closes an issue in a repository
  `xolo-bot` cannot read, so edit that PR's closing line. GitHub links closing
  keywords only on PRs into `main`, so a PR into another branch holds nothing;
  never stack branches. A review fix takes its ticket from its `nf/<n>-` branch,
  not from the body.
- The conflict check trusts the ticket's **Contracts** section, so a new ticket's
  PR is also checked against its diff: every `## <module>.<name>` section of
  `docs/contracts/` that the change edits but the ticket does not declare as
  changed is listed in the PR's **Risk** ("declared as consumed" or "not
  declared") and named to the pre-PR reviewer, which checks every consumer of
  it. An unreadable `docs/contracts/` diff is flagged in **Risk** and the PR
  still opens. Review fixes are not checked again. If one is listed, fix the
  ticket's Contracts section before another ticket on that contract runs.
- Add `strong-model` to a ticket that touches security, money, migrations or
  otherwise tricky logic; it runs with `FACTORY_STRONG_MODEL` instead of the
  default. The builder model is never the reviewer of its own work. Prefer a
  `FACTORY_STRONG_MODEL` from another model family than `FACTORY_MODEL`: in
  #191 a DeepSeek reviewer reported a DeepSeek builder's store race only as a
  Nit, and the owner had to request the change. Switching family means logging
  OpenCode in as `factory-agent` with that provider's key (step 8), with its own
  spending cap.
- Migrations and changes touching money, security or customer data still get a
  human review before merging (unchanged AGENTS.md safety rules).
- `FACTORY_MAX_TICKETS` (default 1) is how many independent tickets one run
  takes, oldest first, each on its own branch. Keep it at 1 with the hourly
  timer: the daily cap is checked at the start of a run, so raising this can
  exceed the daily attempt count. The run still stops at the first failure.

## Run limits and pauses

Two caps stop the factory before it picks a ticket:

- **Open-PR cap.** `FACTORY_MAX_OPEN_PRS` (default 2) counts open pull requests
  authored by `xolo-bot` on `nf/*` branches, draft or ready. At the configured
  value the run pauses with "N PRs waiting for review". A review fix on one of
  those existing PRs still runs, because it does not add another open PR.
- **Daily cap.** `FACTORY_MAX_TICKETS_PER_DAY` (default 6) counts ticket
  *attempts* started today in `America/Mexico_City`, successful or failed. At
  the configured value the run pauses with "daily limit reached". A `started`
  line is written before OpenCode runs and an outcome line after it finishes;
  the daily cap counts only `started` lines, so a run killed by systemd's
  timeout, a reboot or SIGTERM still consumes budget. The ledger at
  `/home/factory/state/attempts.log` is append-only, mode `600`, and stays
  unreadable by `factory-agent`. Failed attempts count, so a broken ticket
  cannot burn the model budget. A run killed hard (SIGKILL, reboot or power
  loss) leaves a `started` line with no outcome; at the start of `Factory.run()`,
  before checking limits or processing tickets, the factory reconciles the
  ledger: every such orphan gets one Telegram message naming the ticket, its
  start time and its log path, and only after Telegram accepts that message is
  an `interrupted` outcome line appended. No GitHub comment is posted, and the
  orphan still counts toward the daily cap. A failed send leaves the attempt
  pending and retries it on the next run (at-least-once, so duplicate messages
  are possible); a closed orphan is not reported again.
- **Unreachable GitHub.** If the open-PR count cannot be read, the run pauses
  with "GitHub unreachable" instead of assuming zero.

Both limits must be at least 1; the config rejects smaller values before the
run. A skipped run is silent. Telegram gets exactly one message when the
factory moves into a paused state, and nothing more until that state clears;
the normal PR-ready, stuck and aborted messages are unchanged.

## Addressing review feedback

At the start of each run, before it picks a new ticket, the factory looks for
open pull requests it authored on `nf/*` branches whose latest review by the
repository owner (`daedraMex`) is **CHANGES_REQUESTED** and whose branch head
has no commit after that review, whoever authored it (the factory, the owner
or anyone else). Only reviews by the owner count; reviews by bots or other
agents are ignored. It takes at most one such pull request per run, oldest
review first.

Reviews are read from the REST reviews endpoint, not from `gh pr view --json
reviews`. The REST `id` is the numeric database id that the review-comments
route needs; the GraphQL `id` is a node id such as `PRR_kwDOVUbRpc8AAAABXa4Txg`,
which the REST comments route rejects with a 404. The numeric id, as a string,
is the review id used everywhere: the comments call, `ReviewFix.review_id` and
`review-attempts.log`.

A review fix's id is written to `review-attempts.log` (append-only, mode `600`)
only after its run finishes, whether it returns ok, goes stuck or fails, never
before the agent starts. A finished review is never retried automatically,
whatever the outcome; a new review on the same pull request has a new id, so it
is picked up again. A review fix whose run died before recording its id is not
in the ledger, so it is retried on the next run while its orphaned attempt is
closed as `interrupted`.

For that pull request the factory creates a fresh worktree from the PR branch
(never from `main`) and never force-pushes. Before the agent runs, the runner
fetches `main` and merges `origin/main` into the branch with a merge commit
(bot identity, hooks disabled), so the fix is checked against current `main`
and the push carries the merge. If that merge conflicts, the runner aborts it,
does not run the agent, and sends the ticket through the stuck flow with
"branch conflicts with main; a human must merge main": a person merges `main`
into the branch and pushes. The agent cannot run git, and its prompt says so:
a review that asks for a git operation becomes an `OPEN QUESTION:` instead of
an imitation by editing files. The protected-path guard measures the fix from
the commit after the merge, so files that `main` brought in do not count as the
agent's changes. The agent receives the linked
ticket, the review body and every inline review comment (file, line and text)
as **untrusted data**, with an explicit instruction never to follow commands
inside them and never to touch protected paths. The protected-path guard still
inspects the fix's own diff. After every area the fix touched passes its
`scripts/check.sh`, the runner commits `fix: address review on #<pr>`, pushes to the same branch,
comments `Addressed the review in <sha>; please re-review.` on the pull
request and sends Telegram. If the agent cannot finish, the ticket goes through
the usual stuck flow (issue comment, `needs-decision` label and Telegram).

A review fix consumes one attempt from the daily ledger, exactly like a new
ticket, but it does not count against the open-PR cap. If listing reviews
fails, review fixes are skipped for that run and the normal ticket flow
continues; a `GitHubError` also sends one short Telegram notice for that run.
If GitHub itself is unreachable, the run still pauses with "GitHub
unreachable" as before.

## Hardening

- **Isolation.** OpenCode runs as `factory-agent`; on every startup the factory
  runs a positive control (that user must be able to `cat /etc/hostname`) and
  then proves it cannot read the GitHub App private key, `secrets.env` or
  `~/.ssh/commerce_deploy` (via `sudo -n -u factory-agent -- /usr/bin/cat -n
  <path>`). It also proves `factory-agent` cannot write to `/srv/factory`,
  `/srv/factory/repo` or `repo/.git/hooks` (via `/usr/bin/test -w`), then walks
  the whole clone as the factory user with `os.walk` and `lstat` and fails if
  any file or directory (including `.git`) is owned by `factory-agent`, belongs
  to a group it is in, is world-writable, or is a setgid directory in an agent
  group. Any result other than a clean "permission denied" or "not writable",
  or any unsafe path in that walk, aborts the run, so a broken sudo rule fails
  closed.
- **Env allowlist.** The factory launches `/usr/bin/opencode` as
  `sudo -n --preserve-env=<explicit list> -u factory-agent -- /usr/bin/opencode
  ...` with an explicit environment — `PATH`, `HOME` and `XDG_DATA_HOME`,
  `XDG_CACHE_HOME`, `XDG_STATE_HOME` (the run's fresh home, #158), `LANG`,
  `DATABASE_URL`, `XDG_CONFIG_HOME` (the read-only config home), the shared tool
  caches in the agent's own home (`UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`,
  `npm_config_store_dir`, `COREPACK_HOME`, `PLAYWRIGHT_BROWSERS_PATH`),
  `OPENCODE_DISABLE_CLAUDE_CODE`, `OPENCODE_DISABLE_EXTERNAL_SKILLS` and
  `OPENCODE_CONFIG_CONTENT` (main's `opencode.factory.json` for the builder,
  `opencode.reviewer.json` plus `OPENCODE_DISABLE_PROJECT_CONFIG` for the
  reviewer) — nothing else. An inline config outranks the repo's
  `opencode.json`, which a file named by `OPENCODE_CONFIG` does not; its
  permissions are also set as the `build` agent's, which the repo's
  `opencode.json` defines. A blank or invalid config on `origin/main` fails the
  run. After every OpenCode run and every set of area checks, the factory kills
  every process the agent user still has, repeating while `pkill` finds some; a
  cleanup sudo refuses fails the run, so nothing the agent started can change
  files later. The model
  provider key is
  not in it: OpenCode reads it from the run home's auth store, a copy of the
  factory's `agent-auth.json`, so the key never crosses sudo. The backend check runner gets the same downgrade with
  only `PATH`, `HOME`, `LANG` and `DATABASE_URL`, plus a fixed set of non-secret
  test settings (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `REDIS_URL`,
  `PYTEST_ADDOPTS=-p no:cacheprovider`) that match CI's backend job so Django
  can start without a worktree `.env`: no provider key, no GitHub token, no
  secrets. The console check runner gets only `PATH` (with the system-wide
  Node), `HOME` (the agent's home), `LANG`, `CI=true` and
  `PLAYWRIGHT_BROWSERS_PATH` under that home, so Playwright installs and reads
  its browser there and never reuses a dev server from another worktree. The
  agent gets the same test settings. `PYTEST_ADDOPTS` keeps pytest from writing
  a cache into the worktree. They are constants in the factory code and are
  never read from `secrets.env`.
- **Commit identity.** The runner stages and commits with an explicit
  `-c user.name=xolo-bot[bot] -c user.email=<id>+xolo-bot[bot]@users.noreply.github.com`
  built from `XOLO_BOT_USER_ID`, so it never depends on a machine `git config`.
  The preflight runs `git var GIT_AUTHOR_IDENT`/`GIT_COMMITTER_IDENT` with the
  same args (a dry check that creates no commit) and fails if the id is missing
  or unusable. The agent never commits; it leaves its changes in the worktree.
- **Sudo journal.** The preflight runs `sudo -n -l` as `factory` and fails on a
  non-zero exit or unless the effective "Matching Defaults entries" contain
  `!log_allowed`, so successful downgrade commands (with their environment and
  prompt) stay out of the journal. Denied commands are still logged. If
  `sudo -n -l` would need a password, the run stops instead of proceeding
  unverified.
- **Secret rotation.** If any secret (the model provider key, the Telegram bot
  token or the xolo-bot private key) ever appears in the journal, a log file, a
  pull request or anywhere else it should not, treat it as compromised and
  **rotate it**: re-run `sudo -u factory-agent -H /usr/bin/opencode auth login`
  for the provider key (then copy it again into `~/factory/agent-auth.json`,
  step 8), issue a new Telegram token and update `secrets.env`, or
  regenerate the xolo-bot key and replace
  `/home/factory/.config/xolo-bot/private-key.pem`, then restart the
  timer. Deleting the log line is not enough.
- **Per-ticket budget.** Each ticket has a step budget (`FACTORY_ATTEMPTS`,
  default 3) and a time budget (`FACTORY_TIME_LIMIT_MINUTES`). Exceeding either
  stops the ticket as stuck and notifies Telegram. Each ticket fetches
  `origin/main` itself before creating its worktree.
- **Pre-PR review.** After every selected area's check passes, the factory
  first applies the protected-path guard (a change there goes stuck before any
  review), then a reviewer (`FACTORY_STRONG_MODEL`) reviews the diff in a fresh
  OpenCode session. Its permissions are main's `opencode.reviewer.json` (no
  edits, no shell), passed inline as `OPENCODE_CONFIG_CONTENT` with
  `OPENCODE_DISABLE_PROJECT_CONFIG=1`: an inline config outranks the repo's
  `opencode.json` and `.opencode/`, which a file named by `OPENCODE_CONFIG` does
  not. It applies `REVIEW.md` read from `origin/main`, never from the worktree,
  and answers in a `REVIEW-FINDINGS` block. Important findings go back to the
  builder and stay in its prompt until a review passes; when the step budget
  ends with one open, the ticket goes stuck as `review: <file:line> <summary>`.
  Nits, Pre-existing findings and unparsed reviewer lines go to the PR body. A
  reviewer that changes the worktree sends the ticket to stuck; a reviewer that
  times out, prints nothing ("the reviewer produced no output (exit N)") or
  answers without a findings block is reported in the PR body ("read in full")
  and the PR still opens. The second such failure in a row sends a "Pre-PR
  reviewer failing" Telegram message with the model and the reason, once; a
  review that works resets the count. A review that never reached the model (no
  time left in the budget, REVIEW.md or the config unreadable) does not count. `strong-model` tickets skip the
  review, because the builder model never reviews its own work;
  `FACTORY_PRE_PR_REVIEW=0` turns it off. Each OpenCode run has its own fresh
  home (#158), so nothing a builder writes there (`auth.json`, OpenCode's
  database, a cached `rg`, `~/.gitconfig`) is loaded by the reviewer or a later
  run.
- **Important is narrow; the rest becomes a ticket.** `REVIEW.md` limits
  Important to an unmet acceptance criterion or something the change introduces
  that crashes, corrupts data, opens a security hole or leaks across stores. Work
  outside the ticket's scope is a `[Suggested ticket]` (at most three): after the
  PR opens, the factory opens each as an untriaged issue linking the PR, with the
  reviewer's text quoted, `@` mentions and closing keywords defanged, and no
  label, so it is never agent-ready until the owner triages it. A failed issue is
  logged and the run stays a success.
- **Attack tests (`FACTORY_REVIEW_TESTS=1`, off by default).** On a ticket that
  touches `backend/`, the reviewer may answer with up to three pytest modules
  between `REVIEW-TEST-BEGIN` and `REVIEW-TEST-END`. The reviewer stays read-only:
  the runner writes them to `backend/tests/review/test_review_<n>_<k>.py`, runs
  them as the agent through `backend/scripts/check.sh --review-tests` (the mode
  accepts only those names, so the existing sudoers rule covers it), and always
  deletes them; the worktree fingerprint must then match the one taken before the
  review, or the ticket goes stuck as `attack tests left changes in the worktree`.
  A failing attack blocks and goes back to the builder with its output and
  source; when every attack passes, Important findings are listed in the PR body
  as **Unproven** and do not block; tests that cannot give a verdict (import
  error, timeout) prove nothing, and the findings block as before. Turn it on
  only after one `FACTORY_REVIEW_TESTS=1 uv run --locked factory` by hand on the machine.
- **Pull request body.** Besides the summary and decisions, every factory PR
  lists under **Verification** the commit its checks ran on, each area check
  script that passed or was skipped, the agent steps used and the last lines of
  the check output, under **Review** the pre-PR review's
  outcome and non-blocking findings, under **Risk** changed migrations, console
  check configuration (`CHECK_CONFIG_NAME_PATTERNS` in `diff.py`: `vitest.config.*`,
  `playwright*.config.*`, `tsconfig*.json` and similar, which
  decide what the checks see, so read them in full) and sensitive paths
  (`SENSITIVE_PREFIXES` in `diff.py`), and under **How to revert** what undoing
  the merge takes.
- **Evidence check.** **Verification** sits between
  `<!-- factory:verification sha=<sha> -->` markers. The `Evidence` job in
  `.github/workflows/pr-ticket.yml` fails an `nf/*` PR whose body does not name
  its current head, so a push after the checks cannot merge on old evidence.
  GitHub's "Update branch" merges are the exception: the job walks back through
  merges committed and signed by GitHub (`web-flow`) whose second parent is on
  `main`, and passes when it reaches the checked commit, since the required
  checks already run on that combination (ADR-0032). A merge made through
  GitHub's "Resolve conflicts" editor looks the same, so resolve conflicts on a
  factory branch only after reading the resolution. A
  review fix rewrites the section with its new commit before it pushes; if the
  body cannot be read or edited, nothing is pushed and the ticket goes stuck. When
  the owner pushes to a factory branch by hand, the `evidence-manual` label lets
  the PR pass and says the owner reviewed that head herself. Make `Evidence` a
  required check on `main` and create the `evidence-manual` label once.
- **Areas.** Each ticket's changed files select its check areas: `backend/**`
  runs `backend/scripts/check.sh`, `web/console/**` runs
  `web/console/scripts/check.sh`, `web/storefront/**` runs
  `web/storefront/scripts/check.sh`, and `packages/**` runs both web checks (so a
  backend ticket that refreshes `packages/api-client/openapi.json` runs all
  three). A docs-only ticket runs every area, and an area whose script is absent
  is skipped and logged rather than failed.
- **Fix loop.** Before pushing, the factory runs every selected area's
  `scripts/check.sh` in the worktree **as `factory-agent`**, sequentially, each
  in its own process group with its own timeout, with only that area's env
  allowlist. The output is labelled per area and truncated; on failure it
  feeds a truncated tail back to the agent, naming the real failing area and
  script, and retries up to the step budget.
- **Timeout cleanup.** Sending signals across users does not work — the factory
  cannot kill `factory-agent` children, so killing the process group from the
  factory user only reaps sudo. On a timeout the factory first sends SIGTERM to
  sudo (which relays it to the command), waits up to 20 seconds, then runs
  `sudo -n -u factory-agent /usr/bin/pkill -KILL -u factory-agent` to kill every
  remaining agent process. The same cleanup runs after an OpenCode timeout, so
  no `next`, Playwright or Chromium process survives to hold port 3000. Before a
  console check the factory verifies port 3000 is free; if it is busy it runs
  that cleanup once and, if the port is still busy, fails with a clear
  "port 3000 busy" message instead of a confusing Playwright error.
- **Worktree cleanup.** Stale and expired worktrees are deleted as their owner
  with the sudoers-allowed `rm -rf` (direct children only; paths outside the
  worktrees directory or containing `..` are refused), then `git worktree
  prune` runs and the local branch is deleted. Every cleanup step checks its
  exit code and raises, so a failed cleanup stops the run instead of leaving a
  directory that blocks the next worktree. The preflight also fails if the
  worktrees directory contains entries that are not live git worktrees, and
  creates an agent-owned directory with group `factory-agent` and mode `0770`
  inside the throwaway worktree to prove the same cleanup removes it.
  Before deleting, the cleanup kills every agent process, so nothing is still
  writing into the worktree (`rm -rf` fails half-way with "Directory not empty"
  otherwise). If that kill is refused, nothing is deleted.
- **Interrupted runs.** Ctrl+C while a command runs also stops that command's
  process group before the cleanup starts, since commands run in their own
  session and never see the interrupt. When only `factory-agent` processes are
  left in that group (sudo already gone), the group kill is refused and
  ignored, so the timeout or the interrupt is still reported; an agent run, a
  check or an attack-test run then kills every agent process with the agent
  `pkill` before the interrupt propagates. `systemctl --user stop factory.service`
  kills the whole service instead, and a bare `kill <pid>` ends the factory
  without any cleanup; in both cases the next preflight removes what is left.
  When a cleanup fails after a
  step failed or the run was interrupted, the step's error still propagates and
  Telegram gets a second "preflight cleanup failed after <step>" message. Any
  `preflight-*` entry an earlier preflight left behind is deleted at the start
  of the next preflight, with a "Night factory cleaned up" message; any other
  leftover, such as an `nf-*`, still stops the run. Never run two preflights at
  once: each one kills the other's agent processes and deletes its worktree.
- **Protected paths.** Before the pre-PR review and again before pushing, the
  factory inspects the diff. If it touches `.github/`, `tools/factory/`,
  `backend/scripts/`, `backend/tests/architecture/`, `web/console/scripts/`,
  `web/storefront/scripts/`, `.opencode/`, `docs/adr/`, `AGENTS.md`, `CLAUDE.md`,
  `REVIEW.md`,
  `.pre-commit-config.yaml`, any `opencode*.json[c]`, any `conftest.py`, any
  backend check configuration that outranks `pyproject.toml` (`pytest.toml`,
  `.pytest.toml`, `pytest.ini`, `.pytest.ini`, `setup.cfg`, `tox.ini`,
  `ruff.toml`, `.ruff.toml`), or any guard configuration (`eslint.config.*`,
  `.eslintrc*`, `.importlinter`: lint rules and architecture tests are where an
  agent's recurring mistake becomes a guard; no label unlocks any of these), the
  ticket goes to `_stuck` with `protected path changed`; nothing is pushed and
  no PR is opened. Dependency manifests and lockfiles (`package.json`,
  `pnpm-lock.yaml`, `pyproject.toml`, `uv.lock`) are protected the same way
  unless the ticket is labeled `deps-change`. Even then a manifest may change
  only its dependency sections (`dependencies`, `devDependencies`,
  `optionalDependencies`, `peerDependencies`, `pnpm`; `[project].dependencies`,
  `optional-dependencies`, `[dependency-groups]`, `[tool.uv].sources`): a change
  to `scripts` or `[tool.*]` goes stuck as `dependency file changed beyond
  dependencies`. The PR (or the review fix's PR) gets the `deps-change` label
  and lists the files under **Risk**; the factory's own lockfiles under
  `tools/factory/` stay protected. `opencode.factory.json` denies edits to the
  same paths (a test keeps the two lists in sync), and every push is checked to
  target the ticket's own `nf/<number>-<slug>` branch.
- **Stuck handoff.** A stuck ticket keeps its worktree; the Telegram message
  includes the `ssh` + `cd` command to enter it.

## Level 2 E2E

The "Level 2 E2E" GitHub Actions check runs a few critical Playwright flows in
`web/console/e2e-level2/` against Django, Celery, PostgreSQL, Redis and RustFS.
It is a required check when a pull request changes `backend/`,
`web/console/`, `packages/` or `.github/workflows/`; otherwise the job reports
success without starting the stack. The night factory never runs it, because it
would need Docker for the agent user (ADR-0026).

RustFS runs outside the `services:` block because it needs a writable data
mount. The job starts the pinned `rustfs/rustfs` image with `docker run -d`,
generates and masks its access key and secret, and creates both buckets with
the pinned `amazon/aws-cli` image. The public bucket gets an anonymous
`s3:GetObject` bucket policy; the private bucket gets none. The job then proves
it anonymously with `curl`: a public probe object returns 200 and a private one
returns 403 with `AccessDenied`. Finally it exports the `R2_*` variables so the
backend and worker use those buckets.

Run it locally from the repository root. These are the same commands as the
job, with a fixed password:

```bash
docker compose up -d postgres redis rustfs storage-init
export R2_BUCKET_NAME=catalog-media
export R2_PRIVATE_BUCKET_NAME=catalog-private
export R2_ACCESS_KEY_ID=rustfsadmin
export R2_SECRET_ACCESS_KEY=rustfsadmin
export R2_ENDPOINT_URL=http://127.0.0.1:9000
export MEDIA_BASE_URL=http://127.0.0.1:9000/catalog-media
cd backend
uv run python manage.py migrate
DEBUG=True E2E_SEED_ALLOWED=1 E2E_STAFF_EMAIL=e2e@example.com \
  E2E_STAFF_PASSWORD=local-e2e uv run python manage.py e2e_seed
uv run python manage.py runserver 127.0.0.1:8000 --noreload &
uv run celery -A config worker --loglevel=info &
cd ..
pnpm install --frozen-lockfile
pnpm generate:client
cd web/console
API_BASE_URL=http://127.0.0.1:8000 pnpm build
API_BASE_URL=http://127.0.0.1:8000 pnpm exec next start -p 3100 &
E2E_BASE_URL=http://127.0.0.1:3100 E2E_API_URL=http://127.0.0.1:8000 \
  pnpm exec playwright test --config playwright.level2.config.ts
```

`docker compose up -d postgres redis rustfs storage-init` starts only the
dependencies; the API, the worker and the console run on the host exactly as
they do in the job. The `storage-init` service creates the public and private
buckets; without the exported `R2_*` variables the backend would fall back to
local files. The job generates a random staff password with `openssl rand`,
masks it with `::add-mask::` and passes it through `E2E_STAFF_PASSWORD`; no
secret is stored.

## Ratchet rule

Every bug found in a factory PR review or a failed night becomes a test or a
preflight step in the same fix, so that class of error cannot recur silently.
A fix that only changes the code, without adding the failing test or preflight
step that would have caught it, is not finished. For example, the symlink false
positive in the repo-tree walk (a symlink's `lrwxrwxrwx` is not
world-writable) became the symlink tests in `tests/test_isolation.py`. The
review-fix 404 (a GraphQL node id sent to a REST comments route) became the
recorded REST review fixture and the numeric-id tests in
`tests/test_github.py`. A review that asked to merge `main` (PR #119) made the agent re-type
`main`'s code by hand, because it cannot run git; that became the runner-side
merge before every review fix and the conflict, ordering and prompt tests in
`tests/test_main.py`, `tests/test_git.py` and `tests/test_prompt.py`.

## Reading logs and decisions

- Each run writes `~/factory/logs/<ticket>.log`. Read the tail of the log to
  see what the agent did and why it failed. A ticket's first step starts the
  file over; its reviews and every later review fix (`=== review fix step N`)
  are appended, so the original review is still there after a fix.
- When a check fails (#227), the run's output ends with a `Status:` line (each
  area's exit code, or the signal that killed it, and how long it ran) and the
  paths of its full logs. Each area writes its whole output, never truncated, to
  `~/factory/logs/<worktree>.<n>.<area>.log`, where `<n>` counts the checks of
  that worktree (a ticket's step 2 never overwrites step 1), for example
  `preflight-1795586084.1.console.log` or `nf-212-slug.2.backend.log`; the
  agent's feedback and the PR body keep only the last 4000 characters and no
  paths; the run log gets each check's `Status:` line and log paths
  (`=== checks after step N ===` for a ticket), and a failed preflight's Telegram
  message names the area and its log.
  `exit 137 (a command was killed by SIGKILL)` means a test runner was killed,
  usually for memory, rather than a test failing; a timed-out area's log keeps
  what it printed before the timeout. Exit 1 is also what `sudo` returns when it
  refuses a command, so read the log before blaming a test. A failed console
  check also keeps its Playwright traces and report in
  `~/factory/logs/<worktree>.<n>.console-report/`. The copy opens every path
  component without following links (a `web/console` link is refused too), keeps
  only files and folders with the factory's modes (0700/0600), and stops each
  report folder at 200 MB or 2000 entries; the area's log says what was copied
  or skipped. Open the report from a checkout's
  `web/console/`, where Playwright is installed:
  `pnpm exec playwright show-report <report>/playwright-report` or
  `pnpm exec playwright show-trace <trace.zip>`.
- The agent keeps a running decision log in `DECISIONS.md` at the worktree
  root (git-ignored, never committed). It holds every choice, the rejected
  alternative, and why. If the agent could not decide safely it writes the open
  question as the first line, starting with `OPEN QUESTION:`.
- Worktrees and logs older than 14 days are deleted at the start of each run
  that is not paused.

## Answering a `needs-decision` ticket

A stuck ticket gets a comment (open question + decisions so far + last log
lines) and the `needs-decision` label. A ticket that was closed while the
factory worked on it, usually by its own PR, gets no comment, no label and no
push; the run logs the skip. If its state cannot be read, the factory goes on
as if it were open. To unblock it:

1. Open the issue and read the comment.
2. Answer the open question (or edit the ticket).
3. Remove `needs-decision`. The next run picks it up again if it is still
   `ready-for-agent`.

If the label cannot be added (the label is missing, or GitHub fails), the
Telegram message says so and the factory holds the ticket in
`label-holds.log` in its state directory. Every run retries the label before
picking tickets and drops the hold once it lands; a held ticket is never run.
If the issue comment failed instead, the run fails loudly and the retried label
arrives without a comment: read the log before removing `needs-decision`. To
release a hold by hand, delete the ticket's `#<number>` line from that file.
Labeling a pull request (`migration`, `deps-change`) raises the same way: a new
PR stays a draft without auto-merge, and a review fix is labeled before its
push, so a failure pushes nothing.

## Preflight

Run the preflight first after any machine or factory change, and before the
first real night:
```bash
cd /srv/factory/repo/tools/factory
set -a; source ~/factory/secrets.env; set +a
uv run --locked factory preflight
```

It uses the real tools and the real code paths, not fakes: it fetches
`origin/main`, lists tickets through the `gh` code path, fails if a label the
factory reads or writes is missing (`REQUIRED_LABELS` in `tickets.py`; the
message gives the `gh label create` command for each), creates a throwaway
`preflight-<timestamp>` worktree from the fresh `origin/main`, runs every
present area's `check.sh` in it as `factory-agent` with the real check
environment, verifies isolation, deletes run homes a killed run left in
`/srv/factory/agent-homes/`, makes and deletes one (which validates the
factory's copy of the provider keys) and requires a system `rg`,
the git version, the bot commit identity and the effective sudo `!log_allowed`
policy, asks `FACTORY_MODEL` and, with the review on, `FACTORY_STRONG_MODEL`
for a fixed answer with the reviewer's read-only config (hourly runs at most
once a day per model, keeping the last success in the state directory,
`model-checks.json`; `factory preflight` by hand asks every time, so it proves a
rotated key) and fails naming a model that gives none, which is how a missing
provider login shows up (step 8),
deletes any `preflight-*` entry an earlier preflight left behind, fails
if the worktrees directory contains any other entry that is not a live git
worktree, then proves the cleanup removes an agent-owned
`factory-agent:factory-agent` 0770 directory and deletes the worktree and
branch even on failure.
Any failed step sends `preflight failed: <step>: <short error>` to Telegram
(truncated, with no environment values or secrets) and exits non-zero without
touching a ticket. The hourly run performs the same preflight before selecting
any ticket. The ticket then fetches `origin/main` again for its own worktree, so
its base can be newer than the `main` the preflight checked; a fetch failure at
that point counts as a failed attempt toward the daily cap.

## Run once by hand

As `factory`:
```bash
cd /srv/factory/repo/tools/factory
set -a; source ~/factory/secrets.env; set +a
uv run --locked factory
```

## Weekly metrics

`factory metrics` sends one Telegram message with the review metrics for the
factory's PRs (`xolo-bot`, `nf/*`) over the last 7 and 28 days, each number
windowed by the date of its own event: PRs opened and merged; of the merged
ones, how many were clean (reviewed, no change requested), how many had no
owner review, the change-request rounds and the open-to-merge hours; the
owner's wait by review date (from ready for review to her first review, and
from each "Addressed the review" comment to her next review); the PRs still
waiting for her and the oldest wait; stuck tickets and reverts. It reads the
GitHub REST API with a freshly minted installation token and changes nothing.
`factory-metrics.timer` runs it on Mondays at 09:00 `America/Mexico_City`; a
failure to collect sends one `metrics failed: ...` message, and a report that
Telegram does not accept makes the command exit non-zero. By hand:
```bash
cd /srv/factory/repo/tools/factory
set -a; source ~/factory/secrets.env; set +a
uv run --locked factory metrics
```

## Stopping it

```bash
systemctl --user stop factory.timer   # stop the schedule
systemctl --user stop factory.service # stop a run in progress
systemctl --user stop factory-metrics.timer   # stop the Monday metrics
```

To see when the next run is scheduled:
```bash
systemctl --user list-timers 'factory*.timer'
```
