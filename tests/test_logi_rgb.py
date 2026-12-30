#!/usr/bin/env python3
"""Tests fuer logi-rgb mit simulierten Geraeten (keine Hardware noetig).

Aufruf:  python3 tests/test_logi_rgb.py
"""
import importlib.machinery
import importlib.util
import os
import shutil
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("logirgb", os.path.join(HERE, "..", "logi-rgb"))
_spec = importlib.util.spec_from_loader("logirgb", _loader)
L = importlib.util.module_from_spec(_spec)
_loader.exec_module(L)


# Report-Deskriptoren (vereinfacht, Aufbau wie bei echten Geraeten)
DESC_G810_HIDPP = bytes.fromhex(
    "0643FF0A0206A101851175089513150026FF00090281000902910 0C0".replace(" ", "")
    + "0643FF0A0406A101851275089543150026FF00090481000904910 0C0".replace(" ", ""))
DESC_KBD_BOOT = bytes.fromhex("05010906A101050719E029E7150025017501950881029501750881018105C0")
DESC_MOUSE_HIDPP = bytes.fromhex(
    "0600FF0901A101851075089506150026FF0009018100090191 00C0".replace(" ", "")
    + "0600FF0902A101851175089513150026FF0009028100090291 00C0".replace(" ", ""))


class FakeDevice(object):
    """Minimaler HID++ 2.0-Emulator."""

    def __init__(self, name, features, zones, dev_index=0xFF, fail_first=0):
        self.name = name.encode()
        self.features = features          # feature_id -> index
        self.zones = zones                # Liste (location, [effect_ids])
        self.dev_index = dev_index
        self.rx = []                      # empfangene Pakete
        self.queue = []
        self.fail_first = fail_first      # erste N Anfragen ignorieren
        self.zone_effects = {}            # zone -> (effect_index, params, persist)
        self.keys = {}                    # (grp, code) -> rgb
        self.commits = 0
        self.sw_control = None
        self.startup = None

    # Transport-Schnittstelle
    def write(self, data):
        data = bytes(data)
        self.rx.append(data)
        assert len(data) == L.REPORT_LEN[data[0]], "falsche Paketlaenge %d" % len(data)
        if self.fail_first > 0:
            self.fail_first -= 1
            return
        resp = self.handle(data)
        if resp is not None:
            self.queue.append(resp)

    def read(self, timeout):
        return self.queue.pop(0) if self.queue else None

    def close(self):
        pass

    def reply(self, req, payload):
        out = bytearray(20)
        out[0:4] = bytes([0x11, req[1], req[2], req[3]])
        out[4:4 + len(payload)] = payload
        return bytes(out)

    def error(self, req, code):
        return bytes([0x11, req[1], 0xFF, req[2], req[3], code] + [0] * 14)

    def handle(self, req):
        if req[1] != self.dev_index:
            return bytes([0x10, req[1], 0x8F, req[2], req[3], 0x08, 0x00])
        fi, fn = req[2], req[3] >> 4
        p = req[4:]
        by_index = {v: k for k, v in self.features.items()}
        if fi == 0x00:
            if fn == 0:
                fid = (p[0] << 8) | p[1]
                return self.reply(req, bytes([self.features.get(fid, 0), 0, 0]))
            if fn == 1:
                return self.reply(req, bytes([4, 2, p[2]]))
        feat = by_index.get(fi)
        if feat == L.FEAT_DEVICE_NAME:
            if fn == 0:
                return self.reply(req, bytes([len(self.name)]))
            if fn == 1:
                return self.reply(req, self.name[p[0]:p[0] + 16])
        if feat == L.FEAT_COLOR_LED_EFFECTS:
            if fn == 0:
                return self.reply(req, bytes([len(self.zones)]))
            if fn == 1:
                loc, effs = self.zones[p[0]]
                return self.reply(req, bytes([p[0], loc >> 8, loc & 0xFF, len(effs)]))
            if fn == 2:
                eid = self.zones[p[0]][1][p[1]]
                return self.reply(req, bytes([p[0], p[1], eid >> 8, eid & 0xFF]))
            if fn == 3:
                if p[1] >= len(self.zones[p[0]][1]):
                    return self.error(req, 2)
                self.zone_effects[p[0]] = (p[1], bytes(p[2:12]), p[12])
                return self.reply(req, bytes(p[:1]))
            if fn == 5:
                self.startup = bytes(p[:3])
                return self.reply(req, b"")
            if fn == 8:
                self.sw_control = bytes(p[:2])
                return self.reply(req, b"")
        if feat == L.FEAT_PER_KEY:
            if fn == 3:
                grp, count = p[1], p[3]
                for n in range(count):
                    code, r, g, b = p[4 + n * 4: 8 + n * 4]
                    self.keys[(grp, code)] = (r, g, b)
                return self.reply(req, b"")
            if fn == 5:
                self.commits += 1
                return self.reply(req, b"")
        return self.error(req, 7)


def make_g810(**kw):
    effs = [0x0000, 0x0001, 0x000A, 0x0003, 0x0004]
    return FakeDevice("G810 Orion Spectrum",
                      {0x0000: 0x00, 0x0005: 0x03, 0x8070: 0x0D, 0x8080: 0x0C},
                      [(0x0001, effs), (0x0002, effs)], **kw)


def make_g502(**kw):
    # absichtlich andere Reihenfolge: statisch ist hier Effekt-Index 2
    effs = [0x0000, 0x0003, 0x0001, 0x000A]
    return FakeDevice("G502 HERO Gaming Mouse",
                      {0x0000: 0x00, 0x0005: 0x02, 0x8070: 0x07},
                      [(0x0001, effs), (0x0002, effs)], **kw)


class SysfsFixture(object):
    def __init__(self):
        self.root = tempfile.mkdtemp()

    def add(self, node, pid, desc):
        d = os.path.join(self.root, node, "device")
        os.makedirs(d)
        with open(os.path.join(d, "uevent"), "w") as f:
            f.write("HID_ID=0003:0000046D:0000%04X\nHID_PHYS=usb-test/input1\n" % pid)
        with open(os.path.join(d, "report_descriptor"), "wb") as f:
            f.write(desc)

    def cleanup(self):
        shutil.rmtree(self.root)


def args(**kw):
    a = types.SimpleNamespace(config=os.devnull, device=None, settle=0, retries=1, color=None)
    a.__dict__.update(kw)
    return a


def write_conf(text):
    fd, path = tempfile.mkstemp(suffix=".conf")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return path


class TestProtocol(unittest.TestCase):
    def setUp(self):
        self.sys = SysfsFixture()
        self.devs = {}

    def tearDown(self):
        self.sys.cleanup()

    def factory(self, path):
        return self.devs[path]

    def run_apply(self, conf_text, persist=False, **kw):
        conf = write_conf(conf_text)
        try:
            return L.cmd_apply(args(config=conf, **kw), persist=persist,
                               transport_factory=self.factory, sysfs=self.sys.root)
        finally:
            os.unlink(conf)

    def test_descriptor_parser(self):
        ids, pages = L.parse_report_descriptor(DESC_G810_HIDPP)
        self.assertEqual(ids, {0x11, 0x12})
        self.assertIn(0xFF43, pages)
        ids, _ = L.parse_report_descriptor(DESC_KBD_BOOT)
        self.assertEqual(ids, set())

    def test_g810_static_matches_legacy_openrgb_bytes(self):
        kb = make_g810()
        self.devs["/dev/hidraw1"] = kb
        self.sys.add("hidraw0", 0xC337, DESC_KBD_BOOT)   # normale Tastatur-Schnittstelle
        self.sys.add("hidraw1", 0xC337, DESC_G810_HIDPP)
        rc = self.run_apply("[keyboard]\ncolor = 00a0ff\nlogo = ffffff\n[mouse]\nenabled = no\n")
        self.assertEqual(rc, 0)
        # Gleiche Bytes wie LogitechG810Controller::SendMode (OpenRGB bis Aug. 2026)
        expect_keys = bytes([0x11, 0xFF, 0x0D, 0x3D, 0x00, 0x01, 0x00, 0xA0, 0xFF] + [0] * 11)
        expect_logo = bytes([0x11, 0xFF, 0x0D, 0x3D, 0x01, 0x01, 0xFF, 0xFF, 0xFF] + [0] * 11)
        self.assertIn(expect_keys, kb.rx)
        self.assertIn(expect_logo, kb.rx)
        # Per-Key-Frames: 0x12-Report, Feature 0x0C, Funktion 3 (wie SendDirectFrame)
        frames = [p for p in kb.rx if p[0] == 0x12]
        self.assertTrue(frames)
        for f in frames:
            self.assertEqual(f[:4], bytes([0x12, 0xFF, 0x0C, 0x3D]))
            self.assertLessEqual(f[7], 14)
        # Commit wie SendCommit
        self.assertEqual(kb.rx[-1], bytes([0x11, 0xFF, 0x0C, 0x5D] + [0] * 16))
        self.assertEqual(kb.commits, 1)
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x04)], (0x00, 0xA0, 0xFF))   # A
        self.assertEqual(kb.keys[(L.GRP_LOGO, 0x01)], (0xFF, 0xFF, 0xFF))
        self.assertEqual(kb.keys[(L.GRP_IND, 0x03)], (0x00, 0xA0, 0xFF))    # Caps-LED
        self.assertEqual(len(kb.keys), len(L.KEYMAP))

    def test_g810_key_overrides_with_german_layout(self):
        kb = make_g810()
        self.devs["/dev/hidraw1"] = kb
        self.sys.add("hidraw1", 0xC331, DESC_G810_HIDPP)
        rc = self.run_apply("[keyboard]\ncolor = 000000\nlayout = de\n"
                            "[keyboard.keys]\nwasd = ff0000\nz = 00ff00\nü = 0000ff\n"
                            "indicators = ffffff\n[mouse]\nenabled = no\n")
        self.assertEqual(rc, 0)
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1A)], (255, 0, 0))     # W
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1C)], (0, 255, 0))     # deutsches Z = US-Y-Position
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1D)], (0, 0, 0))       # deutsches Y unveraendert
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x2F)], (0, 0, 255))     # Ü
        self.assertEqual(kb.keys[(L.GRP_IND, 0x02)], (255, 255, 255))  # Game-Mode-LED

    def test_g810_breathing_params_match_legacy(self):
        kb = make_g810()
        self.devs["/dev/hidraw1"] = kb
        self.sys.add("hidraw1", 0xC337, DESC_G810_HIDPP)
        self.run_apply("[keyboard]\neffect = breathing\ncolor = 112233\nspeed = 5000\n[mouse]\nenabled = no\n")
        pkt = [p for p in kb.rx if p[:4] == bytes([0x11, 0xFF, 0x0D, 0x3D]) and p[4] == 0][0]
        # Legacy: [5]=2, [6..8]=RGB, [9..10]=Periode, [12]=0x64
        self.assertEqual(pkt[5], 0x02)
        self.assertEqual(pkt[6:9], bytes([0x11, 0x22, 0x33]))
        self.assertEqual((pkt[9] << 8) | pkt[10], 5000)
        self.assertEqual(pkt[12], 0x64)
        self.assertFalse([p for p in kb.rx if p[0] == 0x12])  # kein Per-Key bei Effekten

    def test_g810_fallback_when_queries_fail(self):
        kb = make_g810()
        kb.features = {0x0000: 0x00, 0x8070: 0x0D, 0x8080: 0x0C}
        orig = kb.handle

        def no_zone_info(req):
            if req[2] == 0x0D and (req[3] >> 4) in (0, 1, 2):
                return kb.error(req, 7)
            return orig(req)
        kb.handle = no_zone_info
        self.devs["/dev/hidraw1"] = kb
        self.sys.add("hidraw1", 0xC337, DESC_G810_HIDPP)
        rc = self.run_apply("[keyboard]\ncolor = 010203\n[mouse]\nenabled = no\n")
        self.assertEqual(rc, 0)
        self.assertEqual(kb.zone_effects[0][0], 1)
        self.assertEqual(kb.zone_effects[1][0], 1)

    def test_g502_static_uses_discovered_effect_index(self):
        ms = make_g502()
        self.devs["/dev/hidraw4"] = ms
        self.sys.add("hidraw4", 0xC08B, DESC_MOUSE_HIDPP)
        rc = self.run_apply("[keyboard]\nenabled = no\n[mouse]\ncolor = ff8000\nlogo = 0000ff\n")
        self.assertEqual(rc, 0)
        self.assertEqual(ms.sw_control, b"\x00\x00")
        self.assertEqual(ms.zone_effects[0], (2, bytes([0xFF, 0x80, 0x00] + [0] * 7), 0))
        self.assertEqual(ms.zone_effects[1], (2, bytes([0x00, 0x00, 0xFF] + [0] * 7), 0))

    def test_g502_cycle_and_save_persists(self):
        ms = make_g502()
        self.devs["/dev/hidraw4"] = ms
        self.sys.add("hidraw4", 0xC332, DESC_MOUSE_HIDPP)
        self.run_apply("[keyboard]\nenabled = no\n[mouse]\neffect = cycle\nspeed = 10000\nbrightness = 50\n",
                       persist=True)
        idx, params, persist = ms.zone_effects[0]
        self.assertEqual(idx, 1)                                   # cycle ist Index 1
        self.assertEqual((params[5] << 8) | params[6], 10000)
        self.assertEqual(params[7], 50)
        self.assertEqual(persist, 1)

    def test_receiver_finds_mouse_in_slot(self):
        ms = make_g502(dev_index=2)
        self.devs["/dev/hidraw7"] = ms
        self.sys.add("hidraw7", 0xC539, DESC_MOUSE_HIDPP)
        rc = self.run_apply("[keyboard]\nenabled = no\n[mouse]\ncolor = 00ff00\n")
        self.assertEqual(rc, 0)
        self.assertEqual(ms.zone_effects[0][1][:3], bytes([0, 255, 0]))
        sets = [p for p in ms.rx if p[2] == 0x07 and (p[3] >> 4) == 3]
        self.assertEqual(len(sets), 2)
        self.assertTrue(all(p[1] == 2 for p in sets))

    def test_retry_after_lost_answers(self):
        kb = make_g810(fail_first=3)
        self.devs["/dev/hidraw1"] = kb
        self.sys.add("hidraw1", 0xC337, DESC_G810_HIDPP)
        L.Hidpp.__init__.__defaults__ = (L.DEV_DIRECT, 0.01)
        try:
            rc = self.run_apply("[mouse]\nenabled = no\n")
        finally:
            L.Hidpp.__init__.__defaults__ = (L.DEV_DIRECT, 0.5)
        self.assertEqual(rc, 0)
        self.assertEqual(kb.commits, 1)

    def test_device_filter_ignores_other_nodes(self):
        self.sys.add("hidraw0", 0xC337, DESC_KBD_BOOT)
        rc = self.run_apply("", device="/dev/hidraw0")
        self.assertEqual(rc, 0)

    def test_test_command_colors_everything(self):
        kb, ms = make_g810(), make_g502()
        self.devs.update({"/dev/hidraw1": kb, "/dev/hidraw4": ms})
        self.sys.add("hidraw1", 0xC337, DESC_G810_HIDPP)
        self.sys.add("hidraw4", 0xC08B, DESC_MOUSE_HIDPP)
        rc = self.run_apply("[keyboard.keys]\nwasd = 00ff00\n", color="ff0000")
        self.assertEqual(rc, 0)
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1A)], (255, 0, 0))
        self.assertEqual(ms.zone_effects[1][1][:3], bytes([255, 0, 0]))

    def test_bad_config_reports_error(self):
        conf = write_conf("[keyboard.keys]\nfoo = ff0000\n")
        try:
            self.assertEqual(L.main(["-c", conf, "apply"]), 2)
        finally:
            os.unlink(conf)

    def test_shipped_config_parses(self):
        p = L.load_profile(os.path.join(HERE, "..", "logi-rgb.conf"))
        self.assertEqual((p.kb_color, p.kb_logo), ((255, 0, 0), (0, 255, 0)))


def orgb(r, g, b):
    return (b << 16) | (g << 8) | r


def g810_controller(base, overrides, mode=None, active=0):
    names = list(L.OPENRGB_LED_NAMES)
    colors = [orgb(*overrides.get(n, base)) for n in names]
    modes = mode or [{"name": "Direct", "color_mode": 1}]
    return {"name": "Logitech G810 Orion Spectrum", "vendor": "Logitech", "active_mode": active,
            "modes": modes, "leds": [{"name": n} for n in names], "colors": colors}


def g502_controller(primary, logo, mode_name="Static", brightness=None):
    m = {"name": mode_name, "color_mode": 1}
    if brightness is not None:
        m.update(brightness=brightness, brightness_min=0, brightness_max=100)
    return {"name": "G502 HERO Gaming Mouse", "active_mode": 1,
            "modes": [{"name": "Direct"}, m],
            "leds": [{"name": "Primary"}, {"name": "Logo"}],
            "colors": [orgb(*primary), orgb(*logo)]}


class TestImport(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "profiles"))
        self.out = os.path.join(self.dir, "logi-rgb.conf")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def save(self, name, controllers):
        import json
        with open(os.path.join(self.dir, "profiles", name + ".json"), "w") as f:
            json.dump({"profile_name": name, "profile_version": 6, "controllers": controllers}, f)

    def run_import(self, profile=None, **kw):
        a = types.SimpleNamespace(dir=self.dir, list=False, if_default=False, profile=profile,
                                  output=self.out, no_apply=True)
        a.__dict__.update(kw)
        return L.cmd_import(a)

    def test_hannes_direct_profile(self):
        self.save("Hannes", [
            g810_controller((255, 0, 0), {"Key: W": (0, 255, 0), "Key: A": (0, 255, 0),
                                          "Key: S": (0, 255, 0), "Key: D": (0, 255, 0),
                                          "Logo": (255, 255, 255), "Key: Media Mute": (0, 0, 255)}),
            g502_controller((255, 0, 0), (255, 255, 255)),
        ])
        self.save("Anderes", [g810_controller((1, 2, 3), {})])
        self.assertEqual(self.run_import("hannes"), 0)
        p = L.load_profile(self.out)
        self.assertEqual((p.kb_effect, p.kb_color, p.kb_logo, p.kb_layout), ("static", (255, 0, 0), (255, 255, 255), "us"))
        resolved = {}
        for name, color in p.kb_keys:
            for key in L.resolve_keys(name, p.kb_layout):
                resolved[key] = color
        self.assertEqual(resolved, {L.KEYMAP[k]: (0, 255, 0) for k in "wasd"} | {L.KEYMAP["mute"]: (0, 0, 255)})
        self.assertEqual((p.ms_enabled, p.ms_effect, p.ms_color, p.ms_logo), (True, "static", (255, 0, 0), (255, 255, 255)))
        self.assertFalse(L.is_default_config(self.out))

    def test_import_result_drives_devices_like_profile(self):
        self.save("Hannes", [g810_controller((10, 20, 30), {"Key: Z": (9, 9, 9), "Caps Lock Indicator": (1, 1, 1)})])
        self.run_import("Hannes")
        kb = make_g810()
        sysfs = SysfsFixture()
        try:
            sysfs.add("hidraw1", 0xC337, DESC_G810_HIDPP)
            L.cmd_apply(args(config=self.out), transport_factory=lambda p: kb, sysfs=sysfs.root)
        finally:
            sysfs.cleanup()
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1D)], (9, 9, 9))      # US-Z-Position
        self.assertEqual(kb.keys[(L.GRP_KEYS, 0x1C)], (10, 20, 30))
        self.assertEqual(kb.keys[(L.GRP_IND, 0x03)], (1, 1, 1))
        self.assertEqual(kb.zone_effects[0][1][:3], bytes([10, 20, 30]))

    def test_missing_mouse_stays_untouched(self):
        self.save("Hannes", [g810_controller((0, 0, 255), {})])
        self.run_import("Hannes")
        p = L.load_profile(self.out)
        self.assertTrue(p.kb_enabled)
        self.assertFalse(p.ms_enabled)

    def test_static_mode_specific_and_breathing(self):
        kb = g810_controller((0, 0, 0), {}, mode=[{"name": "Direct"}, {"name": "Static", "color_mode": 2,
                                                                        "colors": [orgb(5, 6, 7)]}], active=1)
        ms = g502_controller((200, 100, 0), (200, 100, 0), mode_name="Breathing", brightness=50)
        ms["modes"][1]["speed"] = 40
        self.save("Hannes", [kb, ms])
        self.run_import("Hannes")
        p = L.load_profile(self.out)
        self.assertEqual((p.kb_effect, p.kb_color, p.kb_keys), ("static", (5, 6, 7), []))
        self.assertEqual((p.ms_effect, p.ms_speed, p.ms_brightness, p.ms_logo), ("breathing", 4000, 50, None))

    def test_static_brightness_scales_colors(self):
        self.save("Hannes", [g502_controller((200, 100, 0), (0, 0, 0), brightness=50)])
        self.run_import("Hannes")
        p = L.load_profile(self.out)
        self.assertEqual(p.ms_color, (100, 50, 0))

    def test_autoload_profile_used_without_name(self):
        import json
        self.save("Hannes", [g810_controller((1, 1, 1), {})])
        self.save("Test", [g810_controller((2, 2, 2), {})])
        with open(os.path.join(self.dir, "OpenRGB.json"), "w") as f:
            json.dump({"ProfileManager": {"open_profile": {"enabled": True, "name": "Hannes"}}}, f)
        self.assertEqual(self.run_import(None, if_default=True), 0)
        self.assertEqual(L.load_profile(self.out).kb_color, (1, 1, 1))

    def test_if_default_keeps_custom_config(self):
        with open(self.out, "w") as f:
            f.write("[keyboard]\ncolor = 123456\n")
        self.save("Hannes", [g810_controller((1, 1, 1), {})])
        self.run_import("Hannes", if_default=True)
        self.assertEqual(L.load_profile(self.out).kb_color, (0x12, 0x34, 0x56))

    def test_default_template_is_detected(self):
        shutil.copy(os.path.join(HERE, "..", "logi-rgb.conf.example"), self.out)
        self.assertTrue(L.is_default_config(self.out))
        with open(self.out, "a") as f:
            f.write("\n# geaendert\n")
        self.assertFalse(L.is_default_config(self.out))

    def test_legacy_orp_gives_hint(self):
        open(os.path.join(self.dir, "Hannes.orp.bak"), "wb").close()
        self.assertEqual(self.run_import("Hannes"), 4)

    def test_unknown_profile(self):
        self.assertEqual(self.run_import("Gibtsnicht"), 4)


class TestHannesProfile(unittest.TestCase):
    """Die mitgelieferte logi-rgb.conf muss genau das OpenRGB-Profil Hannes.orp ergeben."""

    FIXTURE = os.path.join(HERE, "fixtures", "Hannes.orp")

    def drive(self, conf):
        kb, ms = make_g810(), make_g502()
        sysfs = SysfsFixture()
        try:
            sysfs.add("hidraw1", 0xC337, DESC_G810_HIDPP)
            sysfs.add("hidraw4", 0xC332, DESC_MOUSE_HIDPP)
            devs = {"/dev/hidraw1": kb, "/dev/hidraw4": ms}
            rc = L.cmd_apply(args(config=conf), transport_factory=lambda p: devs[p], sysfs=sysfs.root)
        finally:
            sysfs.cleanup()
        self.assertEqual(rc, 0)
        return kb, ms

    def test_orp_parser(self):
        ctrls = L.parse_openrgb_orp(self.FIXTURE)
        self.assertEqual([c["name"] for c in ctrls], ["Logitech G810 Orion Spectrum", "Tunable RGB Gaming Mouse G502"])
        kb = ctrls[0]
        self.assertEqual(kb["modes"][kb["active_mode"]]["name"], "Direct")
        self.assertEqual(len(kb["leds"]), 117)
        self.assertEqual(len(kb["colors"]), 117)

    def test_shipped_config_equals_profile(self):
        tmp = tempfile.mkdtemp()
        try:
            imported = os.path.join(tmp, "imported.conf")
            a = types.SimpleNamespace(dir=tmp, list=False, if_default=False, profile=self.FIXTURE,
                                      output=imported, no_apply=True)
            self.assertEqual(L.cmd_import(a), 0)
            kb1, ms1 = self.drive(imported)
            kb2, ms2 = self.drive(os.path.join(HERE, "..", "logi-rgb.conf"))
        finally:
            shutil.rmtree(tmp)
        self.assertEqual(kb1.keys, kb2.keys)
        self.assertEqual(kb1.zone_effects, kb2.zone_effects)
        self.assertEqual(ms1.zone_effects, ms2.zone_effects)
        # Stichproben gegen das Original
        self.assertEqual(kb2.keys[L.KEYMAP["w"]], (0, 0, 255))
        self.assertEqual(kb2.keys[L.KEYMAP["e"]], (0, 255, 0))
        self.assertEqual(kb2.keys[L.KEYMAP["5"]], (255, 255, 0))
        self.assertEqual(kb2.keys[L.KEYMAP["space"]], (255, 0, 0))
        self.assertEqual(kb2.keys[L.KEYMAP["logo"]], (0, 255, 0))
        self.assertEqual(ms2.zone_effects[0][1][:3], bytes([255, 0, 0]))   # Hauptzone rot
        self.assertEqual(ms2.zone_effects[1][1][:3], bytes([0, 255, 0]))   # Logo gruen

    def test_example_template_parses(self):
        p = L.load_profile(os.path.join(HERE, "..", "logi-rgb.conf.example"))
        self.assertEqual(p.kb_color, (0, 160, 255))


if __name__ == "__main__":
    unittest.main(verbosity=2)
