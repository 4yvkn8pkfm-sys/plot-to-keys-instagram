# Plot to Keys Instagram bot: setup

The bot runs on GitHub Actions every hour, for free. It posts once a day at 9am UK time, replies to comments and DMs, writes new posts when the queue runs low, and emails a weekly report on Mondays.

## 1. Instagram professional account
Instagram app > your profile > ☰ > Settings and activity > Account type and tools > Switch to professional account > Business.
Then: Settings > Messages and story replies > Message controls > Connected tools > turn on **Allow access to messages** (lets the bot answer DMs).

## 2. GitHub
1. Make a free account at github.com.
2. New repository, named `plot-to-keys-instagram`, **Public** (Instagram fetches post images from it; no secrets are stored in files).
3. Upload everything in this folder (including the hidden `.github` folder).

## 3. Instagram access token (Meta for Developers)
1. developers.facebook.com > My Apps > Create app.
2. Use case: **Manage messaging & content on Instagram**.
3. In the app: Instagram > API setup with Instagram login > **Generate access tokens** > Add account > log in to the Plot to Keys Instagram account and allow all permissions.
4. Copy the token it shows. It lasts 60 days; the bot renews it automatically.

## 4. Claude API key (for smart replies and new posts)
console.anthropic.com > sign up > Billing (add a few pounds of credit) > API keys > Create key. Usage is typically pennies a day.
Without this key the bot still posts the queue and sends a standard DM reply, but won't answer comments or write new posts.

## 5. Add the secrets to GitHub
Repository > Settings > Secrets and variables > Actions > New repository secret:

| Name | Value |
|---|---|
| IG_ACCESS_TOKEN | the token from step 3 |
| ANTHROPIC_API_KEY | the key from step 4 |
| SMTP_HOST | smtp-relay.brevo.com |
| SMTP_PORT | 587 |
| SMTP_USER | your Brevo SMTP login |
| SMTP_PASS | a Brevo SMTP key (make a new one just for the bot) |
| SMTP_FROM | plot-keys@outlook.com |
| GH_PAT (optional) | a fine-grained GitHub token for this repo with Secrets: read & write, so the bot can save renewed Instagram tokens |

Optional variables (same page, Variables tab): `REPORT_EMAIL` (where the weekly report goes), `POST_HOUR_UK` (default 9).

## 6. Test, then go live
Repository > Actions > Instagram bot > Run workflow (leave "Test run" ticked) > open the run and check the log says "Running as @yourname".
After that it runs on its own every hour. To pause it: Actions > Instagram bot > ⋯ > Disable workflow.

## Changing things
- Posts are in `content/posts.json`, images in `content/images/`. The next post is the first one not listed in `state.json` → `posted`.
- The bot's knowledge and rules are in `content/brand.md`. Edit it to change what it says.
- Anything it won't answer (complaints, abuse, business enquiries) is listed in the weekly email for you.
