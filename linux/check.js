'use strict'
// Offline checks for the Linux host. No display or Electron session required.
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const vm = require('node:vm')
const { assets, manifest, metadata, origin } = require('./assets')
const { AUDIO_ROOT, resolveAudioPath, parseRange } = require('./audio-server')

async function check() {
  assert.equal(Object.keys(manifest).length, 920)
  const manifestFiles = new Set(Object.values(manifest).flat())
  assert.equal(manifestFiles.size, 1528)
  assert.equal(resolveAudioPath('/audio-obfuscated/e8/e85f894d6ef7ffb8.mp3'),
    path.join(AUDIO_ROOT, 'e8/e85f894d6ef7ffb8.mp3'))
  assert.equal(resolveAudioPath('/audio-obfuscated/%2e%2e/main.jsc'), null)
  assert.deepEqual(parseRange('bytes=0-12', 100), { start: 0, end: 12, status: 206 })
  assert.deepEqual(parseRange('bytes=-7', 100), { start: 93, end: 99, status: 206 })
  assert.equal(parseRange('bytes=100-', 100), null)

  const load = (name, headers) => assets(new Request(new URL(name, origin), { headers }), async (url, options) => {
    const data = await fs.readFile(new URL(url))
    return new Response(data, { headers: options.headers })
  })
  const read = async name => (await load(name)).text()
  const index = await read('/renderer/index.html')
  assert(index.includes('../renderer.js') && index.indexOf('../renderer.js') < index.indexOf('System.import'))
  for (const match of index.matchAll(/(?:src|href)="([^" ]+)"/g)) {
    if (match[1].startsWith('.png')) continue // Commented apple-touch-icon example in the game HTML.
    assert((await load(new URL(match[1], origin + '/renderer/index.html'))).ok)
  }
  for (const name of ['/main.jsc', '/renderer/..%2fmain.jsc', '/renderer/%2e%2e%2fboot.js']) {
    assert.equal((await load(name)).status, 404)
  }
  const settings = JSON.parse(await read('/renderer/src/settings.json'))
  for (const bundle of settings.assets.projectBundles) {
    const base = '/renderer/assets/' + bundle + '/'
    const config = JSON.parse(await read(base + 'config.json'))
    if (config.hasPreloadScript) new vm.Script(await read(base + 'index.js'))
    if (bundle === 'main') assert(Object.hasOwn(config.scenes, settings.launch.launchScene))
  }
  const window = {}
  const electron = {
    contextBridge: { exposeInMainWorld(name, api) { window[name] = api } },
    ipcRenderer: {
      sendSync: (_, name) => name === 'manifest' ? manifest : metadata,
      invoke: async (_, name) => name === 'audioPort' ? 48123 : null
    }
  }
  const preload = await fs.readFile(path.join(__dirname, 'preload.js'), 'utf8')
  vm.runInNewContext(preload, { window, location: { pathname: '/renderer/index.html' }, require: () => electron })
  await vm.runInNewContext(await read('/renderer.js'), { window, console, Audio: class {} })
  assert.equal(window.appInfo.Version, metadata.Version)
  assert.equal(window.audioEngine.pool.length, 60)
  for (const [event, paths] of Object.entries(manifest)) {
    const url = window.audioEngine.nameToPath(event)
    assert(url.startsWith('http://127.0.0.1:48123/audio-obfuscated/'))
    for (const file of [paths].flat()) assert((await load(file)).ok)
  }
  const sample = await load(manifest.UI_Tick_0, { Range: 'bytes=0-12' })
  assert.equal(sample.status, 206)
  assert.match(sample.headers.get('Content-Range'), /^bytes 0-12\/\d+$/)
  assert.equal((await sample.arrayBuffer()).byteLength, 13)
  const suffix = await load(manifest.UI_Tick_0, { Range: 'bytes=-7' })
  assert.equal(suffix.status, 206)
  assert.equal((await suffix.arrayBuffer()).byteLength, 7)
  const markdownWindow = await read('/md-window.html')
  assert(markdownWindow.includes('docs.js'))
  assert(markdownWindow.includes('class="close-btn"'))
  assert(markdownWindow.includes('border: 2px solid #4CAF50;'))
  assert((await read('/keybind-window.html')).includes('keybindAPI'))
  console.log('Linux asset and preload checks passed')
}
check().catch(error => { console.error(error); process.exitCode = 1 })
