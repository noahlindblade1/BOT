// Cross-platform supervisor for the local dashboard and paper loop.
import { fork, spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { runBot } from '../bot.mjs';

process.chdir(fileURLToPath(new URL('../',import.meta.url)));
const stop = new AbortController();
const windows = process.platform === 'win32';
const team = process.argv.includes('--team');
const forward = process.argv.includes('--forward');
const url = 'http://127.0.0.1:8787/' + (team ? '#agents' : forward ? '#ledger' : '#desk');
for (const sig of ['SIGINT','SIGTERM']) process.once(sig, () => stop.abort());

function findPython() {
  const candidates = process.env.PYTHON ? [[process.env.PYTHON]]
    : windows ? [['py','-3'], ['python'], ['python3']] : [['python3'], ['python']];
  for (const [name,...args] of candidates) {
    const check = spawnSync(name, [...args, '-c',
      'import sys; print(sys.executable); sys.exit(int(sys.version_info < (3, 10)))'],
      {encoding:'utf8', timeout:8000, env:{...process.env,PYTHONIOENCODING:'utf-8'}});
    if (check.status === 0 && check.stdout.trim()) return check.stdout.trim();
  }
  throw new Error('Install Python 3.10 or newer, or set PYTHON to its executable path.');
}

function openBrowser() {
  if (process.env.NO_BROWSER === '1') return;
  if (process.platform === 'linux' && !process.env.DISPLAY && !process.env.WAYLAND_DISPLAY) return;
  const [cmd,...args] = windows ? ['cmd.exe','/d','/c','start','',url]
    : [process.platform === 'darwin' ? 'open' : 'xdg-open', url];
  const browser = spawn(cmd,args,{stdio:'ignore',windowsHide:true});
  browser.once('error',()=>console.log('Open',url,'in your browser.'));
  browser.unref();
}

async function launch() {
  process.env.PYTHON = findPython();
  if (!forward && !team && !existsSync('data/history.json')) {
    console.log('Fetching historical markets from Kalshi. The first run can take several minutes.');
    await new Promise((ok,fail)=>{
      const init = spawn(process.env.PYTHON,['scripts/history.py'],{signal:stop.signal,stdio:'inherit'});
      init.once('error',fail);
      init.once('close',code=>code===0 ? ok() : fail(new Error('Could not build the historical dataset.')));
    });
  }
  if (stop.signal.aborted) return;
  const server = fork('scripts/serve.mjs');
  try {
    await new Promise((ok,fail)=>{
      const timer = setTimeout(()=>fail(new Error('Dashboard startup timed out.')), 15_000);
      timer.unref();
      server.once('error',fail);
      server.once('exit',()=>{
        if (!stop.signal.aborted) {
          console.error('Dashboard stopped unexpectedly. Check that port 8787 is free.');
          process.exitCode = 1;
          stop.abort();
        }
        ok();
      });
      server.on('message',message=>{
        if (message === 'ready') {
          clearTimeout(timer);
          ok();
        }
      });
      stop.signal.addEventListener('abort',ok,{once:true});
    });
    if (stop.signal.aborted) return;
    console.log('Paper mode at', url, 'Press Ctrl+C to stop the bot and dashboard.');
    const args = ['--loop'];
    if (process.argv.includes("--audited")) args.push("--settings","audited-paper.json");
    else if (process.argv.includes("--favorite")) args.push("--settings","favorite-paper.json");
    else if (existsSync('private/settings.json')) args.push('--settings','private/settings.json');
    openBrowser();
    if (forward||team) {
      await new Promise((ok,fail)=>{
        const worker=spawn(team?process.execPath:process.env.PYTHON,[team?'scripts/run-team.mjs':'scripts/forward.py','--loop'],{signal:stop.signal,stdio:'inherit'});
        worker.once('error',fail);
        worker.once('close',code=>code===0||stop.signal.aborted?ok():fail(new Error('Paper process stopped. Check output above.')));
      });
    } else await runBot(args,stop);
  } finally {
    stop.abort();
    if (server.exitCode === null && server.signalCode === null) server.kill();
  }
}

launch().catch(e=>{
  if (e.name === 'AbortError') return;
  console.error(e.message);
  process.exitCode = 1;
});
