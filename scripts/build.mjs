import { mkdir, copyFile, rm } from 'node:fs/promises';
await rm('public', { recursive: true, force: true });
await mkdir('public/assets', { recursive: true });
for (const file of ['index.html', 'assets/signal.css', 'assets/signal.js', 'assets/signal-core.svg', 'assets/sample.json']) {
  await copyFile(file, `public/${file}`);
}
console.log('Built static frontend in public/');
