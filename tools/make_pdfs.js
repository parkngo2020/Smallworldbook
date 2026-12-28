// Builds one PDF per book and language (full story, 10 pages) from the full shop page.
// Usage: node make_pdfs.js <full-page.html> <output-dir> [id1,id2,...]
// Needs Node + Playwright (chromium). Output files: <id>-<lang>.pdf
const fs = require('fs'), path = require('path'), vm = require('vm'), cp = require('child_process');
const { chromium } = require('playwright');

const [src, outDir, only] = process.argv.slice(2);
const html = fs.readFileSync(src, 'utf8');
const data = JSON.parse(cp.execFileSync('node', [path.join(__dirname, 'extract_data.js'), src], { maxBuffer: 1 << 29 }).toString());
const { CHAR, BOOKS } = data;

// the same drawing code as the website, so the PDF pictures match the site
const i0 = html.indexOf('/* One layout per page'), i1 = html.indexOf('  var $ = function');
if (i0 < 0 || i1 < i0) throw new Error('scene code not found in the page');
const ctx = vm.createContext({ CHAR, T: () => 'page' });
vm.runInContext(html.slice(i0, i1) + '\nthis.scene = scene;', ctx);

const L = {
  fr: { sub: "Un petit livre de huit pages d'histoire", end: 'Fin', endSub: (n) => `Bonne nuit, ${n}. Bonne nuit, toi.` },
  en: { sub: 'A little book with eight story pages', end: 'The End', endSub: (n) => `Good night, ${n}. Good night, you.` },
  it: { sub: 'Un piccolo libro con otto pagine di storia', end: 'Fine', endSub: (n) => `Buonanotte, ${n}. Buonanotte anche a te.` },
};
const esc = (x) => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const CSS = `@page{size:200mm 250mm;margin:0}*{box-sizing:border-box}html,body{margin:0}
.pg{width:200mm;height:250mm;position:relative;overflow:hidden;page-break-after:always;break-after:page;background:#fbf9ff;display:flex;flex-direction:column;font-family:"DM Sans","Liberation Sans",Arial,sans-serif;color:#26234d}
.pg svg{display:block;width:200mm;height:160mm;flex:none}.pg svg text{font-family:"DM Sans","Liberation Sans",Arial,sans-serif}
.txt{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:0 17mm 10mm;text-align:center}
.story{font-size:19pt;line-height:1.5;font-weight:600;margin:0}h1{font-size:31pt;line-height:1.15;margin:0 0 4mm;font-weight:700}
.sub{font-size:14pt;color:#625f8a;margin:0}.brand{font-size:11pt;letter-spacing:.12em;text-transform:uppercase;color:#625f8a;margin-top:7mm}
.num{position:absolute;bottom:7mm;left:0;right:0;text-align:center;font-size:10pt;color:#8a87b0}`;

function bookHtml(b, lang) {
  const t = L[lang], title = b.title[lang] || b.title.fr, pages = b.pages[lang];
  let body = '';
  for (let i = 0; i < 10; i++) {
    let txt;
    if (i === 0) txt = `<h1>${esc(title)}</h1><p class="sub">${esc(t.sub)}</p><p class="brand">Les Petits Dodos</p>`;
    else if (i === 9) txt = `<h1>${esc(t.end)}</h1><p class="sub">${esc(t.endSub(b.name))}</p><p class="brand">Les Petits Dodos</p>`;
    else txt = `<p class="story">${esc(pages[i - 1])}</p>`;
    body += `<section class="pg">${ctx.scene(b, i)}<div class="txt">${txt}</div>${i > 0 ? `<div class="num">${i + 1} / 10</div>` : ''}</section>`;
  }
  return `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const want = only ? new Set(only.split(',')) : null;
  const jobs = [];
  for (const b of BOOKS) {
    if (want && !want.has(b.id)) continue;
    for (const lang of ['fr', 'en', 'it']) {
      if (!b.pages[lang]) continue;
      if (b.pages[lang].length !== 8) throw new Error(`${b.id}/${lang}: expected 8 pages`);
      jobs.push({ b, lang });
    }
  }
  const browser = await chromium.launch();
  let done = 0, next = 0;
  async function worker() {
    const page = await browser.newPage();
    while (next < jobs.length) {
      const { b, lang } = jobs[next++];
      await page.setContent(bookHtml(b, lang), { waitUntil: 'load' });
      await page.pdf({ path: path.join(outDir, `${b.id}-${lang}.pdf`), preferCSSPageSize: true, printBackground: true });
      if (++done % 25 === 0) console.log(`${done}/${jobs.length}`);
    }
    await page.close();
  }
  await Promise.all([worker(), worker(), worker(), worker()]);
  await browser.close();
  console.log(`done: ${done} PDF in ${outDir}`);
})().catch((e) => { console.error(e); process.exit(1); });
