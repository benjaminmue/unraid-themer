#!/usr/bin/env python3
"""Run the plugin's store helpers (include/store.php) against tampered input.

Run:  python3 test/test_store_rules.py [--require-php] [--php "<command>"]

Two things are checked. A theme from the store is only saved when its bytes
match the sha256 the registry index lists for it; a changed, cut-short or
swapped file, a missing or malformed checksum and a file the index does not
list are refused. And the remove buttons for user-added themes keep a file
name from the flash drive as inert attribute text: whatever the name holds,
the button has no event handler and gives back exactly that name. CI passes
--require-php, so a runner without PHP fails instead of skipping."""
import hashlib, json, os, shlex, shutil, subprocess, sys, tempfile
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugin/usr/local/emhttp/plugins/unraid.themer")
STORE = os.path.join(PLUGIN, "include/store.php")

THEME = ":root { --accent: #e0a458; }\n"
GOOD = hashlib.sha256(THEME.encode()).hexdigest()

# name -> (downloaded text, index entry); the first one alone is accepted
VERIFY = {
    "matching file":           (THEME, {"file": "x.css", "sha256": GOOD}),
    "upper-case checksum":     (THEME, {"file": "x.css", "sha256": GOOD.upper()}),
    "one byte changed":        (THEME.replace("a458", "a459"), {"file": "x.css", "sha256": GOOD}),
    "cut short":               (THEME[:-2], {"file": "x.css", "sha256": GOOD}),
    "appended rule":           (THEME + "body { color: red; }\n", {"file": "x.css", "sha256": GOOD}),
    "empty download":          ("", {"file": "x.css", "sha256": GOOD}),
    "no checksum":             (THEME, {"file": "x.css"}),
    "empty checksum":          (THEME, {"file": "x.css", "sha256": ""}),
    "short checksum":          (THEME, {"file": "x.css", "sha256": GOOD[:63]}),
    "checksum with junk":      (THEME, {"file": "x.css", "sha256": GOOD + "\n"}),
    "checksum as list":        (THEME, {"file": "x.css", "sha256": [GOOD]}),
    "entry is not an object":  (THEME, "x.css"),
}
VERIFY_OK = {"matching file", "upper-case checksum"}

INDEX = {"themes": [
    {"file": "nord.css", "sha256": GOOD},
    {"file": "../boot.css", "sha256": GOOD},
    {"file": ["array.css"], "sha256": GOOD},
    "string-entry.css",
]}
# requested file -> listed in the index under a usable name?
ENTRY = {
    "nord.css":        True,
    "dracula.css":     False,   # not in the index
    "../boot.css":     False,   # listed, but not a registry file name
    "Nord.css":        False,
    "nord.css ":       False,
    "array.css":       False,
    "string-entry.css": False,
}

# file names someone with write access to the flash share could plant
STEMS = [
    "nord",
    'x")||alert(1)//',
    "x\")&&alert(document.cookie);//",
    "x' onmouseover='alert(1)",
    "x&quot;);alert(1);//",
    "<img src=x onerror=alert(1)>",
    "x</button><script>alert(1)</script>",
    "x\\u0022);alert(1);//",
    "ü-thème",
]


class Buttons(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.text = [], ""

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_startendtag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text += data


def check_button(stem, html):
    """"" when the button is inert and carries the name intact, else why not."""
    p = Buttons()
    p.feed(html)
    p.close()
    if [t for t, _ in p.tags] != ["button"]:
        return f"markup breaks out: {[t for t, _ in p.tags]}"
    attrs = p.tags[0][1]
    if set(attrs) != {"type", "name", "value", "data-confirm", "style"}:
        return f"unexpected attributes {sorted(attrs)}"
    if attrs["value"] != stem:
        return f"value comes back as {attrs['value']!r}"
    if attrs["data-confirm"] != f"Remove {stem}?":
        return f"question comes back as {attrs['data-confirm']!r}"
    if p.text != f"{stem} x":
        return f"label comes back as {p.text!r}"
    return ""


def main():
    args = sys.argv[1:]
    php_cmd = args[args.index("--php") + 1] if "--php" in args else ("php" if shutil.which("php") else None)
    if not php_cmd:
        print("  FAIL  no php binary" if "--require-php" in args else "  NOTE  no php binary, nothing checked")
        sys.exit(1 if "--require-php" in args else 0)

    tmp = tempfile.mkdtemp(prefix="themer-store-")
    try:
        with open(os.path.join(tmp, "cases.json"), "w", encoding="utf-8") as f:
            json.dump({"verify": VERIFY, "index": INDEX, "entry": list(ENTRY), "stems": STEMS}, f)
        shutil.copy(STORE, os.path.join(tmp, "store.php"))
        with open(os.path.join(tmp, "run.php"), "w", encoding="utf-8") as f:
            f.write("<?php\nrequire __DIR__ . '/store.php';\n"
                    "$c = json_decode(file_get_contents($argv[1]), true);\n"
                    "$out = ['verify' => [], 'entry' => [], 'button' => []];\n"
                    "foreach ($c['verify'] as $k => [$raw, $e]) $out['verify'][$k] = themer_store_verify($raw, $e);\n"
                    "foreach ($c['entry'] as $f) $out['entry'][$f] = themer_store_entry($c['index'], $f) !== null;\n"
                    "$out['entry']['#no index'] = themer_store_entry(null, 'nord.css') !== null;\n"
                    "foreach ($c['stems'] as $s) $out['button'][$s] = themer_remove_button($s, \"$s x\", 'Remove', 'margin:0;');\n"
                    "echo json_encode($out);\n")
        res = subprocess.run(shlex.split(php_cmd) + [os.path.join(tmp, "run.php"), os.path.join(tmp, "cases.json")],
                             capture_output=True, text=True, check=True)
        got = json.loads(res.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    results = []
    for name in VERIFY:
        err = got["verify"][name]
        ok = (err == "") if name in VERIFY_OK else (err != "")
        results.append((ok, f"download, {name}: " + (f"refused ({err})" if err else "accepted")))
    for f, want in ENTRY.items():
        have = got["entry"][f]
        results.append((have == want, f"index lookup {f!r}: " + ("found" if have else "not listed")))
    results.append((got["entry"]["#no index"] is False, "index lookup with the store offline: not listed"))
    for s in STEMS:
        err = check_button(s, got["button"][s])
        results.append((err == "", f"remove button for {s!r}: " + (err or "inert, name intact")))

    # The page must not go back to building confirm() calls from file names.
    page = open(os.path.join(PLUGIN, "UnraidThemer.page"), encoding="utf-8").read()
    results.append(("confirm(" not in page.replace("confirm(b.getAttribute('data-confirm'))", ""),
                    "settings page builds no confirm() call from a theme name"))

    bad = 0
    for ok, line in results:
        if not ok or "--verbose" in args:
            print(f"  {'PASS' if ok else 'FAIL'}  {line}")
        bad += 0 if ok else 1
    print(f"\n{len(results) - bad}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
