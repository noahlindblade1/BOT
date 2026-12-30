"""Five-minute shared-ledger worker. No order API or messaging credentials."""
import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
import time

ROOT = Path(__file__).resolve().parents[1]
REPO = 'repos/noahlindblade1/BOT'
FILE = REPO + '/contents/team.json'
BRANCH = 'paper-feed'
LOG = ROOT / 'private' / 'windows-runner.log'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TASK = 'Market Lab - shared scanner'

def log(message):
    LOG.parent.mkdir(exist_ok=True)
    if LOG.exists() and LOG.stat().st_size > 500000:
        LOG.replace(LOG.with_suffix('.previous.log'))
    line = time.strftime('%Y-%m-%d %H:%M:%S') + '  ' + message
    with LOG.open('a', encoding='utf-8') as f:
        f.write(line + '\n')
    if sys.stdout:
        print(line, flush=True)

def program(name):
    # A scheduled session can have an older PATH than the window that ran setup.
    config = LOG.parent / 'programs.json'
    if config.is_file():
        value = json.loads(config.read_text(encoding='utf-8')).get(name)
        if value and Path(value).is_file() and Path(value).name.lower() == name+'.exe':
            return value
    path = shutil.which(name)
    if not path:
        raise RuntimeError('Missing ' + name + '. Run Install-Market-Lab.cmd again.')
    return path


def api(path, body=None):
    cmd = [program('gh'), 'api', '--hostname', 'github.com', path]
    if body is not None:
        cmd.extend(['--method', 'PUT', '--input', '-'])
    result = subprocess.run(cmd, input=json.dumps(body).encode() if body is not None else b'',
                            capture_output=True, timeout=15, creationflags=FLAGS,
                            env={**os.environ, 'GH_PROMPT_DISABLED':'1'})
    if result.returncode:
        if body and b'HTTP 409' in result.stderr:
            raise FileExistsError('Newer scan already published')
        raise RuntimeError('GitHub read failed. Check connection and gh auth status.' if body is None else
                           'GitHub write unconfirmed. Check ledger and repo access. No retry.')
    return json.loads(result.stdout)

def verify(state):
    accounts = state.get('accounts', [])
    if (state.get('version') != 1 or type(state.get('asOf')) is not int or
        not 0 < state['asOf'] <= int(time.time()) or len(accounts) != 3 or
        {a['id'] for a in accounts} != {'stable','target','lab'}):
        raise ValueError('Unexpected shared ledger or computer clock')
    for a in accounts:
        if any(type(a[k]) is not int for k in ('cash','equity','realized','exposure')):
            raise ValueError('Non-integer account data')
        for h in a['positions']:
            if (any(type(h[k]) is not int for k in ('qty','cost','mark')) or
                h['qty'] <= 0 or h['cost'] <= 0 or not 0 <= h['mark'] <= 100):
                raise ValueError('Invalid position')
        if (sum(h['cost'] for h in a['positions']) != a['exposure'] or
            a['cash'] + a['exposure'] != 1000000 + a['realized'] or
            a['cash'] + sum(h['qty'] * h['mark'] for h in a['positions']) != a['equity']):
            raise ValueError('Account did not reconcile')

def read():
    blob = api(FILE + '?ref=' + BRANCH)
    if blob['encoding'] != 'base64':
        raise ValueError('Expected a small JSON feed')
    state = json.loads(base64.b64decode(blob['content']))
    verify(state)
    return state, blob['sha']

def calculate(before):
    with tempfile.TemporaryDirectory(prefix='market-lab-') as folder:
        path = Path(folder) / 'team.json'
        path.write_text(json.dumps(before), encoding='utf-8')
        env = {k:v for k,v in os.environ.items() if k.upper() in
               {'SYSTEMROOT','PATH','TEMP','TMP','USERPROFILE','LOCALAPPDATA','PATHEXT','LANG',
                'WINDIR','HOME','HTTPS_PROXY','HTTP_PROXY','NO_PROXY','SSL_CERT_FILE'}}
        env.update(MARKET_LAB_STATE_DIR=folder, MARKET_LAB_RUNNER='windows',
                   PYTHON=str(Path(sys.executable).with_name('python.exe')) if os.name == 'nt' else sys.executable, MARKET_LAB_INTERVAL='300', PYTHONUTF8='1')
        subprocess.run([program('node'), 'scripts/run-team.mjs', '--hosted'], cwd=ROOT, env=env,
                       capture_output=True, check=True, timeout=276, creationflags=FLAGS)
        return json.loads(path.read_text(encoding='utf-8'))

def run(dry=False):
    before, sha = read()
    log('Scanning both catalogs and existing positions.')
    after = calculate(before)
    verify(after)
    if after['asOf'] <= before['asOf'] or after.get('runner') != 'windows':
        raise ValueError('Scan did not advance')
    raw = (json.dumps(after, ensure_ascii=False, separators=(',',':'), allow_nan=False)+'\n').encode()
    if len(raw) > 950000:
        raise ValueError('Ledger needs archiving')
    if not dry:
        identity = dict(name='Market Lab', email='market-lab@users.noreply.github.com')
        # Update only the file version we read. Never merge, retry or force a stale write.
        result = api(FILE, dict(message='Refresh shared scanner', branch=BRANCH, sha=sha,
                                author=identity, committer=identity, content=base64.b64encode(raw).decode()))
        if result.get('content',{}).get('path') != 'team.json' or not result.get('commit',{}).get('sha'):
            raise RuntimeError('Publication unconfirmed. Check GitHub. No retry.')
    if dry:
        log('Scan diagnostics: ' + str([(v['venue'],v['listed'],v['complete'],v['errors']) for v in after['radar']['venues']])[:320])
    log(('Preview only. ' if dry else 'Published. ') +
        str(sum(v['listed'] for v in after['radar']['venues'])) + ' listings. ' +
        str(len(after['errors'])) + ' portfolio / entry issues. ' +
        str(len(after['radar']['opportunities'])) + ' verified baskets.')

def task(mode):
    if os.name != 'nt':
        raise RuntimeError('Installation needs Windows Task Scheduler')
    quiet = Path(sys.executable).with_name('pythonw.exe')
    env = dict(os.environ, ML_ROOT=str(ROOT), ML_TASK=TASK if mode != 'validate' else TASK+'-CI-'+str(os.getpid()),
               ML_PY=str(quiet if quiet.is_file() else sys.executable), ML_MODE=mode)
    script = (ROOT / 'scripts' / 'schedule.ps1').read_text(encoding='utf-8')
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script], env=env, check=True)


def install():
    if os.name != 'nt':
        raise RuntimeError('Installation needs Windows Task Scheduler')
    binaries = {name: program(name) for name in ['gh','node']}
    if int(subprocess.check_output([binaries['node'],'-p','process.versions.node.split(".")[0]'])) < 22:
        raise RuntimeError('Update Node.js to 22 or newer')
    if os.getenv('GH_TOKEN') or os.getenv('GITHUB_TOKEN'):
        raise RuntimeError('Open a window without temporary GitHub token variables. Use gh auth login for the scheduled task.')
    if subprocess.call([binaries['gh'],'auth','status','--hostname','github.com'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
        subprocess.run([binaries['gh'],'auth','login','--hostname','github.com','--web'], check=True)
    if api(REPO).get('permissions',{}).get('push') is not True:
        raise RuntimeError('Sign in to GitHub CLI with permission to update BOT')
    read()
    LOG.parent.mkdir(exist_ok=True)
    (LOG.parent / 'programs.json').write_text(json.dumps(binaries),encoding='utf-8')
    task('install')
    log('Registered. Check Bots in about 4 minutes. Keep the folder, stay signed in and keep the PC awake.')


def status():
    task('status')
    if LOG.exists():
        print('Local log (PC time)')
        for line in LOG.read_text(encoding='utf-8').splitlines()[-8:]:
            print(line)
    state, _ = read()
    print('Most recent shared starts (Arizona time)')
    scans = state.get('recentScans', [])
    for entry in scans[-4:]:
        at = datetime.fromtimestamp(entry['start'], timezone(timedelta(hours=-7)))
        print(at.strftime('%b %d %H:%M:%S'), entry['runner'],
              'OK' if all(entry[k] for k in ['marks','signals','coverage']) else 'Check feed issues')
    if not scans or scans[-1]['runner'] != 'windows':
        print('Waiting for a published Windows scan. GitHub is the backup.')
    elif time.time()-scans[-1]['start'] > 600:
        print('Windows scan is overdue. Review the local log.')
    elif len(scans) >= 2 and scans[-2]['runner']=='windows' and 270 <= scans[-1]['start']-scans[-2]['start'] <= 330:
        print('Verified two Windows starts about five minutes apart.')
    else:
        print('Windows scan found. Check again after the next cycle to verify the interval.')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for flag in ('install','remove','once','dry-run','status'):
        mode.add_argument('--'+flag, action='store_true')
    opts = cli.parse_args()
    if opts.install:
        install()
    elif opts.remove:
        task('remove')
        log('Windows task removed.')
    elif opts.status:
        status()
    else:
        run(opts.dry_run)

if __name__ == '__main__':
    try:
        main()
    except FileExistsError:
        log('Another runner won this slot. No overwrite.')
    except Exception as e:
        safe = str(e) if type(e) in (ValueError,RuntimeError) else type(e).__name__
        log('Stopped: '+safe[:150]+'. Check internet, dependencies, clock and GitHub CLI sign-in.')
        sys.exit(1)
