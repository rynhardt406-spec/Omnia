"use strict";
// Loaded last, when every page has added itself.
(async () => { await refresh(); C.view = S?.view || "month"; await refresh(); freshen(); })();
