'use strict'

// Cocos overlays the name editor with a native input. Its child Confirm
// button still lives on the canvas, where Cocos listens for mousedown.
document.addEventListener('mousedown', event => {
  const { target } = event
  if (event.button !== 0 || !target.matches?.('input.cocosEditBox') || target !== document.activeElement) return
  const cc = window.System?.get?.(System.resolve('cc'))
  const edit = cc?.director.getScene()?.getComponentInChildren('PlayerSelector')?.PlayerNameEditBox
  if (!edit?.isFocused()) return
  const confirm = edit.node.getComponentsInChildren(cc.Button).find(button =>
    button.clickEvents.some(event => event.handler === 'editPlayer'))
  if (!confirm?.enabledInHierarchy || !confirm.interactable) return
  const transform = confirm.node.getComponent(cc.UITransform)
  const canvas = document.getElementById('GameCanvas')
  if (!transform || !canvas) return

  // Cocos tests in canvas pixels with the origin at the bottom left.
  const rect = canvas.getBoundingClientRect()
  const point = new cc.Vec2((event.clientX - rect.left) * canvas.width / rect.width,
    (rect.bottom - event.clientY) * canvas.height / rect.height)
  if (!transform.hitTest(point)) return

  // Finish text editing and pass the press to the normal Cocos button
  // handling. The real mouseup decides whether to commit or cancel.
  event.preventDefault()
  event.stopPropagation()
  canvas.focus()
  canvas.dispatchEvent(new MouseEvent('mousedown', event))
}, true)
