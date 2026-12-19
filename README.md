# mcsm-restart

One action: ask an MCSM instance to restart. That is all.

docker-deploy-code pulls code when the container starts, so restart is the
whole deploy. This action does not upload artifacts, keep versions, dedupe,
wait for health, roll back, or call anything back.

## CLI

~~~bash
MCSM_API_KEY=... python3 restart.py \
  --panel-url https://YOUR-PANEL-HOST:3443 \
  --daemon-id YOUR-DAEMON-ID \
  --instance-id YOUR-INSTANCE-UUID
~~~

The key can also live in a file:

~~~bash
# ~/.config/mcsm-restart/api-key.env
MCSM_API_KEY=YOUR-API-KEY-HERE
~~~

~~~bash
python3 restart.py --panel-url ... --daemon-id ... --instance-id ...
~~~

Options --key-file / MCSM_KEY_FILE and --key-name / MCSM_KEY_NAME override
the location and key name. --dry-run prints the redacted request.
--action open starts a stopped instance instead of restarting it.
--require-running (or MCSM_REQUIRE_RUNNING=true) checks the status first and
exits 3 without touching a non-running instance.

Exit codes: 0 = panel accepted; 1 = panel rejected or non-200; 2 = bad
arguments, missing credentials, or a failed status check; 3 = not running
(only with --require-running).

## GitHub Actions

Use the repository directly:

~~~yaml
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: gsmainagent/mcsm-restart-action@v1
        with:
          panel-url: https://YOUR-PANEL-HOST:3443
          daemon-id: ${{ secrets.MCSM_DAEMON_ID }}
          instance-id: ${{ secrets.MCSM_INSTANCE_ID }}
          api-key: ${{ secrets.MCSM_API_KEY }}
~~~

Or vendor this directory as .github/actions/mcsm-restart/ and use
uses: ./.github/actions/mcsm-restart.

There is no build step: the image pulls on start, and this step only restarts.

## Tests

~~~bash
python3 tests/test_restart.py
~~~

No real panel is touched: a local mock checks the default path,
--require-running, the env override, and a failed status check.

## Notes

- The restart call returns immediately. OK means the panel accepted the
  request, not that the app is ready.
- A stopped instance is started, not ignored: MCSM restart is stop (errors
  ignored) then start. Use --require-running to make that case exit 3 instead.
  In a transitional state the HTTP call can still return 200 while the restart
  aborts later; that failure only shows in the instance log.
- An API key has the same permissions as its account. For CI, prefer a
  low-privilege account bound to that one instance.
- Instances are addressed by uuid + daemonId; MCSM has no restart-by-name API.
