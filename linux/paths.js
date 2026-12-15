'use strict'
const path = require('node:path')

// Packaged games live in per-user data. Keep the original source checkout layout usable.
const base = process.env.PVZ_INSTALL && path.resolve(process.env.PVZ_INSTALL)
const root = base ? path.join(base, 'game') : path.resolve(__dirname, '../game')
const audioPath = path.join(base || __dirname, 'audio.json')
module.exports = { root, audioPath }
