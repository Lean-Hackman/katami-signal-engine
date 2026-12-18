import { mkdir, copyFile, rm } from 'node:fs/promises';
await rm('public', { recursive: true, force: true });
await mkdir('public/assets', { recursive: true });
for (const file of ['index.html', 'assets/signal.css', 'assets/home.js', 'assets/research.js', 'assets/signal-core.svg']) {
  await copyFile(file, `public/${file}`);
}
for (const group of ['policy', 'filings']) {
  await mkdir(`public/${group}`, { recursive: true });
  await copyFile(`pages/${group}.html`, `public/${group}/index.html`);
}
console.log('Built static frontend in public/');
