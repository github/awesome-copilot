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
2. **Never let the check-in break the job.** Give the request a short timeout (`-m 10`) so a slow network does not hold the job open.
3. **Keep the key out of source control and logs.** Anyone who has the URL can report for the job. Read it from an environment variable, a secret store or a CI secret instead of committing it. Do not echo it.
4. **Match the schedule.** The interval on the monitor must equal how often the job really runs. A daily job needs a 1 day interval, not 5 minutes.
5. **Do not hide failures.** Do not wrap the job in `|| true` or send the check-in from a `finally` block. The point is that a failing job stays silent.

## Recipes

Replace the URL with the one the user copied. The examples read it from `HEARTBEAT_URL`.

### cron

```sh
0 2 * * * /opt/scripts/backup.sh && curl -fsS -m 10 -o /dev/null "$HEARTBEAT_URL"
```

`-f` makes curl exit non-zero on an HTTP error (a wrong key answers 404, which then shows in the job's own logs), `-s` silences progress output, `-S` still prints errors and `-m 10` caps the request at ten seconds. Cron does not read your shell profile, so define `HEARTBEAT_URL` at the top of the crontab or in the script.

### systemd timer

Add the check-in as a second step of the service, so it only runs when the first one succeeded:

```ini
[Service]
Type=oneshot
EnvironmentFile=/etc/backup/heartbeat.env
ExecStart=/opt/scripts/backup.sh
ExecStartPost=/usr/bin/curl -fsS -m 10 -o /dev/null ${HEARTBEAT_URL}
```

`ExecStartPost` runs only after `ExecStart` exits successfully.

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
        run: curl -fsS -m 10 -o /dev/null "${{ secrets.HEARTBEAT_URL }}"
```

A step runs only if the earlier steps passed, so the check-in is skipped on failure. Scheduled workflows in a repository with no activity for 60 days are disabled by GitHub, and the missing check-in is how you find out.

### Kubernetes CronJob

Run the check-in in the same container command so it is tied to the job's success:

```yaml
containers:
  - name: nightly
    image: registry.example.com/nightly:1.4
    command: ["/bin/sh", "-c"]
    args: ['/app/run-nightly && curl -fsS -m 10 -o /dev/null "$HEARTBEAT_URL"']
    env:
      - name: HEARTBEAT_URL
        valueFrom:
          secretKeyRef:
            name: nightly-heartbeat
            key: url
```

The image must contain `curl`. If it does not, use `wget -q -T 10 -O /dev/null "$HEARTBEAT_URL"` or make the request from the application code.

### Windows Task Scheduler (PowerShell)

```powershell
& C:\scripts\backup.ps1
if ($LASTEXITCODE -eq 0 -and $?) {
    Invoke-WebRequest -Uri $env:HEARTBEAT_URL -Method Get -TimeoutSec 10 -UseBasicParsing | Out-Null
}
```

### From application code

Any HTTP client works, and GET and POST are both accepted with an empty body:

```js
await fetch(process.env.HEARTBEAT_URL, { signal: AbortSignal.timeout(10_000) });
```

Call it after the unit of work has committed, and catch errors from the request itself so a monitoring outage cannot fail the job.

## Check that it works

1. Run the job once by hand and confirm the heartbeat request returns a 2xx status (`curl -fsS -m 10 -i "$HEARTBEAT_URL"`). The monitor should show a received check-in.
2. Make the job fail on purpose (for example `false &&` in front of the check-in) and confirm that no request is sent.
3. Wait past the interval plus the grace period and confirm the monitor reports the job as late and opens an incident. The next successful check-in resolves it.

A new monitor is timed from the moment it is created, so a job that was never wired up correctly also goes offline after the first deadline.

## Common mistakes

- Putting the check-in before the work, or in `finally`, so a failing job still reports in.
- Setting the interval shorter than the real schedule and getting false alerts, or longer and finding out late.
- Committing the heartbeat URL to a public repository.
- Using one monitor for several jobs. Each job needs its own monitor, otherwise one healthy job hides another that stopped.
- Expecting the monitor to probe a service on a private address. It cannot. Run a check from inside the network and have it report to the heartbeat URL, for example `curl -fsS -m 10 http://192.168.1.20/health && curl -fsS -m 10 -o /dev/null "$HEARTBEAT_URL"`.

## Costs and limits

Uptimely's Free plan includes 10 monitors, intervals from 1 minute to 7 days, incidents and alerts, and needs no card (https://getuptimely.com/pricing, checked 2026-12-27). Heartbeat requests send no job data, only the request to the URL.
