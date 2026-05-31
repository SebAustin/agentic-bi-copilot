# Tableau Setup Guide

This guide walks through obtaining Tableau Cloud credentials and wiring them into the project.

---

## 1. Sign up for the Tableau Developer Program

The Tableau Developer Program provides a free Tableau Cloud developer site — a full Tableau
Cloud instance you can use without a paid licence.

1. Go to [https://www.tableau.com/developer](https://www.tableau.com/developer).
2. Click **Join the Tableau Developer Program**.
3. Sign in with an existing Tableau / Salesforce account, or create a new one.
4. After enrolment, you will receive an email with the URL of your developer site. It takes
   the form `https://<pod>.online.tableau.com/#/site/<site-name>`.

Keep the pod URL (e.g. `https://10ax.online.tableau.com`) and the site name (e.g.
`developer123456`) — you will need both below.

---

## 2. Create a Personal Access Token (PAT)

PATs are the recommended authentication method for server-to-server API access and are
required by `tableauserverclient`.

1. Log in to your Tableau Cloud developer site.
2. Click your avatar in the top-right corner and choose **My Account Settings**.
3. Scroll to the **Personal Access Tokens** section.
4. Click **Create a new token**.
5. Enter a name for the token (e.g. `agentic-bi-copilot-dev`).
6. Click **Create**.
7. **Copy the token secret immediately** — it is shown only once. Store it in a password
   manager before closing the dialog.

You now have:
- **Token name** — the label you gave it (e.g. `agentic-bi-copilot-dev`)
- **Token secret** — the long alphanumeric string shown after creation

---

## 3. Fill in `.env`

Open the project root `.env` file (copy from `.env.example` if it does not exist yet) and
add the following values:

```dotenv
# Tableau Cloud
TABLEAU_SERVER_URL=https://10ax.online.tableau.com   # your pod URL, no trailing slash
TABLEAU_SITE_ID=developer123456                       # site name from the URL
TABLEAU_TOKEN_NAME=agentic-bi-copilot-dev            # PAT name from step 2
TABLEAU_TOKEN_SECRET=<paste token secret here>        # PAT secret from step 2
```

Replace the placeholder values with your actual credentials. The `TABLEAU_SERVER_URL` is
the pod URL — **not** the full URL including the site fragment.

To find the exact values:
- **Server URL:** Everything up to and including `.com` in your browser's address bar when
  logged in, e.g. `https://10ax.online.tableau.com`.
- **Site ID:** The path segment after `#/site/` in the browser URL, e.g. if your URL is
  `https://10ax.online.tableau.com/#/site/developer123456/home` then the site ID is
  `developer123456`.

---

## 4. Verify the connection

Run the verification script to confirm that the credentials are correct and the API is
reachable:

```bash
uv run python scripts/verify_tableau.py
```

Expected output:

```
Connected to https://10ax.online.tableau.com
Projects found: 3
  - Default (id=abc123de-...)
  - My Project (id=def456gh-...)
  - Samples (id=ghi789ij-...)
```

If you see an error, check:

| Error | Likely cause |
|---|---|
| `401 Unauthorized` | Wrong token name or secret; token may have expired |
| `404 Not Found` | Wrong `TABLEAU_SERVER_URL` or `TABLEAU_SITE_ID` |
| `TSC error: SSL` | Corporate proxy intercepting TLS; try from outside the VPN |
| `Token not found` | Token was deleted from the Tableau Cloud UI |

---

## 5. How the agent uses Tableau

The `visualization` node in the LangGraph agent:

1. Receives the pandas DataFrame produced by the `execution` node.
2. Serialises it to a Tableau Hyper extract using `pantab`.
3. Creates a new workbook with a sheet pointing to the extract.
4. Publishes the workbook to the Tableau Cloud site using `tableauserverclient`.
5. Returns the view URL (`https://<pod>.online.tableau.com/#/site/<site>/views/<name>`)
   which is stored in `CitedMetricAnswer.tableau_view_url`.

The view URL is included in every successful answer so users can drill into the underlying
data interactively.

---

## 6. Required Tableau Cloud permissions

The user account associated with the PAT must have at minimum:

- **Creator** or **Explorer (can publish)** site role — required to publish workbooks.
- **Write** permission on at least one project — the agent publishes to the project named
  `agentic-bi-copilot` by default (created automatically on first publish if the account has
  permission to create projects).

If you are using the Tableau Developer Program site, your account is automatically a
**Site Administrator Creator** and has all required permissions.
