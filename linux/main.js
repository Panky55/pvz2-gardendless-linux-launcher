'use strict'
const { app, BrowserWindow, dialog, ipcMain, Menu, protocol, screen, session } = require('electron')
const path = require('node:path')
const fs = require('node:fs/promises')
const { root, origin, assets, metadata, manifest } = require('./assets')
const { startAudioServer } = require('./audio-server')
const partition = 'persist:game'

const profile = path.join(app.getPath('appData'), 'pvz2-ge-linux')
require('node:fs').mkdirSync(profile, { recursive: true })
app.setPath('userData', profile)
app.setPath('sessionData', profile)
protocol.registerSchemesAsPrivileged([{
  scheme: 'pvz', privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true }
}])

let game, editor, bindings
let audioServer, audioServerPort = 0
function createWindow(options) {
  const win = new BrowserWindow({
    useContentSize: true, backgroundColor: '#04090a', icon: path.join(root, 'icons/icon.png'),
    ...options,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'), sandbox: true, contextIsolation: true,
      nodeIntegration: false, autoplayPolicy: 'no-user-gesture-required',
      partition
    }
  })
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', event => event.preventDefault())
  win.webContents.on('preload-error', (_, file, error) => console.error(file, error))
  return win
}

function openMarkdownOverlay(url) {
  const encodedUrl = JSON.stringify(url)
  return game.webContents.executeJavaScript(`(() => {
    const id = 'gardendless-markdown-overlay'
    window.__gardendlessCloseMarkdown?.()
    const overlay = document.createElement('div')
    overlay.id = id
    overlay.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.68)'
    const frame = document.createElement('iframe')
    frame.title = 'Game information'
    frame.src = ${encodedUrl}
    frame.style.cssText = 'display:block;width:100%;height:100%;border:0;background:transparent'
    overlay.append(frame)
    const close = event => {
      if (event.source === frame.contentWindow && event.data?.type === 'gardendless-close-markdown') {
        window.__gardendlessCloseMarkdown()
      }
    }
    window.__gardendlessCloseMarkdown = () => {
      window.removeEventListener('message', close)
      overlay.remove()
      delete window.__gardendlessCloseMarkdown
    }
    window.addEventListener('message', close)
    document.body.append(overlay)
    return true
  })()`).catch(error => {
    console.error('Could not open the in-game information overlay', error)
    throw error
  })
}

function editKeys(values, lang) {
  if (editor) { editor.focus(); return null }
  bindings = { ...values }
  let result = null
  editor = createWindow({ parent: game, modal: true, width: 800, height: 600 })
  return new Promise(resolve => {
    editor.once('closed', () => {
      editor = null
      resolve(result)
      bindings = null
    })
    editor.once('apply', value => { result = value })
    editor.loadURL(origin + '/keybind-window.html?lang=' + (lang === 'zh' ? 'zh' : 'en'))
      .catch(error => { console.error(error); editor?.close() })
  })
}

ipcMain.on('read', (event, name) => {
  event.returnValue = name === 'version' ? metadata
    : name === 'manifest' ? manifest : null
})
ipcMain.handle('game', async (event, method, ...args) => {
  const [a, b, icon] = args
  if (event.sender === editor?.webContents) {
    if (method === 'bindings') return bindings
    if (method === 'finish') { editor.emit('apply', a); editor.close() }
    return
  }
  if (event.sender !== game.webContents) return
  switch (method) {
    case 'audioPort': return audioServerPort
    case 'fullscreen': return game.setFullScreen(Boolean(a))
    case 'isFullScreen': return game.isFullScreen()
    case 'center': return game.center()
    case 'setSize':
      if (Number.isInteger(a) && Number.isInteger(b) && a >= 640 && b >= 400 && a <= 8192 && b <= 8192) {
        game.setContentSize(a, b)
      }
      return
    case 'quit': return game.close()
    case 'toggleDevTools': return game.webContents.toggleDevTools()
    case 'closeDevTools': return game.webContents.closeDevTools()
    case 'openKeybindWindow': return editKeys(a, b)
    case 'openLocalLevel': {
      const { canceled, filePaths } = await dialog.showOpenDialog(game, {
        title: 'Play a local level', properties: ['openFile'],
        filters: [{ name: 'Level JSON', extensions: ['json'] }]
      })
      if (canceled) return
      try {
        const content = await fs.readFile(filePaths[0], 'utf8')
        const level = JSON.parse(content)
        if (!Array.isArray(level.LevelData || level.objects)) throw new Error('Missing level data')
        game.webContents.send('local-level', content)
      } catch (error) {
        await dialog.showMessageBox(game, { message: 'Could not open level', detail: error.message })
      }
      return
    }
    case 'isMarkdownWindowOpen':
      return game.webContents.executeJavaScript(
        "Boolean(document.getElementById('gardendless-markdown-overlay'))")
    case 'closeMarkdownWindow':
      return game.webContents.executeJavaScript('window.__gardendlessCloseMarkdown?.()')
    case 'openMarkdownWindow': {
      if (!/^docs[/](about|update)[.](en|zh)[.]md$/.test(a)) return
      return openMarkdownOverlay(origin + '/md-window.html?' + new URLSearchParams({ file: a, title: b, icon }))
    }
    case 'captureScreenshot': {
      try {
        const file = path.join(app.getPath('pictures'), 'PvZ2-GE-' + Date.now() + '.png')
        const image = await game.webContents.capturePage()
        await fs.writeFile(file, image.toPNG(), { flag: 'wx' })
        return { ok: true, path: file }
      } catch (error) { return { ok: false, error: error.message } }
    }
    case 'unavailable':
      await dialog.showMessageBox(game, { message: a + ' is unavailable in this offline Linux build.' })
      return null
  }
})

async function start() {
  Menu.setApplicationMenu(null)
  audioServer = await startAudioServer()
  audioServerPort = audioServer.port
  console.log('[audio] server:', audioServer.origin)
  const storage = session.fromPartition(partition)
  storage.protocol.handle('pvz', async request => {
    try {
      return await assets(request)
    } catch (error) {
      console.error('Asset unavailable', request.url, error.message)
      return new Response(null, { status: 404 })
    }
  })
  storage.webRequest.onBeforeRequest((request, done) => {
    const isAudioRequest = request.url.startsWith(audioServer.origin + '/')
    done({ cancel: /^(https?|wss?):/.test(request.url) && !isAudioRequest })
  })
  const bounds = screen.getPrimaryDisplay().workAreaSize
  const scale = Math.min(1.25, bounds.width / 1024, (bounds.height - 48) / 640)
  game = createWindow({ width: Math.floor(1024 * scale), height: Math.floor(640 * scale) })
  game.on('closed', () => app.quit())
  game.webContents.on('before-input-event', (event, input) => {
    if (input.type === 'keyDown' && !input.isAutoRepeat && !input.alt && ['F4', 'F11'].includes(input.key)) {
      event.preventDefault()
      game.setFullScreen(!game.isFullScreen())
    }
  })
  game.webContents.on('console-message', (_, details) => {
    if (details.level === 'error') console.log(details.message)
  })
  game.webContents.on('render-process-gone', (_, details) => {
    console.error('Game renderer exited', details.reason)
    app.exit(1)
  })
  await game.loadURL(origin + '/renderer/index.html')
}
app.on('before-quit', () => audioServer?.server.close())
app.whenReady().then(start).catch(error => { console.error(error?.stack || error); app.exit(1) })
