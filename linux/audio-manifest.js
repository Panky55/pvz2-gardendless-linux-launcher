'use strict'

const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')

const { root: game, audioPath: outputPath } = require('./paths')
const encryptedPath = path.join(game, 'audio-obfuscated', 'audio-manifest.enc')
const keyPath = path.join(game, 'manifest-key.jsc')

function readManifestKey() {
  const data = fs.readFileSync(keyPath)
  const text = data.toString('latin1')
  const candidates = text.match(/[0-9a-f]{64}/gi) || []
  for (const candidate of candidates) {
    if (candidate.length === 64) return Buffer.from(candidate, 'hex')
  }
  throw new Error('Could not locate the 256-bit audio manifest key')
}

function decryptManifest() {
  const encrypted = fs.readFileSync(encryptedPath)
  if (encrypted.length < 29) throw new Error('Audio manifest is truncated')
  const iv = encrypted.subarray(0, 12)
  const tag = encrypted.subarray(12, 28)
  const ciphertext = encrypted.subarray(28)
  const decipher = crypto.createDecipheriv('aes-256-gcm', readManifestKey(), iv)
  decipher.setAuthTag(tag)
  return Buffer.concat([decipher.update(ciphertext), decipher.final()])
}

function main() {
  const manifest = JSON.parse(decryptManifest())
  if (!manifest || Array.isArray(manifest) || !Object.keys(manifest).length) throw new Error('Empty audio manifest')
  let references = 0
  const files = new Set()
  for (const [name, value] of Object.entries(manifest)) {
    const values = Array.isArray(value) ? value : [value]
    if (!values.length || values.some(file => typeof file !== 'string' || !/^[0-9a-f]{2}\/[0-9a-f]{16}\.mp3$/i.test(file))) {
      throw new Error('Invalid audio manifest entry: ' + name)
    }
    manifest[name] = values.length === 1
      ? 'audio-obfuscated/' + values[0]
      : values.map(file => 'audio-obfuscated/' + file)
    references += values.length
    values.forEach(file => files.add(file))
  }
  for (const file of files) {
    if (!fs.statSync(path.join(game, 'audio-obfuscated', file)).isFile()) {
      throw new Error('Audio manifest references missing file: ' + file)
    }
  }
  fs.writeFileSync(outputPath, JSON.stringify(manifest, null, 2) + '\n')
  console.log('Mapped ' + references + ' references across ' + files.size + ' external audio files to ' + Object.keys(manifest).length + ' events.')
}

try {
  main()
} catch (error) {
  console.error('[audio-manifest] ' + error.message)
  process.exitCode = 1
}
