import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
loader = importlib.machinery.SourceFileLoader("nameof", str(ROOT / "nameof"))
spec = importlib.util.spec_from_loader("nameof", loader)
nameof = importlib.util.module_from_spec(spec)
loader.exec_module(nameof)

APT = nameof.load_map()

PACMAN_OUT = """extra/htop 3.4.1-1 [installed]
    Interactive process viewer
extra/btop 1.4.0-1
    A monitor of resources
"""

AUR_JSON = {"results": [
    {"Name": "visual-studio-code-bin", "Version": "1.9-1", "Description": "Editor",
     "NumVotes": 1500, "Popularity": 12.5, "OutOfDate": None},
    {"Name": "old-pkg", "Version": "1", "Description": None,
     "NumVotes": 1, "Popularity": 0, "OutOfDate": 1700000000},
]}


class TestApt(unittest.TestCase):
    def tr(self, q):
        return nameof.translate_apt(q.split(), q, APT)

    def names(self, b, src=None):
        return [c for c, _ in nameof.deb_candidates(b, src)]

    def test_curated_table(self):
        self.assertEqual(self.tr("build-essential"), ["base-devel"])
        self.assertEqual(self.tr("libssl-dev"), ["openssl"])

    def test_generated_table_loaded(self):
        self.assertGreater(len(APT["generated"]), 10000)
        self.assertEqual(self.tr("libgtk-3-dev"), ["gtk3"])
        self.assertEqual(self.tr("qtbase5-dev"), ["qt5-base"])

    def test_curated_wins_over_generated(self):
        apt = {"apt": {"foo": "manual"}, "generated": {"foo": "auto"}}
        self.assertEqual(nameof.translate_apt(["foo"], "foo", apt), ["manual"])

    def test_description_not_translated(self):
        self.assertEqual(self.tr("grabar pantalla"), [])
        # palabras sueltas de una descripcion no se traducen como paquetes apt
        apt = {"apt": {"code": "vsc"}, "generated": {}}
        self.assertEqual(nameof.translate_apt(["code", "editor"], "code editor", apt), [])

    def test_several_apt_names(self):
        self.assertEqual(self.tr("build-essential libssl-dev"), ["base-devel", "openssl"])

    def test_candidates(self):
        self.assertIn("foo", self.names("libfoo2-dev"))
        self.assertEqual(self.names("python3-xyz")[0], "python-xyz")
        self.assertEqual(self.names("libfoo-bar-perl")[0], "perl-foo-bar")
        self.assertEqual(self.names("openjdk-21-jdk")[0], "jdk21-openjdk")
        self.assertEqual(self.names("qtbase5-dev")[0], "qt5-base")
        self.assertEqual(self.names("libqt5svg5-dev")[0], "qt5-svg")
        self.assertIn("gtk3", self.names("libgtk-3-dev"))
        self.assertIn("gtk3", self.names("libgtk-3-0", "gtk+3.0"))

    def test_candidates_weak_not_for_aur(self):
        weak = [c for c, strong in nameof.deb_candidates("libfoo-dev") if not strong]
        self.assertIn("foo", weak)


class TestRepology(unittest.TestCase):
    DATA = [
        {"repo": "ubuntu_24_04", "binnames": ["openssl", "libssl-dev"]},
        {"repo": "arch", "srcname": "openssl", "binname": "openssl"},
        {"repo": "arch", "binname": "lib32-openssl"},
        {"repo": "aur", "binname": "openssl-git"},
    ]

    def test_confirmed_by_debian_binnames(self):
        self.assertEqual(nameof.parse_repology(self.DATA, "libssl-dev"), ["openssl"])

    def test_unconfirmed_is_ignored(self):
        self.assertEqual(nameof.parse_repology(self.DATA, "libfoo-dev"), [])
        self.assertEqual(nameof.parse_repology([], "x"), [])
        self.assertEqual(nameof.parse_repology({"error": 1}, "x"), [])

    def test_aur_fallback_skips_vcs(self):
        d = [{"repo": "debian_12", "binnames": ["foo"]},
             {"repo": "aur", "binname": "foo-git"}, {"repo": "aur", "binname": "foo-bin"}]
        self.assertEqual(nameof.parse_repology(d, "foo"), ["foo-bin"])


class TestParse(unittest.TestCase):
    def test_pacman(self):
        p = nameof.parse_pacman_ss(PACMAN_OUT)
        self.assertEqual([x.name for x in p], ["htop", "btop"])
        self.assertTrue(p[0].installed)
        self.assertFalse(p[1].installed)
        self.assertEqual(p[1].desc, "A monitor of resources")

    def test_aur(self):
        p = nameof.parse_aur(AUR_JSON)
        self.assertEqual(p[0].source, "aur")
        self.assertTrue(p[1].ood)
        self.assertEqual(p[1].desc, "")
        self.assertEqual(nameof.parse_aur({"results": []}), [])


class TestRank(unittest.TestCase):
    def test_exact_beats_partial(self):
        alts = nameof.alternatives(["htop"], {})
        a = nameof.Pkg("htop", "extra")
        b = nameof.Pkg("htop-vim", "aur", popularity=50, votes=900)
        sa = nameof.score(a, "htop", alts, [])
        sb = nameof.score(b, "htop", alts, [])
        self.assertGreater(sa, sb)

    def test_not_covering_query_dropped(self):
        alts = nameof.alternatives(["grabar", "pantalla"], APT["synonyms"])
        p = nameof.Pkg("foo", "extra", desc="record only audio")
        self.assertLess(nameof.score(p, "grabar-pantalla", alts, []), 0)

    def test_synonym_match(self):
        alts = nameof.alternatives(["grabar", "pantalla"], APT["synonyms"])
        p = nameof.Pkg("kooha", "extra", desc="Elegant screen recorder")
        self.assertGreater(nameof.score(p, "grabar-pantalla", alts, []), 0)

    def test_apt_candidate_marked(self):
        p = nameof.Pkg("base-devel", "extra")
        s = nameof.score(p, "build-essential", [{"build-essential"}], ["base-devel"])
        self.assertGreaterEqual(s, 100)
        self.assertEqual(p.via, "apt")


class TestCommand(unittest.TestCase):
    def test_repo(self):
        self.assertEqual(nameof.build_command(nameof.Pkg("a", "extra"), "yay"),
                         ["sudo", "pacman", "-S", "a"])

    def test_aur_helper(self):
        self.assertEqual(nameof.build_command(nameof.Pkg("a", "aur"), "yay"), ["yay", "-S", "a"])

    def test_aur_no_helper(self):
        c = nameof.build_command(nameof.Pkg("a", "aur"), None)
        self.assertIn("makepkg -si", nameof.cmd_str(c))

    def test_regex_escape(self):
        self.assertEqual(nameof.rx_escape("g++"), r"g\+\+")


if __name__ == "__main__":
    unittest.main()
