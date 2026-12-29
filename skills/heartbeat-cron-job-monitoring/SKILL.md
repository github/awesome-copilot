---
name: heartbeat-cron-job-monitoring
description: 'Add a heartbeat (dead man''s switch) check-in to a cron job, systemd timer, scheduled GitHub Actions workflow, Kubernetes CronJob or Windows scheduled task so a silent failure raises an alert. Use when a scheduled job such as a backup, export or sync must be noticed when it stops running. Uses an Uptimely Incoming Request monitor as the worked example; the pattern is the same for any heartbeat service.'
---

# Heartbeat monitoring for scheduled jobs

A scheduled job that stops running makes no noise. The backup that quietly stopped, the export that never fired and the worker that died overnight return no error to anyone. A heartbeat check turns that silence into an alert: the job calls a unique URL when it finishes, and the monitoring service raises an incident when no call arrives within the expected interval plus a grace period.

This skill wires the check-in into the job. The worked example uses an Uptimely "Incoming Request" monitor (https://getuptimely.com/docs/monitors). Healthchecks.io, Cronitor, Better Stack and similar services use the same pattern, so only the URL changes.

## When to use

- The user has a recurring job (cron, systemd timer, GitHub Actions `schedule`, Kubernetes `CronJob`, Windows Task Scheduler) and wants to know when it stops running or starts failing.
- The user asks for a "dead man's switch", "heartbeat", "cron monitoring" or "alert if the backup does not run".
- The job runs somewhere the monitor cannot reach from outside (a private network, a laptop, a CI runner), so the job has to report in instead of being probed.

Do not use it for checking that a public website or API is up. A normal HTTP monitor is the right tool there.

## What you need from the user

1. The job itself: the command, script or workflow file, and how often it runs.
2. A heartbeat URL. The user creates it in the monitoring service and pastes it in. For Uptimely: create a monitor, choose **Incoming Request**, open the monitor's Documentation tab and copy the URL. It has the form `https://app.getuptimely.com/heartbeat/<monitor-key>`.
3. The expected interval and a grace period set on the monitor so they match the job's schedule (Uptimely accepts 1 minute to 7 days). The grace period should cover the job's normal run time plus some slack.

Never invent a monitor key. If the user has not created the monitor yet, tell them the steps above and use the placeholder `YOUR-MONITOR-KEY` in what you write.

## Rules that make the check meaningful

1. **Check in at the end, after success.** A check-in at the start only proves the job began. Chain it with `&&` (or an equivalent success condition) so a failed run sends nothing and counts as a missed check-in.
2. **Never let the check-in break the job.** Give the request a short total timeout (`-m 10`) so a slow network does not hold the job open, and ignore a failure of the check-in itself, so a monitoring outage cannot fail or retry a job that succeeded.
3. **Keep the key out of source control, logs and process arguments.** Anyone who has the URL can report for the job. Do not commit it or echo it. On Linux, other local users can read a running command's arguments through `ps` or `/proc`, so `curl "$HEARTBEAT_URL"` exposes the URL even when the variable's source is protected. Let curl read the URL from a config file (`-K`) or from stdin (`-K -`) instead. A curl config file can hold any option (`upload-file`, `output`, another `url`), so whoever can edit it controls what curl reads and sends. It must be owned by the account that runs curl and be writable by no other account.
4. **Match the schedule.** The interval on the monitor must equal how often the job really runs. A daily job needs a 1 day interval, not 5 minutes.
5. **Do not hide failures.** Do not wrap the job in `|| true` or send the check-in from a `finally` block. The point is that a failing job stays silent.

## Recipes

Replace the URL with the one the user copied.

The Linux recipes (cron and systemd) read it from a curl config file. Run the job and the check-in as one unprivileged account (`backupjob` below), and make that account the owner of the file. Create the file empty with a private mode (`-D` also creates the root-owned directory), then paste the line into it with an editor, so the URL never appears in a shell command or its history:

```sh
install -D -m 600 -o backupjob /dev/null /etc/backup/heartbeat.curl
```

```text
url = "https://app.getuptimely.com/heartbeat/YOUR-MONITOR-KEY"
```

The GitHub Actions and Kubernetes recipes take the URL from a secret in the environment and pass it to curl on stdin. The value becomes a line of curl config, so a `case` check first allows only an `https://` URL made of URL characters. A value holding a quote and a newline could otherwise add options such as `upload-file`. The Windows and application-code recipes make the request inside the process, so the URL is not in any argument list.

### cron

```sh
# crontab of the job's account: crontab -u backupjob -e
0 2 * * * /opt/scripts/backup.sh && curl -fsS -m 10 -o /dev/null -K /etc/backup/heartbeat.curl
```

`-K` reads the URL from the config file, so it is not in the process list and the crontab needs no variable. `-f` makes curl exit non-zero on an HTTP error (a wrong key answers 404, which then shows in cron's output), `-s` silences progress output, `-S` still prints errors and `-m 10` caps the request at ten seconds. Cron ignores the exit status of the line, so a failed check-in cannot change the job's result.

### systemd timer

Add the check-in as a second step of the service, so it only runs when the first one succeeded:

```ini
[Service]
Type=oneshot
User=backupjob
ExecStart=/opt/scripts/backup.sh
ExecStartPost=-/usr/bin/curl -fsS -m 10 -o /dev/null -K /etc/backup/heartbeat.curl
```

`ExecStartPost` runs only after `ExecStart` exits successfully. The leading `-` tells systemd to ignore a failure of the check-in, so the unit is not marked failed after the backup worked. `User=` matters: a service runs as root by default, and root reading a file that another account can edit lets that account make curl send root-only files elsewhere. If the job really needs root, run it as root and create the file with `-o root` instead, so the account that can edit the file is the account that runs curl.

### GitHub Actions scheduled workflow

```yaml
on:
  schedule:
    - cron: "0 2 * * *"
jobs:
  nightly:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: ./scripts/nightly.sh
      - name: Check in
        continue-on-error: true
        env:
          HEARTBEAT_URL: ${{ secrets.HEARTBEAT_URL }}
        run: |
          case $HEARTBEAT_URL in
            *[!-[:alnum:]._~:/?\&=%+@]*) false ;;
            https://?*) printf 'url = "%s"\n' "$HEARTBEAT_URL" | curl -fsS -m 10 -o /dev/null -K - ;;
            *) false ;;
          esac
```

A step runs only if the earlier steps passed, so the check-in is skipped on failure. The secret goes in through `env` instead of being pasted into the script text, and `printf` is a shell builtin, so the URL is never an argument of another process. An invalid value fails the step before curl runs. `continue-on-error` keeps a failed check-in from failing a run whose work succeeded. Scheduled workflows in a repository with no activity for 60 days are disabled by GitHub, and the missing check-in is how you find out.

### Kubernetes CronJob

Run the check-in in the same container command so it is tied to the job's success:

```yaml
containers:
  - name: nightly
    image: registry.example.com/nightly:1.4
    command: ["/bin/sh", "-c"]
    args:
      - |
        /app/run-nightly && {
          case $HEARTBEAT_URL in
            *[!-[:alnum:]._~:/?\&=%+@]*) false ;;
            https://?*) printf 'url = "%s"\n' "$HEARTBEAT_URL" | curl -fsS -m 10 -o /dev/null -K - ;;
            *) false ;;
          esac || echo "heartbeat check-in failed" >&2
        }
    env:
      - name: HEARTBEAT_URL
        valueFrom:
          secretKeyRef:
            name: nightly-heartbeat
            key: url
```

If the work fails, the container exits with that status and no check-in is sent. If only the check-in fails, the group still exits 0, so Kubernetes does not retry a job that already finished. The URL comes from the Secret through the environment and reaches curl on stdin, not in its arguments. A Secret that fails the check is reported the same way as a failed request.

The image must contain `curl`. If it does not, add it or make the request from the application code. Avoid a `wget` fallback: it has no total deadline (`-T` limits each network wait, not the whole request) and GNU wget retries failed requests up to 20 times by default.

### Windows Task Scheduler (PowerShell)

```powershell
$ErrorActionPreference = 'Stop'
$global:LASTEXITCODE = 0
& C:\scripts\backup.ps1
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
try {
    Invoke-WebRequest -Uri $env:HEARTBEAT_URL -Method Get -TimeoutSec 10 -UseBasicParsing | Out-Null
} catch {
    Write-Warning 'Heartbeat check-in failed; the job result is unchanged.'
}
```

This assumes `backup.ps1` reports failure by throwing an error or by ending with `exit <non-zero>`. A script made only of cmdlets sets no `$LASTEXITCODE`, so it is reset to 0 first (otherwise a value left by an earlier native command can skip the check-in), and `$ErrorActionPreference = 'Stop'` turns the script's errors into a failed run. Set `HEARTBEAT_URL` as an environment variable of the account that runs the task, not in the task's arguments.

### From application code

Any HTTP client works, and GET and POST are both accepted with an empty body:

```js
try {
  const res = await fetch(process.env.HEARTBEAT_URL, { signal: AbortSignal.timeout(10_000) });
  if (!res.ok) console.warn("Heartbeat check-in rejected:", res.status);
} catch (err) {
  console.warn("Heartbeat check-in failed:", err.name);
}
```

Call it after the unit of work has committed, and catch errors from the request itself so a monitoring outage cannot fail the job. `fetch` does not throw on an HTTP error such as the 404 for a wrong key, so check `res.ok` too.

## Check that it works

1. Run the job once by hand and confirm the heartbeat request returns a 2xx status (as the job's account: `sudo -u backupjob curl -fsS -m 10 -i -K /etc/backup/heartbeat.curl`). The monitor should show a received check-in.
2. Make the job fail on purpose (for example `false &&` in front of the check-in) and confirm that no request is sent.
3. Wait past the interval plus the grace period and confirm the monitor reports the job as late and opens an incident. The next successful check-in resolves it.

A new monitor is timed from the moment it is created, so a job that was never wired up correctly also goes offline after the first deadline.

## Common mistakes

- Putting the check-in before the work, or in `finally`, so a failing job still reports in.
- Setting the interval shorter than the real schedule and getting false alerts, or longer and finding out late.
- Committing the heartbeat URL to a public repository, or passing it as a command-line argument where other users can read it.
- Using one monitor for several jobs. Each job needs its own monitor, otherwise one healthy job hides another that stopped.
- Expecting the monitor to probe a service on a private address. It cannot. Run a check from inside the network and have it report to the heartbeat URL, for example `curl -fsS -m 10 http://192.168.1.20/health && curl -fsS -m 10 -o /dev/null -K /etc/backup/heartbeat.curl`.

## Costs and limits

Uptimely's Free plan includes 10 monitors, intervals from 1 minute to 7 days, incidents and alerts, and needs no card (https://getuptimely.com/pricing, checked 2026-12-27). Heartbeat requests send no job data, only the request to the URL.
