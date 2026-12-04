const L = require('./lib.js'); const S = __dirname;
(async () => {
  const { browser, ctx, pg } = await L.abrir();
  await pg.goto(L.BASE + '/web/login', { waitUntil: 'networkidle' });
  await pg.fill('input[name=login]', 'ana.rodriguez@example.com'); await pg.fill('input[name=password]', 'ana-demo-2026');
  await Promise.all([pg.waitForNavigation({ waitUntil: 'networkidle' }).catch(() => {}), pg.click('form.oe_login_form button[type=submit]')]);
  console.log('login ->', pg.url());
  await ctx.storageState({ path: S + '/estado_ana.json' });
  await browser.close();
})();
