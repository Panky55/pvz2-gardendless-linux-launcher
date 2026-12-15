'use strict'

const path = require('node:path')
const fs = require('node:fs/promises')
const { createReadStream } = require('node:fs')
const { Readable } = require('node:stream')
const { root, audioPath } = require('./paths')
const origin = 'pvz://game'
const info = require(path.join(root, 'app-info.json'))
const metadata = { ...info, version: info.Version, buildTime: info.BuildTime }
const manifest = require(audioPath)

const MIME_TYPES = {
  '.bin': 'application/octet-stream',
  '.cconb': 'application/octet-stream',
  '.css': 'text/css; charset=utf-8',
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.mp3': 'audio/mpeg',
  '.pak': 'application/octet-stream',
  '.pkm': 'application/octet-stream',
  '.png': 'image/png',
  '.pvr': 'application/octet-stream',
  '.ttf': 'font/ttf',
  '.wasm': 'application/wasm'
}

// Keep the renderer's loopback HTTP URLs. Chromium's media loader handles
// metadata and byte ranges more reliably over HTTP than over the custom asset scheme.
function linuxAudio(source) {
  return source
}

async function serveFile(file, request) {
  let stat
  try {
    stat = await fs.stat(file)
  } catch (error) {
    if (error.code === 'ENOENT') return new Response(null, { status: 404 })
    throw error
  }
  if (!stat.isFile()) return new Response(null, { status: 404 })

  let start = 0
  let end = stat.size - 1
  let status = 200
  const range = request.headers.get('range')
  if (range) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(range)
    if (!match || (!match[1] && !match[2])) {
      return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${stat.size}` } })
    }
    if (!match[1]) {
      const suffix = Number(match[2])
      start = Math.max(0, stat.size - suffix)
      end = stat.size - 1
    } else {
      start = Number(match[1])
      end = match[2] ? Number(match[2]) : stat.size - 1
    }
    if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start > end || start >= stat.size) {
      return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${stat.size}` } })
    }
    end = Math.min(end, stat.size - 1)
    status = 206
  }
  const headers = {
    'Accept-Ranges': 'bytes',
    'Content-Length': String(Math.max(0, end - start + 1)),
    'Content-Type': MIME_TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream'
  }
  if (status === 206) headers['Content-Range'] = `bytes ${start}-${end}/${stat.size}`
  if (request.method === 'HEAD') return new Response(null, { status, headers })
  const stream = Readable.toWeb(createReadStream(file, { start, end }))
  return new Response(stream, { status, headers })
}

async function assets(request) {
  const url = new URL(request.url)
  const name = decodeURIComponent(url.pathname.slice(1))
  if (url.protocol !== 'pvz:' || url.host !== 'game' || name.split('/').some(x => !x || x === '..' || x === '.')) {
    return new Response(null, { status: 404 })
  }
  const file = path.join(root, name)
  const html = text => new Response(text, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })
  const script = text => new Response(text, { headers: { 'Content-Type': 'text/javascript; charset=utf-8' } })
  if (name === 'renderer/index.html') {
    const original = await fs.readFile(file, 'utf8')
    return html(original.replace('<body>', '<body><script src="../renderer.js"></script><script src="../profile.js"></script>'))
  }
  if (name === 'renderer.js') return script(linuxAudio(await fs.readFile(file, 'utf8')))
  if (name === 'md-window.html') {
    const original = await fs.readFile(file, 'utf8')
    return html(original.replace('</head>', [
      '<script src="libs/marked.min.js"></script>',
      '<script src="libs/purify.min.js"></script>',
      '<script src="docs.js"></script></head>'
    ].join('')))
  }
  if (name === 'docs.js' || name === 'profile.js') return script(await fs.readFile(path.join(__dirname, name), 'utf8'))
  if (!/^(renderer|audio-obfuscated|fonts|icons|libs|docs)[/]/.test(name) && name !== 'keybind-window.html') {
    return new Response(null, { status: 404 })
  }
  // Forward byte ranges for media seeking. The files came from the link-free extractor.
  return serveFile(file, request)
}

module.exports = { root, origin, metadata, manifest, assets }
