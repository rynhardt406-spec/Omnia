"""Google Calendar, through the accounts and calendar service of the desktop.

Signing in happens in the system's Online Accounts window, so Omnia never sees
a password or a token. Evolution Data Server then keeps the calendars in step
with Google, also after a spell offline. Everything here can block, so app.py
only calls it from a worker thread.
"""
import datetime as dt
import shutil
import subprocess
import threading

import gi

from .tasks import TaskError

try:
    gi.require_version("ECal", "2.0")
    gi.require_version("EDataServer", "1.2")
    gi.require_version("ICalGLib", "3.0")
    from gi.repository import ECal, EDataServer, ICalGLib
except (ImportError, ValueError):
    ECal = None
from gi.repository import Gio, GLib, GObject  # noqa: E402

NEEDS = "sudo apt install gir1.2-ecal-2.0 evolution-data-server gnome-online-accounts-gtk"
WINDOWS = [["gnome-online-accounts-gtk"], ["gnome-control-center", "online-accounts"]]
DONT_WAIT = 0xFFFFFFFF
WAIT = 25  # seconds before a stuck call is given up
FREQ = {"day": "DAILY", "week": "WEEKLY", "month": "MONTHLY", "year": "YEARLY"}
CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def open_accounts():
    """Show the system's Online Accounts window."""
    for w in WINDOWS:
        if shutil.which(w[0]):
            subprocess.Popen(w, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    raise TaskError(f"Online Accounts is not installed. Run: {NEEDS}")


def signed_in():
    """Google accounts in Online Accounts."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    found = bus.call_sync("org.gnome.OnlineAccounts", "/org/gnome/OnlineAccounts", "org.freedesktop.DBus.ObjectManager",
                          "GetManagedObjects", None, None, Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
    out = []
    for parts in found.values():
        a = parts.get("org.gnome.OnlineAccounts.Account")
        if a and a.get("ProviderType") == "google":
            out.append({"name": a.get("PresentationIdentity", "Google"), "off": bool(a.get("CalendarDisabled")),
                        "expired": bool(a.get("AttentionNeeded"))})
    return out


class limit:
    """A Gio.Cancellable that gives up by itself."""

    def __enter__(self):
        c = Gio.Cancellable()
        self.timer = threading.Timer(WAIT, c.cancel)
        self.timer.daemon = True
        self.timer.start()
        return c

    def __exit__(self, kind, error, _tb):
        self.timer.cancel()
        if isinstance(error, GLib.Error):
            if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.CANCELLED):
                late = TaskError("Google did not answer in time. Try again.")
                late.again = True
                raise late from error
            raise TaskError(f"Google Calendar: {error.message}") from error


class Google:
    def __init__(self, accounts=signed_in):
        self.accounts = accounts
        self.registry = None
        self.clients = {}

    # ---------- which calendars
    def sources(self):
        """Every enabled calendar that belongs to a Google account."""
        if not ECal:
            raise TaskError(f"Google Calendar needs a few system packages. Run: {NEEDS}")
        if not self.registry:
            with limit() as c:
                self.registry = EDataServer.SourceRegistry.new_sync(c)
        for s in self.registry.list_enabled(EDataServer.SOURCE_EXTENSION_CALENDAR):
            top = self.registry.ref_source(s.get_parent()) if s.get_parent() else None
            if (top and top.has_extension(EDataServer.SOURCE_EXTENSION_COLLECTION)
                    and top.get_extension(EDataServer.SOURCE_EXTENSION_COLLECTION).get_backend_name() == "google"):
                yield s, top

    def client(self, uid):
        source = next((s for s, _ in self.sources() if s.get_uid() == uid), None)
        if not source:
            self.clients.pop(uid, None)
            raise TaskError("That Google calendar is no longer there.")
        if uid not in self.clients:
            with limit() as c:
                client = ECal.Client.connect_sync(source, ECal.ClientSourceType.EVENTS, DONT_WAIT, c)
            client.set_default_timezone(self.zone())
            # ECal has its own connect(), which hides the one for signals.
            GObject.Object.connect(client, "backend-died", lambda *_: self.clients.pop(uid, None))
            self.clients[uid] = client
        return self.clients[uid]

    @staticmethod
    def zone():
        name = ECal.system_timezone_get_location()
        return name and ICalGLib.Timezone.get_builtin_timezone(name) or ICalGLib.Timezone.get_utc_timezone()

    def look(self, lo, hi, hidden=(), ask=False):
        """How the link is doing, the calendars, and their events from lo to hi."""
        accounts, cals, events, trouble = [], [], [], []
        try:
            accounts = self.accounts()
        except GLib.Error as e:
            trouble.append(f"Online Accounts: {e.message}")
        for s, top in self.sources():
            cal = {"id": s.get_uid(), "name": s.get_display_name(), "account": top.get_display_name(), "write": False}
            if cal["name"] == cal["account"]:  # the main one is named after the address
                cal["name"] = "Google"
            cals.append(cal)
            try:
                client = self.client(cal["id"])
                cal["write"] = not client.is_readonly()
                if cal["id"] not in hidden:
                    events += self.events(client, cal, lo, hi, trouble)
                if ask:
                    self.refresh(client)
            except TaskError as e:
                self.clients.pop(cal["id"], None)
                trouble.append(f"{cal['name']}: {e}")
        cals.sort(key=lambda c: (c["account"], not c["write"], c["name"].lower()))
        expired = any(a["expired"] for a in accounts)
        step = "expired" if expired else "ready" if cals else "none" if not accounts else \
            "off" if all(a["off"] for a in accounts) else "waiting"
        return {"step": step, "calendars": cals, "events": events, "trouble": trouble}

    @staticmethod
    def refresh(client):
        """Have the service look for news. What it finds shows up a little later."""
        try:
            if client.check_refresh_supported():
                with limit() as c:
                    client.refresh_sync(c)
        except TaskError:  # offline: the events it already has still show
            pass

    # ---------- reading
    def events(self, client, cal, lo, hi, trouble):
        zone, out, bad = self.zone(), [], []
        start = int(dt.datetime.combine(lo, dt.time()).timestamp())
        stop = int(dt.datetime.combine(hi + dt.timedelta(1), dt.time()).timestamp())

        def found(comp, a, b, *_):
            try:
                status = comp.get_first_property(ICalGLib.PropertyKind.STATUS_PROPERTY)
                if not status or status.get_value_as_string() != "CANCELLED":
                    out.append(self.item(comp, a, b, zone, cal))
            except Exception as e:  # raised in here it would vanish without a word
                bad.append(e)
            return True
        utc = lambda t: f'(make-time "{dt.datetime.fromtimestamp(t, dt.timezone.utc):%Y%m%dT%H%M%SZ}")'
        with limit() as c:
            comps = client.get_object_list_as_comps_sync(
                f'(occur-in-time-range? {utc(start)} {utc(stop)} "{zone.get_location() or "UTC"}")', c)[1]
        # Asking for all instances at once misses days of a series that were
        # moved on their own, so each series is asked for by itself.
        series = {p.get_uid() for p in comps if p.has_recurrences() or p.is_instance()}
        with limit() as c:
            for p in comps:
                if p.get_uid() not in series:
                    client.generate_instances_for_object_sync(p.get_icalcomponent(), start, stop, c, found)
            for uid in series:
                client.generate_instances_for_uid_sync(uid, start, stop, c, found)
        if bad:
            trouble.append(f"{cal['name']}: {len(bad)} event{'s' if len(bad) > 1 else ''} could not be read ({bad[0]}).")
        return [e for e in out if e["day"] <= str(hi) and e["end"] >= str(lo)]

    @staticmethod
    def item(comp, a, b, zone, cal):
        moment = lambda t: dt.datetime.fromtimestamp(t.as_timet_with_zone(t.get_timezone() or zone))
        day = lambda t: dt.date(t.get_year(), t.get_month(), t.get_day())
        repeats = ECal.util_component_has_recurrences(comp)
        single = ECal.util_component_is_instance(comp)
        e = {"src": "google", "cal": cal["id"], "where": cal["name"], "uid": comp.get_uid(),
             "rid": comp.get_recurrenceid().as_ical_string() if single else "",
             "text": comp.get_summary() or "(no title)", "start": "", "stop": "",
             "repeat": "repeats" if repeats else "", "locked": ""}
        if a.is_date():
            first = day(a)
            last = max(first, day(b) - dt.timedelta(1))  # Google's last day is the one after
        else:
            s, t = moment(a), moment(b)
            first, last = s.date(), t.date()
            e["start"], e["stop"] = f"{s:%H:%M}", f"{t:%H:%M}" if t > s else ""
            if t - s < dt.timedelta(1):  # a late night belongs to the day it began
                last = first
            elif t.time() == dt.time():
                last -= dt.timedelta(1)
        e["day"], e["end"] = str(first), str(last)
        if not cal["write"]:
            e["locked"] = "This calendar is read-only."
        elif comp.count_properties(ICalGLib.PropertyKind.ATTENDEE_PROPERTY):
            e["locked"] = "This event has guests, so change it in Google Calendar."
        return e

    # ---------- writing. Each returns what was done and how to undo it.
    def writable(self, uid):
        client = self.client(uid)
        if client.is_readonly():
            raise TaskError("That Google calendar is read-only.")
        with limit() as c:  # so times are saved with a zone the calendar knows
            client.add_timezone_sync(self.zone(), c)
        return client

    def fetch(self, client, uid, rid):
        try:
            with limit() as c:
                comp = client.get_object_sync(uid, rid or None, c)[1]
        except TaskError as e:
            if getattr(e, "again", False):
                raise
            raise TaskError("That event was just changed in Google. Try again.") from e
        if comp.count_properties(ICalGLib.PropertyKind.ATTENDEE_PROPERTY):
            raise TaskError("This event has guests, so change it in Google Calendar.")
        return comp

    def put_times(self, comp, e):
        """Set when a component happens, from an Event."""
        for kind in ("DTSTART", "DTEND", "DURATION"):
            k = getattr(ICalGLib.PropertyKind, kind + "_PROPERTY")
            while p := comp.get_first_property(k):
                comp.remove_property(p)
        last = e.last or e.day
        if e.start:
            clock = lambda d, s: dt.datetime.combine(d, dt.time.fromisoformat(s))
            a = clock(e.day, e.start)
            b = clock(last, e.stop) if e.stop else a + dt.timedelta(hours=1)
            if b <= a:
                b += dt.timedelta(1)
            zone = self.zone().get_tzid()
            when = [f";TZID={zone}:{t:%Y%m%dT%H%M%S}" if zone and zone != "UTC" else f":{t:%Y%m%dT%H%M%S}Z" for t in (a, b)]
        else:
            when = [f";VALUE=DATE:{t:%Y%m%d}" for t in (e.day, last + dt.timedelta(1))]
        for name, value in zip(("DTSTART", "DTEND"), when):
            comp.add_property(ICalGLib.Property.new_from_string(name + value))

    @staticmethod
    def rrule(e):
        r = e.repeat
        s = f"FREQ={FREQ[r.unit]};INTERVAL={r.n}"
        if r.days:
            s += ";BYDAY=" + ",".join(CODES[d] for d in r.days)
        if r.until:
            if e.start:  # the end of that day here, said in UTC
                t = dt.datetime.combine(r.until, dt.time(23, 59, 59)).astimezone(dt.timezone.utc)
                s += f";UNTIL={t:%Y%m%dT%H%M%SZ}"
            else:
                s += f";UNTIL={r.until:%Y%m%d}"
        return s

    def create(self, client, comp):
        with limit() as c:
            return client.create_object_sync(comp, ECal.OperationFlags.NONE, c)[1]

    def modify(self, client, comp):
        # THIS on the event itself leaves the days of a series that were changed on their own alone.
        with limit() as c:
            client.modify_object_sync(comp, ECal.ObjModType.THIS, ECal.OperationFlags.NONE, c)

    def remove(self, client, uid, rid, mod):
        with limit() as c:
            client.remove_object_sync(uid, rid, mod, ECal.OperationFlags.NONE, c)

    def add(self, cal, e):
        client = self.writable(cal)
        comp = ICalGLib.Component.new(ICalGLib.ComponentKind.VEVENT_COMPONENT)
        comp.set_summary(e.text)
        self.put_times(comp, e)
        if e.repeat:
            comp.add_property(ICalGLib.Property.new_from_string("RRULE:" + self.rrule(e)))
        uid = self.create(client, comp)
        return f"Added “{e.text}” to Google", lambda: self.remove(self.writable(cal), uid, None, ECal.ObjModType.ALL)

    def change(self, cal, uid, rid, label, how):
        client = self.writable(cal)
        comp = self.fetch(client, uid, rid)
        before = comp.as_ical_string()
        how(comp)
        self.modify(client, comp)
        return label, lambda: self.modify(self.writable(cal), ICalGLib.Component.new_from_string(before))

    def edit(self, ref, was, e):
        """was: the event as it was shown. e: as it should be. Repeating ones only take a new name."""
        if ref["repeat"] and (e.day, e.last, e.start, e.stop) != (was.day, was.last, was.start, was.stop):
            raise TaskError("Change the day or time of a repeating event in Google Calendar.")
        if e == was:
            return "Nothing changed", None

        def how(comp):
            if e.text != was.text:
                comp.set_summary(e.text)
            if (e.day, e.last, e.start, e.stop) != (was.day, was.last, was.start, was.stop):
                self.put_times(comp, e)
        return self.change(ref["cal"], ref["uid"], "" if ref["repeat"] else ref["rid"], f"Changed “{e.text}”", how)

    def move(self, ref, was, days):
        if ref["repeat"]:
            raise TaskError("This event repeats. Change its day in Google Calendar.")
        return self.change(ref["cal"], ref["uid"], ref["rid"], f"Moved “{was.text}”", lambda comp: self.put_times(comp, was.shift(days)))

    def skip(self, ref):
        """Leave out one day of a series."""
        client = self.writable(ref["cal"])
        before = self.fetch(client, ref["uid"], "").as_ical_string()
        self.remove(client, ref["uid"], ref["rid"], ECal.ObjModType.THIS)
        return (f"Skipped “{ref['text']}” that day",
                lambda: self.modify(self.writable(ref["cal"]), ICalGLib.Component.new_from_string(before)))

    def delete(self, ref):
        client = self.writable(ref["cal"])
        self.fetch(client, ref["uid"], "" if ref["repeat"] else ref["rid"])  # still there, and no guests
        if ref["rid"] and not ref["repeat"]:  # one changed day of a series
            self.remove(client, ref["uid"], ref["rid"], ECal.ObjModType.THIS)
            return f"Deleted “{ref['text']}”", None
        with limit() as c:
            parts = client.get_objects_for_uid_sync(ref["uid"], c)[1]
        before = [p.get_icalcomponent().as_ical_string() for p in parts]
        self.remove(client, ref["uid"], None, ECal.ObjModType.ALL)

        def undo():
            """Google will not take the old id back, so it returns under a new one."""
            client, uid = self.writable(ref["cal"]), None
            for part in sorted(before, key=lambda s: "\nRECURRENCE-ID" in s):
                comp = ICalGLib.Component.new_from_string(part)
                comp.set_uid(uid or EDataServer.util_generate_uid())
                if uid:
                    self.modify(client, comp)
                else:
                    uid = self.create(client, comp) or comp.get_uid()
        return f"Deleted “{ref['text']}”", undo
