'use strict';

/**
 * GenBox desktop shell.
 *
 * Owns one bundled Python backend process (PyInstaller onefile), forwards the
 * runtime it needs (data dir, port, bundled ffmpeg, bundled OpenTake host), and
 * shows the local web UI. Nothing here requires Python, Node, ffmpeg or any
 * other tool to be installed on the machine.
 */

const { app, BrowserWindow, Menu, dialog, shell } = require('electron');
const { spawn, execFileSync } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');

const APP_TITLE = 'GenBox';
const READY_TIMEOUT_MS = 240000;
const IS_WINDOWS = process.platform === 'win32';
const EXE_SUFFIX = IS_WINDOWS ? '.exe' : '';

const resourcesRoot = app.isPackaged
  ? process.resourcesPath
  : path.join(__dirname, 'resources-dev');

const backendPath = path.join(resourcesRoot, 'backend', `GenBox${EXE_SUFFIX}`);
const opentakePath = path.join(resourcesRoot, 'opentake', `opentake${EXE_SUFFIX}`);
const ffmpegDir = path.join(resourcesRoot, 'ffmpeg');

let backendProcess = null;
let backendLog = null;
let mainWindow = null;
let splashWindow = null;
let baseUrl = null;
let quitting = false;

// ── process helpers ───────────────────────────────────────────

function findFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function probeServer(url) {
  return new Promise((resolve) => {
    const request = http.get(url, { timeout: 3000 }, (response) => {
      response.resume();
      resolve(response.statusCode === 200);
    });
    request.on('timeout', () => {
      request.destroy();
      resolve(false);
    });
    request.on('error', () => resolve(false));
  });
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function writeBackendLog(chunk) {
  if (backendLog && !backendLog.destroyed) {
    backendLog.write(chunk);
  }
}

function backendEnvironment(port) {
  const env = { ...process.env };

  // A machine-wide Python install must never leak into the bundled runtime.
  delete env.PYTHONPATH;
  delete env.PYTHONHOME;
  delete env.PYTHONSTARTUP;
  // The desktop shell is single-user and loopback only.
  delete env.GENBOX_TRUST_NETWORKS;
  delete env.GENBOX_STUDIO_ACCESS;
  delete env.GENBOX_OPENTAKE_MCP_URL;
  delete env.GENBOX_OPENTAKE_MCP_TOKEN;

  env.APP_MODE = 'dev';
  env.GENBOX_HOST = '127.0.0.1';
  env.GENBOX_PORT = String(port);
  env.GENBOX_NO_BROWSER = '1';
  env.GENBOX_DATA_DIR = app.getPath('userData');
  env.ALLOWED_ORIGINS = `http://127.0.0.1:${port},http://localhost:${port}`;
  env.PYTHONUTF8 = '1';
  env.PYTHONIOENCODING = 'utf-8';

  if (fs.existsSync(ffmpegDir)) {
    env.PATH = `${ffmpegDir}${path.delimiter}${env.PATH || ''}`;
    env.OPENTAKE_FFMPEG = path.join(ffmpegDir, `ffmpeg${EXE_SUFFIX}`);
    env.OPENTAKE_FFPROBE = path.join(ffmpegDir, `ffprobe${EXE_SUFFIX}`);
  }

  if (fs.existsSync(opentakePath)) {
    env.GENBOX_OPENTAKE_EXECUTABLE = opentakePath;
  }

  return env;
}

async function startBackend() {
  if (!fs.existsSync(backendPath)) {
    throw new Error(
      `找不到内置后端：${backendPath}\n请先运行 build.py 生成 dist/GenBox.exe 再打包桌面版。`
    );
  }

  const port = await findFreePort();
  const embedPort = await findFreePort();
  const logDir = path.join(app.getPath('userData'), 'logs');
  fs.mkdirSync(logDir, { recursive: true });
  backendLog = fs.createWriteStream(path.join(logDir, 'backend.log'), { flags: 'a' });

  const env = backendEnvironment(port);
  env.GENBOX_OPENTAKE_EMBED_PORT = String(embedPort);

  writeBackendLog(
    `\n=== ${new Date().toISOString()} starting GenBox backend on 127.0.0.1:${port} ` +
      `(openTake embed port ${embedPort}) ===\n`
  );
  writeBackendLog(`[shell] data dir: ${env.GENBOX_DATA_DIR}\n`);
  writeBackendLog(`[shell] ffmpeg: ${env.OPENTAKE_FFMPEG || 'not bundled'}\n`);
  writeBackendLog(`[shell] opentake: ${env.GENBOX_OPENTAKE_EXECUTABLE || 'not bundled'}\n`);

  backendProcess = spawn(backendPath, [], {
    cwd: path.dirname(backendPath),
    env,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  backendProcess.stdout.setEncoding('utf8');
  backendProcess.stderr.setEncoding('utf8');
  backendProcess.stdout.on('data', writeBackendLog);
  backendProcess.stderr.on('data', writeBackendLog);
  backendProcess.on('exit', (code, signal) => {
    writeBackendLog(`\n=== backend exited code=${code} signal=${signal} ===\n`);
    const crashed = !quitting;
    backendProcess = null;
    if (crashed) {
      reportBackendCrash();
    }
  });

  baseUrl = `http://127.0.0.1:${port}`;
  return baseUrl;
}

async function waitForBackend(url) {
  const deadline = Date.now() + READY_TIMEOUT_MS;
  const healthUrl = `${url}/api/setup/status`;
  while (Date.now() < deadline) {
    if (backendProcess === null) {
      throw new Error('后端进程已退出，请查看日志了解原因。');
    }
    if (await probeServer(healthUrl)) {
      return;
    }
    await delay(400);
  }
  throw new Error('后端启动超时，请查看日志了解原因。');
}

function stopBackend() {
  const child = backendProcess;
  if (!child) {
    return;
  }
  backendProcess = null;
  const pid = child.pid;
  if (IS_WINDOWS && pid) {
    // PyInstaller onefile runs a bootloader parent plus its extracted child, and
    // the backend spawns the OpenTake host. Kill the whole tree synchronously so
    // nothing survives this process exiting.
    try {
      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], {
        windowsHide: true,
        stdio: 'ignore',
        timeout: 10000,
      });
    } catch {
      // Already gone, or taskkill could not finish in time.
    }
    return;
  }
  try {
    child.kill('SIGTERM');
  } catch {
    // The process is already gone; nothing else to clean up.
  }
}

function logLocation() {
  return path.join(app.getPath('userData'), 'logs', 'backend.log');
}

function readLogTail() {
  try {
    const content = fs.readFileSync(logLocation(), 'utf8');
    return content.slice(-2000);
  } catch {
    return '';
  }
}

function reportBackendCrash() {
  if (quitting) {
    return;
  }
  const tail = readLogTail();
  dialog.showMessageBox({
    type: 'error',
    title: `${APP_TITLE} 已停止`,
    message: '后台服务意外退出。',
    detail: tail ? `最近的日志：\n\n${tail}` : `日志位置：${logLocation()}`,
    buttons: ['退出'],
  }).finally(() => app.quit());
}

// ── windows ───────────────────────────────────────────────────

function createSplash() {
  splashWindow = new BrowserWindow({
    width: 440,
    height: 280,
    frame: false,
    resizable: false,
    show: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    backgroundColor: '#0b0f19',
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  splashWindow.loadFile(path.join(__dirname, 'splash.html'));
  splashWindow.on('closed', () => {
    splashWindow = null;
  });
}

function createMainWindow(url) {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    show: false,
    backgroundColor: '#0b0f19',
    title: APP_TITLE,
    icon: path.join(__dirname, 'assets', 'icon.ico'),
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });

  mainWindow.once('ready-to-show', () => {
    if (splashWindow) {
      splashWindow.close();
      splashWindow = null;
    }
    mainWindow.show();
    ensureWebView2().catch(() => {});
  });

  // Keep the bundled shell on its own origin; external links go to the browser.
  mainWindow.webContents.setWindowOpenHandler(({ url: target }) => {
    shell.openExternal(target);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, target) => {
    if (baseUrl && target.startsWith(baseUrl)) {
      return;
    }
    event.preventDefault();
    shell.openExternal(target);
  });

  mainWindow.loadURL(url);
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function openStudioPage() {
  if (mainWindow && baseUrl) {
    mainWindow.loadURL(`${baseUrl}/studio/`);
  }
}

// ── WebView2 (only needed by the bundled OpenTake host) ───────

const WEBVIEW2_KEYS = [
  'HKLM\\SOFTWARE\\WOW6432Node\\Microsoft\\EdgeUpdate\\Clients\\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
  'HKLM\\SOFTWARE\\Microsoft\\EdgeUpdate\\Clients\\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
  'HKCU\\Software\\Microsoft\\EdgeUpdate\\Clients\\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
];

function registryValueExists(key) {
  return new Promise((resolve) => {
    const child = spawn('reg', ['query', key, '/v', 'pv'], { windowsHide: true, stdio: 'ignore' });
    child.on('error', () => resolve(false));
    child.on('exit', (code) => resolve(code === 0));
  });
}

async function ensureWebView2() {
  if (!IS_WINDOWS) {
    return;
  }
  for (const key of WEBVIEW2_KEYS) {
    if (await registryValueExists(key)) {
      return;
    }
  }
  const setup = path.join(resourcesRoot, 'webview2', 'MicrosoftEdgeWebview2Setup.exe');
  const skipMarker = path.join(app.getPath('userData'), '.webview2-declined');
  if (!fs.existsSync(setup) || fs.existsSync(skipMarker)) {
    return;
  }
  const { response } = await dialog.showMessageBox(mainWindow, {
    type: 'warning',
    title: '需要 WebView2 运行时',
    message: '视频剪辑器（OpenTake）需要 Microsoft Edge WebView2 运行时。',
    detail: '当前系统未检测到该运行时。可以立即安装（需要联网，约 2 MB），安装完成后剪辑器即可使用。',
    buttons: ['立即安装', '以后再说'],
    defaultId: 0,
    cancelId: 1,
  });
  if (response !== 0) {
    fs.writeFileSync(skipMarker, new Date().toISOString());
    return;
  }
  spawn(setup, ['/silent', '/install'], { detached: true, stdio: 'ignore', windowsHide: true }).unref();
}

function buildMenu() {
  const template = [
    {
      label: '文件',
      submenu: [
        { label: '在浏览器中打开', click: () => baseUrl && shell.openExternal(baseUrl) },
        { label: '打开数据目录', click: () => shell.openPath(app.getPath('userData')) },
        { label: '打开日志', click: () => shell.openPath(logLocation()) },
        { type: 'separator' },
        { role: 'quit', label: '退出' },
      ],
    },
    {
      label: '页面',
      submenu: [
        { label: 'GenBox 主界面', click: () => mainWindow && baseUrl && mainWindow.loadURL(baseUrl) },
        { label: '视频创作工作台', click: openStudioPage },
        { type: 'separator' },
        { role: 'reload', label: '刷新' },
        { role: 'toggleDevTools', label: '开发者工具' },
      ],
    },
    {
      label: '编辑',
      submenu: [
        { role: 'undo', label: '撤销' },
        { role: 'redo', label: '重做' },
        { type: 'separator' },
        { role: 'cut', label: '剪切' },
        { role: 'copy', label: '复制' },
        { role: 'paste', label: '粘贴' },
        { role: 'selectAll', label: '全选' },
      ],
    },
    {
      label: '视图',
      submenu: [
        { role: 'resetZoom', label: '实际大小' },
        { role: 'zoomIn', label: '放大' },
        { role: 'zoomOut', label: '缩小' },
        { type: 'separator' },
        { role: 'togglefullscreen', label: '全屏' },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

// ── lifecycle ─────────────────────────────────────────────────

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) {
        mainWindow.restore();
      }
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    buildMenu();
    createSplash();
    try {
      const url = await startBackend();
      await waitForBackend(url);
      createMainWindow(url);
    } catch (error) {
      if (splashWindow) {
        splashWindow.close();
        splashWindow = null;
      }
      dialog.showMessageBox({
        type: 'error',
        title: `${APP_TITLE} 启动失败`,
        message: String(error && error.message ? error.message : error),
        detail: `日志位置：${logLocation()}`,
        buttons: ['退出'],
      }).finally(() => app.quit());
    }
  });

  app.on('window-all-closed', () => {
    app.quit();
  });

  app.on('before-quit', () => {
    quitting = true;
    stopBackend();
    if (backendLog) {
      backendLog.end();
      backendLog = null;
    }
  });

  app.on('will-quit', stopBackend);
}