# Kitakawa Discord Profile Widget Updater

Automatically rotates 16 paired **Airi** (`1160 × 1200` hero & mini-profile) and **Hina** (`512 × 512` progress thumbnail) manga panels daily at **midnight UTC+8**, while updating an **hour-based milestone progress bar** every hour from **26 November 2026** (`720h` / 30d → `2400h` / 100d → `8760h` / 365d → `12000h` → `17520h` → `24000h`).

---

## 1. Discord Developer Portal — Widget Editor Bindings

In **Games → Widget**, configure the fields with these exact `User Data` keys:

| Surface | Field | Value Type | Value / Data Field |
| --- | --- | --- | --- |
| **Widget Top** (`Hero` layout) | Image | User Data | `hero_image` |
| **Mini Profile** | Image | User Data | `hero_image` |
| **Widget Bottom → Objective** | Image | User Data | `thumb_image` |
| **Widget Bottom → Objective** | Name | User Data *(or Custom String)* | `counter_title` *(or static `݁ ˖Ი𐑼⋆`)* |
| **Widget Bottom → Objective** | Description | *(toggled OFF)* | *(if toggled ON later: `counter_desc`)* |
| **Widget Bottom → Progress** | Current Value | User Data | `progress_current` |
| **Widget Bottom → Progress** | Max Value *(ON)* | User Data | `progress_max` |
| **Activity Accessory → Stat** | Text | User Data | `activity_stat` |

Click **Save** in the Developer Portal once all validation errors clear.

---

## 2. Create a Public GitHub Repository & Add Secrets

> **Why public?** Discord fetches dynamic `Media` URLs from its servers, so the PNGs in `assets/` must be publicly reachable (`raw.githubusercontent.com`). Your Bot Token is never committed — it stays encrypted inside GitHub Actions Secrets.

1. Push this folder to a new **public** GitHub repository (branch `main`).
2. In your repo on GitHub, open **Settings → Secrets and variables → Actions → New repository secret** and add:
   * `DISCORD_BOT_TOKEN` — Your application's Bot Token (**Bot** tab in Developer Portal).
   * `DISCORD_APP_ID` — Your application's **Application ID** (**General Information** tab).
   * `DISCORD_USER_ID` — Your Discord User ID (Developer Mode → right-click your profile → **Copy User ID**).
   * `PROVIDER_USER_ID` *(optional)* — Leave unset if this is the first API write (defaults to `DISCORD_USER_ID`). If your account already has an Application Identity record with a specific external ID, put that exact ID here.

---

## 3. One-Time Account Authorisation (if needed)

Your Discord account must authorise your app with the `application_identities.write` scope before the Bot Token can write to your profile. If the first workflow run returns `403` / missing scope:

1. In the Developer Portal → **OAuth2**, add a redirect URI (e.g. `https://localhost`).
2. Open this URL in your browser (replace `YOUR_APP_ID`):
   ```
   https://discord.com/oauth2/authorize?client_id=YOUR_APP_ID&response_type=code&redirect_uri=https%3A%2F%2Flocalhost&scope=application_identities.write
   ```
3. Click **Authorise** (it's fine if `localhost` shows a browser error page afterwards — the grant is already saved on Discord).

---

## 4. Test & Run

* **Manual trigger:** Go to your repo's **Actions → Update Discord Widget → Run workflow**. You can optionally enter a pair number (`1`–`8`) to test any specific Airi + Hina pair immediately.
* **Automatic schedule:** Runs every day at **00:00 UTC+8** (`16:00 UTC`).
* **Adding more pairs later:** Drop `pair_09_airi_hero.png` into `assets/hero/` and `pair_09_hina_thumb.png` into `assets/thumb/` — the script discovers them automatically.
* **Local dry run:**
  ```powershell
  python update_widget.py --dry-run
  ```
