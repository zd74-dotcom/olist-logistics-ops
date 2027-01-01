/* Run from the repository root with playwright-core and a local Chromium/Chrome. */
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
const fs = require("node:fs");
const print = console.log;

async function checkResearch(page, width) {
  const report = JSON.parse(fs.readFileSync("research/results.json","utf8"));
  await page.locator('a[href="research.html"]').first().click();
  await page.waitForURL(/\/research\.html$/);
  assert.deepEqual(JSON.parse(await page.locator("#data").textContent()),report);
  assert.equal(await page.locator("#intro").textContent(),report.headline);
  assert.equal(await page.locator("#decision").textContent(),report.decision);
  assert((await page.locator("#snapshot").getAttribute("href")).endsWith(report.evidence.snapshot));
  async function verifyLayout() {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth-window.innerWidth);
    assert(overflow<=1,"Research overflow at " +width+ "px");
    assert(!/NaN|Infinity|undefined|@@DATA@@/.test(await page.locator("body").innerText()));
  }
  await verifyLayout();
  if (process.env.STUDY_CAPTURE && [1440,390].includes(width)) {
    await page.screenshot({path:process.env.STUDY_CAPTURE+width+".png",fullPage:true});
  }
  const answer = page.locator("#answer");
  for (const rule of ["timestamp","calendar"]) {
    await page.selectOption("#rule",rule);
    for (const share of [30,60]) {
      await page.selectOption("#share",String(share));
      for (const days of [4.5,5.5,6.5]) {
        await page.selectOption("#days",String(days));
        const test = report.grid.filter(r => r.rule===rule && r.share===share && r.days===days
          && (r.period==="all" || r.period.includes("Jan")));
        const count = test.flatMap(r=>[r.flat_cents,r.indexed_cents]).filter(x=>x>=500).length;
        assert.equal(await answer.innerText(),count+" of 6");
        const months=test.find(r=>r.period==="all").monthly;
        const flat=months.filter(m=>m.flat_cents>=500).length;
        const indexed=months.filter(m=>m.indexed_cents>=500).length;
        const note=await page.locator("#stability").innerText();
        assert(note.includes(flat+" of 19") && note.includes("and "+indexed+" with IPCA"));
      }
    }
  }
  await page.fill("#fixed","500");
  assert.equal(await answer.innerText(),"0 of 6");
  assert.match(await page.locator("#stability").innerText(),/0 of 19/);
  await verifyLayout();
  await page.fill("#fee","-0.01");
  assert(await page.locator("#error").isVisible());
  assert.equal(await page.locator(".bar").count(),0);
  await page.fill("#fixed","0");
  await page.fill("#fee","0.00");
  assert.equal(await answer.innerText(),"6 of 6");
  await verifyLayout();
  await page.locator('nav a[href="index.html"]').click();
  await page.waitForURL(/\/index\.html$/);
}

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
      await checkResearch(page, width);
      print(width, "px", count, "views checked");
      await page.close();
    }
    assert.deepEqual(failures,[]);
  } finally {
    await browser.close();
  }
})().catch(e => {console.error(e); process.exitCode=1;});
