'use strict'
const { contextBridge, ipcRenderer } = require('electron')
const invoke = (method, ...args) => ipcRenderer.invoke('game', method, ...args)
const sync = method => ipcRenderer.sendSync('read', method)
const ignore = () => {}
const offline = async () => ({ ok: false, error: 'Unavailable in the offline Linux version' })
const observe = event => callback => {
  const listener = () => callback()
  window.addEventListener(event, listener)
  return () => window.removeEventListener(event, listener)
}

if (location.pathname === '/keybind-window.html') {
  contextBridge.exposeInMainWorld('keybindAPI', {
    get: () => invoke('bindings'),
    apply: bindings => invoke('finish', bindings),
    cancel: () => invoke('finish', null)
  })
} else {
  const api = {
    getVersionInfo: () => sync('version'),
    getAudioRoot: () => 'pvz://game/',
    getAudioManifestSync: () => sync('manifest'),
    getAudioServerPort: () => invoke('audioPort'),
    getCurrentResolutionSync: () => screen.width + '×' + screen.height,
    getAllResolutionsSync: () => ['1024×640', '1280×800', '1600×1000', screen.width + '×' + screen.height],
    getMassageSync: () => '',
    isFocused: () => document.hasFocus(),
    onWindowFocused: observe('focus'),
    onWindowUnfocused: observe('blur'),
    fullScreen: () => invoke('fullscreen', true),
    window: () => invoke('fullscreen', false),
    setResolution: (width, height) => invoke('setSize', width, height),
    openAuthWindow: () => invoke('unavailable', 'Online play'),
    openGithubWindow: () => invoke('openLocalLevel'),
    openUrl: () => invoke('unavailable', 'Opening external links'),
    openMusicPackWindow: () => invoke('unavailable', 'Music packs'),
    isGithubWindowOpen: () => false,
    getAccounts: () => [],
    listMusicPacks: () => [],
    onAuthChanged: () => ignore,
    onPvpLogsClosed: () => ignore,
    onGithubPlayLevel: ignore,
    onGithubPlayLevelContent: callback => {
      ipcRenderer.on('local-level', (_, data) => callback(data))
    },
    onGithubCommentUpdated: ignore,
    onAudioPlayed: ignore,
    onGithubChangedPaths: ignore,
    onMusicPackChanged: ignore,
    checkRemoteUpdate: ignore,
    closeUpdateWindow: ignore,
    closeGithubWindow: ignore,
    closeMusicPackWindow: ignore,
    nircmd: ignore
  }
  for (const name of ['setSize', 'center', 'quit', 'isFullScreen', 'captureScreenshot',
    'openKeybindWindow', 'openMarkdownWindow', 'isMarkdownWindowOpen', 'closeMarkdownWindow',
    'toggleDevTools', 'closeDevTools']) {
    api[name] = (...args) => invoke(name, ...args)
  }
  for (const name of ['pvpProfile', 'playerMe', 'getPlayerCard', 'getAvatarImage', 'avatarCount',
    'setAvatarIndex', 'pvpFormation', 'pvpNeighbors', 'pvpStreet', 'pvpMove', 'pvpAttack',
    'pvpDefenseLog', 'logoutAccount', 'showPvpLogs', 'hidePvpLogs', 'showLeaderboard',
    'hideLeaderboard', 'refreshLeaderboard', 'setLeaderboardOpacity', 'showStreetBoard',
    'hideStreetBoard', 'refreshStreetBoard', 'setStreetBoardOpacity']) api[name] = offline
  contextBridge.exposeInMainWorld('electronAPI', api)
}
