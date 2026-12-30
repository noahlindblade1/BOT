# Run Market Lab every five minutes on Windows

[Download ZIP](https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip) · [Open Bots](https://noahlindblade1.github.io/BOT/docs/#agents) · [Shared ledger](https://github.com/noahlindblade1/BOT/blob/paper-feed/team.json)

This installer uses the existing three simulated accounts and publishes updates to `team.json` on the public `paper-feed` branch. The public dashboard and your existing private alerts follow that branch. The PC reads public exchange data. It has no exchange login, payment information or live-order function.

## One-time setup

1. On the PC that stays on, download the ZIP above. Right-click it in File Explorer, select **Extract All**, and choose a permanent folder under your own user profile, such as `C:\Users\YourName\MarketLab`. Open the extracted `BOT-main` folder. Keep the folder and its contents in place.
2. Double-click **Install-Market-Lab.cmd**. Windows may hide `.cmd`. Use your normal Windows account. The separate `Start-Agents.cmd` launcher runs a local simulation and will not update the shared accounts.
3. If the installer finds missing software, it offers to install it through Windows Package Manager. Press **Y** and follow the prompts. When installation finishes, close the window and double-click **Install-Market-Lab.cmd** again. If needed, install [Python 3.12](https://www.python.org/downloads/windows/) with **Add Python to PATH**, [Node.js LTS 22 or newer](https://nodejs.org/en/download) and [GitHub CLI](https://cli.github.com/) manually. Reopen the installer afterwards.
4. If GitHub CLI asks you to sign in, choose **HTTPS** if prompted and complete sign-in in your browser with the GitHub account that can write to this repository. Use the one-time code only on GitHub's own device page when prompted. Keep all credentials out of chat and project files. A ChatGPT connection to GitHub is separate from your PC sign-in.
5. Wait for **Verified indefinite five-minute trigger in Task Scheduler** and **Registered**. Press any key to close the installer. The first scan starts immediately in the background. You can close the browser and terminal.

## Keep it running

- Connect the PC to power and the internet. In **Settings → System → Power & battery → Screen, sleep & hibernate timeouts**, set plugged-in sleep and hibernation, if shown, to **Never**. Some desktops call the section **Power**. The display can turn off. Leave a laptop lid open if closing it puts the computer to sleep.
- The default Windows task runs as your signed-in user. Use **Windows + L** to lock the screen. Signing out, powering down and sleep stop PC scans. Sign back in after a restart. A logon trigger starts the scanner again and the five-minute timer repeats indefinitely.
- To run through restarts without signing in, use **Task Scheduler → Task Scheduler Library → Market Lab - shared scanner → Properties → General → Run whether user is logged on or not** if your Windows account supports it. Keep the same user, leave **Do not store password** unchecked, and enter the Windows account password only in the Windows dialog. A PIN may not work. The installer never requests this password. Verify from another device after a restart while signed out. If the task cannot read the GitHub sign-in or local policy blocks it, use the default signed-in mode. Reinstalling restores the default.
- One cycle starts every five minutes while the task is available. Slow, skipped or failed cycles can leave gaps. The worker skips overlaps and starts the next run from the shared ledger. GitHub Actions skips a PC start within the preceding seven minutes. The backup can be delayed or skipped. Concurrent writes are checked against the original version of the ledger.

## Verify with two starts

After about **10 minutes**, double-click **Check-Market-Lab.cmd**. Look for **Verified two Windows starts about five minutes apart**. The tool reads the registered task, recent log entries and the published ledger. The check accepts a 30-second difference either way and flags an overdue scan. A recent **OK** means no recorded mark, entry or discovery errors for that scan. It does not guarantee full catalogs or trade opportunities.

On [Bots](https://noahlindblade1.github.io/BOT/docs/#agents), find **Scan monitor**. **Last publisher** should say **Windows PC**. Open **Recent starts and market coverage** to compare start times in Arizona. Finish times vary. The page checks for changes every 30 seconds while visible and the public copy can lag behind the repository.

## If a scan is missing

- Check `private\windows-runner.log` inside the extracted folder. A normal cycle logs **Scanning** followed by **Published**. Times in the log follow the PC clock. A concurrent winner means the other runner published first.
- Press **Windows + R**, enter `taskschd.msc`, then open **Task Scheduler Library**. Find **Market Lab - shared scanner**. Check that the task is enabled, the next run time is present and **Last Run Result** is `0x0` after completion. If it is ready and overdue, right-click and choose **Run** once. A running task can show `0x41301`.
- For GitHub login errors, open Terminal and run `gh auth status --hostname github.com`. Use `gh auth login --hostname github.com --web` to sign in to an account with repository write access. If needed, use `gh auth switch` to select the correct signed-in account. Run the installer again. Never put a GitHub token in this project.
- For clock errors, enable automatic date and time and click **Sync now** in Windows settings. If scans run but no trades appear, check the decision log, stale marks and model review. A completed scan may find nothing worth trading.

## Stop or upgrade

Double-click **Remove-Market-Lab.cmd** in the original folder to remove just the Windows task. The GitHub backup, three accounts and private notification preferences remain. To upgrade, remove the old task, extract a fresh ZIP to a permanent folder and run the new installer. The ledger remains on GitHub.

[Windows power settings](https://support.microsoft.com/en-us/windows/experience/power-battery/power-settings-in-windows-11) · [Task logon types](https://learn.microsoft.com/en-us/windows/win32/taskschd/principal-logontype) · [GitHub CLI login](https://cli.github.com/manual/gh_auth_login) · [GitHub schedule limits](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
