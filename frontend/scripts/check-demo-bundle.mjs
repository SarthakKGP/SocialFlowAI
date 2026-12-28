import console from 'node:console'
import { createHash } from 'node:crypto'
import { readdir, readFile } from 'node:fs/promises'
import { basename, extname } from 'node:path'
import { URL } from 'node:url'

const root = new URL('../dist-demo/', import.meta.url)
const assets = new URL('assets/', root)
const rootNames = (await readdir(root)).sort()
const required = ['_headers', 'assets', 'index.html']
if (rootNames.join(',') !== required.join(',')) {
  throw new Error('Unexpected demo output layout. Rebuild dist-demo before deploying.')
}

const deny = {
  operator_transport: /X-Socialflow-Dashboard|\/api\/publisher\/jobs\/|Could not reach the local dashboard|Dashboard password/i,
  private_origin: /https?:\/\/(?:[\w-]+\.)?trycloudflare\.com|https?:\/\/(?:localhost|127\.0\.0\.1):80[01][0-9]/i,
  private_key: /-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----/,
  credentials: /AIza[\w-]{35}|\bEAA[A-Za-z0-9]{45,}|\bgh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{16,}|postgres(?:ql)?:\/\/[^\s/:]+:[^\s/@]+@/,
}
const source = new URL('../../examples/demo_media/', import.meta.url)
const originals = ['python-course-post.jpg', 'python-course-story.jpg', 'python-course-reel.mp4']
const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const approvedMedia = new Set(await Promise.all(originals.map(async name => hash(await readFile(new URL(name, source))))))
const names = await readdir(assets)
let scanned = 0
let media = 0
for (const [directory, files] of [[root, ['index.html', '_headers']], [assets, names]]) {
  for (const name of files) {
    const bytes = await readFile(new URL(name, directory))
    const ext = extname(name)
    if (ext === '.jpg' || ext === '.mp4') {
      if (!approvedMedia.delete(hash(bytes))) throw new Error(`Unapproved demo media: ${basename(name)}`)
      media++
    } else if (!['.js', '.css', '.html'].includes(ext) && name !== '_headers') {
      throw new Error(`Unexpected demo file type: ${basename(name)}`)
    }
    for (const [category, pattern] of Object.entries(deny)) {
      if (pattern.test(bytes.toString('latin1'))) throw new Error(`Demo scan blocked ${basename(name)} (${category})`)
    }
    scanned++
  }
}
if (approvedMedia.size !== 0 || media !== originals.length) throw new Error('Missing demo media.')
const headers = await readFile(new URL('_headers', root), 'utf8')
if (!headers.includes("connect-src 'none'") || !headers.includes("form-action 'none'")) {
  throw new Error('The demo CSP must block API connections and native form submission.')
}
console.log(`Scanned ${scanned} demo files. Verified ${media} original fictional assets and the network-blocking CSP.`)
