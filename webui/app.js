"use strict";

const APP_ID = document.querySelector("meta[name=spacetrend]").content;
const $ = (id) => document.getElementById(id);

const TEXT = {
  en: {
    scanNow: "Scan now", settings: "Settings", volumes: "When will it be full?", growth: "What grew?",
    never: "No scan yet.", last: "Last scan {0}. Next scan {1}.", running: "Scanning, {0} files so far {1}",
    attempt_failed: "The scan of {0} failed. Older figures are shown; the system journal has the error type.",
    attempt_interrupted: "The scan of {0} was interrupted, so folder figures are older.",
    slowScan: "The last scan took {0} hours, so scans cannot run every day.",
    window1: "1 day", window7: "7 days", window30: "30 days",
    compared: "Comparing {0} with {1}", gap: " ({0} days apart, because no scan was closer to {1} days)",
    used: "{0} used of {1}, {2} free", insufficient: "Not enough data yet",
    insufficientMore: "An estimate needs 14 days with at least 10 daily scans. So far: {0} days, {1} scans.",
    capacity: "The volume changed size, so the calculation started again.",
    stale: "No estimate: the latest reading is {0} days old", age: "The latest reading is {0} days old.",
    changed: "The pace changed recently: about {0} per day now, about {1} per day before. This looks at the last two weeks only.",
    recent: "At the recent pace, about {0} days would be left.",
    notFilling: "Not filling up", unclear: "No clear trend",
    noTrend: "The daily change lies between {0} and {1}, so there is no steady growth to project.",
    worst: "If it kept growing at the fastest pace seen, about {0} days would be left.",
    beyond: "More than 2 years left", full: "This volume is full",
    about: "About {0} days left", range: "Likely between {0} and {1} days. Around {2}, at {3} per day.",
    rangeOpen: "Between {0} days and more than 2 years. Around {2}, at {3} per day.",
    rate: "Growing by about {0} per day.", basis: "Based on {0} daily scans over {1} days.",
    warning: "Below your {0}-day warning", dailyTable: "Daily figures", day: "Day", usedShort: "Used",
    freeShort: "Free", capacityLine: "Full at {0}",
    folder: "Folder", change: "Change", now: "Size now", cause: "Why",
    rest: "{0} (everything else in it)", newFolder: "new folder", partial: "some subfolders could not be read",
    kind_new: "New, or small before", kind_arrived: "Copied or moved in", kind_grew: "Grew", kind_shrank: "Shrank",
    kind_removed: "Removed, or small now", kind_moved: "Moved here", kind_moved_out: "Moved away",
    n_new: "large files that are new or were small before: {0}", n_arrived: "large files copied or moved in: {0}", n_grew: "large files that grew: {0}",
    n_shrank: "large files that shrank: {0}", n_removed: "large files removed or small now: {0}", n_moved: "large files moved here: {0}",
    n_moved_out: "large files moved away: {0}", small: "smaller files", from: "from {0}", to: "to {0}",
    more: "and {0} more", modified: "modified {0}",
    grewNone: "No scanned folder grew in this period.", grewNoneCompared: "None of the compared folders grew in this period.",
    noneCompared: "No folder could be compared for this period.", shrank: "Folders that shrank",
    outside: "Outside the scanned folders", volumeChange: "Volume change", folderChange: "Explained by scanned folders",
    unexplained: "Not explained", volume: "Volume",
    outsideHelp: "Growth that no scanned folder explains can come from snapshots, recycle bins, other apps, folders without access, or files written during the scan. A file hard-linked in several shared folders counts in each of them, so less than zero is possible.",
    excluded: "Not compared", new_share: "first scanned after the start of this period",
    access_changed: "the readable part changed, so a comparison would mislead", no_access: "no access",
    missing: "folder not found", link_limit: "too many hard-linked files to count exactly",
    growthLater: "Not enough data yet. A {0}-day comparison is possible after {1}.",
    chooseTitle: "Choose the shared folders to watch",
    choose: "SpaceTrend scans nothing until you tick folders in Settings. It reads names, sizes and dates only.",
    app: "SpaceTrend", scanTime: "Daily scan at", largeMb: "Large file, from (MB)", warnDays: "Warn when fewer days are left than",
    folders: "Shared folders to scan", noAccess: "no access",
    grant: "To give access: Control Panel > Shared Folder > Edit > Permissions > Application user > {0} > Read-only. SpaceTrend never changes permissions itself.",
    noReadings: "No volume has been read yet.", noVolumes: "No volumes were found.", noShares: "No shared folders are visible to SpaceTrend.",
    save: "Save", saveScan: "Save and scan now", cancel: "Cancel",
    privacy: "Privacy",
    privacy1: "SpaceTrend works only on this NAS. Nothing is sent to the developer or to anyone else, and there is no sharing with third parties.",
    privacy2: "Recorded: names, sizes and dates of folders and large files in the shared folders you tick, the space used on the volumes, and these settings. File contents are never opened.",
    privacy3: "Kept for: folder and file records 180 days, daily volume readings 800 days, then deleted automatically. Settings stay until you change or delete them.",
    privacy4: "Security: the service runs without administrator rights, uses no network, and only its own user can open the database.",
    privacy5: "Your choice: untick folders or withdraw the read permission at any time. Delete everything with the button below or by removing the app. The full policy is in PRIVACY.md at the support address of the app.",
    erase: "Delete all history and settings", eraseSure: "Really delete? This cannot be undone", eraseBusy: "A scan is running. Try again when it has finished.",
    badSettings: "These settings were not accepted. Check the values and try again.",
    foot: "Sizes are space used on disk; 1 GB = 1024 MB. Everyone who may open SpaceTrend can change its settings, tick any shared folder that SpaceTrend can read, and see folder and file names from it, even without access of their own.",
    ended: "Your TOS session ended. Sign in to TOS again, then reopen SpaceTrend.",
    forbidden: "You have no permission to use SpaceTrend. Ask an administrator for access.",
    database_unavailable: "SpaceTrend cannot open its history database. Check that its data folder is writable and the disk is not full, then restart the app.",
    failed: "SpaceTrend did not answer. Check that the app is running, then reload this page.",
  },
  zh: {
    scanNow: "立即扫描", settings: "设置", volumes: "什么时候会满？", growth: "哪里变大了？",
    never: "还没有扫描过。", last: "上次扫描 {0}，下次扫描 {1}。", running: "正在扫描，已统计 {0} 个文件 {1}",
    attempt_failed: "{0} 的扫描失败，目前显示的是较早的数据；错误类型见系统日志。",
    attempt_interrupted: "{0} 的扫描被中断，文件夹数据是较早的。",
    slowScan: "上次扫描用了 {0} 小时，因此无法每天扫描一次。",
    window1: "1 天", window7: "7 天", window30: "30 天",
    compared: "对比 {0} 与 {1}", gap: "（实际相隔 {0} 天，因为没有更接近 {1} 天的扫描）",
    used: "已用 {0}，共 {1}，剩余 {2}", insufficient: "数据还不够",
    insufficientMore: "估算需要跨 14 天、至少 10 次每日扫描。目前：{0} 天，{1} 次。",
    capacity: "存储卷容量有变化，已重新开始计算。",
    stale: "无法估算：最近一次读数是 {0} 天前的", age: "最近一次读数是 {0} 天前的。",
    changed: "增长速度最近有变化：现在每天约 {0}，之前每天约 {1}。这里只依据最近两周的数据。",
    recent: "按最近的速度，大约还能用 {0} 天。",
    notFilling: "没有写满的趋势", unclear: "趋势不明确",
    noTrend: "每天变化在 {0} 到 {1} 之间，没有稳定增长可供推算。",
    worst: "如果一直按出现过的最快速度增长，大约还能用 {0} 天。",
    beyond: "两年以上才会满", full: "存储卷已满",
    about: "大约还能用 {0} 天", range: "可能在 {0} 到 {1} 天之间。大约在 {2}，每天增加 {3}。",
    rangeOpen: "最快 {0} 天，最慢两年以上。大约在 {2}，每天增加 {3}。",
    rate: "每天大约增加 {0}。", basis: "依据 {1} 天内的 {0} 次每日扫描。",
    warning: "低于你设置的 {0} 天警戒线", dailyTable: "每日数据", day: "日期", usedShort: "已用",
    freeShort: "剩余", capacityLine: "容量上限 {0}",
    folder: "文件夹", change: "变化", now: "当前大小", cause: "原因",
    rest: "{0}（其余内容）", newFolder: "新文件夹", partial: "部分子文件夹无法读取",
    kind_new: "新增，或原本较小", kind_arrived: "复制或移入", kind_grew: "变大", kind_shrank: "变小",
    kind_removed: "已删除，或已变得很小", kind_moved: "移动到这里", kind_moved_out: "已移走",
    n_new: "{0} 个大文件是新增的或原本较小", n_arrived: "复制或移入 {0} 个大文件", n_grew: "{0} 个大文件变大",
    n_shrank: "{0} 个大文件变小", n_removed: "{0} 个大文件已删除或变得很小", n_moved: "移入 {0} 个大文件",
    n_moved_out: "移走 {0} 个大文件", small: "较小的文件", from: "来自 {0}", to: "移到 {0}",
    more: "还有 {0} 个", modified: "修改于 {0}",
    grewNone: "这段时间内，已扫描的文件夹都没有变大。", grewNoneCompared: "这段时间内，参与对比的文件夹都没有变大。",
    noneCompared: "这段时间没有任何文件夹可以对比。", shrank: "变小的文件夹",
    outside: "已扫描文件夹以外", volumeChange: "存储卷变化", folderChange: "已扫描文件夹能解释的部分",
    unexplained: "无法解释的部分", volume: "存储卷",
    outsideHelp: "已扫描文件夹解释不了的增长，可能来自快照、回收站、其他应用、没有权限的文件夹，或扫描期间写入的文件。同一文件若以硬链接出现在多个共享文件夹中，会在每个文件夹里各算一次，因此可能出现负数。",
    excluded: "未参与对比", new_share: "在这段时间开始之后才首次扫描",
    access_changed: "可读取的范围有变化，对比会造成误导", no_access: "没有权限",
    missing: "找不到文件夹", link_limit: "硬链接文件太多，无法精确统计",
    growthLater: "数据还不够。{1} 之后才能做 {0} 天对比。",
    chooseTitle: "选择要关注的共享文件夹",
    choose: "在“设置”里勾选之前，SpaceTrend 不会扫描任何文件夹。它只读取名称、大小和日期。",
    app: "SpaceTrend", scanTime: "每天扫描时间", largeMb: "大文件标准（MB 起）", warnDays: "剩余天数低于多少时警告",
    folders: "要扫描的共享文件夹", noAccess: "没有权限",
    grant: "授权方法：控制面板 > 共享文件夹 > 编辑 > 权限 > 应用用户 > {0} > 只读。SpaceTrend 不会自行更改权限。",
    noReadings: "还没有读取过存储卷。", noVolumes: "没有找到存储卷。", noShares: "SpaceTrend 看不到任何共享文件夹。",
    save: "保存", saveScan: "保存并立即扫描", cancel: "取消",
    privacy: "隐私",
    privacy1: "SpaceTrend 只在这台 NAS 上运行。不会向开发者或任何其他人发送数据，也不与第三方共享。",
    privacy2: "记录内容：你勾选的共享文件夹中，文件夹和大文件的名称、大小、日期，存储卷的已用空间，以及这些设置。从不打开文件内容。",
    privacy3: "保留期限：文件夹和文件记录 180 天，每日存储卷读数 800 天，到期自动删除。设置保留到你更改或删除为止。",
    privacy4: "安全措施：服务没有管理员权限，不使用网络，数据库只有它自己的用户能打开。",
    privacy5: "你的选择：可以随时取消勾选文件夹或收回读取权限。点下面的按钮或卸载应用即可删除全部数据。完整政策见应用支持地址中的 PRIVACY.md。",
    erase: "删除全部历史和设置", eraseSure: "确定删除？无法恢复", eraseBusy: "正在扫描，请在扫描结束后重试。",
    badSettings: "设置未被接受，请检查填写的内容后重试。",
    foot: "大小为实际占用的磁盘空间，1 GB = 1024 MB。凡是能打开 SpaceTrend 的用户，都能更改设置、勾选 SpaceTrend 可以读取的任何共享文件夹，并看到其中的文件夹和文件名，即使他们自己没有访问权限。",
    ended: "TOS 登录已失效。请重新登录 TOS，然后再打开 SpaceTrend。",
    forbidden: "你没有使用 SpaceTrend 的权限，请联系管理员开通。",
    database_unavailable: "SpaceTrend 无法打开历史数据库。请确认数据文件夹可写、磁盘未满，然后重启应用。",
    failed: "SpaceTrend 没有响应。请确认应用正在运行，然后刷新页面。",
  },
};

// Helpers ---------------------------------------------------------------------
let language = "en";
let days = 7;
let halted = false;     // after a lost session or missing permission no more calls are made
let timer = 0;

function t(key, ...values) {
  return TEXT[language][key].replace(/\{(\d)\}/g, (_, i) => values[i]);
}

/** Builds an element. Text is always set as text, never as HTML. */
function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== ""));
  return node;
}

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  return node;
}

function size(bytes, sign) {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let value = Math.abs(bytes), unit = 0;
  while (value >= 1023.5 && unit < units.length - 1) { value /= 1024; unit++; }
  const digits = unit === 0 || value >= 100 ? 0 : value >= 10 ? 1 : 2;
  const mark = bytes < 0 ? "\u2212" : sign && bytes > 0 ? "+" : "";
  return mark + value.toLocaleString(locale(), { maximumFractionDigits: digits }) + " " + units[unit];
}
const locale = () => (language === "zh" ? "zh-CN" : "en");
const date = (ts) => new Date(ts * 1000).toLocaleDateString(locale(), { year: "numeric", month: "short", day: "numeric" });
const moment = (ts) => new Date(ts * 1000).toLocaleString(locale(), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
const whole = (n) => Math.round(n).toLocaleString(locale());
/** "/Volume1/photos/2024" -> "Volume1/photos/2024" */
const shown = (path) => path.replace(/^.*?\/(?=Volume\d+(\/|$))/, "");

function notice(key) {
  $("notice").textContent = t(key);
  $("notice").dataset.key = key;
  $("notice").hidden = false;
}

// Talking to the backend through the TOS proxy ----------------------------------
class Handled extends Error {}

function halt(key) {
  halted = true;
  clearTimeout(timer);
  $("content").hidden = true;
  $("scan").disabled = $("open-settings").disabled = true;
  if ($("settings").open) $("settings").close();
  notice(key);
  throw new Handled(key);
}

function csrfToken() {
  const found = document.cookie.split(";").map((c) => c.trim()).find((c) => c.startsWith("X-Csrf-Token="));
  return found ? found.slice("X-Csrf-Token=".length) : "";
}

async function call(name, body) {
  if (halted) throw new Handled("halted");
  let response, data = null;
  try {
    response = await fetch(`/v2/proxy/${APP_ID}/${name}`, {
      method: body ? "POST" : "GET",
      credentials: "include",
      redirect: "manual",
      headers: { "X-Csrf-Token": csrfToken(), ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    data = await response.json().catch(() => null);
  } catch (error) {
    notice("failed");
    throw new Handled("failed");
  }
  // Depending on the TOS version a lost session is a 401, a redirect, or a 200 with a code.
  const code = data ? Number(data.code_num) : 0;
  if (response.status === 401 || response.type === "opaqueredirect" ||
      (data && data.is_login === false) || code === 117) halt("ended");
  if (response.status === 403 || code === 97) halt("forbidden");
  if (data && data.error === "database_unavailable") { notice("database_unavailable"); throw new Handled(); }
  if (response.status === 400 && name === "settings") throw new Error("bad_settings");
  if (response.status === 409) return data;
  if (!response.ok || !data) { notice("failed"); throw new Handled("failed"); }
  return data;
}

/** Runs a UI action; errors that already produced a notice stay quiet. */
const run = (action) => action().catch((error) => {
  if (!(error instanceof Handled)) { console.error(error); notice("failed"); }
});

// Volumes -----------------------------------------------------------------------
function estimate(volume, warnDays) {
  const f = volume.forecast;
  const lines = [];
  let headline;
  if (f.status === "insufficient") {
    headline = t("insufficient");
    lines.push(t("insufficientMore", f.span_days, f.samples));
  } else if (f.status === "stale") {
    headline = t("stale", whole(f.age_days));
  } else if (f.status === "full") {
    headline = t("full");
  } else if (f.status === "not_filling" || f.status === "unclear") {
    headline = t(f.status === "unclear" ? "unclear" : "notFilling");
    lines.push(t("noTrend", size(f.rate_low, true), size(f.rate_high, true)));
    if (f.earliest) lines.push(t("worst", whole(f.earliest)));
  } else if (f.status === "beyond") {
    headline = t("beyond");
    lines.push(t("rate", size(f.rate)));
    if (f.earliest) lines.push(t("worst", whole(f.earliest)));
  } else {
    headline = t("about", whole(f.days));
    lines.push(t(f.latest ? "range" : "rangeOpen", whole(Math.floor(f.earliest)), f.latest ? whole(Math.ceil(f.latest)) : "",
      date(f.date), size(f.rate)));
  }
  if (f.status !== "stale" && f.age_days > 3) lines.push(t("age", whole(f.age_days)));
  if (f.before !== null && f.status !== "stale") lines.push(t("changed", size(f.rate, true), size(f.before, true)));
  // Without this line a warning next to a longer or missing estimate would look wrong.
  if (volume.warning && f.recent_days !== null && !(f.days <= warnDays)) lines.push(t("recent", whole(f.recent_days)));
  if (f.rate !== undefined) lines.push(t("basis", f.samples, whole(f.span_days)));
  if (f.capacity_changed) lines.push(t("capacity"));
  return [
    el("p", { className: "headline" }, headline),
    volume.warning ? el("p", { className: "badge" }, t("warning", warnDays)) : null,
    lines.map((line) => el("p", { className: "soft" }, line)),
  ];
}

function chart(volume) {
  const history = volume.history, f = volume.forecast, day = 86400;
  const W = 520, H = 132, left = 4, right = 4, top = 16, bottom = 18;
  const first = history[0].ts, last = history[history.length - 1];
  const projected = f.status === "estimate";
  const ahead = projected ? Math.min((f.latest || f.days * 2) * day, Math.max(last.ts - first, 30 * day) * 1.5) : 0;
  const end = Math.max(last.ts + ahead, first + day);
  const limit = last.used + last.avail;     // what this service could still see filled
  const x = (ts) => left + (ts - first) / (end - first) * (W - left - right);
  const y = (v) => H - bottom - v / Math.max(limit, 1) * (H - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${shown(volume.volume)}: ${t("used", size(volume.used), size(volume.total), size(volume.avail))}` });
  root.append(svg("line", { class: "grid", x1: left, x2: W - right, y1: y(0), y2: y(0) }),
    svg("line", { class: "limit", x1: left, x2: W - right, y1: y(limit), y2: y(limit) }),
    svg("text", { x: left, y: y(limit) - 5 }, t("capacityLine", size(limit))));
  if (projected) {
    const at = (rate) => {          // where a line with this pace leaves the plot
      const seconds = Math.min(ahead, (limit - last.used) / rate * day);
      return [x(last.ts + seconds), y(last.used + rate * seconds / day)];
    };
    const [hx, hy] = at(f.rate_high), [lx, ly] = at(f.rate_low), [mx, my] = at(f.rate);
    const corner = hy <= y(limit) + 0.5 ? `${lx},${hy}` : "";
    root.append(svg("polygon", { class: "range", points: `${x(last.ts)},${y(last.used)} ${hx},${hy} ${corner} ${lx},${ly}` }),
      svg("line", { class: "guess", x1: x(last.ts), y1: y(last.used), x2: mx, y2: my }));
  }
  root.append(svg("polyline", { class: "used", points: history.map((s) => `${x(s.ts)},${y(s.used)}`).join(" ") }),
    svg("circle", { class: "dot", r: 5, cx: x(last.ts), cy: y(last.used) }),
    svg("text", { x: left, y: H - 4 }, date(first)));
  if (history.length > 1) {
    const middle = x(last.ts) > W - 90;
    root.append(svg("text", { x: x(last.ts), y: H - 4, "text-anchor": middle ? "end" : "middle" },
      x(last.ts) - left > 150 ? date(last.ts) : ""));
  }

  const cross = svg("line", { class: "cross", y1: top, y2: H - bottom, visibility: "hidden" });
  const mark = svg("circle", { class: "dot", r: 4, visibility: "hidden" });
  const tip = el("div", { className: "tip", hidden: true });
  root.append(cross, mark);
  root.addEventListener("pointermove", (event) => {
    const box = root.getBoundingClientRect(), scale = Math.min(box.width / W, box.height / H);
    const px = (event.clientX - box.left - (box.width - W * scale) / 2) / scale;
    const near = history.reduce((a, b) => (Math.abs(x(b.ts) - px) < Math.abs(x(a.ts) - px) ? b : a));
    for (const [node, attributes] of [[cross, { x1: x(near.ts), x2: x(near.ts) }], [mark, { cx: x(near.ts), cy: y(near.used) }]]) {
      node.setAttribute("visibility", "visible");
      Object.entries(attributes).forEach(([k, v]) => node.setAttribute(k, v));
    }
    tip.textContent = `${date(near.ts)}: ${t("usedShort")} ${size(near.used)}, ${t("freeShort")} ${size(near.avail)}`;
    tip.hidden = false;
    const card = root.parentElement.getBoundingClientRect();
    const place = box.left - card.left + (box.width - W * scale) / 2 + x(near.ts) * scale;
    tip.style.left = `${Math.max(8, Math.min(place - tip.offsetWidth / 2, card.width - tip.offsetWidth - 8))}px`;
    tip.style.top = `${box.top - card.top - 18}px`;
  });
  root.addEventListener("pointerleave", () => {
    tip.hidden = true;
    [cross, mark].forEach((node) => node.setAttribute("visibility", "hidden"));
  });
  return [root, tip];
}

function drawVolumes(data) {
  const cards = data.volumes.map((v) => el("article", { className: "card" },
    el("div", { className: "top" }, el("h3", {}, shown(v.volume)),
      el("p", { className: "soft" }, t("used", size(v.used), size(v.total), size(v.avail)))),
    estimate(v, data.warn_days),
    chart(v),
    el("details", {}, el("summary", {}, t("dailyTable")), el("div", { className: "daily" },
      table([[t("day")], [t("usedShort"), true], [t("freeShort"), true]],
        v.history.slice().reverse().map((s) => el("tr", {}, el("td", {}, date(s.ts)),
          el("td", { className: "number" }, size(s.used)), el("td", { className: "number" }, size(s.avail)))))))));
  $("volumes").replaceChildren(...(cards.length ? cards : [el("p", { className: "soft" }, t("noReadings"))]));
}

// Growth ------------------------------------------------------------------------
function table(columns, rows) {
  return el("table", {},
    el("thead", {}, el("tr", {}, columns.map(([label, number, extra]) =>
      el("th", { scope: "col", className: `${number ? "number" : ""} ${extra || ""}` }, label)))),
    el("tbody", {}, rows));
}

function cause(row) {
  const parts = Object.entries(row.causes).sort((a, b) => Math.abs(b[1].change) - Math.abs(a[1].change))
    .map(([kind, c]) => `${t("n_" + kind, whole(c.count))} (${size(c.change, true)})`);
  if (Math.abs(row.small) >= 1024 * 1024 || !parts.length) parts.push(`${t("small")} (${size(row.small, true)})`);
  if (row.new) parts.unshift(t("newFolder"));
  if (row.partial) parts.push(t("partial"));
  return parts.join(language === "zh" ? "；" : "; ");
}

function eventLine(event) {
  const where = event.source ? t("from", shown(event.source)) : event.target ? t("to", shown(event.target)) : t("modified", date(event.mtime));
  return el("li", {}, el("span", { className: "kind" }, t("kind_" + event.kind)),
    el("span", { className: "path" }, shown(event.path), " ", el("span", { className: "soft" }, where)),
    el("span", {}, size(event.change, true)));
}

function folderRows(rows) {
  const largest = Math.max(...rows.map((r) => Math.abs(r.change)));
  return rows.flatMap((row) => {
    const label = row.rest ? t("rest", shown(row.path)) : shown(row.path);
    const bar = el("div", { className: "growbar" });
    bar.style.width = `${Math.abs(row.change) / largest * 100}%`;
    const total = Object.values(row.causes).reduce((sum, c) => sum + c.count, 0);
    const list = el("tr", { hidden: true }, el("td", { colSpan: 5 }, el("ul", { className: "events" },
      row.events.map(eventLine),
      total > row.events.length ? el("li", { className: "soft" }, t("more", whole(total - row.events.length))) : null)));
    const name = total ? el("button", { type: "button", className: "toggle path", ariaExpanded: "false",
      onclick: (event) => {
        list.hidden = !list.hidden;
        event.currentTarget.setAttribute("aria-expanded", String(!list.hidden));
      } }, label) : el("span", { className: "plain path" }, label);
    return [el("tr", {}, el("td", {}, name), el("td", { className: "barcell" }, bar),
      el("td", { className: "number" }, size(row.change, true)),
      el("td", { className: "number" }, row.now === null || row.rest ? "" : size(row.now)),
      el("td", {}, cause(row))), total ? list : null];
  }).filter(Boolean);
}

function drawGrowth(g, chosen) {
  const box = $("growth");
  $("window-line").textContent = "";
  if (!chosen) {
    box.replaceChildren(el("div", { className: "panel" }, el("div", { className: "empty" },
      el("h3", {}, t("chooseTitle")), el("p", { className: "soft" }, t("choose")),
      el("button", { type: "button", className: "main", onclick: () => run(openSettings) }, t("settings")))));
    return;
  }
  if (g.status !== "ok") {
    const text = g.status === "no_scan" ? t("never") : t("growthLater", g.days, moment(g.ready_after));
    box.replaceChildren(el("div", { className: "panel" }, el("p", { className: "empty" }, text)));
    return;
  }
  $("window-line").textContent = t("compared", moment(g.from), moment(g.to)) +
    (g.actual_days > g.days * 1.25 + 0.25 ? t("gap", g.actual_days, g.days) : "");
  const columns = [[t("folder")], ["", false, "barcell"], [t("change"), true], [t("now"), true], [t("cause")]];
  const parts = [el("div", { className: "panel" }, g.grew.length ? table(columns, folderRows(g.grew))
    : el("p", { className: "empty" }, t(!g.excluded.length ? "grewNone"
      : Object.keys(g.shares).length ? "grewNoneCompared" : "noneCompared")))];
  if (g.shrank.length) {
    parts.push(el("details", {}, el("summary", {}, `${t("shrank")} (${g.shrank.length})`),
      el("div", { className: "panel" }, table(columns, folderRows(g.shrank)))));
  }
  if (g.excluded.length) {
    parts.push(el("section", {}, el("h2", {}, t("excluded")), el("div", { className: "panel" }, el("ul", { className: "events" },
      g.excluded.map((s) => el("li", {}, el("span", { className: "path" }, shown(s.path), " ",
        el("span", { className: "soft" }, t(s.reason)))))))));
  }
  if (g.volumes.length) {
    parts.push(el("section", {}, el("h2", {}, t("outside")), el("div", { className: "panel" },
      table([[t("volume")], [t("volumeChange"), true], [t("folderChange"), true], [t("unexplained"), true]],
        g.volumes.map((v) => el("tr", {}, el("td", {}, shown(v.volume)), ...[v.change, v.folders, v.unexplained].map((n) =>
          el("td", { className: "number" }, size(n, true))))))),
      el("p", { className: "soft" }, t("outsideHelp"))));
  }
  box.replaceChildren(...parts);
}

// Settings ------------------------------------------------------------------------
async function openSettings() {
  const data = await call("settings");
  const s = data.settings, dialog = $("settings");
  const known = new Set(data.shares.map((share) => share.path));
  const shares = data.shares.concat(s.shares.filter((p) => !known.has(p)).map((path) => ({ path, missing: true })));
  const boxes = shares.map((share) => {
    const box = el("input", { type: "checkbox", value: share.path, checked: s.shares.includes(share.path),
      disabled: !share.readable && !s.shares.includes(share.path) });
    return [box, el("label", {}, box, el("span", { className: "path" }, shown(share.path)),
      share.readable ? null : el("span", { className: "soft" }, t(share.missing ? "missing" : "noAccess")))];
  });
  const field = (label, props) => {
    const input = el("input", { id: `field-${props.name}`, ...props });
    return [input, el("div", { className: "field" }, el("label", { htmlFor: input.id }, label), input)];
  };
  const [time, timeRow] = field(t("scanTime"), { name: "time", type: "time", value: s.scan_time, required: true });
  const [large, largeRow] = field(t("largeMb"), { name: "large", type: "number", min: 1, max: 1000000, required: true, value: s.large_mb });
  const [warn, warnRow] = field(t("warnDays"), { name: "warn", type: "number", min: 1, max: 730, required: true, value: s.warn_days });
  const problem = el("p", { className: "error", role: "alert", hidden: true }, t("badSettings"));
  const save = async (scan) => {
    if (![time, large, warn].every((input) => input.reportValidity())) return;
    try {
      await call("settings", { shares: boxes.map(([box]) => box).filter((box) => box.checked).map((box) => box.value),
        scan_time: time.value, large_mb: Number(large.value), warn_days: Number(warn.value) });
    } catch (error) {
      if (error.message !== "bad_settings") throw error;
      problem.hidden = false;
      return;
    }
    dialog.close();
    if (scan) await startScan(); else await refresh();
  };
  // The first click only asks. A confirm() box may be blocked inside the TOS window.
  let sure = false;
  const erase = el("button", { type: "button", onclick: () => run(async () => {
    if (!sure) { sure = true; erase.textContent = t("eraseSure"); return; }
    const reply = await call("erase", { confirm: "erase" });
    if (reply.error) { sure = false; erase.textContent = t("erase"); busy.hidden = false; return; }
    dialog.close();
    await refresh();
  }) }, t("erase"));
  const busy = el("p", { className: "error", role: "alert", hidden: true }, t("eraseBusy"));
  dialog.replaceChildren(
    el("h2", { id: "settings-title" }, t("settings")),
    el("h3", {}, t("folders")),
    el("div", { className: "shares" }, boxes.length ? boxes.map(([, row]) => row)
      : el("p", { className: "soft" }, t(data.volumes.length ? "noShares" : "noVolumes"))),
    el("p", { className: "soft" }, t("grant", data.app_user)),
    timeRow, largeRow, warnRow, problem,
    el("details", { className: "privacy" }, el("summary", {}, t("privacy")),
      [1, 2, 3, 4, 5].map((n) => el("p", { className: "soft" }, t(`privacy${n}`))), erase, busy),
    el("div", { className: "actions" },
      el("button", { type: "button", onclick: () => dialog.close() }, t("cancel")),
      el("button", { type: "button", onclick: () => run(() => save(false)) }, t("save")),
      el("button", { type: "button", className: "main", onclick: () => run(() => save(true)) }, t("saveScan"))));
  if (!dialog.open) dialog.showModal();
}

// Page ------------------------------------------------------------------------------
let wasRunning = false;

/** What the reader should know when the last scan did not go as planned. */
function scanProblem(last, attempt) {
  if (attempt && attempt.status !== "done") return " " + t(`attempt_${attempt.status}`, moment(attempt.started));
  const hours = last ? (last.finished - last.started) / 3600 : 0;
  return hours > 24 ? " " + t("slowScan", whole(hours)) : "";
}

function drawStatus(status) {
  const running = status.running;
  $("scan").disabled = Boolean(running);
  $("scan-line").textContent = running ? t("running", whole(running.files), running.share ? `(${shown(running.share)})` : "")
    : (status.last_scan ? t("last", moment(status.last_scan.started), moment(status.next_scan)) : t("never"))
      + scanProblem(status.last_scan, status.last_attempt);
}

async function startScan() {
  await call("scan", {});
  wasRunning = true;
  $("scan").disabled = true;
  await poll();
}

async function poll() {
  clearTimeout(timer);
  const status = await call("status");
  if (wasRunning && !status.running) {
    // A scan that was only just requested may not have begun yet: look once more.
    await new Promise((resolve) => setTimeout(resolve, 400));
    if (!(await call("status")).running) { wasRunning = false; return refresh(); }
  }
  wasRunning = Boolean(status.running) || wasRunning;
  drawStatus(status);
  if (wasRunning) timer = setTimeout(() => run(poll), 1500);
}

async function refresh() {
  const [status, volumes, growth, settings] = await Promise.all(
    [call("status"), call("volumes"), call(`growth?days=${days}`), call("settings")]);
  $("notice").hidden = true;
  $("content").hidden = false;
  drawStatus(status);
  drawVolumes(volumes);
  drawGrowth(growth, settings.settings.shares.length > 0);
  if (status.running) { wasRunning = true; timer = setTimeout(() => run(poll), 1500); }
}

function drawFrame() {
  document.documentElement.lang = language === "zh" ? "zh-CN" : "en";
  $("language").value = language;
  $("scan").textContent = t("scanNow");
  $("open-settings").textContent = t("settings");
  $("volumes-title").textContent = t("volumes");
  $("growth-title").textContent = t("growth");
  $("footnote").textContent = t("foot");
  $("windows").setAttribute("aria-label", t("growth"));
  $("windows").replaceChildren(...[1, 7, 30].map((n) => el("button", { type: "button", ariaPressed: String(n === days),
    onclick: () => { days = n; drawFrame(); run(refresh); } }, t(`window${n}`)), ));
  if (!$("notice").hidden) notice($("notice").dataset.key);
}

let saved = null;
try { saved = localStorage.getItem("spacetrend-language"); } catch (error) { /* storage may be blocked */ }
language = saved in TEXT ? saved : navigator.language.toLowerCase().startsWith("zh") ? "zh" : "en";
$("language").addEventListener("change", (event) => {
  language = event.target.value;
  try { localStorage.setItem("spacetrend-language", language); } catch (error) { /* not remembered */ }
  drawFrame();
  if (!halted) run(refresh);
});
$("scan").addEventListener("click", () => run(startScan));
$("open-settings").addEventListener("click", () => run(openSettings));
drawFrame();
run(refresh);
