'use strict'

const http = require('node:http')
const path = require('node:path')
const fs = require('node:fs/promises')
const { createReadStream } = require('node:fs')

const { root: GAME_ROOT } = require('./paths')
const AUDIO_ROOT = path.join(GAME_ROOT, 'audio-obfuscated')
const MIME_TYPES = {
  '.mp3': 'audio/mpeg',
  '.ogg': 'audio/ogg',
  '.wav': 'audio/wav',
  '.m4a': 'audio/mp4',
  '.aac': 'audio/aac',
  '.flac': 'audio/flac'
}

function headers(type, extra = {}) {
  return {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
    'Access-Control-Allow-Headers': 'Range',
    'Cross-Origin-Resource-Policy': 'cross-origin',
    'Accept-Ranges': 'bytes',
    'Content-Type': type,
    ...extra
  }
}

function rejectResponse(response, status, extra = {}) {
  response.writeHead(status, headers('text/plain; charset=utf-8', extra))
  response.end()
}

function resolveAudioPath(requestUrl) {
  let pathname
  try {
    pathname = decodeURIComponent(new URL(requestUrl, 'http://127.0.0.1').pathname)
  } catch {
    return null
  }
  if (!pathname.startsWith('/')) return null
  const relative = pathname.slice(1)
  if (!relative || !relative.startsWith('audio-obfuscated/') || relative.split('/').some(part => !part || part === '.' || part === '..')) return null
  if (!relative.toLowerCase().endsWith('.mp3')) return null
  const file = path.resolve(GAME_ROOT, relative)
  if (!file.startsWith(AUDIO_ROOT + path.sep)) return null
  return file
}

function parseRange(value, size) {
  if (!value) return { start: 0, end: size - 1, status: 200 }
  const match = /^bytes=(\d*)-(\d*)$/.exec(value.trim())
  if (!match || (!match[1] && !match[2])) return null

  let start
  let end
  if (!match[1]) {
    const suffix = Number(match[2])
    if (!Number.isSafeInteger(suffix) || suffix <= 0) return null
    start = Math.max(0, size - suffix)
    end = size - 1
  } else {
    start = Number(match[1])
    end = match[2] ? Number(match[2]) : size - 1
  }
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || end < start || start >= size) return null
  return { start, end: Math.min(end, size - 1), status: 206 }
}

async function handleRequest(request, response) {
  if (request.method === 'OPTIONS') {
    response.writeHead(204, headers('text/plain; charset=utf-8'))
    response.end()
    return
  }
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    rejectResponse(response, 405, { Allow: 'GET, HEAD, OPTIONS' })
    return
  }

  const file = resolveAudioPath(request.url)
  if (!file) {
    rejectResponse(response, 404)
    return
  }

  let stat
  try {
    stat = await fs.stat(file)
  } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ENOTDIR') rejectResponse(response, 404)
    else rejectResponse(response, 500)
    return
  }
  if (!stat.isFile()) {
    rejectResponse(response, 404)
    return
  }

  const range = parseRange(request.headers.range, stat.size)
  if (!range) {
    rejectResponse(response, 416, { 'Content-Range': 'bytes */' + stat.size })
    return
  }

  const length = range.end - range.start + 1
  const responseHeaders = headers(
    MIME_TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream',
    { 'Content-Length': String(length) }
  )
  if (range.status === 206) responseHeaders['Content-Range'] = 'bytes ' + range.start + '-' + range.end + '/' + stat.size
  response.writeHead(range.status, responseHeaders)
  if (request.method === 'HEAD') {
    response.end()
    return
  }

  const stream = createReadStream(file, { start: range.start, end: range.end })
  stream.on('error', () => response.destroy())
  response.on('close', () => stream.destroy())
  stream.pipe(response)
}

function startAudioServer() {
  return new Promise((resolve, reject) => {
    const server = http.createServer((request, response) => {
      handleRequest(request, response).catch(error => {
        console.error('[audio] request failed:', error)
        if (!response.headersSent) rejectResponse(response, 500)
        else response.destroy()
      })
    })
    const onError = error => {
      server.removeListener('listening', onListening)
      reject(error)
    }
    const onListening = () => {
      server.removeListener('error', onError)
      const address = server.address()
      if (!address || typeof address === 'string') {
        server.close()
        reject(new Error('Audio server did not receive a TCP address'))
        return
      }
      resolve({
        server,
        port: address.port,
        origin: 'http://127.0.0.1:' + address.port
      })
    }
    server.once('error', onError)
    server.once('listening', onListening)
    server.listen(0, '127.0.0.1')
  })
}

module.exports = { AUDIO_ROOT, startAudioServer, resolveAudioPath, parseRange }
