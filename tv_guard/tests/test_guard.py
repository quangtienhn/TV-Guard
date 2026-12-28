import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import guard  # noqa: E402

TZ = timezone(timedelta(hours=7), "Asia/Saigon")


def at(day, hh, mm=0):
    # 2026-12-28 is a Monday; 2026-12-26/27 are Sat/Sun.
    return datetime(2026, 12, day, hh, mm, tzinfo=TZ)


def fresh(day=28):
    return dict(guard.DEFAULT_SETTINGS), guard.default_state(at(day, 8).date())


class TestCounting(unittest.TestCase):
    def test_counts_foreground_app(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 60)
        self.assertEqual(st["used_seconds"], 60)

    def test_excluded_app_and_source_not_counted(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "playing", "com.webos.app.browser", "", 60)
        s["excluded_sources"] = ["HDMI 2"]
        guard.tick(s, st, at(28, 10), "playing", "com.webos.app.hdmi2", "HDMI 2", 60)
        self.assertEqual(st["used_seconds"], 0)

    def test_tv_off_not_counted(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "off", "youtube.leanback.v4", "", 60)
        guard.tick(s, st, at(28, 10), "unavailable", "", "", 60)
        self.assertEqual(st["used_seconds"], 0)

    def test_weekday_vs_weekend_limit(self):
        s, st = fresh()
        self.assertEqual(guard.limit_minutes(s, at(28, 10).date()), 60)   # Mon
        self.assertEqual(guard.limit_minutes(s, at(26, 10).date()), 120)  # Sat
        self.assertEqual(guard.limit_minutes(s, at(27, 10).date()), 120)  # Sun


class TestLocking(unittest.TestCase):
    def test_quota_lock_and_enforce(self):
        s, st = fresh()
        st["used_seconds"] = 60 * 60
        actions = guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 5)
        self.assertIn("lock", actions)
        self.assertTrue(st["locked"])
        # Escaping to a counted app while locked triggers enforcement.
        actions = guard.tick(s, st, at(28, 10, 1), "playing", "netflix", "", 5)
        self.assertIn("enforce_lock", actions)
        # Sitting on the lock page (browser) does not.
        actions = guard.tick(s, st, at(28, 10, 2), "playing",
                             "com.webos.app.browser", "", 5)
        self.assertNotIn("enforce_lock", actions)

    def test_manual_lock_enforces_with_quota_remaining(self):
        # Real-user bug: manual lock at 9.2/120 min never enforced, so
        # reopening YouTube escaped for good.
        s, st = fresh()
        st["used_seconds"] = 9.2 * 60
        guard.manual_lock(st)
        actions = guard.tick(s, st, at(28, 10), "playing",
                             "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertIn("enforce_lock", actions)
        self.assertTrue(st["locked"])
        self.assertEqual(st["lock_reason"], "manual")

    def test_manual_lock_enforces_even_excluded_app(self):
        s, st = fresh()
        s["excluded_apps"] = ["com.webos.app.browser", "netflix"]
        s["excluded_sources"] = ["HDMI 2"]
        guard.manual_lock(st)
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix", "", 5)
        self.assertIn("enforce_lock", actions)
        actions = guard.tick(s, st, at(28, 10, 1), "playing",
                             "com.webos.app.hdmi2", "HDMI 2", 5)
        self.assertIn("enforce_lock", actions)

    def test_quota_lock_respects_excluded_app(self):
        s, st = fresh()
        s["excluded_apps"] = ["com.webos.app.browser", "netflix"]
        st["used_seconds"] = 60 * 60
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 5)
        self.assertTrue(st["locked"])
        actions = guard.tick(s, st, at(28, 10, 1), "playing", "netflix", "", 5)
        self.assertNotIn("enforce_lock", actions)

    def test_browser_foreground_never_enforces(self):
        s, st = fresh()
        guard.manual_lock(st)
        actions = guard.tick(s, st, at(28, 10), "playing",
                             "com.webos.app.browser", "", 5)
        self.assertNotIn("enforce_lock", actions)
        # TV off while manual-locked: nothing to pull back.
        actions = guard.tick(s, st, at(28, 10, 1), "off", "", "", 5)
        self.assertNotIn("enforce_lock", actions)

    def test_counting_continues_while_locked_and_escaped(self):
        # Real-user bug: used time froze at 9.2 min while locked.
        s, st = fresh()
        st["used_seconds"] = 9.2 * 60
        guard.manual_lock(st)
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 60)
        self.assertAlmostEqual(st["used_seconds"], 9.2 * 60 + 60)
        # Sitting on the lock page (browser) still counts nothing.
        guard.tick(s, st, at(28, 10, 1), "playing",
                   "com.webos.app.browser", "", 60)
        self.assertAlmostEqual(st["used_seconds"], 9.2 * 60 + 60)

    def test_quota_lock_escape_counts_deeper_negative(self):
        s, st = fresh()
        st["used_seconds"] = 60 * 60
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 0)
        self.assertTrue(st["locked"])
        guard.tick(s, st, at(28, 10, 1), "playing", "youtube.leanback.v4", "", 120)
        self.assertAlmostEqual(
            guard.remaining_minutes(s, st, at(28, 10).date()), -2.0)

    def test_warnings_at_10_and_2(self):
        s, st = fresh()
        st["used_seconds"] = 50 * 60
        self.assertIn("warn10", guard.tick(
            s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 0))
        st["used_seconds"] = 58 * 60
        self.assertIn("warn2", guard.tick(
            s, st, at(28, 10, 1), "playing", "youtube.leanback.v4", "", 0))
        # Not repeated.
        self.assertNotIn("warn2", guard.tick(
            s, st, at(28, 10, 2), "playing", "youtube.leanback.v4", "", 0))

    def test_sleep_window_crossing_midnight(self):
        self.assertTrue(guard.in_sleep_window(at(28, 21, 30), "21:00", "07:00"))
        self.assertTrue(guard.in_sleep_window(at(28, 2, 0), "21:00", "07:00"))
        self.assertFalse(guard.in_sleep_window(at(28, 12, 0), "21:00", "07:00"))
        self.assertFalse(guard.in_sleep_window(at(28, 7, 0), "21:00", "07:00"))

    def test_sleep_locks_and_morning_unlocks(self):
        s, st = fresh()
        actions = guard.tick(s, st, at(28, 21, 30), "playing", "netflix", "", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "sleep")
        actions = guard.tick(s, st, at(29, 8), "playing", "netflix", "", 5)
        self.assertIn("unlock", actions)

    def test_no_lock_launch_when_tv_off(self):
        s, st = fresh()
        actions = guard.tick(s, st, at(28, 22), "off", "", "", 5)
        self.assertNotIn("lock", actions)
        self.assertFalse(st["locked"])

    def test_bonus_unlocks_quota(self):
        s, st = fresh()
        st["used_seconds"] = 60 * 60
        guard.tick(s, st, at(28, 10), "playing", "netflix", "", 5)
        self.assertTrue(st["locked"])
        guard.add_bonus(st, 15)
        self.assertFalse(st["locked"])
        self.assertAlmostEqual(
            guard.remaining_minutes(s, st, at(28, 10).date()), 15 - 5 / 60)

    def test_parent_mode_no_count_no_lock(self):
        s, st = fresh()
        st["used_seconds"] = 60 * 60
        guard.start_parent_mode(st, at(28, 22).timestamp(), 2.0)
        actions = guard.tick(s, st, at(28, 22, 30), "playing", "netflix", "", 300)
        self.assertEqual(actions, [])
        self.assertEqual(st["used_seconds"], 60 * 60)
        self.assertFalse(st["locked"])

    def test_disabled_unlocks_and_stops_counting(self):
        s, st = fresh()
        guard.manual_lock(st)
        s["enabled"] = False
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix", "", 60)
        self.assertIn("unlock", actions)
        self.assertEqual(st["used_seconds"], 0)

    def test_daily_rollover_resets(self):
        s, st = fresh()
        st["used_seconds"] = 3600
        st["bonus_minutes"] = 15
        guard.manual_lock(st)
        st["lock_reason"] = "quota"
        guard.tick(s, st, at(29, 8), "off", "", "", 0)
        self.assertEqual(st["used_seconds"], 0)
        self.assertEqual(st["bonus_minutes"], 0)
        self.assertFalse(st["locked"])


class TestPinAndSessions(unittest.TestCase):
    def test_pin_hash_and_verify(self):
        stored = guard.hash_pin("1234")
        self.assertNotIn("1234", stored["hash"])
        self.assertTrue(guard.verify_pin("1234", stored))
        self.assertFalse(guard.verify_pin("9999", stored))
        self.assertFalse(guard.verify_pin("1234", None))

    def test_pin_lockout_after_3_wrong(self):
        _, st = fresh()
        st["pin"] = guard.hash_pin("1234")
        now = 1_000_000.0
        self.assertEqual(guard.check_pin(st, "0000", now), "wrong")
        self.assertEqual(guard.check_pin(st, "0000", now), "wrong")
        self.assertEqual(guard.check_pin(st, "0000", now), "locked_out")
        # Even the correct PIN is refused during lockout.
        self.assertEqual(guard.check_pin(st, "1234", now + 60), "locked_out")
        self.assertEqual(
            guard.check_pin(st, "1234", now + guard.PIN_LOCKOUT_SECONDS + 1), "ok")

    def test_pin_not_set(self):
        _, st = fresh()
        self.assertEqual(guard.check_pin(st, "1234", 0), "not_set")

    def test_session_idle_expiry(self):
        sessions = guard.Sessions(idle_seconds=600)
        token = sessions.create(now_epoch=1000)
        self.assertTrue(sessions.valid(token, now_epoch=1500))
        # Touching at 1500 extends the idle window.
        self.assertTrue(sessions.valid(token, now_epoch=2000))
        self.assertFalse(sessions.valid(token, now_epoch=2700))
        self.assertFalse(sessions.valid("bogus", now_epoch=1000))
        self.assertFalse(sessions.valid(None, now_epoch=1000))



class TestUiRelativeApiPaths(unittest.TestCase):
    """Regression: absolute "/api/..." fetch paths break under the HA
    ingress prefix (/api/hassio_ingress/<token>/), hitting HA Core instead
    of the add-on and making the panel show the PIN pad with no way to
    set the first PIN. API paths in ui.html must stay relative."""

    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html").read_text(
            encoding="utf-8")

    def test_no_absolute_fetch_or_api_paths(self):
        self.assertNotIn('fetch("/', self.ui)
        self.assertNotIn("fetch('/", self.ui)
        self.assertNotIn('api("/', self.ui)
        self.assertNotIn("api('/", self.ui)

    def test_relative_api_paths_present(self):
        for path in ('api("api/status")', 'api("api/pin"', 'api("api/action"'):
            self.assertIn(path, self.ui)

    def test_lock_page_detection_tolerates_prefix(self):
        self.assertIn('location.pathname.endsWith("/lock")', self.ui)
        self.assertNotIn('location.pathname === "/lock"', self.ui)

    def test_pin_pad_hidden_until_pin_set(self):
        self.assertIn("const pinScreen = !data.authed && data.pin_set;",
                      self.ui)
        self.assertIn('show("lock-screen", pinScreen);', self.ui)

    def test_pin_pad_shown_immediately_on_lock_page(self):
        # No "parent unlock" button to press before the PIN pad appears.
        self.assertNotIn("btn-show-pin", self.ui)
        self.assertNotIn("pinPadOpen", self.ui)
        self.assertIn('show("pin-view", pinScreen);', self.ui)

    def test_panel_pin_card_is_reset_only(self):
        self.assertIn("Đặt lại PIN khi quên", self.ui)
        self.assertIn('$("pin-current-label").classList.toggle("hidden", !!data.ingress)',
                      self.ui)

    def test_lock_reason_shown_in_status(self):
        self.assertIn("khóa thủ công", self.ui)
        self.assertIn("Phụ huynh đã khóa TV", self.ui)

    def test_compact_panel_only_under_ingress(self):
        # HA panel gets compact type; TV page keeps large type.
        self.assertIn('classList.toggle("compact", !!data.ingress)', self.ui)
        self.assertIn("body.compact { --btn-h:46px; --fs:15.5px;", self.ui)

    def test_lock_screen_fits_one_screen_with_bg_image(self):
        # v0.5.0: drawn gradient/decor by default, custom photo cover.
        self.assertIn("body.lock-layout { height:100vh; overflow:hidden;",
                      self.ui)
        self.assertIn("background-size:cover;", self.ui)
        self.assertIn('id="lock-decor"', self.ui)
        self.assertNotIn("lock-bg.svg", self.ui)

    def test_lock_message_setting_in_form(self):
        self.assertIn('id="set-lock-message"', self.ui)
        self.assertIn('lock_message: $("set-lock-message").value.trim()', self.ui)
        self.assertIn(
            '$("set-lock-message").value = data.settings.lock_message || "";',
            self.ui)


class TestLockScreen(unittest.TestCase):
    def test_default_message_per_reason(self):
        s, _ = fresh()
        self.assertIn("hết giờ", guard.lock_message_text(s, "quota"))
        self.assertIn("đi ngủ", guard.lock_message_text(s, "sleep"))
        self.assertIn("khóa TV", guard.lock_message_text(s, "manual"))
        # Unknown/empty reason falls back to quota text.
        self.assertEqual(guard.lock_message_text(s, ""),
                         guard.lock_message_text(s, "quota"))

    def test_custom_message_wins(self):
        s, _ = fresh()
        s["lock_message"] = "Nghỉ mắt đi con, mai xem tiếp!"
        self.assertEqual(guard.lock_message_text(s, "sleep"),
                         "Nghỉ mắt đi con, mai xem tiếp!")
        s["lock_message"] = "   "
        self.assertIn("đi ngủ", guard.lock_message_text(s, "sleep"))

    def test_lock_message_in_default_settings(self):
        self.assertEqual(guard.DEFAULT_SETTINGS["lock_message"], "")

    def test_svg_contains_message_per_reason(self):
        s, _ = fresh()
        for reason in ("quota", "sleep", "manual"):
            svg = guard.render_lock_svg(s, reason)
            self.assertIn('viewBox="0 0 1920 1080"', svg)
            self.assertIn(guard.LOCK_MESSAGES[reason].split()[0], svg)

    def test_svg_escapes_custom_message(self):
        s, _ = fresh()
        s["lock_message"] = '<script>alert("x")</script> & <b>hi</b>'
        svg = guard.render_lock_svg(s, "quota")
        self.assertNotIn("<script>", svg)
        self.assertNotIn("<b>hi</b>", svg)
        self.assertIn("&lt;script&gt;", svg)
        self.assertIn("&amp;", svg)

    def test_svg_wraps_long_message(self):
        s, _ = fresh()
        s["lock_message"] = ("Hôm nay con đã xem đủ rồi, tắt TV đi học bài "
                             "rồi mai bố cho xem tiếp nhé con yêu")
        svg = guard.render_lock_svg(s, "quota")
        self.assertGreaterEqual(svg.count("<tspan"), 2)
        self.assertLessEqual(svg.count("<tspan"), 3)

    def test_lock_url_cache_busted(self):
        url = guard.build_lock_url("192.168.1.105", 8766, 1_700_000_000)
        self.assertEqual(
            url,
            f"http://192.168.1.105:8766/lock?v={guard.VERSION}&t=1700000000")
        # Different launch time -> different URL (no stale cached page).
        self.assertNotEqual(
            url, guard.build_lock_url("192.168.1.105", 8766, 1_700_000_005))
        self.assertEqual(guard.build_lock_url("", 8766, 0), "")
        self.assertEqual(guard.build_lock_url("  ", 8766, 0), "")


if __name__ == "__main__":
    unittest.main()


class TestResolveHostPort(unittest.TestCase):
    def test_supervisor_mapping(self):
        payload = {"result": "ok", "data": {"network": {"8765/tcp": 8766}}}
        self.assertEqual(guard.resolve_host_port(0, payload), (8766, "supervisor"))

    def test_option_wins_over_supervisor(self):
        payload = {"result": "ok", "data": {"network": {"8765/tcp": 8766}}}
        self.assertEqual(guard.resolve_host_port(9000, payload), (9000, "option"))

    def test_fallback_when_no_supervisor(self):
        self.assertEqual(guard.resolve_host_port(0, None), (8765, "fallback"))
        self.assertEqual(guard.resolve_host_port(
            0, {"data": {"network": {"8765/tcp": None}}}), (8765, "fallback"))
        self.assertEqual(guard.resolve_host_port(0, {"data": {}}),
                         (8765, "fallback"))


class TestReturnToLastApp(unittest.TestCase):
    def test_last_app_tracked_and_browser_does_not_overwrite(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4",
                   "YouTube AdFree", 5)
        self.assertEqual(st["last_app"], "youtube.leanback.v4")
        # Lock page (browser) must not replace the return target.
        guard.tick(s, st, at(28, 10, 1), "playing",
                   "com.webos.app.browser", "", 5)
        self.assertEqual(st["last_app"], "youtube.leanback.v4")
        self.assertEqual(guard.return_target(st),
                         ("app", "youtube.leanback.v4"))

    def test_hdmi_source_is_return_target(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "playing", "com.webos.app.hdmi2",
                   "HDMI 2", 5)
        self.assertEqual(guard.return_target(st), ("source", "HDMI 2"))

    def test_no_last_app_returns_none(self):
        _, st = fresh()
        self.assertIsNone(guard.return_target(st))
        st["last_app"] = "com.webos.app.browser"
        self.assertIsNone(guard.return_target(st))

    def test_bonus_unlocks_quota_lock_for_return(self):
        # Server returns to last app only when bonus lifts an actual lock.
        s, st = fresh()
        st["used_seconds"] = 60 * 60
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 5)
        self.assertTrue(st["locked"])
        guard.add_bonus(st, 15)
        self.assertFalse(st["locked"])
        self.assertEqual(guard.return_target(st),
                         ("app", "youtube.leanback.v4"))

    def test_bonus_while_not_locked_just_adds_minutes(self):
        s, st = fresh()
        guard.add_bonus(st, 15)
        self.assertFalse(st["locked"])
        self.assertEqual(st["bonus_minutes"], 15)


class TestRemotePinEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html").read_text(
            encoding="utf-8")
        root = Path(__file__).resolve().parents[2]
        cls.config = (root / "tv_guard" / "config.yaml").read_text(encoding="utf-8")
        cls.server = (root / "tv_guard" / "app" / "server.py").read_text(
            encoding="utf-8")

    def test_digit_keys_all_forms(self):
        self.assertIn("/^[0-9]$/.test(ev.key", self.ui)
        self.assertIn("code >= 48 && code <= 57", self.ui)
        self.assertIn("code >= 96 && code <= 105", self.ui)
        self.assertIn("ev.keyCode || ev.which", self.ui)

    def test_ok_submits_and_back_erases(self):
        self.assertIn('ev.key === "Enter" || code === 13', self.ui)
        self.assertIn("code === 461", self.ui)  # webOS remote Back
        self.assertIn("code === 8", self.ui)    # Backspace
        self.assertIn("backspacePin()", self.ui)

    def test_on_screen_pad_visible_on_lock_screen(self):
        # v0.2.0: pad is shown immediately, no "show keyboard" step.
        # Real-TV evidence v0.1.5-v0.1.9: webOS browser sends no remote
        # key to the page before the first pointer click, so the flow
        # is one aim-free click anywhere, then remote digits.
        self.assertIn("#pin-pad { display:grid;", self.ui)
        self.assertNotIn("btn-show-pad", self.ui)
        self.assertNotIn("show-pad", self.ui)
        self.assertIn(
            "bấm OK chuột bay một lần rồi nhập PIN", self.ui)
        # Whole lock screen is the click target: capture-phase pointer
        # handlers + preventDefault so focus sticks in the PIN field.
        self.assertIn(
            'document.addEventListener("pointerdown", '
            "activatePinFromPointer, true)", self.ui)
        self.assertIn(
            'document.addEventListener("mousedown", '
            "activatePinFromPointer, true)", self.ui)
        self.assertIn(
            'document.addEventListener("click", '
            "activatePinFromPointer, true)", self.ui)
        self.assertIn("ev.preventDefault();\n  focusPinInput();", self.ui)

    def test_launch_mode_default_is_full(self):
        self.assertIn("launch_mode: full", self.config)
        self.assertIn('"launch_mode": "full"', self.server)
        self.assertIn("list(full|launcher_open|launcher_launch)", self.config)

    def test_launch_commands_full_sequence(self):
        url = "http://192.168.1.105:8766/lock?v=0.1.9&t=1"
        cmds = guard.launch_commands("full", url)
        # Proven navigation first, then fullMode launch at the same URL.
        self.assertEqual(cmds[0], ("system.launcher/open", {"target": url}))
        self.assertEqual(cmds[1][0], "system.launcher/launch")
        self.assertEqual(cmds[1][1]["id"], "com.webos.app.browser")
        self.assertEqual(cmds[1][1]["params"],
                         {"target": url, "fullMode": True})

    def test_launch_commands_fallbacks(self):
        url = "http://h/lock"
        self.assertEqual(guard.launch_commands("launcher_open", url),
                         [("system.launcher/open", {"target": url})])
        launch = guard.launch_commands("launcher_launch", url)
        self.assertEqual(len(launch), 1)
        self.assertEqual(launch[0][1]["params"],
                         {"target": url, "fullMode": True})
        # Unknown mode falls back to the safest sequence, never nothing.
        self.assertEqual(guard.launch_commands("bogus", url),
                         guard.launch_commands("full", url))
        self.assertIn("guard.launch_commands", self.server)

    def test_spatial_navigation_wiring(self):
        self.assertIn("function spatialPick(rects, current, dir)", self.ui)
        self.assertIn("function moveFocus(dir)", self.ui)
        self.assertIn('querySelectorAll("button, input, select")', self.ui)
        self.assertIn("scrollIntoView", self.ui)
        # Left/Right inside a typing field keep native caret behaviour.
        self.assertIn('arrowDir === "left" || arrowDir === "right"', self.ui)
        # OK on a focused button clicks it (pad digits navigable).
        self.assertIn('["BUTTON", "SELECT"].includes(', self.ui)

    def test_spatial_pick_geometry(self):
        # Run the pure JS function under node: a bonus row, then a row
        # below it. Down from the last bonus button (+45) reaches the
        # row below; at every edge focus STOPS (v0.2.0, no wrap-around:
        # pressing further returns -1 and moveFocus stays put).
        import json as _json, re, shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        fn = re.search(r"function spatialPick.*?\n}\n", self.ui, re.S).group(0)
        rects = ([{"left": i * 110, "top": 0, "width": 100, "height": 50}
                  for i in range(6)] +
                 [{"left": i * 160, "top": 80, "width": 150, "height": 50}
                  for i in range(3)])
        script = fn + f"""
const r = {_json.dumps(rects)};
const out = [spatialPick(r, 5, "down"), spatialPick(r, 5, "right"),
             spatialPick(r, 0, "left"), spatialPick(r, 8, "down"),
             spatialPick(r, 6, "up"), spatialPick(r, 2, "right"),
             spatialPick(r, 6, "left"), spatialPick(r, 8, "right"),
             spatialPick(r, 0, "up"), spatialPick(r, 7, "down")];
console.log(JSON.stringify(out));"""
        got = _json.loads(subprocess.run(
            [node, "-e", script], capture_output=True, text=True,
            check=True).stdout)
        self.assertIn(got[0], (6, 7, 8))   # +45 down -> row below
        self.assertEqual(got[1], -1)       # +45 right: edge, stop
        self.assertEqual(got[2], -1)       # first left: edge, stop
        self.assertEqual(got[3], -1)       # bottom row down: stop
        self.assertIn(got[4], (0, 1, 2))   # row below up -> bonus row
        self.assertEqual(got[5], 3)        # right along the row
        self.assertEqual(got[6], -1)       # row-below first left: stop
        self.assertEqual(got[7], -1)       # row-below last right: stop
        self.assertEqual(got[8], -1)       # top row up: stop
        self.assertEqual(got[9], -1)       # bottom row down again: stop
        # moveFocus honours -1 by staying put, never wrapping.
        self.assertIn("if (next < 0) return;", self.ui)

    def test_bonus_return_wiring_in_server(self):
        self.assertIn("def return_to_last_app", self.server)
        self.assertIn('"is_volume_muted": False', self.server)
        self.assertIn('action in ("bonus", "bonus15", "parent2h", "unlock", "reset_day")',
                      self.server)
        self.assertIn("was_locked and not st.get(\"locked\")", self.server)


class TestSessionRevokedOnLock(unittest.TestCase):
    def test_revoke_all_kills_every_session(self):
        sessions = guard.Sessions()
        t1 = sessions.create(1000.0)
        t2 = sessions.create(1000.0)
        self.assertTrue(sessions.valid(t1, 1001.0))
        sessions.revoke_all()
        self.assertFalse(sessions.valid(t1, 1002.0))
        self.assertFalse(sessions.valid(t2, 1002.0))

    def test_idle_expiry_without_touch(self):
        # Status polls check with touch=False, so an open background tab
        # cannot keep the session alive forever.
        sessions = guard.Sessions(idle_seconds=300)
        token = sessions.create(1000.0)
        self.assertTrue(sessions.valid(token, 1200.0, touch=False))
        self.assertFalse(sessions.valid(token, 1301.0, touch=False))

    def test_lock_paths_revoke_sessions_in_server(self):
        root = Path(__file__).resolve().parents[2]
        server = (root / "tv_guard" / "app" / "server.py").read_text(
            encoding="utf-8")
        # New lock (tick), escape enforcement and manual lock all revoke.
        self.assertGreaterEqual(server.count("SESSIONS.revoke_all()"), 3)
        self.assertIn("def is_authed(handler: BaseHTTPRequestHandler, "
                      "touch: bool = False)", server)


class TestSessionLimit(unittest.TestCase):
    def session_settings(self):
        s, st = fresh()  # Monday
        s["weekday_limit_minutes"] = 120
        s["session_limit_weekday"] = 30
        s["session_limit_weekend"] = 45
        s["session_gap_minutes"] = 5
        return s, st

    def test_session_limit_locks_with_session_reason(self):
        s, st = self.session_settings()
        actions = guard.tick(s, st, at(28, 10), "playing",
                             "youtube.leanback.v4", "", 30 * 60)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "session")
        self.assertIn("lần này", guard.lock_message_text(s, "session"))
        # Daily still has time; the session is the binding limit.
        self.assertAlmostEqual(
            guard.remaining_minutes(s, st, at(28, 10).date()), 90)
        self.assertAlmostEqual(
            guard.effective_remaining_minutes(s, st, at(28, 10).date()), 0)

    def test_session_disabled_by_default(self):
        s, st = fresh()
        self.assertEqual(s["session_limit_weekday"], 0)
        self.assertIsNone(guard.session_remaining_minutes(s, st, at(28, 10).date()))
        guard.tick(s, st, at(28, 10), "playing", "netflix", "", 30 * 60)
        self.assertFalse(st["locked"])  # daily 60 not reached

    def test_weekend_session_limit(self):
        s, _ = self.session_settings()
        self.assertEqual(guard.session_limit_minutes(s, at(28, 10).date()), 30)
        self.assertEqual(guard.session_limit_minutes(s, at(26, 10).date()), 45)
        self.assertEqual(guard.session_limit_minutes(s, at(27, 10).date()), 45)

    def test_break_resets_session_daily_accumulates(self):
        s, st = self.session_settings()
        # Session 1: 20 of 30 minutes, then TV off.
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 20 * 60)
        guard.tick(s, st, at(28, 10, 1), "off", "", "", 0)
        # Session 2 after a 9-minute break: full fresh 30 available,
        # daily keeps accumulating (20 + 10 = 30 of 120).
        guard.tick(s, st, at(28, 10, 10), "playing",
                   "youtube.leanback.v4", "", 10 * 60)
        self.assertEqual(st["session_used_seconds"], 10 * 60)
        self.assertEqual(st["used_seconds"], 30 * 60)
        self.assertFalse(st["locked"])

    def test_short_break_keeps_session(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 20 * 60)
        # 3-minute break (app switch / ads): session continues.
        guard.tick(s, st, at(28, 10, 2), "playing",
                   "com.webos.app.browser", "", 0)
        guard.tick(s, st, at(28, 10, 3), "playing",
                   "youtube.leanback.v4", "", 60)
        self.assertEqual(st["session_used_seconds"], 21 * 60)

    def test_quick_tv_off_on_does_not_reset_session(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 29 * 60)
        guard.tick(s, st, at(28, 10, 1), "off", "", "", 0)
        # Back on 2 minutes later: same session, locks at 30 total.
        actions = guard.tick(s, st, at(28, 10, 2), "playing",
                             "youtube.leanback.v4", "", 60)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "session")

    def test_session_lock_clears_after_real_break(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 30 * 60)
        self.assertTrue(st["locked"])
        # Sitting on the lock page past the gap = a real break: session
        # resets and the session lock lifts (daily still has time).
        actions = guard.tick(s, st, at(28, 10, 6), "playing",
                             "com.webos.app.browser", "", 0)
        self.assertIn("unlock", actions)
        self.assertEqual(st["session_used_seconds"], 0)
        self.assertEqual(st["used_seconds"], 30 * 60)

    def test_bonus_unlocks_session_lock(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4", "", 30 * 60)
        self.assertTrue(st["locked"])
        guard.add_bonus(st, 10, s, at(28, 10).date())
        self.assertFalse(st["locked"])
        self.assertAlmostEqual(
            guard.session_remaining_minutes(s, st, at(28, 10).date()), 10)

    def test_unlock_after_session_expiry_starts_fresh_session(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing",
                   "youtube.leanback.v4", "", 30 * 60)
        self.assertTrue(st["locked"])
        self.assertEqual(st["lock_reason"], "session")
        # PIN + Unlock: fresh session, daily keeps accumulating.
        reset = guard.manual_unlock(st, s, at(28, 10).date(),
                                    at(28, 10).timestamp())
        self.assertTrue(reset)
        self.assertFalse(st["locked"])
        self.assertEqual(st["session_used_seconds"], 0)
        self.assertEqual(st["used_seconds"], 30 * 60)
        # Next ticks count into the new session, no immediate re-lock.
        actions = guard.tick(s, st, at(28, 10, 1), "playing",
                             "youtube.leanback.v4", "", 10 * 60)
        self.assertNotIn("lock", actions)
        self.assertFalse(st["locked"])
        self.assertEqual(st["session_used_seconds"], 10 * 60)
        self.assertEqual(st["used_seconds"], 40 * 60)

    def test_unlock_with_daily_exhausted_relocks_as_quota(self):
        s, st = self.session_settings()
        s["weekday_limit_minutes"] = 60
        st["used_seconds"] = 75 * 60
        st["session_used_seconds"] = 30 * 60
        guard.tick(s, st, at(28, 10), "playing", "netflix", "", 0)
        self.assertEqual(st["lock_reason"], "quota")
        reset = guard.manual_unlock(st, s, at(28, 10).date(),
                                    at(28, 10).timestamp())
        self.assertTrue(reset)  # session still resets...
        self.assertEqual(st["session_used_seconds"], 0)
        # ...but the daily limit is untouched: re-locks as quota.
        actions = guard.tick(s, st, at(28, 10, 1), "playing",
                             "netflix", "", 60)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")

    def test_unlock_before_session_expiry_keeps_session(self):
        s, st = self.session_settings()
        guard.tick(s, st, at(28, 10), "playing",
                   "youtube.leanback.v4", "", 10 * 60)
        guard.manual_lock(st)
        reset = guard.manual_unlock(st, s, at(28, 10).date(),
                                    at(28, 10).timestamp())
        self.assertFalse(reset)
        self.assertFalse(st["locked"])
        self.assertEqual(st["session_used_seconds"], 10 * 60)

    def test_bonus_must_cover_both_limits_to_unlock(self):
        s, st = self.session_settings()
        s["weekday_limit_minutes"] = 60
        st["used_seconds"] = 75 * 60          # daily 15 over
        st["session_used_seconds"] = 30 * 60  # session exactly full
        guard.tick(s, st, at(28, 10), "playing", "netflix", "", 0)
        self.assertEqual(st["lock_reason"], "quota")
        guard.add_bonus(st, 10, s, at(28, 10).date())
        self.assertTrue(st["locked"])  # daily still exhausted
        guard.add_bonus(st, 10, s, at(28, 10).date())
        self.assertFalse(st["locked"])  # both have time again

    def test_warnings_follow_tighter_limit(self):
        s, st = self.session_settings()
        st["session_used_seconds"] = 20 * 60  # 10 left in session, 120 daily
        st["session_last_counted_epoch"] = at(28, 10).timestamp()
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix", "", 0)
        self.assertIn("warn10", actions)

    def test_old_state_without_session_fields_migrates(self):
        s, st = self.session_settings()
        del st["session_used_seconds"], st["session_last_counted_epoch"]
        st["used_seconds"] = 600
        guard.tick(s, st, at(28, 10), "playing", "netflix", "", 60)
        self.assertEqual(st["used_seconds"], 660)
        self.assertEqual(st["session_used_seconds"], 60)


class TestBonusOptions(unittest.TestCase):
    def test_parse_string_and_list(self):
        self.assertEqual(guard.parse_bonus_options("10, 15,20, 30,45"),
                         [10, 15, 20, 30, 45])
        self.assertEqual(guard.parse_bonus_options([45, 10, 10, 15]),
                         [10, 15, 45])
        self.assertEqual(guard.DEFAULT_SETTINGS["bonus_options"],
                         [10, 15, 20, 30, 45])

    def test_parse_rejects_garbage(self):
        for bad in ("", "abc", "10, x", [0], [241], list(range(1, 10)), None, 15):
            with self.assertRaises(ValueError, msg=repr(bad)):
                guard.parse_bonus_options(bad)

    def test_validate_settings_patch(self):
        cleaned = guard.validate_settings_patch({
            "session_limit_weekday": 30, "session_gap_minutes": 5,
            "bonus_options": "5, 10", "unknown_key": 1})
        self.assertEqual(cleaned["session_limit_weekday"], 30)
        self.assertEqual(cleaned["bonus_options"], [5, 10])
        self.assertNotIn("unknown_key", cleaned)
        for bad in ({"bonus_options": "x"}, {"session_gap_minutes": 0},
                    {"session_gap_minutes": 61},
                    {"session_limit_weekday": -1},
                    {"weekday_limit_minutes": "abc"},
                    {"sleep_start": "25:00"}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                guard.validate_settings_patch(bad)

    def test_bonus_action_wiring_in_server_and_ui(self):
        root = Path(__file__).resolve().parents[2]
        server = (root / "tv_guard" / "app" / "server.py").read_text(
            encoding="utf-8")
        ui = (root / "tv_guard" / "app" / "ui.html").read_text(encoding="utf-8")
        self.assertIn('action in ("bonus", "bonus15")', server)
        self.assertIn("minutes not in options", server)
        self.assertIn("validate_settings_patch", server)
        self.assertIn('id="bonus-buttons"', ui)
        self.assertIn('action("bonus", {minutes})', ui)
        self.assertIn('id="set-bonus-options"', ui)
        self.assertIn('bonus_options: $("set-bonus-options").value', ui)


class TestPinInputFocus(unittest.TestCase):
    """v0.4.0: the PIN entry must NOT be an <input> — a focused input
    makes webOS pop its virtual keyboard over the lock screen (real-TV
    report after v0.3.2). PIN shows as dots on a tabindex=-1 div;
    digits arrive via the page keydown handler after the activation
    click. Focus/refocus behaviour from v0.1.7 stays."""

    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html").read_text(
            encoding="utf-8")

    def test_pin_is_dots_div_not_input(self):
        self.assertIn('<div id="pin-display" tabindex="-1"', self.ui)
        self.assertNotIn('id="pin-input"', self.ui)
        self.assertNotIn('id="pin-capture"', self.ui)
        self.assertIn("#pin-display { font-size:34px;", self.ui)
        self.assertIn('"●".repeat(pin.length) + "○".repeat(slots - pin.length)',
                      self.ui)

    def test_focused_when_pin_screen_appears_and_refocused(self):
        self.assertIn("function focusPinInput()", self.ui)
        self.assertIn("if (pinVisibleNow && (!wasPinVisible", self.ui)
        # Periodic refocus only when focus is nowhere (never steals
        # focus from settings/buttons).
        self.assertIn("document.activeElement === document.body", self.ui)
        self.assertIn("}, 1000);", self.ui)

    def test_click_anywhere_focuses_display_div(self):
        self.assertIn('document.addEventListener("click"', self.ui)
        self.assertIn('const el = $("pin-display");', self.ui)
        self.assertIn("}, true);  // capture phase", self.ui)
        # Keydown digit path stays capture-phase; no input sync left.
        self.assertIn("pressDigit(digit);", self.ui)

    def test_session_status_line_and_settings_fields(self):
        self.assertIn('id="stat-session"', self.ui)
        self.assertIn('$("stat-used").textContent = `${data.used_minutes} phút`;', self.ui)
        self.assertIn('id="stat-remaining"', self.ui)
        self.assertIn('id="set-session-weekday"', self.ui)
        self.assertIn('id="set-session-weekend"', self.ui)
        self.assertIn('id="set-session-gap"', self.ui)
        self.assertIn("hết giờ phiên này", self.ui)


class TestCountMode(unittest.TestCase):
    def test_all_mode_counts_everything_except_excluded(self):
        s, st = fresh()
        self.assertEqual(s["count_mode"], "all")
        guard.tick(s, st, at(28, 10), "playing", "netflix", "Netflix", 60)
        guard.tick(s, st, at(28, 10), "playing", "com.webos.app.browser", "", 60)
        self.assertEqual(st["used_seconds"], 60)

    def test_selected_mode_only_ticked_apps_count(self):
        s, st = fresh()
        s["count_mode"] = "selected"
        s["counted_apps"] = ["youtube.leanback.v4"]
        guard.tick(s, st, at(28, 10), "playing", "netflix", "Netflix", 60)
        self.assertEqual(st["used_seconds"], 0)  # free viewing
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4",
                   "YouTube", 60)
        self.assertEqual(st["used_seconds"], 60)

    def test_selected_mode_source_and_exclusion_wins(self):
        s, st = fresh()
        s["count_mode"] = "selected"
        s["counted_sources"] = ["HDMI 1"]
        s["counted_apps"] = ["youtube.leanback.v4"]
        s["excluded_apps"] = ["youtube.leanback.v4"]
        self.assertTrue(guard.is_counted(s, "playing", "hdmi", "HDMI 1"))
        self.assertFalse(guard.is_counted(
            s, "playing", "youtube.leanback.v4", "YouTube"))

    def test_selected_mode_unticked_app_not_pulled_back(self):
        # v0.7.2: quota gone but an unticked app is free viewing — the
        # lock must not even engage there. It engages on the ticked
        # app, then does not enforce back on the unticked one.
        s, st = fresh()
        s["count_mode"] = "selected"
        s["counted_apps"] = ["youtube.leanback.v4"]
        st["used_seconds"] = 999 * 60
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix",
                             "Netflix", 5)
        self.assertNotIn("lock", actions)
        self.assertFalse(st["locked"])
        actions = guard.tick(s, st, at(28, 10, 1), "playing",
                             "youtube.leanback.v4", "YouTube", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")
        actions = guard.tick(s, st, at(28, 10, 2), "playing", "netflix",
                             "Netflix", 5)
        self.assertNotIn("enforce_lock", actions)  # unticked = free
        self.assertTrue(st["locked"])  # engaged lock does not auto-lift
        actions = guard.tick(s, st, at(28, 10, 3), "playing",
                             "youtube.leanback.v4", "YouTube", 5)
        self.assertIn("enforce_lock", actions)

    def test_manual_lock_still_locks_everything(self):
        s, st = fresh()
        s["count_mode"] = "selected"
        guard.manual_lock(st)
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix",
                             "Netflix", 5)
        self.assertIn("enforce_lock", actions)

    def test_seen_apps_recorded_capped_and_browser_skipped(self):
        s, st = fresh()
        guard.tick(s, st, at(28, 10), "playing", "youtube.leanback.v4",
                   "YouTube AdFree", 5)
        guard.tick(s, st, at(28, 10), "playing", "com.webos.app.browser",
                   "", 5)
        guard.tick(s, st, at(28, 10), "playing", "", "HDMI 2", 5)
        self.assertIn("youtube.leanback.v4", st["seen_apps"])
        self.assertEqual(
            st["seen_apps"]["youtube.leanback.v4"]["source"], "YouTube AdFree")
        self.assertNotIn("com.webos.app.browser", st["seen_apps"])
        self.assertIn("source:HDMI 2", st["seen_apps"])
        for i in range(40):
            guard.record_seen(st, f"app{i}", "", 1000.0 + i)
        self.assertLessEqual(len(st["seen_apps"]), guard.SEEN_APPS_CAP)

    def test_old_state_without_seen_apps_migrates(self):
        s, st = fresh()
        del st["seen_apps"]
        guard.tick(s, st, at(28, 10), "playing", "netflix", "Netflix", 5)
        self.assertIn("netflix", st["seen_apps"])

    def test_validate_count_mode_patch(self):
        cleaned = guard.validate_settings_patch(
            {"count_mode": "selected",
             "counted_apps": ["a", "a", " b "],
             "counted_sources": ["HDMI 1"]})
        self.assertEqual(cleaned["count_mode"], "selected")
        self.assertEqual(cleaned["counted_apps"], ["a", "b"])
        with self.assertRaises(ValueError):
            guard.validate_settings_patch({"count_mode": "sometimes"})


class TestQuotaLockCountedAppOnly072(unittest.TestCase):
    """v0.7.2: quota/session locks engage only on a counted app.

    Mirrors the real install: selected mode, only YouTube AdFree
    ticked, weekday daily 90 / session 30 / gap 3, TiviBro and Home
    free. Monday 2026-12-28.
    """

    def user_settings(self):
        s, st = fresh()
        s["weekday_limit_minutes"] = 90
        s["weekend_limit_minutes"] = 150
        s["session_limit_weekday"] = 30
        s["session_limit_weekend"] = 45
        s["session_gap_minutes"] = 3
        s["sleep_enabled"] = False
        s["count_mode"] = "selected"
        s["counted_apps"] = ["youtube.leanback.v4"]
        return s, st

    def test_daily_exhausted_free_app_no_lock_counted_locks(self):
        s, st = self.user_settings()
        st["used_seconds"] = 90 * 60
        for app in ("app.tivibro.tv", "com.mbs.communityhome"):
            actions = guard.tick(s, st, at(28, 19), "playing", app, "", 5)
            self.assertNotIn("lock", actions)
            self.assertFalse(st["locked"])
        actions = guard.tick(s, st, at(28, 19, 1), "playing",
                             "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")

    def test_session_exhausted_free_app_no_lock_counted_locks(self):
        s, st = self.user_settings()
        st["used_seconds"] = 30 * 60
        st["session_used_seconds"] = 30 * 60
        st["session_last_counted_epoch"] = at(28, 19).timestamp()
        actions = guard.tick(s, st, at(28, 19), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertNotIn("lock", actions)
        self.assertFalse(st["locked"])
        actions = guard.tick(s, st, at(28, 19, 1), "playing",
                             "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "session")

    def test_sleep_locks_even_on_free_app(self):
        s, st = self.user_settings()
        s["sleep_enabled"] = True
        actions = guard.tick(s, st, at(28, 21, 30), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "sleep")

    def test_engaged_quota_lock_not_lifted_by_free_app(self):
        s, st = self.user_settings()
        st["used_seconds"] = 90 * 60
        guard.tick(s, st, at(28, 19), "playing",
                   "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertTrue(st["locked"])
        # Switching to a free app: no pull-back, but no auto-unlock.
        actions = guard.tick(s, st, at(28, 19, 1), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertNotIn("enforce_lock", actions)
        self.assertNotIn("unlock", actions)
        self.assertTrue(st["locked"])
        # Sitting on the lock page does not lift it either.
        actions = guard.tick(s, st, at(28, 19, 2), "playing",
                             "com.webos.app.browser", "", 5)
        self.assertNotIn("unlock", actions)
        self.assertTrue(st["locked"])
        # Back to the counted app: watchdog pulls back.
        actions = guard.tick(s, st, at(28, 19, 3), "playing",
                             "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertIn("enforce_lock", actions)

    def test_session_gap_on_free_app_fresh_session_daily_still_blocks(self):
        s, st = self.user_settings()
        st["used_seconds"] = 90 * 60
        st["session_used_seconds"] = 30 * 60
        st["session_last_counted_epoch"] = at(28, 19).timestamp()
        # Free app past the 3-minute gap: session resets, no lock.
        actions = guard.tick(s, st, at(28, 19, 4), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertNotIn("lock", actions)
        self.assertEqual(st["session_used_seconds"], 0)
        # Daily is still exhausted: opening YouTube locks as quota.
        actions = guard.tick(s, st, at(28, 19, 5), "playing",
                             "youtube.leanback.v4", "YouTube AdFree", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")

    def test_excluded_app_no_quota_lock_in_all_mode(self):
        s, st = fresh()
        s["excluded_apps"] = ["com.webos.app.browser", "netflix"]
        st["used_seconds"] = 60 * 60
        actions = guard.tick(s, st, at(28, 10), "playing", "netflix", "", 5)
        self.assertNotIn("lock", actions)
        self.assertFalse(st["locked"])
        actions = guard.tick(s, st, at(28, 10, 1), "playing",
                             "youtube.leanback.v4", "", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")

    def test_sleep_end_with_quota_left_unlocks(self):
        s, st = self.user_settings()
        s["sleep_enabled"] = True
        guard.tick(s, st, at(28, 21, 30), "playing",
                   "app.tivibro.tv", "", 5)
        self.assertEqual(st["lock_reason"], "sleep")
        actions = guard.tick(s, st, at(29, 8), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertIn("unlock", actions)
        self.assertFalse(st["locked"])

    def test_sleep_end_quota_exhausted_stays_locked_as_quota(self):
        s, st = self.user_settings()
        s["sleep_enabled"] = True
        st["used_seconds"] = 90 * 60
        guard.tick(s, st, at(28, 21, 30), "playing",
                   "app.tivibro.tv", "", 5)
        self.assertEqual(st["lock_reason"], "sleep")
        # Morning, same day not rolled over in this tick sequence is
        # impossible (date changes), so simulate sleep end same evening
        # by disabling the window: lock stays, reason becomes quota.
        s["sleep_enabled"] = False
        actions = guard.tick(s, st, at(28, 21, 31), "playing",
                             "app.tivibro.tv", "", 5)
        self.assertNotIn("unlock", actions)
        self.assertTrue(st["locked"])
        self.assertEqual(st["lock_reason"], "quota")
        # Bonus now lifts it (quota semantics, not sleep).
        guard.add_bonus(st, 15, s, at(28, 21, 31).date())
        self.assertFalse(st["locked"])


class TestResetBonusAndUi017(unittest.TestCase):
    def test_reset_bonus_zeroes_and_relocks_via_tick(self):
        s, st = fresh()
        st["used_seconds"] = 70 * 60
        guard.add_bonus(st, 30, s, at(28, 10).date())
        self.assertEqual(st["bonus_minutes"], 30)
        guard.reset_bonus(st)
        self.assertEqual(st["bonus_minutes"], 0)
        actions = guard.tick(s, st, at(28, 10), "playing",
                             "youtube.leanback.v4", "YouTube", 5)
        self.assertIn("lock", actions)
        self.assertEqual(st["lock_reason"], "quota")

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        cls.ui = (root / "tv_guard" / "app" / "ui.html").read_text(
            encoding="utf-8")
        cls.server = (root / "tv_guard" / "app" / "server.py").read_text(
            encoding="utf-8")

    def test_unlock_button_first_and_only_when_locked(self):
        self.assertLess(self.ui.index('id="btn-unlock"'),
                        self.ui.index('id="bonus-buttons"'))
        self.assertIn('show("btn-unlock", !!data.locked)', self.ui)

    def test_reset_bonus_wiring_with_confirm(self):
        self.assertIn('id="btn-reset-bonus"', self.ui)
        self.assertIn('action("reset_bonus")', self.ui)
        self.assertIn("confirm(", self.ui)
        self.assertIn('elif action == "reset_bonus":', self.server)
        self.assertIn('"bonus_minutes": int(st["bonus_minutes"])', self.server)

    def test_app_selection_ui_wiring(self):
        self.assertIn('id="set-count-mode"', self.ui)
        self.assertIn('id="seen-apps"', self.ui)
        self.assertIn('id="set-counted-manual"', self.ui)
        self.assertIn("renderSeenApps(data)", self.ui)
        self.assertIn('"counted_now": guard.is_counted(', self.server)
        self.assertIn('"seen_apps"', self.server)

    def test_light_panel_blue_lock_no_system_scheme(self):
        # v0.7.0: light cream panel (YGuard reference); the lock
        # screen keeps its blue v0.5.0 gradient untouched.
        self.assertNotIn("prefers-color-scheme", self.ui)
        self.assertIn("--bg:#faf6ef", self.ui)
        self.assertIn("--teal:#0f766e", self.ui)
        self.assertIn("body.lock-layout { height:100vh; overflow:hidden;",
                      self.ui)
        self.assertIn("background:linear-gradient(160deg, #0b3d91", self.ui)


if __name__ == "__main__":
    unittest.main()


class TestResetDayAndAnyKeyPin(unittest.TestCase):
    def test_reset_day_unlocks_quota_and_session(self):
        for reason in ("quota", "session"):
            s, st = fresh()
            st.update(used_seconds=3600, session_used_seconds=1800,
                      bonus_minutes=15, locked=True, lock_reason=reason)
            self.assertTrue(guard.reset_day(st))
            self.assertEqual((st["used_seconds"], st["session_used_seconds"],
                              st["bonus_minutes"]), (0.0, 0.0, 0))
            self.assertFalse(st["locked"])

    def test_reset_day_keeps_manual_and_sleep_lock(self):
        for reason in ("manual", "sleep"):
            s, st = fresh()
            st.update(used_seconds=600, bonus_minutes=10,
                      locked=True, lock_reason=reason)
            self.assertFalse(guard.reset_day(st))
            self.assertEqual(st["used_seconds"], 0.0)
            self.assertTrue(st["locked"])
            self.assertEqual(st["lock_reason"], reason)

    def test_any_key_activates_pin_entry(self):
        ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")
        # Pad visible immediately; hint states the one-click flow.
        self.assertIn("bấm OK chuột bay một lần rồi nhập PIN", ui)
        self.assertNotIn("btn-show-pad", ui)
        # Any-key kept as a bonus path: a key arriving while focus is
        # nowhere focuses the PIN field, a digit counts as digit one.
        self.assertIn("if (firstDigit !== null) pressDigit(firstDigit);", ui)
        # One aim-free pointer click anywhere activates PIN entry.
        self.assertIn("function activatePinFromPointer(ev)", ui)
        self.assertIn('"pointerdown", activatePinFromPointer, true', ui)

    def test_action_buttons_solid_and_aria_disabled(self):
        ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")
        # v0.7.0 outline groups on white; red only for Khóa ngay.
        self.assertIn("button.reset, button.guard { color:var(--muted); }", ui)
        self.assertIn("button.danger { border-color:var(--danger-border);", ui)
        self.assertIn("button.primary { background:var(--teal);", ui)
        self.assertIn('id="btn-reset-bonus" class="reset"', ui)
        self.assertIn('id="btn-reset-day" class="reset"', ui)
        self.assertIn('id="btn-parent-off" class="parent"', ui)
        self.assertIn('id="btn-enabled" class="guard"', ui)
        self.assertNotIn('class="secondary"', ui)
        # Unavailable = aria-disabled + reason, never the disabled
        # attribute, so arrow navigation can still land on the button.
        self.assertIn('setAttribute("aria-disabled"', ui)
        self.assertIn('button[aria-disabled="true"]', ui)
        self.assertNotIn(".disabled =", ui)
        self.assertIn('setUnavailable("btn-reset-bonus", bonus <= 0,', ui)
        self.assertIn('setUnavailable("btn-parent-off", !data.parent_mode,',
                      ui)
        self.assertIn('blocked("btn-reset-bonus")', ui)
        self.assertIn("Chưa có giờ thưởng nào để đặt lại.", ui)

    def test_ui_unlock_colour_focus_pulse_reset_day(self):
        ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")
        self.assertIn("--unlock:#0f766e", ui)
        self.assertIn('class="unlock primary hidden"', ui)
        # v0.6.0: solid yellow focus like the PIN pad, no pulse.
        self.assertIn("button:focus { outline:none; background:#f7d774;", ui)
        self.assertIn("btn-reset-day", ui)
        self.assertIn('action("reset_day")', ui)


class TestSsapAutoClick(unittest.TestCase):
    """v0.3.0: add-on pairs with the TV over SSAP and injects the
    pointer click itself, so no manual mouse click before PIN entry.
    Mock SSAP server: hello -> getSystemInfo -> register (PROMPT then
    registered, fragmented) -> getPointerInputSocket -> pointer frames.
    Real-TV pairing prompt + click activation remain untested here."""

    def test_registration_payload_permissions(self):
        import ssap
        payload = ssap.registration_payload()
        perms = payload["manifest"]["permissions"]
        self.assertIn("CONTROL_MOUSE_AND_KEYBOARD", perms)
        self.assertIn("CONTROL_INPUT_TEXT", perms)
        self.assertEqual(payload["pairingType"], "PROMPT")
        self.assertNotIn("client-key", payload)
        self.assertNotIn("signatures", payload["manifest"])
        with_key = ssap.registration_payload("KEY123")
        self.assertEqual(with_key["client-key"], "KEY123")
        signed = ssap.registration_payload(signed=True)
        self.assertIn("signatures", signed["manifest"])

    def test_pointer_frames_format(self):
        import ssap
        frames = ssap.CENTER_CLICK_FRAMES
        # v0.3.1 activation: wheel scroll wakes the cursor first
        # (net zero), then moves, wiggle, click, pause, click again.
        self.assertEqual(frames[0], "type:scroll\ndx:0\ndy:1\n\n")
        self.assertEqual(frames[1], "type:scroll\ndx:0\ndy:-1\n\n")
        self.assertEqual(frames[2],
                         "type:move\ndx:-10000\ndy:-10000\ndown:0\n\n")
        self.assertEqual(frames[-1], "type:click\n\n")
        self.assertEqual(frames[-2], "type:click\n\n")
        self.assertEqual(ssap.POINTER_ACTIVATION_SEQUENCE[-2][1], 0.5)
        # Net pointer position ends at screen centre 960,540.
        x = y = 0
        for frame in frames:
            fields = dict(line.split(":", 1) for line in
                          frame.strip().split("\n") if ":" in line)
            if fields.get("type") == "move":
                x = max(0, x + int(fields["dx"]))
                y = max(0, y + int(fields["dy"]))
        self.assertEqual((x, y), (960, 540))
        log = ssap.activation_log_line()
        self.assertTrue(log.startswith("scroll(0,1) scroll(0,-1)"))
        self.assertTrue(log.endswith("click click"))
        self.assertEqual(ssap.ENTER_FRAME, "type:button\nname:ENTER\n\n")
        self.assertEqual(
            ssap.INPUT_SOCKET_URI,
            "ssap://com.webos.service.networkinput/getPointerInputSocket")

    def test_mock_ssap_pair_and_click(self):
        import base64 as b64
        import hashlib
        import json as js
        import socket as sock
        import struct
        import threading
        import ssap

        received = {"register": None, "pointer_frames": []}
        server = sock.socket()
        server.setsockopt(sock.SOL_SOCKET, sock.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(4)
        port = server.getsockname()[1]

        def read_exact(conn, buf, n):
            while len(buf) < n:
                chunk = conn.recv(65536)
                if not chunk:
                    raise ConnectionError("closed")
                buf += chunk
            return buf[:n], buf[n:]

        def handshake(conn):
            buf = b""
            while b"\r\n\r\n" not in buf:
                buf += conn.recv(4096)
            head, buf = buf.split(b"\r\n\r\n", 1)
            key = [line.split(":", 1)[1].strip()
                   for line in head.decode().split("\r\n")
                   if line.lower().startswith("sec-websocket-key")][0]
            accept = b64.b64encode(hashlib.sha1(
                (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()
            ).digest()).decode()
            conn.sendall(("HTTP/1.1 101 Switching Protocols\r\n"
                          "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
            return buf

        def read_frame(conn, buf):
            head, buf = read_exact(conn, buf, 2)
            length = head[1] & 0x7F
            if length == 126:
                ext, buf = read_exact(conn, buf, 2)
                length = struct.unpack(">H", ext)[0]
            mask, buf = read_exact(conn, buf, 4)
            payload, buf = read_exact(conn, buf, length)
            return bytes(b ^ mask[i % 4] for i, b in enumerate(payload)), buf

        def send_frame(conn, payload, fin=True, opcode=1):
            if isinstance(payload, str):
                payload = payload.encode()
            header = bytes([(0x80 if fin else 0) | opcode])
            if len(payload) < 126:
                header += bytes([len(payload)])
            else:
                header += bytes([126]) + struct.pack(">H", len(payload))
            conn.sendall(header + payload)

        def serve():
            # Main SSAP connection.
            conn, _ = server.accept()
            buf = handshake(conn)
            for _ in range(3):  # hello, getSystemInfo, register
                raw, buf = read_frame(conn, buf)
                msg = js.loads(raw)
                if msg.get("type") == "hello":
                    send_frame(conn, js.dumps(
                        {"type": "hello", "id": "hello", "payload": {}}))
                elif msg.get("uri") == "ssap://system/getSystemInfo":
                    send_frame(conn, js.dumps(
                        {"type": "response", "id": msg["id"],
                         "payload": {"returnValue": True}}))
                elif msg.get("type") == "register":
                    received["register"] = msg
                    send_frame(conn, js.dumps(
                        {"type": "response", "id": "register_0",
                         "payload": {"pairingType": "PROMPT"}}))
                    registered = js.dumps(
                        {"type": "registered", "id": "register_0",
                         "payload": {"client-key": "MOCK-KEY-123"}})
                    half = len(registered) // 2
                    send_frame(conn, registered[:half], fin=False)
                    send_frame(conn, registered[half:], opcode=0)
            raw, buf = read_frame(conn, buf)
            msg = js.loads(raw)
            assert msg["uri"] == ssap.INPUT_SOCKET_URI, msg
            send_frame(conn, js.dumps(
                {"type": "response", "id": msg["id"], "payload": {
                    "socketPath": f"ws://127.0.0.1:{port}/pointer"}}))
            # Pointer connection.
            pconn, _ = server.accept()
            pbuf = handshake(pconn)
            for _ in range(len(ssap.CENTER_CLICK_FRAMES)):
                raw, pbuf = read_frame(pconn, pbuf)
                received["pointer_frames"].append(raw.decode())
            pconn.close()
            conn.close()
            server.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        prompts = []
        original_open = ssap.SsapClient._open
        ssap.SsapClient._open = lambda self: ssap.WebSocket.connect(
            f"ws://127.0.0.1:{port}/", timeout=5)
        try:
            client = ssap.SsapClient("127.0.0.1")
            key = client.connect_and_register(
                register_timeout=10,
                on_prompt=lambda: prompts.append(True))
            self.assertEqual(key, "MOCK-KEY-123")
            self.assertEqual(prompts, [True])
            client.pointer_click_center()
            client.close()
        finally:
            ssap.SsapClient._open = original_open
        thread.join(timeout=10)
        perms = received["register"]["payload"]["manifest"]["permissions"]
        self.assertIn("CONTROL_MOUSE_AND_KEYBOARD", perms)
        self.assertEqual(received["pointer_frames"],
                         list(ssap.CENTER_CLICK_FRAMES))

    def test_ssap_wiring_and_no_key_leak(self):
        root = Path(__file__).resolve().parents[2]
        server = (root / "tv_guard" / "app" / "server.py").read_text(
            encoding="utf-8")
        ui = (root / "tv_guard" / "app" / "ui.html").read_text(
            encoding="utf-8")
        config = (root / "tv_guard" / "config.yaml").read_text(
            encoding="utf-8")
        self.assertIn('tv_host: ""', config)
        self.assertIn("tv_host: str", config)
        self.assertIn('"tv_host": ""', server)
        self.assertIn("schedule_auto_click", server)
        self.assertIn("ssap.send_center_click", server)
        self.assertIn("ssap pointer activation sent", server)
        self.assertIn("ssap.activation_log_line()", server)
        self.assertIn('action in ("ssap_pair", "ssap_test_click")', server)
        self.assertIn("if not ingress:", server)
        # Client-key stored in state only; status exposes paired bool.
        self.assertIn('"paired": ENGINE.ssap_paired()', server)
        self.assertNotIn('"client_key":', server)
        self.assertIn('id="ssap-card"', ui)
        self.assertIn('id="btn-ssap-pair"', ui)
        self.assertIn('action("ssap_pair")', ui)
        self.assertIn('action("ssap_test_click")', ui)
        self.assertIn('"ssap_paired": ENGINE.ssap_paired()', server)
        self.assertIn("Đã ghép Home Assistant.", ui)
        # Auto-click only while locked with browser in foreground.
        self.assertIn("foreground != guard.LOCK_BROWSER_APP", server)
        self.assertIn("still_locked", server)


class TestUiRedesign030(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")

    def test_equal_grid_system(self):
        self.assertIn(".action-grid { display:grid;", self.ui)
        self.assertIn("minmax(min(190px, 100%), 1fr)", self.ui)
        self.assertIn("#bonus-buttons { display:contents; }", self.ui)
        self.assertIn("height:var(--btn-h)", self.ui)
        self.assertIn(".overview-grid { display:grid;",
                      self.ui)
        self.assertIn("grid-template-columns:repeat(2, minmax(0, 1fr));",
                      self.ui)
        self.assertIn(".form-grid { display:grid;",
                      self.ui)
        self.assertIn('class="group-label">Thưởng thêm giờ', self.ui)
        self.assertIn('class="group-label">Chế độ xem', self.ui)
        self.assertIn('class="group-label">Đặt lại', self.ui)
        # No emoji button labels (uneven rendering on TV).
        for emoji in ("🔓", "➕", "↩", "🧹", "👔", "🔒", "💾"):
            self.assertNotIn(emoji, self.ui)

    def test_muted_group_colours_and_focus(self):
        for var in ("--bonus:#0f766e", "--unlock:#0f766e",
                    "--danger:#b42318", "--bg:#faf6ef",
                    "--border:#e5ded2"):
            self.assertIn(var, self.ui)
        self.assertIn("button:focus { outline:none; background:#f7d774;",
                      self.ui)
        self.assertIn('button[aria-disabled="true"] { opacity:.45;',
                      self.ui)

class TestDisableWhileLocked(unittest.TestCase):
    """Tắt Guard while locked must return to the pre-lock app and
    unmute, exactly like Unlock; otherwise never navigate."""

    def test_disable_while_lock_page_showing_returns(self):
        self.assertTrue(guard.should_return_on_disable(
            True, False, False, "com.webos.app.browser"))

    def test_no_navigation_when_not_locked_or_elsewhere(self):
        # Not locked: disabling changes nothing on screen.
        self.assertFalse(guard.should_return_on_disable(
            False, False, False, "youtube.leanback.v4"))
        # Locked but foreground escaped the lock page: no yank.
        self.assertFalse(guard.should_return_on_disable(
            True, False, False, "youtube.leanback.v4"))
        # Still locked afterwards / re-enabling: no return.
        self.assertFalse(guard.should_return_on_disable(
            True, True, False, "com.webos.app.browser"))
        self.assertFalse(guard.should_return_on_disable(
            True, False, True, "com.webos.app.browser"))

    def test_server_wiring(self):
        server = (Path(__file__).resolve().parents[1] / "app"
                  / "server.py").read_text(encoding="utf-8")
        self.assertIn('action == "set_enabled" and '
                      'guard.should_return_on_disable(', server)
        self.assertIn("ENGINE.return_to_last_app(return_state)", server)


class TestAutoClickForegroundWait(unittest.TestCase):
    """v0.3.2: v0.3.1 real-TV result — test click moved the cursor,
    but the lock screen never got the auto-click. current_app only
    refreshes on the ~5s HA poll, so the worker's fixed 1.8s check
    still saw the pre-lock app and silently cancelled itself. The
    worker now waits (1s polls, 20s cap) for browser foreground."""

    def _engine(self, state):
        import os
        import tempfile
        import threading
        os.environ.setdefault("TV_GUARD_DATA_DIR",
                              tempfile.mkdtemp(prefix="tv-guard-test-"))
        os.environ.setdefault("TV_GUARD_NO_HA", "1")
        import server
        eng = server.Engine.__new__(server.Engine)
        eng.options = {"tv_host": "192.0.2.10"}
        eng.ssap_status = {"pairing": False, "prompt_shown": False,
                           "last_error": "", "last_click_ok": None,
                           "last_click_at": 0.0}
        eng._ssap_generation = 1
        eng._ssap_last_schedule = 0.0
        eng._ssap_worker_generation = 1

        class FakeStore:
            lock = threading.RLock()
            def __init__(self, st):
                self.state = st
            def save(self):
                pass
        eng.store = FakeStore(state)
        return server, eng

    def _run_worker(self, state, mutate_at):
        """Fake clock: sleep() advances time and applies mutate_at
        (dict second -> state updates). Returns (sent, elapsed)."""
        server, eng = self._engine(state)
        sent = []
        original = server.ssap.send_center_click
        server.ssap.send_center_click = \
            lambda host, key: sent.append((host, key)) or key
        clock = {"t": 0.0}
        applied = set()

        def fake_sleep(seconds):
            clock["t"] += seconds
            for when, updates in mutate_at.items():
                if clock["t"] >= when and when not in applied:
                    applied.add(when)
                    state.update(updates)

        try:
            eng._auto_click_worker(
                1, poll_seconds=1.0, timeout_seconds=20.0,
                initial_delay=1.8, sleep=fake_sleep,
                monotonic=lambda: clock["t"])
        finally:
            server.ssap.send_center_click = original
        return sent, clock["t"], eng

    def test_click_sent_when_browser_arrives_at_second_6(self):
        state = {"locked": True, "current_app": "youtube.leanback.v4",
                 "ssap_client_key": "KEY"}
        sent, elapsed, eng = self._run_worker(state, {
            6: {"current_app": guard.LOCK_BROWSER_APP}})
        self.assertEqual(sent, [("192.0.2.10", "KEY")])
        self.assertGreaterEqual(elapsed, 6)
        self.assertTrue(eng.ssap_status["last_click_ok"])
        self.assertEqual(eng._ssap_worker_generation, 0)

    def test_no_click_when_unlocked_mid_wait(self):
        state = {"locked": True, "current_app": "youtube.leanback.v4",
                 "ssap_client_key": "KEY"}
        sent, elapsed, _ = self._run_worker(state, {
            3: {"locked": False},
            6: {"current_app": guard.LOCK_BROWSER_APP}})
        self.assertEqual(sent, [])
        self.assertLess(elapsed, 6)  # cancelled at unlock, no waiting on

    def test_no_click_on_timeout(self):
        state = {"locked": True, "current_app": "youtube.leanback.v4",
                 "ssap_client_key": "KEY"}
        sent, elapsed, _ = self._run_worker(state, {})
        self.assertEqual(sent, [])
        self.assertGreaterEqual(elapsed, 20)

    def test_test_click_does_not_arm_schedule_throttle(self):
        # Manual test click right before a real lock must not make
        # schedule_auto_click throttle the lock's own click away.
        state = {"locked": True, "current_app": guard.LOCK_BROWSER_APP,
                 "ssap_client_key": "KEY", "ssap_paired_host": "192.0.2.10"}
        server, eng = self._engine(state)
        eng._ssap_worker_generation = 0
        original = server.ssap.send_center_click
        server.ssap.send_center_click = lambda host, key: key
        spawned = []
        eng._auto_click_worker = lambda gen: spawned.append(gen)
        try:
            self.assertEqual(eng.test_click(), "")
            self.assertEqual(eng._ssap_last_schedule, 0.0)
            eng.schedule_auto_click()
            # Worker thread runs the stub; give it a moment.
            import time as _time
            for _ in range(100):
                if spawned:
                    break
                _time.sleep(0.01)
            self.assertEqual(len(spawned), 1)
            # Second schedule while worker marked live: no duplicate.
            eng._ssap_worker_generation = spawned[0]
            eng.schedule_auto_click()
            _time.sleep(0.05)
            self.assertEqual(len(spawned), 1)
        finally:
            server.ssap.send_center_click = original


class TestCustomLockBackground(unittest.TestCase):
    """v0.4.0: parent-uploaded lock background photo + no virtual
    keyboard. Upload/delete ingress-only, magic-byte sniffing, 8MB
    cap, version cache-bust, fallback to the default SVG."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.ui = (root / "app" / "ui.html").read_text(encoding="utf-8")
        cls.server = (root / "app" / "server.py").read_text(encoding="utf-8")

    def test_detect_image_by_magic_bytes(self):
        self.assertEqual(guard.detect_lock_bg_image(b"\xff\xd8\xff\xe0xx"),
                         ("jpg", "image/jpeg"))
        self.assertEqual(
            guard.detect_lock_bg_image(b"\x89PNG\r\n\x1a\nxx"),
            ("png", "image/png"))
        self.assertEqual(
            guard.detect_lock_bg_image(b"RIFF\x04\x00\x00\x00WEBPxx"),
            ("webp", "image/webp"))
        self.assertIsNone(guard.detect_lock_bg_image(b"GIF89a...."))
        self.assertIsNone(guard.detect_lock_bg_image(b""))
        self.assertIsNone(guard.detect_lock_bg_image(b"\xff\xd8"))
        self.assertEqual(guard.LOCK_BG_MAX_BYTES, 8 * 1024 * 1024)

    def test_default_state_has_bg_fields(self):
        _s, st = fresh()
        self.assertEqual(st["lock_bg_ext"], "")
        self.assertEqual(st["lock_bg_version"], 0)

    def test_upload_delete_ingress_only_and_served(self):
        self.assertIn('"/api/lock-bg", "/api/lock-bg/delete"', self.server)
        self.assertIn("if not is_ingress(self):", self.server)
        self.assertIn("guard.detect_lock_bg_image(data)", self.server)
        self.assertIn("guard.LOCK_BG_MAX_BYTES", self.server)
        self.assertIn('path == "/lock-bg-custom"', self.server)
        self.assertIn('"lock_bg_custom": bool(st.get("lock_bg_ext"))',
                      self.server)
        self.assertIn('"lock_bg_version": int(st.get("lock_bg_version") or 0)',
                      self.server)

    def test_panel_card_and_lock_page_use_custom_bg(self):
        self.assertIn('id="bg-card"', self.ui)
        self.assertIn('id="bg-file"', self.ui)
        self.assertIn('accept="image/jpeg,image/png,image/webp"', self.ui)
        self.assertIn('fetch("api/lock-bg"', self.ui)
        self.assertIn('api("api/lock-bg/delete", {})', self.ui)
        self.assertIn("show(\"bg-card\", !!data.ingress)", self.ui)
        self.assertIn("`custom:${data.lock_bg_version || 0}`", self.ui)
        self.assertIn("probe.onerror", self.ui)  # fallback to decor
        self.assertIn("body.lock-layout.custom-bg::before", self.ui)
        self.assertIn("data.lock_message_custom", self.ui)


class TestLockScreenRedesign050(unittest.TestCase):
    """v0.5.0: lock screen after the parent's reference photo — info
    left, PIN card right, countdowns, no Về Home escape button, SSAP
    centre click lands on empty background."""

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.ui = (root / "app" / "ui.html").read_text(encoding="utf-8")
        cls.server = (root / "app" / "server.py").read_text(encoding="utf-8")

    def test_layout_pieces_present(self):
        for frag in ('id="lock-screen"', 'id="lock-brand"', 'id="lock-app"',
                     'id="lock-pill-text"', "DÀNH CHO PHỤ HUYNH",
                     'id="lock-title"', 'id="cd-session-value"',
                     'id="cd-day-value"', "Phiên này còn", "Hôm nay còn",
                     'id="lock-reopen"', "Mã PIN phụ huynh",
                     'id="pin-status"', 'id="lock-footer"',
                     "Di chuyển", "Xóa số"):
            self.assertIn(frag, self.ui)

    def test_no_home_escape_button(self):
        self.assertNotIn("Về Home", self.ui)

    def test_titles_per_reason_and_sleep_reopen(self):
        for frag in ("Hết giờ xem lần này rồi", "Hết giờ xem hôm nay rồi",
                     "Đến giờ đi ngủ rồi", "Phụ huynh đã khóa TV",
                     "Mở lại lúc ${data.sleep_end}",
                     "`Đang khóa · ${reasonShort}`"):
            self.assertIn(frag, self.ui)

    def test_pad_order_and_yellow_focus(self):
        self.assertIn('for (const d of "123456789")', self.ui)
        self.assertIn('padClear.textContent = "Xóa"', self.ui)
        self.assertIn('padOk.textContent = "OK"', self.ui)
        self.assertIn("grid-template-columns:repeat(3, minmax(0, 1fr))", self.ui)
        self.assertIn("#pin-pad button:focus { background:#f7d774;", self.ui)
        # No input anywhere on the lock screen (virtual keyboard).
        lock_html = self.ui[self.ui.index('id="lock-screen"'):
                            self.ui.index('id="main-view"')]
        self.assertNotIn("<input", lock_html)

    def test_countdown_formatting_and_ticker(self):
        self.assertIn("function fmtCountdown(seconds)", self.ui)
        self.assertIn("setInterval(renderCountdowns, 1000);", self.ui)
        self.assertIn("data.session_remaining_seconds", self.ui)
        self.assertIn("data.daily_remaining_seconds", self.ui)
        # Session countdown hidden when the session limit is off.
        self.assertIn('show("cd-session", countdownBase.session !== null);',
                      self.ui)

    def test_status_payload_lock_fields_no_secrets(self):
        for frag in ('"session_remaining_seconds":', 
                     '"daily_remaining_seconds":', '"sleep_end":',
                     '"last_app":', '"last_source":',
                     '"ssap_paired": ENGINE.ssap_paired()',
                     '"lock_message_custom":'):
            self.assertIn(frag, self.server)
        self.assertNotIn('"client_key":', self.server)

    def test_centre_click_lands_on_empty_background(self):
        # SSAP clicks (960,540) on 1920x1080. Info column capped at
        # 820px starting at 4vw=77px ends at 897px < 960; PIN card is
        # the 470px right column ending at 4vw from the right, so it
        # starts at 1920-77-470=1373px > 960. Centre is decor only.
        self.assertIn("#lock-info { max-width:820px;", self.ui)
        self.assertIn("grid-template-columns:minmax(0,1fr) 470px;", self.ui)
        self.assertIn("padding:0 4vw;", self.ui)
        self.assertLess(1920 * 0.04 + 820, 960)
        self.assertGreater(1920 - 1920 * 0.04 - 470, 960)
        # Click-anywhere still only focuses the PIN dots.
        self.assertIn("function activatePinFromPointer(ev)", self.ui)


class TestStripBgMetadata(unittest.TestCase):
    """v0.4.2: EXIF/metadata stripped on upload, image data intact,
    broken files rejected instead of stored with metadata."""

    SECRET = b"SECRET-GPS-10.762622-106.660172"

    # -- builders ----------------------------------------------------
    @staticmethod
    def jpeg_seg(marker, payload):
        return b"\xff" + bytes([marker]) + \
            (len(payload) + 2).to_bytes(2, "big") + payload

    def jpeg(self, extra=b"", scan=b"\x11\x22\xff\x00\x33\xff\xd0\x44",
             tail=b""):
        return (b"\xff\xd8"
                + self.jpeg_seg(0xE0, b"JFIF\x00\x01\x01")
                + extra
                + self.jpeg_seg(0xDB, b"\x00" + b"\x10" * 64)      # DQT
                + self.jpeg_seg(0xC0, b"\x08\x00\x10\x00\x10\x01"
                                b"\x01\x11\x00")                    # SOF0
                + self.jpeg_seg(0xC4, b"\x00" + b"\x00" * 16)      # DHT
                + self.jpeg_seg(0xDA, b"\x01\x01\x00\x00\x3f\x00")  # SOS
                + scan + b"\xff\xd9" + tail)

    @staticmethod
    def png_chunk(ctype, payload):
        import binascii
        return (len(payload).to_bytes(4, "big") + ctype + payload
                + (binascii.crc32(ctype + payload) & 0xFFFFFFFF)
                .to_bytes(4, "big"))

    def png(self, extra=b"", tail=b""):
        ihdr = self.png_chunk(b"IHDR", b"\x00\x00\x00\x01\x00\x00\x00\x01"
                              b"\x08\x02\x00\x00\x00")
        idat = self.png_chunk(b"IDAT", b"\x78\x9c\x63\x00\x01\x00\x00"
                              b"\x05\x00\x01")
        return b"\x89PNG\r\n\x1a\n" + ihdr + extra + idat + \
            self.png_chunk(b"IEND", b"") + tail

    @staticmethod
    def webp_chunk(fourcc, payload):
        return fourcc + len(payload).to_bytes(4, "little") + payload + \
            (b"\x00" if len(payload) & 1 else b"")

    def webp(self, chunks):
        body = b"WEBP" + b"".join(chunks)
        return b"RIFF" + len(body).to_bytes(4, "little") + body

    # -- JPEG ---------------------------------------------------------
    def test_jpeg_metadata_segments_dropped_scan_intact(self):
        extra = (self.jpeg_seg(0xE1, b"Exif\x00\x00" + self.SECRET)
                 + self.jpeg_seg(0xE1, b"http://ns.adobe.com/xap/1.0/\x00"
                                 + self.SECRET)
                 + self.jpeg_seg(0xEC, self.SECRET)
                 + self.jpeg_seg(0xED, b"Photoshop 3.0\x00" + self.SECRET)
                 + self.jpeg_seg(0xFE, self.SECRET))
        out = guard.strip_lock_bg_metadata(
            self.jpeg(extra, tail=self.SECRET), "jpg")
        self.assertNotIn(self.SECRET, out)
        self.assertNotIn(b"Exif", out)
        self.assertIn(b"JFIF", out)                       # APP0 kept
        self.assertIn(b"\x11\x22\xff\x00\x33\xff\xd0\x44", out)  # scan
        self.assertTrue(out.endswith(b"\xff\xd9"))        # tail dropped
        self.assertEqual(guard.strip_lock_bg_metadata(out, "jpg"), out)

    def test_jpeg_without_metadata_unchanged(self):
        img = self.jpeg()
        self.assertEqual(guard.strip_lock_bg_metadata(img, "jpg"), img)

    def test_jpeg_progressive_multi_scan_kept(self):
        scan1 = b"\xaa\xbb\xff\x00\xcc"
        dht = self.jpeg_seg(0xC4, b"\x10" + b"\x00" * 16)
        sos2 = self.jpeg_seg(0xDA, b"\x01\x01\x00\x00\x3f\x00")
        scan2 = b"\xdd\xee\xff\xd3\xff"
        img = self.jpeg(scan=scan1)[:-2] + dht + sos2 + scan2 + b"\xff\xd9"
        out = guard.strip_lock_bg_metadata(img, "jpg")
        self.assertEqual(out, img)

    def test_jpeg_broken_rejected(self):
        good = self.jpeg(self.jpeg_seg(0xE1, b"Exif\x00\x00" + self.SECRET))
        for bad in (good[:10],                       # truncated segment
                    good[:-2],                       # no EOI
                    b"\xff\xd8\xff\xe1\x00\x08Exif",  # overrun
                    b"\xff\xd8hello\xff\xd9"):       # garbage markers
            with self.assertRaises(ValueError):
                guard.strip_lock_bg_metadata(bad, "jpg")

    # -- PNG ----------------------------------------------------------
    def test_png_metadata_chunks_dropped(self):
        extra = (self.png_chunk(b"eXIf", self.SECRET)
                 + self.png_chunk(b"tEXt", b"GPS\x00" + self.SECRET)
                 + self.png_chunk(b"iTXt", b"XML\x00" + self.SECRET)
                 + self.png_chunk(b"zTXt", b"GPS\x00\x00" + self.SECRET)
                 + self.png_chunk(b"tIME", b"\x07\xea\x0c\x1b\x00\x00\x00")
                 + self.png_chunk(b"gAMA", b"\x00\x01\x86\xa0")
                 + self.png_chunk(b"iCCP", b"icc\x00\x00" + b"\x78\x9c"))
        out = guard.strip_lock_bg_metadata(
            self.png(extra, tail=self.SECRET), "png")
        self.assertNotIn(self.SECRET, out)
        for kept in (b"IHDR", b"gAMA", b"iCCP", b"IDAT", b"IEND"):
            self.assertIn(kept, out)
        self.assertEqual(guard.strip_lock_bg_metadata(out, "png"), out)

    def test_png_without_metadata_unchanged(self):
        img = self.png()
        self.assertEqual(guard.strip_lock_bg_metadata(img, "png"), img)

    def test_png_broken_rejected(self):
        good = self.png(self.png_chunk(b"tEXt", b"GPS\x00" + self.SECRET))
        bad_crc = bytearray(good)
        bad_crc[-1] ^= 0xFF
        for bad in (good[:20], bytes(bad_crc),
                    b"\x89PNG\r\n\x1a\n" + self.png_chunk(b"IEND", b"")):
            with self.assertRaises(ValueError):
                guard.strip_lock_bg_metadata(bad, "png")

    # -- WebP ---------------------------------------------------------
    def test_webp_metadata_chunks_and_flags_dropped(self):
        vp8x = self.webp_chunk(b"VP8X", bytes([0x3C]) + b"\x00" * 9)
        iccp = self.webp_chunk(b"ICCP", b"profile")
        vp8 = self.webp_chunk(b"VP8 ", b"\x00" * 10)
        exif = self.webp_chunk(b"EXIF", self.SECRET)
        xmp = self.webp_chunk(b"XMP ", b"<x:xmpmeta>" + self.SECRET)
        out = guard.strip_lock_bg_metadata(
            self.webp([vp8x, iccp, vp8, exif, xmp]), "webp")
        self.assertNotIn(self.SECRET, out)
        self.assertNotIn(b"EXIF", out)
        self.assertNotIn(b"XMP ", out)
        self.assertIn(b"ICCP", out)
        # VP8X flags: ICC (0x20) + Alpha (0x10) kept, EXIF/XMP cleared
        self.assertEqual(out[20], 0x30)
        self.assertEqual(int.from_bytes(out[4:8], "little"), len(out) - 8)
        self.assertEqual(guard.strip_lock_bg_metadata(out, "webp"), out)

    def test_webp_without_metadata_unchanged(self):
        img = self.webp([self.webp_chunk(b"VP8L", b"\x2f" + b"\x00" * 4)])
        self.assertEqual(guard.strip_lock_bg_metadata(img, "webp"), img)

    def test_webp_broken_rejected(self):
        good = self.webp([self.webp_chunk(b"VP8 ", b"\x00" * 10),
                          self.webp_chunk(b"EXIF", self.SECRET)])
        for bad in (good[:-3],                                   # truncated
                    self.webp([self.webp_chunk(b"EXIF", self.SECRET)]),
                    b"RIFF\xff\xff\xff\x7fWEBP"):                # size lie
            with self.assertRaises(ValueError):
                guard.strip_lock_bg_metadata(bad, "webp")

    # -- wiring -------------------------------------------------------
    def test_server_strips_before_saving_and_ui_notes_it(self):
        root = Path(__file__).resolve().parents[1]
        server = (root / "app" / "server.py").read_text(encoding="utf-8")
        ui = (root / "app" / "ui.html").read_text(encoding="utf-8")
        self.assertIn("guard.strip_lock_bg_metadata(data, ext)", server)
        self.assertIn("Ảnh hỏng cấu trúc", server)
        self.assertIn("EXIF/metadata (GPS, thời gian, model máy…) được",
                      ui)
        self.assertIn("xoá tự động khi tải lên", ui)


class TestPanelRedesign060(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")
        cls.server = (Path(__file__).resolve().parents[1] / "app"
                      / "server.py").read_text(encoding="utf-8")

    def test_header_pill_and_overview(self):
        for frag in ('id="panel-header"', 'id="panel-pill-text"',
                     'id="panel-app"', "<h2>Tổng quan</h2>",
                     "Còn trong phiên", "Còn hôm nay", "Đã xem hôm nay",
                     'id="bar-session"', 'id="bar-day"',
                     "Xem tự do còn ${fmtCountdown(left)}",
                     ">Xem 2 giờ<", ">Tắt xem 2 giờ<",
                     "Đang xem tự do rồi.", "Chưa bật xem tự do.",
                     "Guard đang tắt", "Đang xem · tính giờ"):
            self.assertIn(frag, self.ui)
        self.assertIn('"parent_remaining_seconds":', self.server)

    def test_all_controls_kept(self):
        for frag in ('id="btn-unlock"', 'id="btn-parent"',
                     'id="btn-parent-off"', 'id="btn-lock"',
                     'id="btn-enabled"', 'id="btn-reset-bonus"',
                     'id="btn-reset-day"', 'id="ssap-card"',
                     'id="bg-card"', 'id="pin-setup"',
                     'id="set-count-mode"', 'id="seen-apps"',
                     'id="set-sleep-enabled"', 'id="set-lock-message"'):
            self.assertIn(frag, self.ui)
        # Unavailable actions still arrow-focusable + explain.
        self.assertIn('button[aria-disabled="true"]', self.ui)
        self.assertIn("function spatialPick", self.ui)


class TestLightPanel070(unittest.TestCase):
    """v0.7.0: light panel after the YGuard reference, phone
    overflow fixed, header shows the current app. Interface only —
    every control/action from before must still be wired."""

    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")

    def test_light_palette_and_outline_buttons(self):
        for frag in ("--bg:#faf6ef", "--surface:#ffffff",
                     "--border:#e5ded2", "--fg:#14213d",
                     "--muted:#5b6472", "--teal:#0f766e",
                     "button.primary { background:var(--teal);",
                     "button.danger { border-color:var(--danger-border);",
                     "#panel-pill { background:var(--pill-bg);",
                     "button:focus { outline:none; background:#f7d774;"):
            self.assertIn(frag, self.ui)
        # Decor sun/waves only on the lock screen, not the panel.
        self.assertIn("#lock-decor { display:none; }", self.ui)
        self.assertIn("body.lock-layout #lock-decor { display:block;",
                      self.ui)

    def test_no_horizontal_overflow_guards(self):
        for frag in ("html, body { overflow-x:clip; }",
                     "grid-template-columns:repeat(2, minmax(0, 1fr));",
                     ".form-grid > * { min-width:0; }",
                     "width:100%; max-width:100%; min-width:0;",
                     "minmax(min(190px, 100%), 1fr)",
                     "word-break:break-all",
                     "@media (max-width:640px)"):
            self.assertIn(frag, self.ui)

    def test_header_uses_current_app_lock_uses_last(self):
        self.assertIn("function friendlyApp(data, current)", self.ui)
        self.assertIn('$("panel-app").textContent = friendlyApp(data, true);',
                      self.ui)
        self.assertIn('$("lock-app").textContent = friendlyApp(data);',
                      self.ui)

    def test_labels_and_actions_unchanged(self):
        for frag in (">Xem 2 giờ<", ">Tắt xem 2 giờ<", ">Khóa ngay<",
                     'action("parent2h")', 'action("parent_off")',
                     'action("lock")', 'action("unlock")',
                     'action("bonus", {minutes})',
                     'action("update_settings"',
                     'id="btn-save-settings" class="primary"'):
            self.assertIn(frag, self.ui)


class TestHaThemePanel071(unittest.TestCase):
    """v0.7.1: panel follows the HA theme; layout zones; fallback
    light on the TV page; lock screen untouched. Interface only."""

    @classmethod
    def setUpClass(cls):
        cls.ui = (Path(__file__).resolve().parents[1] / "app" / "ui.html") \
            .read_text(encoding="utf-8")

    def test_reads_theme_vars_from_parent(self):
        # CSS variables do not cross the ingress iframe, so the panel
        # reads the classic HA variables from the same-origin parent:
        # home-assistant root first, then body, then html.
        for frag in ('"--primary-background-color", "--bg"',
                     '"--card-background-color", "--surface"',
                     '"--secondary-background-color", "--surface2"',
                     '"--primary-text-color", "--fg"',
                     '"--secondary-text-color", "--muted"',
                     '"--divider-color", "--border"',
                     '"--primary-color", "--primary"',
                     'doc.querySelector("home-assistant")',
                     "window.parent.getComputedStyle",
                     "window.parent === window",
                     "MutationObserver",
                     "dataset.haTheme"):
            self.assertIn(frag, self.ui)
        # var(--ha-...) references resolve against the parent, and a
        # cross-origin/no-parent failure keeps the light fallback.
        self.assertIn("function resolve(styles, value, depth)", self.ui)
        self.assertIn("catch (e)", self.ui)
        self.assertIn("--bg:#faf6ef", self.ui)  # TV/LAN fallback
        # Dark HA theme brightens accent text; yellow focus stays.
        self.assertIn('"#5eead4"', self.ui)
        self.assertIn("button:focus { outline:none; background:#f7d774;",
                      self.ui)
        # Lock screen stays blue, PIN heading explicitly white so a
        # light HA theme cannot wash it out on the navy card.
        self.assertIn("background:linear-gradient(160deg, #0b3d91",
                      self.ui)
        self.assertIn("body.lock-layout #pin-view h2 { margin:0; "
                      "font-size:31px; color:#fff; }", self.ui)

    def test_zone_layout(self):
        for frag in ('class="card overview-card"',
                     'class="overview-grid"',
                     'class="overview-zone"',
                     'class="overview-zone stat"',
                     'class="panel-columns"',
                     'class="aux-grid"',
                     "<h2>Điều khiển</h2>",
                     ".overview-zone + .overview-zone { border-left:",
                     "@media (max-width:980px)",
                     "@media (max-width:760px)",
                     "grid-template-columns:minmax(0, 1fr);"):
            self.assertIn(frag, self.ui)
        # Control card before settings card; aux cards after both.
        self.assertLess(self.ui.index("<h2>Điều khiển</h2>"),
                        self.ui.index("<h2>Cài đặt</h2>"))
        self.assertLess(self.ui.index("<h2>Cài đặt</h2>"),
                        self.ui.index('id="ssap-card"'))
        # Every control kept exactly once.
        for id_ in ("btn-unlock", "btn-parent", "btn-lock",
                    "btn-save-settings", "btn-set-pin",
                    "stat-session", "stat-day", "status-detail"):
            self.assertEqual(self.ui.count(f'id="{id_}"'), 1, id_)
