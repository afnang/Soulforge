// Soulforge page script.
// It only SHOWS numbers: every stat is calculated by the Python code and
// fetched from /api/stats. Your build is kept in the address bar, so you can
// bookmark or share it.

const state = {
  catalog: null,
  hero: null,
  level: 1,
  items: [],
  on: [], // "sometimes" bonuses switched on, as "Item: Property"
  opponent: null, // { hero, level, items, on } for the duel, or null
  distance: 0, // metres between the two in the duel
  headshots: 0, // % of shots that hit the head in the duel
  slot: "weapon",
  requestId: 0,
};

const $ = (id) => document.getElementById(id);
const slotNames = { weapon: "Weapon", vitality: "Vitality", spirit: "Spirit" };

// Small helper to build elements safely (text is never treated as HTML).
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "style") node.style.cssText = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function formatNumber(value) {
  const rounded = Math.round(value * 100) / 100;
  return rounded.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function signed(value) {
  return (value >= 0 ? "+" : "−") + formatNumber(Math.abs(value));
}

// ------------------------------------------------------------ address bar

function readHash() {
  const params = new URLSearchParams(location.hash.slice(1));
  return {
    hero: params.get("hero"),
    level: Number(params.get("level")) || 1,
    items: params.getAll("item"),
    on: params.getAll("on"),
    opponent: params.get("vsHero")
      ? { hero: params.get("vsHero"), level: Number(params.get("vsLevel")) || 1, items: params.getAll("vsItem"), on: params.getAll("vsOn") }
      : null,
    distance: Number(params.get("distance")) || 0,
    headshots: Number(params.get("headshots")) || 0,
  };
}

// Only switched-on bonuses whose item is still in the build (ids are "Item: Property").
const onFor = (items, on) => on.filter((id) => items.some((name) => id.startsWith(name + ": ")));

// The build (and opponent, if any) as address-bar / request parameters.
function buildParams() {
  const params = new URLSearchParams();
  if (state.hero) params.set("hero", state.hero.name);
  params.set("level", state.level);
  state.items.forEach((name) => params.append("item", name));
  onFor(state.items, state.on).forEach((id) => params.append("on", id));
  if (state.opponent) {
    params.set("vsHero", state.opponent.hero);
    params.set("vsLevel", state.opponent.level);
    state.opponent.items.forEach((name) => params.append("vsItem", name));
    onFor(state.opponent.items, state.opponent.on).forEach((id) => params.append("vsOn", id));
    if (state.distance) params.set("distance", state.distance);
    if (state.headshots) params.set("headshots", state.headshots);
  }
  return params;
}

function writeHash() {
  const params = buildParams();
  lastWrittenHash = "#" + params.toString();
  history.replaceState(null, "", lastWrittenHash);
}

let lastWrittenHash = "";

// ------------------------------------------------------------ hero panel

function renderHeroGrid(filter = "") {
  const grid = $("heroGrid");
  const needle = filter.trim().toLowerCase();
  grid.replaceChildren(
    ...state.catalog.heroes
      .filter((hero) => !needle || hero.name.toLowerCase().includes(needle) || hero.role.toLowerCase().includes(needle))
      .map((hero) =>
        el(
          "button",
          {
            class: "heroButton",
            type: "button",
            role: "radio",
            title: hero.name,
            "aria-label": hero.name,
            "aria-checked": String(state.hero?.name === hero.name),
            style: `--color: ${hero.color}`,
            onclick: () => selectHero(hero),
          },
          el("img", { src: hero.image, alt: "", loading: "lazy", width: 42, height: 42 }),
        ),
      ),
  );
}

function selectHero(hero, { refresh = true } = {}) {
  state.hero = hero;
  document.documentElement.style.setProperty("--heroColor", hero.color);
  $("heroName").textContent = hero.name;
  $("heroRole").textContent = hero.role;
  $("heroTags").replaceChildren(...hero.tags.filter((t) => t !== hero.role).map((tag) => el("li", { text: tag })));
  $("heroCardArt").style.backgroundImage = hero.card ? `url("${hero.card}")` : "none";

  const slider = $("levelInput");
  slider.max = hero.maxLevel;
  if (state.level > hero.maxLevel) setLevel(hero.maxLevel, { refresh: false });

  for (const button of $("heroGrid").children) {
    button.setAttribute("aria-checked", String(button.getAttribute("aria-label") === hero.name));
  }
  if (refresh) refreshStats();
}

function setLevel(level, { refresh = true } = {}) {
  state.level = level;
  const slider = $("levelInput");
  slider.value = level;
  slider.style.setProperty("--fill", `${((level - 1) / (slider.max - 1)) * 100}%`);
  $("levelValue").textContent = level;
  if (refresh) refreshStatsSoon();
}

// ------------------------------------------------------------ shop panel

function selectSlot(slot) {
  state.slot = slot;
  document.querySelector(".shopPanel").dataset.slot = slot;
  for (const tab of document.querySelectorAll(".tab")) {
    tab.setAttribute("aria-selected", String(tab.dataset.slot === slot));
  }
  renderTiers();
}

function renderTiers() {
  const items = state.catalog.items.filter((item) => item.slot === state.slot);
  const tiers = [...new Set(items.map((item) => item.tier))].sort((a, b) => a - b);

  $("tierList").replaceChildren(
    ...tiers.map((tier) => {
      const tierItems = items.filter((item) => item.tier === tier);
      const costs = [...new Set(tierItems.map((item) => item.cost))];
      const costText = costs.length === 1 ? `${formatNumber(costs[0])} souls` : "";
      return el(
        "section",
        { class: "tier" },
        el("h3", { class: "tierHead" }, `Tier ${tier}`, el("span", { class: "tierCost", text: costText })),
        el("div", { class: "itemGrid" }, tierItems.map(itemTile)),
      );
    }),
  );
}

function itemTile(item) {
  return el(
    "button",
    {
      class: "itemTile",
      type: "button",
      "data-name": item.name,
      "aria-pressed": String(state.items.includes(item.name)),
      onclick: () => toggleItem(item.name),
      onmouseenter: () => inspect(item),
      onfocus: () => inspect(item),
    },
    el("img", { src: item.image, alt: "", loading: "lazy", width: 44, height: 44 }),
    el("span", { class: "itemName", text: item.name }),
    item.isActive ? el("span", { class: "activeMark", text: "Active" }) : null,
  );
}

// Every item this one is built from, including what those are built from.
function componentsOf(name) {
  const item = state.catalog.items.find((i) => i.name === name);
  return item.componentNames.flatMap((part) => [part, ...componentsOf(part)]);
}

// "Built from" line, with the price left to pay when you own some of the parts.
function builtFromText(item) {
  const parts = componentsOf(item.name);
  const owned = state.catalog.items.filter((i) => parts.includes(i.name) && state.items.includes(i.name));
  const text = `Built from: ${item.componentNames.join(", ")}`;
  if (!owned.length || state.items.includes(item.name)) return text;
  const left = item.cost - owned.reduce((sum, i) => sum + i.cost, 0);
  return `${text}. You own ${owned.map((i) => i.name).join(", ")}, so it costs ${formatNumber(left)} more souls.`;
}

let inspectedItem = null; // the item in the inspector, redrawn when the build changes

function inspect(item) {
  inspectedItem = item;
  const always = item.bonuses.filter((b) => b.kind === "always");
  const sometimes = item.bonuses.filter((b) => b.kind !== "always");
  const bonusItem = (bonus, conditional) =>
    el(
      "li",
      { class: conditional ? "conditional" : null },
      el("span", { class: "value", text: signed(bonus.value) + bonus.postfix }),
      " ",
      bonus.label,
      conditional ? ` (${bonus.note || "sometimes"})` : "",
    );

  $("inspector").replaceChildren(
    el(
      "div",
      { class: "inspectorHead" },
      el("h3", { class: "inspectorName", text: item.name }),
      el("span", { class: "inspectorMeta" }, `${slotNames[item.slot]} · Tier ${item.tier} · `, el("strong", { text: `${formatNumber(item.cost)} souls` })),
    ),
    always.length || sometimes.length
      ? el("ul", { class: "bonusList" }, always.map((b) => bonusItem(b, false)), sometimes.map((b) => bonusItem(b, true)))
      : el("p", { class: "hint", text: "No stat bonuses. This item's effect is an ability." }),
    item.componentNames.length ? el("p", { class: "hint", text: builtFromText(item) }) : "",
  );
}

function toggleItem(name) {
  if (state.items.includes(name)) {
    state.items = state.items.filter((n) => n !== name);
  } else {
    const usedUp = componentsOf(name); // an upgrade is built out of these, so they leave the build
    state.items = [...state.items.filter((n) => !usedUp.includes(n)), name];
  }
  renderBuild();
  refreshStats();
}

function renderBuild() {
  const byName = new Map(state.catalog.items.map((item) => [item.name, item]));
  const chips = state.items.map((name) => {
    const item = byName.get(name);
    const color = `var(--color${slotNames[item.slot]})`;
    return el(
      "li",
      { class: "buildChip", style: `--chipColor: ${color}` },
      el("img", { src: item.image, alt: "", width: 22, height: 22 }),
      el("span", { text: name }),
      el("button", { type: "button", "aria-label": `Remove ${name}`, onclick: () => toggleItem(name), text: "×" }),
    );
  });
  $("buildList").replaceChildren(...chips);
  $("buildEmpty").hidden = state.items.length > 0;
  $("clearBuild").hidden = state.items.length === 0;
  const total = state.items.reduce((sum, name) => sum + byName.get(name).cost, 0);
  $("buildCost").textContent = `${formatNumber(total)} souls`;

  for (const tile of document.querySelectorAll(".itemTile")) {
    tile.setAttribute("aria-pressed", String(state.items.includes(tile.dataset.name)));
  }
  if (inspectedItem) inspect(inspectedItem);
}

// Asks Python for the build with the most gun damage, then swaps it in.
async function findBuild() {
  const button = $("findBuild");
  const asked = buildParams().toString();
  const params = new URLSearchParams({
    hero: state.hero.name,
    level: state.level,
    budget: Math.floor(Number($("budgetInput").value)),
  });
  button.disabled = true;
  button.textContent = "Searching…";
  try {
    const response = await fetch(`/api/bestBuild?${params}`);
    const best = await response.json();
    if (!response.ok) throw new Error(best.error || "Something went wrong");
    if (asked !== buildParams().toString()) throw new Error("your build changed during the search, so it was left alone. Try again.");
    state.items = best.items;
    state.on = []; // the search leaves out "sometimes" bonuses
    $("finderResult").replaceChildren(
      `Best gun damage for ${formatNumber(best.budget)} souls (${best.hero}, level ${best.level}): ${formatNumber(best.damagePerSecond)} a second `,
      el("span", { class: `badge ${best.label}`, text: best.label }),
    );
    $("finderResult").hidden = false;
    $("finderLimits").replaceChildren(...best.limits.map((limit) => el("li", { text: limit })));
    renderBuild();
    refreshStats();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Most gun damage";
  }
}

// ------------------------------------------------------------ stats panel

let refreshTimer;
function refreshStatsSoon() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(refreshStats, 120);
}

async function refreshStats() {
  if (!state.hero) return;
  writeHash();
  const requestId = ++state.requestId;
  const params = buildParams();

  $("app").classList.add("updating");
  try {
    const response = await fetch(`/api/stats?${params}`);
    const data = await response.json();
    if (requestId !== state.requestId) return; // a newer request has started
    if (!response.ok) throw new Error(data.error || "Something went wrong");
    renderStats(data);
    showError(null);
  } catch (error) {
    if (requestId === state.requestId) showError(error.message);
  } finally {
    if (requestId === state.requestId) $("app").classList.remove("updating");
  }
}

function themeFor(key, groups) {
  for (const group of groups) if (group.rows.some((row) => row.key === key)) return group.theme;
  return "neutral";
}

function renderStats(data) {
  $("soulsHint").textContent =
    data.level > 1 ? `${formatNumber(data.soulsForLevel)} souls to reach this level` : "Starting level";

  $("headline").replaceChildren(
    ...data.headline.map((row) =>
      el(
        "div",
        { class: "headStat", "data-theme": themeFor(row.key, [{ theme: "weapon", rows: data.gun.rows }, ...data.groups]) },
        el("span", { class: "headValue" }, formatNumber(row.total), row.unit ? el("span", { class: "unit", text: row.unit.trim() }) : null),
        el("span", { class: "headName" }, row.name, row.label ? el("span", { class: "labelDot", "data-label": row.label, title: row.label }) : null),
      ),
    ),
  );

  renderDuel(data.duel);

  $("statGroups").replaceChildren(
    el(
      "section",
      { class: "statGroup", "data-theme": "weapon" },
      el("h3", { class: "statGroupTitle" }, "Gun", el("span", { class: "gunName", text: data.gun.name })),
      data.gun.rows.map(statRow),
      data.gun.notes.map((note) => el("p", { class: "hint gunNote", text: note })),
    ),
    ...data.groups.map((group) =>
      el(
        "section",
        { class: "statGroup", "data-theme": group.theme },
        el("h3", { class: "statGroupTitle", text: group.title }),
        group.rows.map(statRow),
      ),
    ),
    el(
      "section",
      { class: "statGroup", "data-theme": "spirit" },
      el("h3", { class: "statGroupTitle", text: "Abilities" }),
      data.abilities.flatMap((ability) => [
        el("h4", { class: "abilityName", text: ability.name }),
        ...ability.rows.map(statRow),
        ...ability.notes.map((note) => el("p", { class: "hint gunNote", text: note })),
      ]),
    ),
  );

  $("otherStats").replaceChildren(...data.others.map(statRow));
  $("otherStatsBox").hidden = data.others.length === 0;

  $("skippedList").replaceChildren(
    ...data.skipped.map((s) =>
      el(
        "li",
        {},
        el(
          "label",
          { title: s.affectsEnemy ? "Count this in the duel: it slows the other hero's gun, not yours" : "Count this bonus" },
          el("input", { type: "checkbox", checked: s.switchedOn, onchange: () => toggleOn(s.id) }),
          el("strong", { text: s.item }),
          ` ${signed(s.value)} `,
          s.property.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase(),
          " ",
          el("span", { class: "why", text: `· ${s.affectsEnemy ? "slows the enemy in the duel" : s.reason}` }),
        ),
      ),
    ),
  );
  $("skippedBox").hidden = data.skipped.length === 0;

  $("notModelled").replaceChildren(...data.notModelled.map((note) => el("li", { text: note })));
}

function toggleOn(id) {
  state.on = state.on.includes(id) ? state.on.filter((x) => x !== id) : [...state.on, id];
  refreshStats();
}

// Moves a duel slider ("distance" or "headshots"); the slider itself keeps the value in range.
function setDuelSlider(name, value) {
  const input = $(`${name}Input`);
  input.value = value;
  state[name] = Number(input.value);
  input.style.setProperty("--fill", `${(state[name] / input.max) * 100}%`);
  $(`${name}Value`).textContent = state[name] + (name === "distance" ? " m" : "%");
}

function renderDuel(duel) {
  const count = duel ? duel.opponent.items.length : 0;
  $("duelVs").textContent = duel ? `vs ${duel.opponent.hero} · level ${duel.opponent.level} · ${count} item${count === 1 ? "" : "s"}` : "";
  $("duelHint").hidden = Boolean(duel);
  $("duelSet").textContent = duel ? "Replace with this build" : "Set this build as opponent";
  $("duelClear").hidden = !duel;
  $("duelRows").replaceChildren(...(duel ? duel.rows.map(statRow) : []));
  $("duelNotes").replaceChildren(...(duel ? duel.notes.map((note) => el("p", { class: "hint gunNote", text: note })) : []));
  $("duelSettings").hidden = !duel;
  $("duelVerdict").hidden = !duel;
  if (!duel) return;
  const [mine, theirs] = duel.rows.map((row) => row.total);
  const gap = formatNumber(Math.abs(theirs - mine));
  $("duelVerdict").textContent =
    mine === theirs ? "Dead even." : mine < theirs ? `Your gun wins by ${gap} s.` : `${duel.opponent.hero}'s gun wins by ${gap} s.`;
  if (duel.mayNotReach) $("duelVerdict").textContent += " Only if every bullet reaches, see below.";
}

const openRows = new Set(); // remember which traces are open between updates

// Gun rows multiply their inputs, so they show the sum first and plain numbers (no + signs).
function statRow(row) {
  const isGun = Boolean(row.formula);
  const changed = isGun ? row.label === "estimated" : row.contributions.some((c) => c.modifier || c.label === "estimated");
  const details = el(
    "details",
    {
      class: `statRow${changed ? " changed" : ""}`,
      open: openRows.has(row.key),
      ontoggle: (event) => (event.target.open ? openRows.add(row.key) : openRows.delete(row.key)),
    },
    el(
      "summary",
      {},
      el("span", { class: "statName", text: row.name }),
      el("span", { class: "statValue", title: row.label }, el("span", { class: "labelDot", "data-label": row.label }), formatNumber(row.total) + row.unit),
    ),
    el(
      "ul",
      { class: "trace" },
      isGun ? el("li", { class: "formula" }, el("span", { class: "amount", text: "=" }), el("span", { class: "source", text: row.formula })) : null,
      row.contributions.map((c) =>
        el(
          "li",
          {},
          el("span", { class: "amount", text: isGun ? formatNumber(c.value) : signed(c.value) }),
          el("span", { class: "source" }, c.source, c.modifier && c.modifier !== row.key ? el("span", { class: "modifier", text: c.modifier }) : null),
        ),
      ),
    ),
  );
  return details;
}

function showError(message) {
  const banner = $("errorBanner");
  banner.hidden = !message;
  banner.textContent = message ? `Problem: ${message}` : "";
}

// ------------------------------------------------------------ start up

async function start() {
  try {
    const response = await fetch("/api/catalog");
    state.catalog = await response.json();
  } catch {
    showError("Couldn't load game data. Is the Soulforge server running?");
    return;
  }

  const { patchId, clientVersion } = state.catalog;
  $("patchChip").replaceChildren("Patch ", el("strong", { text: patchId }), clientVersion ? ` · build ${clientVersion}` : "");

  renderHeroGrid();
  selectSlot("weapon");
  applyHash();

  $("heroSearch").addEventListener("input", (event) => renderHeroGrid(event.target.value));
  $("levelInput").addEventListener("input", (event) => setLevel(Number(event.target.value)));
  $("duelSet").addEventListener("click", () => {
    state.opponent = { hero: state.hero.name, level: state.level, items: [...state.items], on: onFor(state.items, state.on) };
    refreshStats();
  });
  for (const name of ["distance", "headshots"]) {
    $(`${name}Input`).addEventListener("input", (event) => {
      setDuelSlider(name, event.target.value);
      refreshStatsSoon();
    });
  }
  $("duelClear").addEventListener("click", () => {
    state.opponent = null;
    refreshStats();
  });
  $("findBuild").addEventListener("click", findBuild);
  $("clearBuild").addEventListener("click", () => {
    state.items = [];
    renderBuild();
    refreshStats();
  });
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => selectSlot(tab.dataset.slot));
  }

  // A pasted or edited link (or Back/Forward) loads that build.
  window.addEventListener("hashchange", () => {
    if (location.hash !== lastWrittenHash) {
      applyHash();
      refreshStats();
    }
  });

  $("app").setAttribute("aria-busy", "false");
  await refreshStats();
}

// Load the hero, level and items written in the address bar.
function applyHash() {
  const saved = readHash();
  const byName = new Map(state.catalog.items.map((item) => [item.name, item]));
  state.items = saved.items.filter((name) => byName.has(name));
  state.on = saved.on;
  setDuelSlider("distance", saved.distance);
  setDuelSlider("headshots", saved.headshots);
  const vs = saved.opponent;
  state.opponent = vs && state.catalog.heroes.some((h) => h.name === vs.hero) ? { ...vs, items: vs.items.filter((name) => byName.has(name)) } : null;
  renderBuild();
  const hero = state.catalog.heroes.find((h) => h.name === saved.hero) ?? state.hero ?? state.catalog.heroes[0];
  selectHero(hero, { refresh: false });
  setLevel(Math.min(Math.max(saved.level, 1), hero.maxLevel), { refresh: false });
}

start();
