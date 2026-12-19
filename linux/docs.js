'use strict'
window.mdAPI = {
  focusWindow: () => window.focus(),
  closeWindow: () => window.parent === window
    ? window.close()
    : window.parent.postMessage({ type: 'gardendless-close-markdown' }, '*'),
  getVersionInfo: () => window.electronAPI.getVersionInfo(),
  async render(file) {
    if (!/^docs[/](update|about)[.](en|zh)[.]md$/.test(file)) throw new Error('Unknown document')
    const response = await fetch(file)
    if (!response.ok) throw new Error('Document unavailable')
    return DOMPurify.sanitize(marked.parse(await response.text()))
  }
}
