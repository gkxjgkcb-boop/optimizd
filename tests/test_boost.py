from pathlib import Path

from sifo_game_hub.optimizer.boost import (HIGH_PERFORMANCE_GUID, GameBoost, PowerPlan, list_user_apps)

BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
DUP = "11111111-2222-3333-4444-555555555555"


class Runner:
    def __init__(self, active=BALANCED, plans=None, fail=False):
        self.active, self.fail, self.calls = active, fail, []
        self.plans = plans if plans is not None else {BALANCED: "Balanced"}

    def __call__(self, args):
        self.calls.append(args)
        if self.fail:
            raise OSError("powercfg missing")
        if args == ["/getactivescheme"]:
            return f"Power Scheme GUID: {self.active}  ({self.plans.get(self.active, '?')})\n"
        if args == ["/list"]:
            lines = [f"Power Scheme GUID: {g}  ({n}){' *' if g == self.active else ''}" for g, n in self.plans.items()]
            return "Existing Power Schemes (* Active)\n-----\n" + "\n".join(lines) + "\n"
        if args[0] == "/duplicatescheme":
            self.plans[DUP] = "High performance"
            return f"Power Scheme GUID: {DUP}  (High performance)\n"
        if args[0] == "/changename":
            self.plans[args[1]] = args[2]
            return ""
        if args[0] == "/setactive":
            self.active = args[1]
            return ""
        raise AssertionError(args)


def test_power_plan_parsing_including_localized_output():
    runner = Runner(plans={BALANCED: "Balanced", HIGH_PERFORMANCE_GUID: "High performance"})
    plan = PowerPlan(runner)
    assert plan.active() == (BALANCED, "Balanced")
    assert plan.list_plans() == [(BALANCED, "Balanced", True), (HIGH_PERFORMANCE_GUID, "High performance", False)]
    french = PowerPlan(lambda a: f"GUID du modèle de gestion de l'alimentation : {BALANCED}  (Utilisation normale)")
    assert french.active() == (BALANCED, "Utilisation normale")
    assert PowerPlan(Runner(fail=True)).active() is None


def test_ensure_high_performance_variants():
    runner = Runner(plans={BALANCED: "Balanced", HIGH_PERFORMANCE_GUID: "High performance"})
    assert PowerPlan(runner).ensure_high_performance() is True and runner.active == HIGH_PERFORMANCE_GUID
    assert PowerPlan(runner).ensure_high_performance() is False                       # already active
    runner = Runner()                                                                 # plan missing -> create once
    assert PowerPlan(runner).ensure_high_performance() is True
    assert runner.active == DUP and runner.plans[DUP] == "SIFO Game Boost"
    runner.active = BALANCED                                                          # next time: reuse, no duplicate
    before = sum(1 for c in runner.calls if c[0] == "/duplicatescheme")
    assert PowerPlan(runner).ensure_high_performance() is True and runner.active == DUP
    assert sum(1 for c in runner.calls if c[0] == "/duplicatescheme") == before
    assert PowerPlan(Runner(fail=True)).ensure_high_performance() is False


class Proc:
    def __init__(self, pid, name, exe="", user="me", rss=0, dies=True, error=False):
        self.pid, self.dies, self.error, self.terminated = pid, dies, error, False
        self.info = {"pid": pid, "name": name, "exe": exe, "username": user,
                     "memory_info": type("M", (), {"rss": rss})()}

    def terminate(self):
        if self.error:
            raise FakePsutil.Error("denied")
        self.terminated = True


class FakePsutil:
    class Error(Exception):
        pass
    HIGH_PRIORITY_CLASS = 0x80

    def __init__(self, procs):
        self.procs, self.priorities = procs, {}

    def process_iter(self, attrs=None):
        return iter(self.procs)

    def wait_procs(self, procs, timeout=None):
        return [p for p in procs if p.dies], [p for p in procs if not p.dies]

    def Process(self, pid=None):
        outer = self

        class P:
            def username(self):
                return "me"

            def nice(self, value):
                outer.priorities[pid] = value
        return P()


class FakePower:
    def __init__(self, changed=True):
        self.changed, self.calls = changed, []

    def active(self):
        return (BALANCED, "Balanced")

    def ensure_high_performance(self):
        self.calls.append("high")
        return self.changed

    def set_active(self, guid):
        self.calls.append(("set", guid))
        return True


def boost_with(procs, power=None, spawned=None, windows=True):
    return GameBoost(power or FakePower(), FakePsutil(procs), (spawned.append if spawned is not None else (lambda e: None)), windows)


def test_only_chosen_unprotected_apps_are_closed(tmp_path: Path):
    discord = tmp_path / "Discord.exe"
    discord.write_bytes(b"x")
    procs = [Proc(1, "Discord.exe", str(discord)), Proc(2, "chrome.exe"), Proc(3, "explorer.exe"),
             Proc(4, "Game.exe"), Proc(5, "Stuck.exe", dies=False)]
    boost = boost_with(procs)
    report = boost.apply(10, 4, ["discord.exe", "explorer.exe", "Game.exe", "Stuck.exe"], True)
    assert report.closed == ["discord.exe"] and report.failed == ["stuck.exe"]
    assert procs[0].terminated and procs[4].terminated
    assert not procs[1].terminated                       # not selected
    assert not procs[2].terminated                       # protected, even when "selected"
    assert not procs[3].terminated                       # the game itself
    assert report.plan_changed and report.priority_set and boost._ps.priorities[4] == 0x80


def test_terminate_errors_are_reported_not_raised():
    boost = boost_with([Proc(1, "A.exe", error=True)])
    report = boost.apply(1, None, ["a.exe"], True)
    assert report.failed == ["a.exe"] and report.closed == [] and not report.priority_set


def test_priority_is_windows_only():
    assert boost_with([], windows=False).apply(1, 99, [], True).priority_set is False


def test_restore_resets_plan_and_reopens_apps_once_after_last_game(tmp_path: Path):
    exe = tmp_path / "Discord.exe"
    exe.write_bytes(b"x")
    power, spawned = FakePower(), []
    boost = boost_with([Proc(1, "Discord.exe", str(exe))], power, spawned)
    boost.apply(1, 100, ["discord.exe"], True)
    second = boost.apply(2, 101, ["discord.exe"], True)        # second game: no second round of closing
    assert second.closed == [] and power.calls.count("high") == 1
    assert boost.release(1) is None and boost.active          # still one game running
    report = boost.release(2)
    assert report.restored and report.relaunched == ["Discord.exe"] and spawned == [str(exe)]
    assert ("set", BALANCED) in power.calls and not boost.active
    assert boost.release(2) is None                           # nothing left to restore


def test_apps_are_not_reopened_when_disabled_and_plan_kept_if_unchanged(tmp_path: Path):
    exe = tmp_path / "A.exe"
    exe.write_bytes(b"x")
    power, spawned = FakePower(changed=False), []
    boost = boost_with([Proc(1, "A.exe", str(exe))], power, spawned)
    boost.apply(1, 5, ["a.exe"], restore_apps=False)
    report = boost.restore_all()
    assert report.restored and spawned == [] and report.relaunched == []
    assert ("set", BALANCED) not in power.calls               # we never changed it, so we don't "restore" it
    assert boost.restore_all() is None


def test_list_user_apps_filters_and_aggregates():
    procs = [Proc(10, "Discord.exe", r"C:\Users\me\AppData\Discord.exe", rss=300),
             Proc(11, "Discord.exe", r"C:\Users\me\AppData\Discord.exe", rss=200),
             Proc(12, "chrome.exe", r"C:\Program Files\Chrome\chrome.exe", rss=900),
             Proc(13, "svchost.exe", r"C:\Windows\System32\svchost.exe", rss=999),
             Proc(14, "OtherUser.exe", "", user="someone-else", rss=999),
             Proc(15, "inwindows.exe", r"C:\Windows\SystemApps\x.exe", rss=999),
             Proc(16, "explorer.exe", r"C:\Users\x\explorer.exe", rss=999)]
    apps = list_user_apps(FakePsutil(procs), system_root=r"C:\Windows")
    assert [(a["name"], a["memory"], a["count"]) for a in apps] == [("chrome.exe", 900, 1), ("Discord.exe", 500, 2)]
