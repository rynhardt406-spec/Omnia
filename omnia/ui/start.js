"use strict";
// Loaded last, when every page has added itself.
(async () => {
  const s = await call("state").catch(() => null);
  if (s && Object.hasOwn(PAGES, s.start)) page = s.start;
  await refresh();
  C.view = S?.view || "month";
  await refresh();
  freshen();
  if (page !== "task") PAGES[page].enter?.();
})();
