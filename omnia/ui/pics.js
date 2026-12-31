"use strict";
// Photos by day. Small copies are fetched for what is in view.
const Ph = {photos: null, folder: "", there: true, notes: {captions: {}, albums: []}, album: "", find: "", shots: false, days: 20, small: new Map(), open: -1, loading: false, failed: "", drawn: ""};
const pp = {};
const photoList = () => {
  const album = Ph.album && new Set(Ph.notes.albums.find(a => a.name === Ph.album)?.photos), low = Ph.find.toLowerCase();
  return (Ph.photos || []).filter(p => (album ? album.has(p.p) : Ph.shots || !p.shot) && (!low || (p.p + " " + (Ph.notes.captions[p.p] || "")).toLowerCase().includes(low)));
};
async function loadPhotos() {
  if (Ph.loading) return;
  Ph.loading = true;
  try {
    const [r, notes] = await Promise.all([call("photos"), call("photo_notes")]);
    Object.assign(Ph, r, {notes, failed: ""});
  } catch (e) { Ph.failed = e.message; }
  Ph.loading = false;
  if (page === "pics") paintPhotos();
}
// Ask for the pictures that came into view, a handful at a time.
const wanted = new Set();
let asking = false;
const watcher = new IntersectionObserver(es => { for (const e of es) e.isIntersecting ? wanted.add(e.target.dataset.p) : wanted.delete(e.target.dataset.p); askSmall(); }, {rootMargin: "300px"});
async function askSmall() {
  if (asking) return;
  asking = true;
  try {
    for (;;) {
      const next = [...wanted].filter(p => !Ph.small.has(p)).slice(0, 8);
      if (!next.length) break;
      const got = await call("thumbs", next);
      for (const p of next) { Ph.small.set(p, got[p] || ""); for (const f of document.querySelectorAll(".photo")) if (f.dataset.p === p) showSmall(f); }
    }
  } catch (e) { say(e.message, true); }
  asking = false;
}
function showSmall(f) {
  const src = Ph.small.get(f.dataset.p), frame = f.querySelector(".frame");
  if (src === undefined) return;
  frame.replaceChildren(src ? el("img", {src, alt: Ph.notes.captions[f.dataset.p] || f.dataset.p}) : el("span", {class: "om-muted"}, "Cannot be shown"));
}
function photoTile(p) {
  const f = el("figure", {class: "photo om-task", tabindex: 0, "data-p": p.p, onclick: () => openPhoto(p.p), onkeydown: enterRow(() => openPhoto(p.p))}, el("div", {class: "frame"}),
    el("figcaption", {}, [p.time, Ph.notes.captions[p.p] || p.p.split("/").pop().replace(/\.\w+$/, "")].filter(Boolean).join(", ")));
  showSmall(f);
  watcher.observe(f);
  return f;
}
function picsPage() {
  pp.main = el("section", {class: "om-panel", "aria-label": "Photos"});
  pp.side = el("section", {class: "om-panel", "aria-label": "Albums"});
  Ph.drawn = "";
  requestAnimationFrame(paintPhotos);
  return [pp.main, pp.side];
}
function paintPhotos() {
  if (!pp.main || page !== "pics") return;
  const list = photoList(), now = JSON.stringify([list, Ph.notes, Ph.album, Ph.find, Ph.shots, Ph.days, Ph.folder, Ph.there, Ph.failed, !Ph.photos, S.today]);
  if (now === Ph.drawn) return;
  Ph.drawn = now;
  watcher.disconnect();
  wanted.clear();
  const top = pp.body?.scrollTop || 0, days = Map.groupBy ? Map.groupBy(list, p => p.day) : list.reduce((m, p) => m.set(p.day, [...(m.get(p.day) || []), p]), new Map());
  const shots = (Ph.photos || []).filter(p => p.shot).length;
  pp.body = el("div", {class: "photos"}, ...(Ph.failed ? [nothing(Ph.failed)] : !Ph.photos ? [nothing("Looking through your photos…")] : !Ph.there ? [nothing(`The folder ${Ph.folder} is missing.`)] : !list.length ? [nothing(Ph.find || Ph.album ? "No photos here." : `No photos in ${Ph.folder}.`)] : []),
    ...[...days].slice(0, Ph.days).map(([d, ps]) => el("div", {class: "photoday", "data-day": d}, el("h3", {}, longDay(d), el("span", {class: "om-r om-muted"}, `${ps.length} photo${ps.length > 1 ? "s" : ""}`)), el("div", {class: "tiles"}, ...ps.slice(0, 200).map(photoTile)))),
    days.size > Ph.days ? el("button", {class: "earlier", onclick: () => { Ph.days += 30; paintPhotos(); }}, "Older photos") : "");
  pp.main.replaceChildren(el("header", {}, el("b", {}, "PICS"), el("span", {}, Ph.album || (Ph.find ? `“${Ph.find}”` : "By day")), el("span", {class: "om-r om-muted"}, `${list.length} photo${list.length === 1 ? "" : "s"}`), Ph.album || Ph.find ? small("Show all", () => { Ph.album = Ph.find = ""; paintPhotos(); }) : ""), pp.body);
  pp.body.scrollTop = top;
  const album = (name, n, pick, on) => el("div", {class: "om-row om-task cells", tabindex: 0, "aria-current": on && "true", onclick: pick, onkeydown: enterRow(pick)}, t(name), el("span", {class: "om-r om-muted"}, n));
  pp.side.replaceChildren(el("header", {}, el("b", {}, "PICS"), el("span", {}, "Albums"), el("span", {class: "om-r om-muted"}, Ph.notes.albums.length || "")),
    album("All photos", (Ph.photos || []).filter(p => Ph.shots || !p.shot).length, () => { Ph.album = Ph.find = ""; paintPhotos(); }, !Ph.album),
    ...Ph.notes.albums.map(a => album(a.name, a.photos.length, () => { Ph.album = a.name; Ph.find = ""; paintPhotos(); }, Ph.album === a.name)),
    Ph.notes.albums.length ? "" : nothing("Open a photo to put it in an album."),
    el("footer", {}, el("div", {class: "om-wrap"}, small("Screenshots", () => { Ph.shots = !Ph.shots; call("shots", Ph.shots); paintPhotos(); }, {"aria-pressed": String(Ph.shots), title: `${shots} screenshots`}), small("Photo folder", async () => { try { if (await call("photo_folder")) { Ph.photos = null; Ph.album = Ph.find = ""; paintPhotos(); loadPhotos(); } } catch (e) { say(e.message, true); } })), el("p", {}, Ph.folder)));
}

// ---------- one photo, large
const viewer = el("div", {class: "viewer", role: "dialog", "aria-label": "Photo", hidden: true});
document.body.append(viewer);
let viewed = "";
async function openPhoto(p) {
  viewed = p;
  let src;
  try { src = await call("photo", p); } catch (e) { return say(e.message, true); }
  if (viewed !== p) return;
  const list = photoList(), i = list.findIndex(x => x.p === p), x = list[i];
  const caption = el("input", {value: Ph.notes.captions[p] || "", placeholder: "Caption", spellcheck: "false", "aria-label": "Caption"}), album = el("input", {placeholder: "New album", spellcheck: "false", "aria-label": "New album"});
  const keep = async (name, ...args) => { if (await act(name, ...args)) { Ph.notes = await call("photo_notes"); paintPhotos(); return true; } };
  const keepCaption = () => caption.value.trim() !== (Ph.notes.captions[p] || "") && keep("caption", p, caption.value);
  caption.onchange = keepCaption;
  const albums = () => el("div", {class: "om-wrap"}, ...Ph.notes.albums.map(a => { const on = a.photos.includes(p); return small(a.name, async () => { if (await keep("album", a.name, p, !on)) bottom.children[1].replaceWith(albums()); }, {"aria-pressed": String(on)}); }),
    el("form", {onsubmit: async e => { e.preventDefault(); if (album.value.trim() && await keep("album", album.value, p, true)) { album.value = ""; bottom.children[1].replaceWith(albums()); } }}, album));
  const bottom = el("div", {class: "under"}, el("div", {class: "om-wrap"}, el("span", {}, x ? [longDay(x.day), x.time].filter(Boolean).join(", ") : ""), caption), albums());
  viewer.replaceChildren(el("div", {class: "over"}, small("‹", () => nextPhoto(-1), {"aria-label": "Newer photo", disabled: i <= 0}), small("›", () => nextPhoto(1), {"aria-label": "Older photo", disabled: i < 0 || i >= list.length - 1}), el("span", {class: "om-muted"}, p), small("Open", () => call("open_photo", p).catch(e => say(e.message, true)), {class: "om-btn om-r"}), small("Close", closePhoto)),
    el("div", {class: "full"}, el("img", {src, alt: Ph.notes.captions[p] || "", onerror: e => e.target.replaceWith(el("p", {class: "om-muted"}, "This photo cannot be shown here."))})), bottom);
  viewer.hidden = false;
}
function nextPhoto(n) { const list = photoList(), x = list[list.findIndex(p => p.p === viewed) + n]; if (x) openPhoto(x.p); }
function closePhoto() {
  document.activeElement.blur();  // hands over a caption being typed
  viewer.hidden = true;
  const last = viewed;
  viewed = "";
  [...document.querySelectorAll(".photo")].find(f => f.dataset.p === last)?.focus();
}
viewer.onkeydown = e => { if (e.key === "Escape") { e.stopPropagation(); closePhoto(); } };
function photoDay(d) {
  Ph.album = Ph.find = "";
  const days = [...new Set(photoList().map(p => p.day))], i = days.findIndex(x => x <= d);
  if (i < 0) return say("No photos from then.");
  Ph.days = Math.max(Ph.days, i + 5);
  paintPhotos();
  pp.body.querySelector(`[data-day="${days[i]}"]`)?.scrollIntoView({block: "start"});
}
PAGES.pics = {
  hint: "Go to a day, or find words: 24 dec", label: "Find photos",
  keys: [["/", "find"], ["Enter", "open"], ["← →", "next"], ["Esc", "close"]],
  value: () => Ph.photos ? fmt(Ph.photos.filter(p => Ph.shots || !p.shot).length) : "photos",
  draw: picsPage, update: paintPhotos, enter: loadPhotos, exit() { if (!viewer.hidden) closePhoto(); return true; },
  async load() { if (Ph.photos) { try { Ph.notes = await call("photo_notes"); paintPhotos(); } catch (e) { say(e.message, true); } } },
  async options(typed) {
    const {day} = await call("look_back", typed), low = typed.toLowerCase(), n = (Ph.photos || []).filter(p => (Ph.shots || !p.shot) && (p.p + " " + (Ph.notes.captions[p.p] || "")).toLowerCase().includes(low)).length;
    return [...(day ? [{code: "PICS", label: `Go to ${longDay(day)}`, note: "", go: () => photoDay(day)}] : []), ...Ph.notes.albums.filter(a => a.name.toLowerCase().includes(low)).map(a => ({code: "PICS", label: `Album ${a.name}`, note: String(a.photos.length), go: () => { Ph.album = a.name; Ph.find = ""; paintPhotos(); }})),
      {code: "PICS", label: `Photos with “${typed}”`, note: String(n), go: () => { Ph.find = typed; Ph.album = ""; paintPhotos(); }}];
  },
  key(e) {
    if (viewer.hidden) return false;
    if (e.key === "ArrowLeft") nextPhoto(-1);
    else if (e.key === "ArrowRight") nextPhoto(1);
    else if (e.key === "Escape") closePhoto();
    else return false;
    return true;
  },
};
