/* Run from the repository root with playwright-core and a local Chromium/Chrome. */
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
const fs = require("node:fs");
const print = console.log;

async function checkControls(page) {
  const route = await page.evaluate(() => window.OLIST_DASHBOARD_DATA.redesign.route);
  for (const rule of ["timestamp", "calendar"]) {
    await page.locator('[data-rule="'+rule+'"]').click();
    assert.equal(await page.locator("#route-share").innerText(),(100*route[rule].lane.met_share).toFixed(2)+"%");
    for (const i of [0,2,1]) {
      await page.selectOption("#pilot-target",String(i));
      const expected = route.pilot.cases[i][rule].brl_per_recovered.toFixed(2);
      assert((await page.locator("#pilot-output").innerText()).includes(expected));
    }
  }
  await page.fill("#pilot-fee","8.00");
  assert.match(await page.locator("#pilot-rule").innerText(),/Revisit/);
  await page.fill("#pilot-fee","-1");
  assert.match(await page.locator("#pilot-output").innerText(),/Enter/);
  await page.locator('[data-tab="kpis"]').click();
  for(const mode of ["region","category","overall"]) {
    await page.locator('#throughput-mode [data-mode="'+mode+'"]').click();
    assert.equal(await page.locator("#tab-kpis .js-plotly-plot").count(),3);
  }
  await page.locator('[data-tab="pareto"]').click();
  for (const mode of ["states_rate","categories","corridors","states"]) {
    await page.locator('#pareto-mode [data-mode="'+mode+'"]').click();
  }
  await page.locator('[data-metric="late"]').click();
  await page.locator('[data-tab="redesign"]').click();
  const budgets = route.hub_economics;
  const fmt = cents => (cents < 0 ? "−" : "") + "R$" + Math.abs(cents/100).toLocaleString(
    "en-US", {minimumFractionDigits:2, maximumFractionDigits:2});
  const cards = page.locator("[data-hub-budget]");
  assert.equal(await cards.count(),4);
  if (process.env.HUB_CAPTURE) {
    const box = await page.locator(".hub-budget").boundingBox();
    assert.ok(box && box.width <= page.viewportSize().width);
    if ([390,1440].includes(page.viewportSize().width))
      await page.locator(".hub-budget").screenshot({path:process.env.HUB_CAPTURE + page.viewportSize().width + ".png"});
  }
  for (const rule of ["calendar","timestamp"]) {
    await page.selectOption("#budget-rule",rule);
    for (const pct of ["0","40","60","80","100"]) {
      await page.selectOption("#budget-share",pct);
      const balances = await page.locator(".budget-balance").allTextContents();
      assert.deepEqual(balances,budgets.areas.map(row=>fmt(row.cases[pct][rule].fixed_budget_brl*100)));
    }
  }
  await page.fill("#budget-unit","1.25");
  await page.fill("#budget-benefit","30.50");
  await page.fill("#budget-fixed","5000.01");
  assert.deepEqual(await page.locator(".budget-balance").allTextContents(),
    budgets.areas.map(row=>fmt(3050*row.cases["100"].timestamp.recovered-125*row.orders-500001)));
  for(const entry of ["-2","","0.001"]) {
    await page.fill("#budget-unit",entry);
    assert.match(await page.locator("#budget-note").innerText(),/Enter nonnegative/);
    assert.equal(await cards.count(),0);
  }
  await page.fill("#budget-unit","0");
  assert.equal(await cards.count(),4);
  const scenarios = await page.evaluate(() => window.OLIST_DASHBOARD_DATA.redesign.scenarios);
  for(const [id,s] of Object.entries(scenarios)) {
    await page.locator('[data-preset="'+id+'"]').click();
    const cards = await page.locator("#sim-kpi-grid .kpi-value").allTextContents();
    assert.equal(cards[1], (100*s.late_delivery_count/s.orders_simulated).toFixed(2)+"%");
    assert.equal(cards[2],s.late_orders_eliminated.toLocaleString("en-US"));
    assert.match(await page.locator("#sim-parity-note").innerText(),/Order-level/);
  }
  await page.locator("#slider-hub").press("ArrowRight");
  assert.match(await page.locator("#sim-parity-note").innerText(),/Approximate/);
  await page.locator("#slider-hub").press("ArrowLeft");
  assert.match(await page.locator("#sim-parity-note").innerText(),/Order-level/);
  await page.locator("#hub-toggles input").first().click();
  assert.match(await page.locator("#sim-parity-note").innerText(),/Approximate/);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome", headless:true,
    args:["--disable-background-networking","--disable-sync","--no-first-run"]
  });
  try {
    const failures = [];
    for (const width of [1440, 768, 390, 320]) {
      const page = await browser.newPage({viewport:{width, height:940}, offline:true});
      page.setDefaultTimeout(6000);
      page.on("pageerror", e => failures.push(String(e)));
      page.on("requestfailed", r => failures.push("Missing " + r.url().split("/").pop()));
      page.on("console", m => { if(m.type() === "error") failures.push(m.text().slice(0,240)); });
      await page.goto(pathToFileURL(path.resolve("dashboard/index.html")).href);
      await page.waitForTimeout(350);
      if(process.env.CAPTURE && width === 1440) {
        fs.mkdirSync("reports/figures", {recursive:true});
        await page.screenshot({path:"reports/figures/dashboard.png",animations:"disabled"});
      }
      if(process.env.MOBILE && width === 390) await page.screenshot({path:process.env.MOBILE});
      const tabs = page.locator(".tab-btn");
      const count = await tabs.count();
      assert.equal(count, 6);
      for (let i=0; i<count; i++) {
        await tabs.nth(i).click();
        await page.waitForTimeout(130);
        const stats = await page.evaluate(() => {
          const panel = document.querySelector(".tab-panel.active");
          const plots = Array.from(panel.querySelectorAll(".js-plotly-plot"));
          return {panel:panel.id, plots:plots.length, empty:plots.filter(p=>!p.data?.length || !p.querySelector("svg") || p.offsetWidth===0).length,
            overflow:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-window.innerWidth};
        });
        if (stats.plots < [1,3,2,3,2,2][i] || stats.empty || stats.overflow > 1) failures.push([width,stats]);
      }
      await tabs.first().focus();
      await page.keyboard.press("ArrowRight");
      assert.equal(await tabs.nth(1).getAttribute("aria-selected"),"true");
      await page.keyboard.press("Home");
      assert.equal(await tabs.first().getAttribute("aria-selected"),"true");
      await checkControls(page);
      print(width, "px", count, "views checked");
      await page.close();
    }
    assert.deepEqual(failures,[]);
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e); process.exitCode=1;});
