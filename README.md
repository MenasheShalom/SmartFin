# SmartFin

A self-hosted cash-flow app for Israeli bank and credit-card accounts, in Hebrew. Every night it
pulls in your transactions, files them into categories, and shows you where the month stands:
how much is left for this week, what the end of the month looks like, and how the past months
went. It runs on a home server or Raspberry Pi with Docker Compose, and your bank logins never
leave that machine.

Design doc: [SmartFin — Architecture & Build Strategy](https://claude.ai/artifact/5jAc5LqeFBF5DHjeyVLBMy) ·
Screens: [design canvas](https://claude.ai/artifact/2dtCTS8E84pz3M2MhyQhAg)

## What it does

- **תזרים (cash flow):** the forecast for the end of the month, what is left to spend this week,
  and the month's income, fixed bills and day-to-day spending.
- **שבועי (weekly):** day-to-day spending week by week (Sunday to Saturday) against a weekly
  allowance.
- **היסטוריה (history):** income, expenses and end-of-month bank balance for every month, with a
  chart you can page or swipe through, and a pie of the selected month's spending by category
  (tap a category to see its subcategories, and a subcategory to see its transactions).
- **תנועות (transactions):** a queue of transactions waiting for a category, one tap each, with
  "remember for next time"; and a searchable list of everything.
- **תוכנית (plan):** expected income, fixed bills, a savings goal, and what that leaves for
  day-to-day spending.
- Alerts over Telegram or email: budget levels, low balance, large charges, failed or stalled
  syncs.
- Works on a phone (add it to your home screen), a tablet or a computer; follows the system
  light/dark setting.

## Layout

| Path | What it is |
|---|---|
| `backend/` | FastAPI API, SQLAlchemy models, Alembic migrations; serves the web app. Also the optional MCP server for Claude (`app/mcp_server`) |
| `frontend/` | The web app: React, TypeScript, Vite |
| `scraper/` | Node.js service using [israeli-bank-scrapers](https://github.com/eshaham/israeli-bank-scrapers) |
| `ops/` | Backup script; `cloud-setup.sh` for a cloud server; `deploy.sh`, run by the Deploy workflow |
| `docker-compose.yml` | Postgres, backend, scraper and backups on separate Docker networks |

## Status

- [x] **Phase 1: Foundation.** Compose skeleton, data model and migrations, one-shot manual scrape
- [x] **Phase 2: Sync.** Nightly scrape of every account into Postgres, de-duplication, scrape logging
- [x] **Phase 3: Categorization and budgets.** Rules, manual overrides, monthly budgets, spend-vs-budget
- [x] **Phase 4: Alerts.** Budget, low balance, large charge and failed sync alerts over Telegram / email
- [x] **Phase 5: The app.** Login, cash-flow plan, weekly view, history, categorizing, settings
- [x] **Phase 6: Hardening.** Backups, encrypted bank logins, stalled-sync alerts, non-root image
- [x] **Phase 7: Set up from the app.** Phone number and password, and bank and card logins, managed in the web app
- [x] **Phase 8: Ask Claude.** An MCP server, so Claude (including the phone app) can answer questions about your money and categorize transactions

## Setting it up

You need Docker with Docker Compose on the machine that will run SmartFin.

1. **Configuration.**

   ```sh
   cp .env.example .env
   ```

   In `.env`, set `POSTGRES_PASSWORD` and `INGEST_TOKEN` (for each: `openssl rand -hex 32`).

2. **Build and start.**

   ```sh
   docker compose build
   docker compose up -d
   ```

3. **Create your login.** Open `http://<server address>:8000`. The first time, it asks you to
   enter your phone number and choose a password; do this right away, since until then anyone who can reach the
   page could claim it. You can change both later under הגדרות.

4. **Connect your banks and credit cards.** In הגדרות › חשבונות וסנכרון, tap
   "הוספת בנק או כרטיס אשראי", pick the bank or card company and enter the details you use on its
   website. SmartFin logs in right away and fetches up to 48 months back (as far as each site
   allows: about 4 years at Max, 3 at Leumi, 18 months at Cal, a year at most others), which can
   take a few minutes; the list shows how it went. After that, every login syncs nightly at `SCRAPE_TIME` (03:00 by
   default), and "סנכרון עכשיו" syncs on demand.

5. **Sort the first transactions.** Open תנועות: each transaction waits for a category. With
   "remember for next time" ticked, the next ones from the same place are filed automatically.
   The monthly bill for a card SmartFin also syncs is marked **מחוץ לתזרים** on its own (see
   [Card bills](#card-bills)); a bill for a card you haven't connected stays as spending, since
   it's the only record of it.

6. **Check the plan.** In תוכנית, see that the fixed bills (rent, insurance, subscriptions) look
   right and set a savings goal. Expected income is the average of the last three months unless
   you set it.

### Bank and card logins

Logins are added, updated and removed in the app (הגדרות › חשבונות וסנכרון). Where they go:

- The app sends them to the backend, which passes them straight on to the scraper's small API
  and keeps nothing. That API listens only on the internal Docker network the backend and scraper
  share, has no published port, and needs `INGEST_TOKEN`.
- The scraper saves them in `scraper/config/accounts.json.enc`, encrypted with AES-256-GCM. They
  are never in the database or the backups, and the app never gets them back: it shows the bank
  and the end of the ID or username (`•••789`), and updating a login means entering it again.
- The key is `SCRAPER_ACCOUNTS_KEY` if you set it in `.env`; otherwise the scraper generates one
  in its own Docker volume (`scraper-keys`), apart from the config folder. The encryption
  protects the file if it is copied or backed up somewhere. The key is on the same machine, so it
  does not protect against someone with access to the server itself. If the key is lost, delete
  `accounts.json.enc` and add the logins again.

What each company asks for:

| Company | Credentials |
|---|---|
| `leumi`, `mizrahi`, `max`, `visaCal`, `otsarHahayal`, `union`, `beinleumi`, `massad`, `pagi` | `username`, `password` |
| `hapoalim` | `userCode`, `password` |
| `discount`, `mercantile` | `id`, `password`, `num` |
| `isracard`, `amex` | `id`, `card6Digits`, `password` |
| `yahav` | `username`, `nationalID`, `password` |
| `beyahadBishvilha`, `behatsdaa` | `id`, `password` |

Banks that ask for a one-time SMS code on every login (One Zero) are not supported.

A Leumi login also brings the charges of the credit cards Leumi shows on its site, read from the
bank's card pages. Each card becomes its own credit-card account under "כרטיסי אשראי בלאומי",
synced with the bank and reported separately, so don't also add those cards through `max`, or
every charge appears twice. Foreign-currency charges are not read yet (the scraper log counts
them), and charges still waiting to be billed are skipped like every other pending charge.

You can still write logins by hand in `scraper/config/accounts.json` (a list of
`{"company": ..., "credentials": {...}}`, see `accounts.example.json`): the scraper reads it, and
the first change made in the app folds it into the encrypted file and deletes it.

## Running it in the cloud (Oracle Cloud, free)

SmartFin needs a machine that is always on, with about 2 GB of RAM for the scraper's browser.
Oracle Cloud's Always Free tier gives you one for nothing: up to 4 Arm CPUs and 24 GB of RAM.
Its Jerusalem region gives the server an Israeli IP address, which banks are less likely to block
than one abroad. Nothing is opened to the internet: you reach the app over
[Tailscale](https://tailscale.com).

1. **Create the account** at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/). Pick
   **Israel Central (Jerusalem)** as the home region: free resources live only there, and it
   can't be changed later. A credit card is needed to verify who you are; the free tier doesn't
   charge it.

2. **Upgrade to Pay As You Go** (Billing › Upgrade and Manage Payment), and set a budget alert
   of $1 (Billing › Budgets). You still pay nothing while you stay inside the free limits, but
   Oracle no longer stops a free VM it considers idle (SmartFin is idle most of the day), and
   free Arm capacity is easier to get.

3. **Create the server.** Compute › Instances › Create instance:
   - Image: **Canonical Ubuntu 24.04**
   - Shape: Ampere › **VM.Standard.A1.Flex**, 2 OCPUs and 12 GB of memory (half the free
     allowance)
   - Networking: the defaults (a new network with a public IP address)
   - SSH keys: "Generate a key pair for me" and **download the private key**

   If it says "Out of capacity", try again later; it usually works within a day.

4. **Run the setup script.** From your computer, with the key you downloaded and the server's
   public IP address (on the instance's page):

   ```sh
   ssh -i ~/Downloads/ssh-key-*.key ubuntu@<public IP>
   curl -fsSL https://raw.githubusercontent.com/MenasheShalom/SmartFin/main/ops/cloud-setup.sh | bash
   ```

   Add `-s -- --with-claude` after `bash` to also turn on the MCP server for Claude (see
   [Ask Claude about your money](#ask-claude-about-your-money)).

   It installs Docker and Tailscale, writes `.env` with new secrets, builds and starts SmartFin
   (the first build takes 10 to 15 minutes), and prints the app's address. Along the way,
   Tailscale prints a link to add the server to your account; if it asks you to turn on HTTPS
   certificates (or Funnel, with `--with-claude`), open that link too, then run the script again.

5. **Open it.** Install Tailscale on your phone and computer and sign in with the same account,
   then open the address the script printed, like `https://<server>.<tailnet>.ts.net` (with
   `--with-claude`, `https://<server>.<tailnet>.ts.net:8443`, since Claude takes port 443). Create
   your login straight away, and add your bank and card logins under הגדרות › חשבונות וסנכרון.

To update SmartFin later, run the script again (it keeps `.env` and your data). Daily backups
land in `~/SmartFin/backups` on the server; copy them somewhere else from time to time, e.g.
over Tailscale: `scp 'ubuntu@<server>:SmartFin/backups/*.gz' .`

**Moving from another machine.** To keep your history, copy the newest file from the old
machine's `backups` folder to the server and restore it (this replaces the server's database,
including the login):

```sh
scp backups/smartfin-YYYYMMDD-HHMM.sql.gz ubuntu@<server>:
ssh ubuntu@<server>
cd SmartFin && gunzip -c ~/smartfin-*.sql.gz | sudo docker compose exec -T db psql -U smartfin smartfin
```

Then add the bank and card logins again in the app: their encryption key stays on the old
machine, on purpose.

## Using it on your phone

On the same Wi-Fi, open `http://<server address>:8000`, log in, and add it to the home screen
(Safari: Share → Add to Home Screen; Chrome: menu → Install app). It opens full screen like an
app.

From outside the home, use [Tailscale](https://tailscale.com) rather than opening a port on your
router: install it on the server and the phone, then on the server run
`tailscale serve --bg 8000`. That gives the app an HTTPS address on your tailnet; opened there,
the login cookie is only ever sent over HTTPS. To make SmartFin reachable only through
Tailscale, also set `BIND_ADDRESS=127.0.0.1`.

On a server set up with `ops/cloud-setup.sh`, every deploy runs `ops/tailscale-serve.sh`, which
sets this up from `.env` and resets anything changed by hand:

| Address | What | Who can reach it |
|---|---|---|
| `https://<server>.<tailnet>.ts.net` | the app, or the MCP server when `COMPOSE_PROFILES=mcp` | tailnet; the MCP server is public (Funnel) |
| `https://<server>.<tailnet>.ts.net:8443` | the app, when `COMPOSE_PROFILES=mcp` | tailnet |
| `http://<server's Tailscale IP>:8000` | the app, when `BIND_ADDRESS=127.0.0.1` | tailnet |

The last one is for a phone where the `ts.net` name doesn't resolve through Tailscale (it then
reaches the public Funnel address instead and fails with an SSL error). The browser sees plain
HTTP, but Tailscale encrypts the connection, and the login works there too.

## Ask Claude about your money

The optional `mcp` service is an [MCP](https://modelcontextprotocol.io) server, so you can ask
Claude, for example in the Claude phone app, "how much is left for this week?", "what did I spend
on food in September?" or "find the Wolt charges this month", or have it sort out your
uncategorized transactions ("categorize this month's uncategorized charges"). The only things it
can change are which category a transaction has and the categorization rules; it can't delete
anything, and everything else runs in read-only transactions on Postgres.

Claude connects from Anthropic's servers, not from your phone, so the MCP server needs a public
HTTPS address. Only this service is published; the web app stays private. Connecting asks for
your SmartFin phone number and password, and only Claude's own callback addresses can receive the
login, so another app can't connect with it.

1. **Turn it on.** In `.env`, set `COMPOSE_PROFILES=mcp`, then deploy (or run
   `sh ops/tailscale-serve.sh && docker compose up -d` on the server). This also starts
   `mcp-tunnel`, a [Cloudflare quick tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/):
   no account, and nothing to open in the firewall, since it only connects out. It gets a
   random `https://<name>.trycloudflare.com` address; `ops/mcp-tunnel.sh` writes it to
   `MCP_PUBLIC_URL` and prints the connector URL.

   The address stays the same while the `mcp-tunnel` container runs, but a new container (after a
   reboot, say) gets a new one. The MCP server follows it by itself (it asks the tunnel for its
   address, and restarts when it changes) and raises an alert with the new connector URL, sent
   over Telegram/email if those are set up (see [Alerts](#alerts)); the connector then has to be
   added again with it.

   Tailscale Funnel is the other option (`MCP_TUNNEL=funnel` in `.env`: the MCP server at
   `https://<machine>.<tailnet>.ts.net`, the app moved to port 8443). From the Oracle server it
   wasn't usable: Funnel's ingress nodes were reachable only through a relay with ~2 s round
   trips, so connections took 6-15 s to set up or failed, and Claude's connector gave up.

2. **Connect Claude.** On claude.ai: Settings › Connectors › Add custom connector, with the URL
   `<MCP_PUBLIC_URL>/mcp`. Leave the advanced OAuth fields empty. Claude opens the SmartFin login;
   sign in. The connector then shows up in the phone app too.

Claude stays connected for 90 days of not using it; using it extends that. Changing your
phone number or password under הגדרות (or resetting it on the server) disconnects Claude, as it logs
out other browsers. To stop it altogether, remove `mcp` from `COMPOSE_PROFILES` and run
`docker compose up -d --remove-orphans` (that also stops the tunnel).

What Claude can see: the cash flow for any month, history, budgets, spending by category,
transactions (search by text, month, dates, category or account), categories, and accounts with
balances and sync status. Account numbers are shown as their last four digits. Your answers
go through Anthropic like any other Claude conversation.

What Claude can change:

| Tool | Does |
|---|---|
| `categorize_transactions` | Sets the category of up to 200 transactions by hand (rules then leave them alone), or hands them back to the rules. With `create_rule`, also adds a rule for each one's description and applies it. |
| `add_rule` | Adds a rule (plain text or regex) and applies it to every transaction not categorized by hand. The same pattern again changes the existing rule. |
| `list_rules` | Read-only: the rules in the order they're tried, so Claude can check before adding one. |

Claude is told to show you its plan before changing many transactions or adding a broad rule.
Deleting or editing rules stays in the web app. If Claude was already connected before these
tools existed, it may need a moment, or reconnecting the connector, to see them.

## Backups

The `backup` service writes a gzipped database dump to `./backups` when the stack starts and then
once a day (if the machine was asleep, as soon as it wakes), keeping `BACKUP_KEEP_DAYS` (14) days. Copy that folder somewhere else from time
to time: it holds all your financial history. To restore one:

```sh
gunzip -c backups/smartfin-YYYYMMDD-HHMM.sql.gz | docker compose exec -T db psql -U smartfin smartfin
```

## Deploying from GitHub

On a server that has a public address (a cloud VM, say), the `Deploy` workflow can update it on
every push to `main`: it connects over SSH and runs `ops/deploy.sh`, which pulls, publishes
SmartFin through Tailscale (`ops/tailscale-serve.sh`), rebuilds what changed and restarts. You can
also run that script by hand. The workflow does nothing until its
secrets are set.

Started from the Actions tab, the workflow also has a **backfill** action: it syncs every login
as far back as a newly added one goes (`SCRAPER_FIRST_MONTHS_BACK`), in the background, to fill
in older history; records already stored are skipped. On the server,
`sudo docker logs -f smartfin-backfill` follows it. By hand, the same is
`docker compose run --rm scraper npm run scrape-once -- --full-history`.

GitHub gets an SSH key to the machine that holds your bank logins, so the key is locked to that
one script: whoever holds it can redeploy `main` or start a backfill, but not open a shell. On the server, in the
SmartFin folder (which must be a git clone that can `git fetch` without a password):

```sh
ssh-keygen -t ed25519 -f ~/gh-deploy -N "" -C github-deploy
echo "restrict,command=\"$PWD/ops/deploy.sh\" $(cat ~/gh-deploy.pub)" >> ~/.ssh/authorized_keys
cat ~/gh-deploy                                   # → secret DEPLOY_SSH_KEY
echo "<public IP> $(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"   # → DEPLOY_KNOWN_HOSTS
```

In the repository's Settings › Secrets and variables › Actions, add `DEPLOY_HOST` (the server's
public IP), `DEPLOY_SSH_KEY` (the whole private key, `BEGIN` and `END` lines included) and
`DEPLOY_KNOWN_HOSTS`. Then delete the private key from the server (`rm ~/gh-deploy`) and run the
workflow once from the Actions tab to check it. `ops/deploy.sh` uses `sudo` for Docker, which
the default user on cloud images may run without a password. Port 22 has to stay open to the
internet, since GitHub's runners connect from changing addresses.

## How it works

### Sync

The scraper logs into each account in turn every night at `SCRAPE_TIME` (Israel time) and
fetches the last `SCRAPER_DAYS_BACK` days. A login just added in the app is synced right away,
`SCRAPER_FIRST_MONTHS_BACK` (48) months back, as far as each site allows. "סנכרון עכשיו"
queues every login, and the sync button on a login's row syncs just that one with its saved
credentials; syncs run one at a time.

When a credit card fails the nightly sync (Isracard, for one, often refuses a login at night),
the scraper tries it again up to `SCRAPER_RETRIES` (10) times, `SCRAPER_RETRY_MINUTES` (10)
minutes apart, after the other logins are done; a Leumi login is retried when its cards fail.
A wrong or expired password, a blocked user or a bank is never retried. Only the last attempt's
failure reaches the backend, so the failure alert comes only if the card never got through, and
the app shows the next attempt on the login's row meanwhile. If the machine was asleep at `SCRAPE_TIME` (a laptop, or Docker Desktop on Windows or
macOS), the nightly run happens as soon as it wakes. It sends the results to the backend's
`/internal/ingest` endpoint, authenticated with `INGEST_TOKEN`. The backend then:

- creates an `accounts` row for each account number it hasn't seen, updates its balance, and
  keeps one balance snapshot per day for the history
- stores new transactions and skips ones it already has. A transaction's identity is a hash of
  its date, amount, description, memo, reference number and installment number, so the
  overlapping days re-scraped each night are not duplicated
- skips pending charges, which can still change, and stores them once they settle
- files each new transaction by the categorization rules
- writes a `scrape_runs` row for every login, including failures and the error, then checks for
  alerts

Bank logins are stored only by the scraper, encrypted. The backend passes them through when you
add one in the app and never stores them, and the scraper has no route to the database.

```sh
docker compose run --rm scraper npm run scrape-once              # scrape and store now
docker compose run --rm scraper npm run scrape-once -- --dry-run # save raw JSON to scraper/output/ only
docker compose logs scraper                                      # nightly run output
```

`.env`, `scraper/config/` (`accounts.json.enc`, and `accounts.json` if you wrote one) and
`scraper/output/` hold your credentials and real transactions. All are gitignored; keep them that
way.

### The cash-flow plan

For each month:

- **Expected income** is what you set in תוכנית, or else the average of the last three months'
  income (never less than what already arrived).
- **Fixed bills** are the categories marked fixed (rent, insurance, subscriptions, ...). Each is
  expected at its budget for the month, or else at last month's amount, and shows as paid,
  partly paid or still expected.
- **Day-to-day spending** gets what is left: expected income, minus fixed bills, minus the
  savings goal. It is split into Sunday-to-Saturday weeks by their number of days.
- **The end-of-month forecast** projects day-to-day spending from the pace so far, blended with
  the plan early in the month (the pace counts more as the month goes on).

Income never counts as spending. Transactions waiting for a category count too: money out as
day-to-day spending, a refund to a card as less spending, and money into a bank account as
income, the same way as in the history. The home and weekly screens say how much of the spending
isn't sorted yet. A fixed bill that isn't sorted counts as day-to-day spending until it is.

### Transactions dated later in the month

A month counts every transaction dated in it, also the ones dated after today: installments
("תשלום 3 מתוך 4") and other charges the cards already list for later in the month. They show
in the month's spending, its weeks, budgets, the pie and the history, and the home screen says
how much of the month's numbers they are. The end-of-month forecast extrapolates only the pace
up to today, and takes the charges already scheduled for the rest of the month as the least
those days will cost, so they aren't counted twice. Bank balances stay as of today.

### Out of the cash flow

Every transaction counts in the cash flow (spending, income, the plan, budgets, the pie and
the history), whatever its category, except the ones marked **מחוץ לתזרים**: card bills, on
their own (see [Card bills](#card-bills)), and anything you mark yourself from the
transaction's screen, such as money moved to savings or investments or a loan between family.
The mark is separate from the category, so a transaction keeps its category either way, and it
works for income too. Marking a card bill as counted overrides the automatic mark; switching it
back returns it to automatic. Marked transactions still show in the transaction lists, tagged.

### Card bills

A card's purchases come in from the card, and the bank shows one charge a month that pays for
them ("ישראכרט", "לאומי מאסטרקרד"). Counting both would count that spending twice, so when the
bank charge pays a card SmartFin syncs, it's marked out of the cash flow on its own, and only
the card's purchases count. It's also filed under the category the earlier card bills are in.
This happens on every sync, for new and older bank lines alike.

- A bill for a card that isn't connected stays as spending: it's the only record of it.
- A card counts as synced for bills dated from its first transaction to its last sync, so
  removing a card's login makes its later bills count as spending again.
- Card companies are recognised by how their bills read in the bank: Isracard (ישראכרט), Amex
  (אמריקן אקספרס), Cal (כאל), Max (מקס איט, לאומי קארד) and Leumi's own cards (לאומי ויזה,
  לאומי מאסטרקרד). Two cards from the same company can't be told apart by the bill, so they
  count as synced if either is.
- Setting a category or the mark by hand always wins, as with rules.

### History

Income and expenses per month come from categorized transactions, and from ones not sorted yet by
their direction: money out of any account is an expense, money into a card is a refund (it
reduces expenses), and money into a bank account is income. Anything out of the cash flow is
left out (see [Out of the cash flow](#out-of-the-cash-flow)). The end-of-month balance is the
total of your bank accounts: the balance snapshot from that month where there is one, otherwise
worked back from today's balance through the transactions since. Months before an account's data
starts show no balance rather than a wrong one.

### Security

- One login: a phone number and password, created in the web app on first start and stored in the
  database as a scrypt hash. Changing the password under הגדרות logs out every other device. If
  you forget it, reset it on the server with `docker compose exec backend python -m app.password`.
  The number can be typed in any common form (050-1234567, +972 50 123 4567) and is stored as
  +972501234567. A login made before phone numbers keeps its old username until a number is set
  under הגדרות.
  Sessions are random tokens in an
  HttpOnly, SameSite=Strict cookie, stored hashed, valid 30 days; logging out ends them. After 5
  wrong passwords, each further try waits longer (up to 15 minutes).
- Changes need an `X-Requested-With` header, which other sites cannot send.
- The web app is served with a strict Content-Security-Policy and no third-party requests: the
  font is bundled.
- The backend runs as a non-root user; the database has no route to the internet.
- The MCP server (off unless turned on) is an OAuth server for its one user: the login form is
  your SmartFin password, with the same lockout after wrong tries; only Claude's callback URLs
  (`MCP_REDIRECT_URIS`) can register; tokens are stored hashed, access tokens last an hour, and
  refreshing replaces both tokens.

## Alerts

After every sync the backend checks for:

| Alert | When | How often |
|---|---|---|
| Budget | a budget reaches each level in `BUDGET_ALERT_LEVELS` (default 80% and 100%); not for fixed bills | once per level per budget per month |
| Low balance | a bank account is below `LOW_BALANCE_THRESHOLD` | at most weekly while it stays low |
| Large charge | a new expense is at or above `LARGE_TRANSACTION_THRESHOLD` | once per transaction |
| Failed sync | a bank login or scrape fails | once per bank per day |
| Stalled sync | no sync has finished for 30 hours (checked hourly) | once a day |

Leave a threshold empty to turn that check off. Alerts show in the app (the bell on the home
screen) and are sent over Telegram and/or email when configured in `.env`; a send that fails is
retried after the next sync, for up to three days. Settings → Alerts, or
`POST /api/alerts/test`, checks the setup.

## API

The API lives under `/api`. Interactive docs are at `/docs`.

### Categories, rules and budgets

The API lives under `/api`. Interactive docs are at http://localhost:8000/docs.

**Categories** have two levels (Food › Groceries) and a kind: `expense` or `income`. A
starter set is created on first start; rename, add or delete freely. Every category counts
in the cash flow; to leave a single transaction out, mark it with
`PUT /api/transactions/{id}/cashflow` (see [Out of the cash flow](#out-of-the-cash-flow)).
The `transfer` kind is gone: migration 0010 turned those categories into expense categories.

**Rules** file transactions into categories as they arrive. A plain pattern matches anywhere
in the description or memo, ignoring case and extra spaces; set `is_regex` for a regular
expression. When several rules match, the higher `priority` wins, then the longer pattern
(so `PAYPAL *SPOTIFY` beats `PAYPAL`), then the older rule. Adding, changing or deleting a rule
re-runs all rules over existing transactions, except ones you categorized by hand.

```sh
curl localhost:8000/api/categories    # ids used below

# Everything from Shufersal is groceries
curl -X POST localhost:8000/api/rules -H 'content-type: application/json' \
  -d '{"match_pattern": "שופרסל", "category_id": 2}'

# What still needs a category this month?
curl 'localhost:8000/api/transactions?month=2026-09&uncategorized=true'

# Categorize one by hand, and remember it for this description from now on
curl -X PATCH localhost:8000/api/transactions/42 -H 'content-type: application/json' \
  -d '{"category_id": 7, "create_rule": true}'
```

A hand-picked category is never overwritten by rules. Send `"category_id": null` to hand the
transaction back to the rules.

**Budgets** are set per expense category per month. A budget on a parent (Food) covers its
subcategories.

```sh
curl -X PUT localhost:8000/api/budgets/2026-09/1 -H 'content-type: application/json' \
  -d '{"limit_amount": 2000}'
curl localhost:8000/api/budgets/summary               # current month to date
curl 'localhost:8000/api/budgets/summary?month=2026-08'
```

The summary gives spent, remaining and percent used for each budget, spending in categories
without a budget, and the count and total of uncategorized transactions. Spending is net:
refunds reduce it. Income and anything out of the cash flow never count as spending.

Every `/api` call needs the login session cookie (and, for changes, an `X-Requested-With:
smartfin` header). The curl examples assume you have logged in with `-c`/`-b` cookie files;
they are here to document the API rather than as the way to use SmartFin.

### Alerts API

```sh
curl -X POST localhost:8000/api/alerts/test    # {"channels":["telegram"],"delivered":true}
curl localhost:8000/api/alerts?unacknowledged=true
curl -X POST localhost:8000/api/alerts/3/acknowledge
```

### Cash flow, history and accounts

```sh
curl localhost:8000/api/cashflow?month=2026-09     # the plan and where it stands
curl -X PUT localhost:8000/api/plans/2026-09 -H 'content-type: application/json' \
  -d '{"expected_income": 15000, "savings_goal": 1000}'
curl localhost:8000/api/history                    # every month: income, expenses, balance
curl localhost:8000/api/accounts                   # balances, masked account numbers
curl localhost:8000/api/sync-status                # the latest sync per bank
```

### Bank logins and your own login

```sh
curl localhost:8000/api/connections              # connected banks and cards, and the companies on offer
curl -X POST localhost:8000/api/connections -H 'content-type: application/json' \
  -d '{"company": "leumi", "credentials": {"username": "...", "password": "..."}}'
curl -X PUT localhost:8000/api/connections/<id> ...  # replace a login's credentials
curl -X DELETE localhost:8000/api/connections/<id>
curl -X POST localhost:8000/api/connections/sync     # sync every login now

curl localhost:8000/api/auth/status              # {"setup_required": true} until the first sign-up
curl -X PUT localhost:8000/api/auth/account -H 'content-type: application/json' \
  -d '{"current_password": "...", "phone": "050-1234567", "new_password": "..."}'
```

## Development

Backend (tests use in-memory SQLite by default; set `DATABASE_URL` to run them on Postgres):

```sh
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

After changing `app/models.py`, generate a migration against a running database:

```sh
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Web app, with the backend running on port 8000 (Vite forwards `/api` to it):

```sh
cd frontend
npm install
npm run dev        # http://localhost:5173
npm test           # unit and component tests
npm run typecheck
```

Sample data, for trying the app or taking screenshots. Only on an empty database: it refuses to
run if there are transactions already.

```sh
docker compose run --rm backend python -m app.demo --yes
```

### End-to-end tests

The Playwright tests log in and click through every screen on a phone-sized browser, check that
nothing scrolls sideways, and run an accessibility scan (axe). They change data, so run them
against a fresh database with the sample data, never your real one. On a database with no login
yet, the first test creates it through the sign-up screen with `E2E_PHONE` and `E2E_PASSWORD`:

```sh
cd frontend
npx playwright install chromium
E2E_BASE_URL=http://localhost:8000 E2E_PHONE=050-0000000 E2E_PASSWORD=demo-pass-123 npm run e2e
```

The test that connects a bank is skipped unless `E2E_CONNECTIONS=1`: adding a login makes the
scraper try it against the real site. Run it only with a scraper that has no internet, e.g. with
a compose override that sets `networks: !override [ingest]` on the `scraper` service. The fake
login then fails at once, which is what the test expects.

Scraper:

```sh
cd scraper
npm install
npm test
```

On a Raspberry Pi or other arm64 machine, run the scraper outside Docker with a system Chromium:
install `chromium` from apt and set `PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium`.
