// Single-file version for checking the desktop layout without a running server.
import { build } from 'vite';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('.', import.meta.url));
const bundle = await build({
  root, publicDir: false,
  build: { write: false, assetsInlineLimit: Infinity, rollupOptions: { input: root + 'src/main.tsx' } },
});
const js = bundle.output.find(entry => entry.type === 'chunk' && entry.isEntry).code;
const css = bundle.output.find(entry => entry.fileName.endsWith('.css')).source;
const icon = await readFile(root + 'public/favicon.svg', 'utf8');
const html = (await readFile(root + 'index.html', 'utf8'))
  .replace('/favicon.svg', () => 'data:image/svg+xml,' + encodeURIComponent(icon))
  .replace('</head>', () => '<style>' + css + '</style></head>')
  .replace('<script type="module" src="/src/main.tsx"></script>',
    () => '<script type="module">' + js.replace(/<\/script/gi, '<\\/script') + '</script>');
await mkdir(root + '../artifacts', { recursive: true });
await writeFile(root + '../artifacts/陪你教_Web预览.html', html);
