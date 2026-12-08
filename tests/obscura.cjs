const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.connectOverCDP('http://127.0.0.1:19457');
  try {
    const page = await browser.newPage();
    await page.goto('http://127.0.0.1:8795/#estilos');
    await page.locator('.estilo').first().waitFor({ state: 'attached', timeout: 60000 });
    const buscador = page.locator('#buscar-estilo');
    await buscador.fill('Meddle');
    const titulos = await page.locator('.estilo h3').allTextContents();
    assert(titulos.some(titulo => titulo.includes('Meddle')));
    assert(titulos.every(titulo => titulo.includes('Meddle')));
    console.log(await page.locator('#live-txt').textContent(), titulos.join(', '));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
