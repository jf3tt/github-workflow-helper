# Octopet

Octopet watches GitHub Actions in the background. When a workflow run changes status, a compact card above the desktop pet shows the repository, workflow, and transition. It follows the pet when you move it and appears below if there is no room above. Hover to pause dismissal, click the card to open the run on GitHub, or use × to dismiss it. With the pet hidden, notifications appear in the screen corner. An active workflow has a persistent card with the workflow status and current job. Close it to hide that attempt, even if its status changes. Each watched repository with an active workflow gets its own card. Cards stack above the pet and scroll when space runs out. Within a repository, the card prioritizes a running workflow, then the most recent run. Octocat plays a grand piano while workflows run.

[Download the Octopet installer for Windows](https://github.com/jf3tt/github-workflow-helper/releases/latest/download/octopet-setup.exe), or the [portable executable](https://github.com/jf3tt/github-workflow-helper/releases/latest/download/octopet.exe). Linux and macOS builds are attached to each [release](https://github.com/jf3tt/github-workflow-helper/releases/latest). They are not signed, so macOS asks you to confirm the first launch: Control-click the app and choose **Open**.

## Choose repositories

Open **Settings…** from the Octopet tray menu and select **Choose** on the **Repositories** card in the **Account** section, which also shows who is signed in and which repositories Octopet watches. Settings apply as soon as you change them. Turn off automatic selection to choose repositories by checkbox, filter the list, or add a repository as `owner/repository`. Save an empty manual list to pause monitoring. You can also click the desktop pet to open the same menu. Drag the pet to move it, or turn off **Show on desktop** in Settings to hide it. On systems without a tray, the pet stays visible so the menu is accessible.

Use the tray menu to refresh immediately, sign in, or check for updates. Settings controls workflow notifications and automatic updates.

## Desktop pet appearance

The Settings window follows the system color scheme and uses the Windows accent color. **Size** offers 56, 80, 112, and 144 px. Octocat taps a tentacle while queued, pauses for approval, and adds a bass part when workflows run together. If one workflow fails while another is playing, Octocat winces and keeps playing. A successful set ends with a final chord and a bow. After a cancelled or skipped run, Octocat closes its eyes for a moment, and its card shows the result in gray. When idle, Octocat glances around, stretches, touches an ear, and waves on hover. Clear **Animate the pet** to keep the current pose still.

## Sign in to GitHub

In the tray menu, select **Sign in with GitHub…**. Octopet uses the [OAuth device flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps#device-flow). It copies a one-time code and opens the GitHub verification page. Enter the code and approve the requested permissions.

Octopet stores the token in Windows Credential Manager, macOS Keychain, or Linux Secret Service when available. Otherwise it uses a protected local file. Select **Sign out** to remove the saved token. For advanced setups, a token supplied through `OCTOPET_TOKEN`, `GITHUB_TOKEN`, or `GH_TOKEN` takes precedence, in that order.

### Configure an OAuth client

A build needs a public Client ID for device sign-in. When configuring your own client:

1. In GitHub, open **Settings → Developer settings → OAuth Apps → New OAuth App**.
2. Create an app named `Octopet`. Use the project URL as the homepage. Device flow does not use the callback URL.
3. Enable **Device Flow** and copy the **Client ID**.
4. Set `client_id` in `config.json`, pass `-ClientId` to the Windows build, or set the Actions repository variable `OCTOPET_CLIENT_ID` for CI builds.

The default `repo` scope lets an OAuth App read Actions runs in private repositories and also grants broader repository access. An empty `scope` limits OAuth access to public repositories. For narrower private-repository permissions, use an installed GitHub App with **Actions: Read** and **Metadata: Read**, enable device flow, and use its Client ID. Disable expiring user authorization tokens if you want Octopet to keep using a saved token without signing in again.

## Windows releases and updates

The installer sets up Octopet for the current user in `%LOCALAPPDATA%\Programs\Octopet` without administrator rights. It adds a Start menu shortcut, starts Octopet when you sign in to Windows unless you clear that option, and can add a desktop shortcut. Uninstall it from **Settings → Apps**; your settings and saved sign-in stay in place.

The portable `octopet.exe` includes Python, Qt, and keyring and needs no installation. To start it with Windows, add a shortcut to `shell:startup`.

Release builds check for a newer stable GitHub release after startup and every six hours. Octopet checks the downloaded file's size and SHA-256 against GitHub's release metadata before replacing the executable and restarting. The previous executable is kept in an `.octopet-update-*` folder beside the current one. The app needs write access to its folder, which the installer's location provides. After an automatic update, **Settings → Apps** may still show the version that was installed; running a newer installer updates it.

If an older build reports a TLS certificate error, close it and replace its executable once with the file from the [latest release](https://github.com/jf3tt/github-workflow-helper/releases/latest). Windows release builds from v0.2.2 use the native certificate store for GitHub connections.

Use **Automatic updates** in Settings to change the setting, or **Check for updates…** from the tray to check immediately. Update errors are recorded in `updates.log` beside `config.json`.

## Build and publish

Run the Windows build from the repository root in PowerShell:

```powershell
.\build_windows.ps1 -ClientId YOUR_CLIENT_ID -ReleaseRepo owner/repository
```

The script creates `.venv-win` and writes the portable build to `dist\octopet.exe`. Pass a public GitHub repository through `-ReleaseRepo` to enable updates from that repository.

The [build workflow](.github/workflows/build.yml) creates Windows, Linux, and macOS builds. To publish a release, push a stable `vX.Y.Z` tag matching the application version. GitHub Actions attaches `octopet-setup.exe`, `octopet.exe`, `octopet-linux-x64`, and `octopet-macos-arm64.zip` to the release, and embeds the repository's address in the Windows build so the installed app can find subsequent releases.

The installer is built with [Inno Setup](https://jrsoftware.org/isinfo.php) from `installer/octopet.iss` after `build_windows.ps1`:

```powershell
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /DAppVersion=0.2.18 installer\octopet.iss
```

`tools/make_icon.py` renders `assets/octopet.ico` from the sprites in sizes from 16 to 256 px. Run it again after changing the idle pose.

## Run from source

```bash
python -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/octopet
```

On Windows, use the corresponding commands under `.venv\Scripts`. Auto-update is available in portable Windows release builds.

## Development

```bash
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/ruff check .
QT_QPA_PLATFORM=offscreen .venv/bin/pytest
```

The [CI workflow](.github/workflows/ci.yml) runs the same checks on every push and pull request. The workflow logic in `octopet/github.py` and `octopet/tracking.py` does not use Qt; the sprite tests do.

`octopet/assets/sprites.json` describes the sprite sheets: which pose each cell holds, where the face sits in each frame so every pose lines up on the desktop, and where effects such as notes and tears are drawn. Update it together with the images.

## Configuration

| Platform | Configuration directory |
| --- | --- |
| Windows | `%APPDATA%\octopet\` |
| macOS | `~/Library/Application Support/octopet/` |
| Linux | `~/.config/octopet/` |

Example `config.json`:

```json
{
  "repos": ["owner/repo", "owner/another"],
  "watch_recent": false,
  "auto_repos": 5,
  "client_id": "",
  "scope": "repo",
  "poll_seconds": 20,
  "notify": true,
  "show_pet": true,
  "animate_pet": true,
  "pet_size": 80,
  "auto_update": true
}
```

Set `watch_recent` to `true` to monitor the `auto_repos` repositories with the most recent pushes. With `watch_recent` set to `false`, Octopet watches the repositories listed in `repos`.

`poll_seconds` is the shortest interval between polls. Octopet waits longer when GitHub asks it to slow down, and it stretches the interval so the hourly API limit lasts until it resets while keeping 10% of it for your other GitHub tools. It looks for reruns of older workflows on every third poll.

On Linux, Wayland may limit window placement. If a notification appears in the wrong place, try `QT_QPA_PLATFORM=xcb octopet` with XWayland. GNOME may require an AppIndicator extension for the tray icon.

Octopet is an independent project and is not affiliated with GitHub.
