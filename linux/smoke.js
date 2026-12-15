'use strict'
const assert = require('node:assert/strict')
const { setTimeout: wait } = require('node:timers/promises')

// Only called with the nonpersistent smoke partition. Locate controls through
// the scene graph, then exercise the actual input path through Chromium.
module.exports = async function smoke(contents) {
  const run = source => contents.executeJavaScript(source)
  await run(`(async () => {
    const { director, Button, Vec3 } = await System.import('cc')
    while (director.getScene()?.name !== 'mainScene' || !window.audioEngine || !window.appInfo) {
      await new Promise(resolve => setTimeout(resolve, 250))
    }
    const clip = new Audio(window.audioEngine.nameToPath('UI_Tick_0'))
    await new Promise((resolve, reject) => {
      clip.onloadedmetadata = resolve
      clip.onerror = () => reject(new Error('Cannot load UI audio'))
      clip.load()
    })
    const scene = director.getScene()
    const canvas = document.getElementById('GameCanvas')
    window.profileField = () => scene.getComponentInChildren('PlayerSelector').PlayerNameEditBox
    window.controlCenter = handler => {
      const node = handler === 'name' ? profileField().node : scene.getComponentsInChildren(Button)
        .filter(b => b.node.activeInHierarchy && b.clickEvents.some(e => e.handler === handler)).at(-1)?.node
      if (!node?.activeInHierarchy) throw new Error('Missing active control ' + handler)
      const camera = director.root.batcher2D.getFirstRenderCamera(node)
      const pos = camera.worldToScreen(new Vec3(), node.worldPosition)
      const rect = canvas.getBoundingClientRect()
      return { x: Math.round(rect.left + pos.x * rect.width / canvas.width),
        y: Math.round(rect.bottom - pos.y * rect.height / canvas.height) }
    }
  })()`)
  async function click(handler) {
    const point = await run('controlCenter(' + JSON.stringify(handler) + ')')
    for (const type of ['mouseMove', 'mouseDown', 'mouseUp']) {
      contents.sendInputEvent({ type, ...point, button: 'left', clickCount: 1 })
      await wait(75)
    }
    await wait(200)
  }
  await wait(2000)
  await click('players')
  await click('editStart')
  await click('name')
  await click('name')
  assert(await run('profileField().isFocused()'), 'Clicking inside the field lost focus')
  await run('document.activeElement.select()')
  await contents.insertText('Sprout')
  assert(await run('profileField().isFocused() && profileField().string === "Sprout"'))
  await click('editPlayer')
  assert(await run('!profileField().node.activeInHierarchy'), 'Confirm did not close the editor')
  await click('editStart')
  assert(await run('profileField().string === "Sprout"'), 'Rename was lost after reopening')
  console.log('Profile rename passed')
  await click('editPlayer')
  await click('players')
  const version = await run(`(async () => {
    const { director } = await System.import('cc')
    const main = director.getScene().getComponentInChildren('mainScene')
    if (main.playersShown) throw new Error('Player selector did not close')
    await main.goToGame()
    while (director.getScene()?.name !== 'inGameScene') {
      await new Promise(resolve => setTimeout(resolve, 250))
    }
    return window.appInfo.Version
  })()`)
  console.log('Tutorial loaded', version)
}
