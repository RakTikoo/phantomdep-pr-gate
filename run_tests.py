#!/usr/bin/env python3
"""Self-contained offline tests: python3 run_tests.py (zero deps, zero network).

Every audit in here uses FakeRegistry loaded from tests/fixtures/registry/.
No test touches LiveRegistry or the network.
"""
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phantomdep as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(ROOT, "fixtures")
REGDIR = os.path.join(ROOT, "tests", "fixtures", "registry")
NOW = datetime(2026, 11, 10, tzinfo=timezone.utc)  # fixed: deterministic ages


def registry():
    # today=NOW: relative fixture dates (created_days_ago) resolve
    # against the same pinned clock the audits use, so ages in this
    # suite stay deterministic on any run date.
    return pd.FakeRegistry.from_fixture_dir(REGDIR, today=NOW)


def run_pair(pair):
    base = os.path.join(FIX, pair, "base")
    head = os.path.join(FIX, pair, "head")
    added = pd.diff_manifests(pd.load_manifests_from_dir(base),
                              pd.load_manifests_from_dir(head))
    return added, pd.audit(added, registry(), head, now=NOW)


class CorpusTests(unittest.TestCase):
    def test_01_clean_npm_ok(self):
        added, results = run_pair("01-clean-npm")
        self.assertEqual([a.name for a in added], ["lodash"])
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_02_typo_pypi_not_found_and_suspect(self):
        added, results = run_pair("02-typo-pypi")
        self.assertEqual([a.name for a in added], ["reqeusts"])
        self.assertIn("NOT-FOUND", results[0].verdicts)
        self.assertIn("SUSPECT-TYPO", results[0].verdicts)
        self.assertEqual(results[0].typo_match, "requests")
        self.assertEqual(pd.exit_code_for(results), 1)

    def test_03_newborn_pypi(self):
        added, results = run_pair("03-newborn-pypi")
        self.assertEqual([a.name for a in added], ["freshpypi-lib"])
        self.assertIn("NEWBORN", results[0].verdicts)
        self.assertEqual(results[0].age_days, 3)
        self.assertNotIn("UNUSED", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 0)  # warning only

    def test_04_unused_npm(self):
        added, results = run_pair("04-unused-npm")
        self.assertEqual([a.name for a in added], ["axios"])
        self.assertIn("UNUSED", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_05_scoped_npm(self):
        added, results = run_pair("05-scoped-npm")
        self.assertEqual([a.name for a in added], ["@babel/core"])
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertTrue(results[0].imported)

    def test_06_version_bump_ignored(self):
        added, results = run_pair("06-version-bump")
        self.assertEqual(added, [])
        self.assertEqual(results, [])

    def test_07_removed_ignored(self):
        added, _ = run_pair("07-removed")
        self.assertEqual(added, [])

    def test_08_devdeps_detected(self):
        added, results = run_pair("08-devdeps-npm")
        self.assertEqual([a.name for a in added], ["eslint"])
        self.assertEqual(results[0].verdicts, ["OK"])

    def test_09_pyproject_alias_and_optional_deps(self):
        added, results = run_pair("09-pyproject-alias")
        self.assertEqual({a.name for a in added}, {"scikit-learn", "requests"})
        for r in results:
            self.assertEqual(r.verdicts, ["OK"], r.name)
            self.assertTrue(r.imported, r.name)

    def test_10_requirements_clean(self):
        added, results = run_pair("10-requirements-clean")
        self.assertEqual([a.name for a in added], ["requests"])
        self.assertEqual(results[0].verdicts, ["OK"])
        # PyPI downloads are honestly unknown, never fabricated
        self.assertIsNone(results[0].weekly_downloads)

    def test_12_typo_lookalike_preact_no_block(self):
        added, results = run_pair("12-typo-lookalike-npm")
        self.assertEqual([a.name for a in added], ["preact"])
        self.assertIn("TYPO-LOOKALIKE", results[0].verdicts)
        self.assertNotIn("SUSPECT-TYPO", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_13_peer_to_deps_move_not_addition(self):
        added, _ = run_pair("13-peer-move-npm")
        self.assertEqual(added, [])

    def test_14_nonregistry_workspace_skipped(self):
        added, results = run_pair("14-nonregistry-npm")
        self.assertEqual([a.name for a in added], ["local-lib"])
        self.assertEqual(results[0].verdicts, ["SKIPPED-NONREGISTRY"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_15_scoped_clean_no_typo(self):
        added, results = run_pair("15-scoped-clean-npm")
        self.assertEqual([a.name for a in added], ["@angular/core"])
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_16_pypi_import_aliases(self):
        added, results = run_pair("16-pypi-import-alias")
        self.assertEqual({a.name for a in added}, {
            "google-auth", "grpcio", "pydantic-settings",
            "python-dotenv", "python-multipart", "scikit-image",
        })
        self.assertEqual(len(results), 6)
        for result in results:
            self.assertTrue(result.imported, result.name)
            self.assertEqual(result.verdicts, ["OK"], result.name)
            self.assertEqual(pd.exit_code_for([result]), 0, result.name)

    def test_11_newborn_npm_low_downloads(self):
        added, results = run_pair("11-newborn-npm")
        self.assertIn("NEWBORN", results[0].verdicts)
        self.assertIn("LOW-DOWNLOADS", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_18_requirements_includes_followed(self):
        added, results = run_pair("18-requirements-includes")
        self.assertEqual([a.name for a in added], ["flask"])
        self.assertEqual(added[0].manifest_path, "requirements.txt")
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_19_requirements_include_cycle_safe(self):
        added, results = run_pair("19-requirements-include-cycle")
        self.assertEqual([a.name for a in added], ["requests"])
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_20_lockfile_direct_added(self):
        added, results = run_pair("20-lockfile-direct-added")
        # lodash enters through the lockfile alone (package.json is
        # unchanged); the transitive uid entry must NOT be audited.
        self.assertEqual([a.name for a in added], ["lodash"])
        self.assertEqual(added[0].manifest_path, "package-lock.json")
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_21_lockfile_typo_blocks(self):
        added, results = run_pair("21-lockfile-typo-blocks")
        self.assertEqual([a.name for a in added], ["lodahs"])
        self.assertIn("SUSPECT-TYPO", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 1)

    def test_22_lockfile_transitive_only_no_findings(self):
        added, results = run_pair("22-lockfile-transitive-only")
        self.assertEqual(added, [])
        self.assertEqual(results, [])

    def test_23_declared_typing_import_counts_as_used(self):
        added, results = run_pair("23-type-checking-declared")
        self.assertEqual([a.name for a in added], ["requests"])
        self.assertIs(results[0].imported, True)
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_24_undeclared_typing_import_is_outside_manifest_delta(self):
        pair = "24-type-checking-undeclared"
        head = os.path.join(FIX, pair, "head")
        undeclared = pd.AddedDep("requests", "pypi", "requirements.txt")
        self.assertIs(pd.check_imported(undeclared, head), True)
        added, results = run_pair(pair)
        self.assertEqual([a.name for a in added], ["flask"])
        self.assertEqual([r.name for r in results], ["flask"])
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_25_cargo_clean_ok(self):
        added, results = run_pair("25-cargo-clean")
        self.assertEqual([a.name for a in added], ["rand", "serde"])
        for r in results:
            self.assertEqual(r.ecosystem, "cargo")
            self.assertEqual(r.section, "dependencies")
            self.assertEqual(r.verdicts, ["OK"], r.name)
            self.assertTrue(r.imported, r.name)
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_26_cargo_bad_blocks_and_skips(self):
        added, results = run_pair("26-cargo-bad")
        by = {r.name: r for r in results}
        self.assertEqual({a.name for a in added},
                         {"serder", "phantom-crate-zzz", "freshcrate-lib",
                          "local-helper", "git-dep"})
        # typosquat-style name, not on crates.io: NOT-FOUND + SUSPECT-TYPO
        self.assertIn("NOT-FOUND", by["serder"].verdicts)
        self.assertIn("SUSPECT-TYPO", by["serder"].verdicts)
        self.assertEqual(by["serder"].typo_match, "serde")
        self.assertTrue(by["serder"].blocking)
        # plain nonexistent name: NOT-FOUND, no typo claim
        self.assertIn("NOT-FOUND", by["phantom-crate-zzz"].verdicts)
        self.assertNotIn("SUSPECT-TYPO", by["phantom-crate-zzz"].verdicts)
        # real but newborn crate: warning only, and it IS imported
        self.assertEqual(by["freshcrate-lib"].verdicts, ["NEWBORN"])
        self.assertEqual(by["freshcrate-lib"].age_days, 3)
        # path / git deps are never audited against crates.io
        self.assertEqual(by["local-helper"].verdicts, ["SKIPPED-NONREGISTRY"])
        self.assertEqual(by["git-dep"].verdicts, ["SKIPPED-NONREGISTRY"])
        self.assertEqual(pd.exit_code_for(results), 1)

    def test_27_cargo_workspace_dependencies(self):
        added, results = run_pair("27-cargo-workspace")
        # The member's unchanged `chrono = { workspace = true }` line is
        # not an addition; the workspace table entry is.
        self.assertEqual([a.name for a in added], ["chrono"])
        self.assertEqual(added[0].manifest_path, "Cargo.toml")
        self.assertEqual(added[0].section_hint, "workspace.dependencies")
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertTrue(results[0].imported)
        self.assertEqual(pd.exit_code_for(results), 0)


class UnitTests(unittest.TestCase):
    def test_levenshtein(self):
        self.assertEqual(pd.levenshtein("requests", "requests"), 0)
        self.assertEqual(pd.levenshtein("reqeusts", "requests"), 2)
        self.assertEqual(pd.levenshtein("lodahs", "lodash"), 2)
        self.assertEqual(pd.levenshtein("", "abc"), 3)

    def test_popular_itself_not_typo(self):
        self.assertIsNone(pd.closest_popular("requests", "pypi"))
        self.assertIsNone(pd.closest_popular("lodash", "npm"))
        self.assertIsNone(pd.closest_popular("@babel/core", "npm"))

    def test_parse_requirements_variants(self):
        deps = pd.parse_requirements(
            "requests>=2.31\nflask[async]==3.0; python_version>'3.8'\n"
            "# comment\n-r other.txt\nnumpy\n")
        self.assertEqual(set(deps), {"requests", "flask", "numpy"})

    def test_requirements_includes_with_resolver(self):
        files = {
            "deps/base.txt": "flask==3.0.0\n-r more.txt\n",
            "deps/more.txt": "numpy>=1.26\n",
        }
        entries = pd._parse_requirements_entries(
            "requests>=2.31\n-r deps/base.txt\n",
            resolver=files.get, _origin="requirements.txt",
            _seen=frozenset({"requirements.txt"}))
        self.assertEqual(set(entries), {"requests", "flask", "numpy"})

    def test_requirements_include_cycle_terminates(self):
        files = {
            "a.txt": "-r b.txt\nflask==3.0.0\n",
            "b.txt": "-r a.txt\nrequests>=2.31\n",
        }
        entries = pd._parse_requirements_entries(
            "-r a.txt\n", resolver=files.get,
            _origin="requirements.txt",
            _seen=frozenset({"requirements.txt"}))
        self.assertEqual(set(entries), {"flask", "requests"})

    def test_requirements_include_missing_and_escaping(self):
        entries = pd._parse_requirements_entries(
            "-r gone.txt\n-r ../outside.txt\nrequests>=2.31\n",
            resolver=lambda target: None, _origin="requirements.txt",
            _seen=frozenset({"requirements.txt"}))
        self.assertEqual(set(entries), {"requests"})

    def test_parse_package_lock_direct_only(self):
        text = json.dumps({
            "name": "x", "lockfileVersion": 3,
            "packages": {
                "": {"dependencies": {"lodash": "^4.17.21",
                                      "@babel/core": "^7.0.0"}},
                "node_modules/lodash": {"version": "4.17.21"},
                "node_modules/@babel/core": {"version": "7.24.0"},
                "node_modules/ms": {"version": "2.1.3"},
                "node_modules/lodash/node_modules/ms": {
                    "version": "2.0.0"},
            }})
        entries = pd._parse_package_lock_entries(text)
        self.assertEqual(set(entries), {"lodash", "@babel/core"})
        self.assertEqual(entries["lodash"].spec, "4.17.21")

    def test_parse_package_lock_v1_not_read(self):
        text = json.dumps({
            "name": "x", "lockfileVersion": 1,
            "dependencies": {"lodash": {"version": "4.17.21"}}})
        self.assertEqual(pd._parse_package_lock_entries(text), {})

    def test_diff_file_lockfile_lines_ignored(self):
        diff = (
            "diff --git a/package-lock.json b/package-lock.json\n"
            "--- a/package-lock.json\n"
            "+++ b/package-lock.json\n"
            "@@ -1,2 +1,3 @@\n"
            '     "node_modules/ms": {"version": "2.1.3"},\n'
            '+    "node_modules/lodahs": {"version": "4.17.21"},\n')
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_parse_pyproject_string_fallback_shapes(self):
        deps = pd.parse_pyproject(
            '[project]\nname="x"\ndependencies=["requests>=2.31"]\n'
            '[project.optional-dependencies]\ndev=["pytest>=8"]\n')
        self.assertIn("requests", deps)
        self.assertIn("pytest", deps)

    def test_unknown_alias_is_unknown_not_unused(self):
        dep = pd.AddedDep(name="some-hyphen-lib", ecosystem="pypi",
                          manifest="requirements.txt")
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.py"), "w") as fh:
                fh.write("print(1)\n")
            self.assertIsNone(pd.check_imported(dep, d))

    def test_diff_file_mode(self):
        diff = (
            "diff --git a/requirements.txt b/requirements.txt\n"
            "--- a/requirements.txt\n+++ b/requirements.txt\n"
            "@@ -1 +1,2 @@\n flask==3.0.0\n+reqeusts==2.31.0\n")
        added = pd.parse_diff_file(diff)
        self.assertEqual([a.name for a in added], ["reqeusts"])

    def test_diff_file_version_bump_cancels(self):
        diff = (
            "diff --git a/package.json b/package.json\n"
            "--- a/package.json\n+++ b/package.json\n"
            '@@ -1 +1 @@\n-    "lodash": "^4.17.20"\n+    "lodash": "^4.17.21"\n')
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_diff_file_single_line_package_json(self):
        diff = (
            "diff --git a/package.json b/package.json\n"
            "--- a/package.json\n+++ b/package.json\n"
            '@@ -1 +1 @@\n-{"name":"x","dependencies":{}}\n'
            '+{"name":"x","dependencies":{"lodash":"^4.17.21"}}\n')
        added = pd.parse_diff_file(diff)
        self.assertEqual([a.name for a in added], ["lodash"])

    def test_fake_registry_missing_is_not_found(self):
        info = registry().lookup("pypi", "definitely-not-in-fixtures-zzz")
        self.assertFalse(info.exists)

    def test_render_comment_and_json(self):
        _, results = run_pair("02-typo-pypi")
        md = pd.render_comment(results)
        self.assertIn("reqeusts", md)
        self.assertIn("Blocking", md)
        data = json.loads(pd.results_to_json(results))
        self.assertEqual(data["exit_code"], 1)

    def test_no_network_guard(self):
        # FakeRegistry has no socket/urllib surface; LiveRegistry never used here.
        self.assertFalse(hasattr(registry(), "_get_json"))


class CliTests(unittest.TestCase):
    def _cli(self, *argv):
        return subprocess.run([sys.executable, os.path.join(ROOT, "phantomdep.py"), *argv],
                              capture_output=True, text=True, timeout=30)

    def test_cli_clean_pair_exit_0(self):
        r = self._cli("--base-dir", os.path.join(FIX, "01-clean-npm", "base"),
                      "--head-dir", os.path.join(FIX, "01-clean-npm", "head"),
                      "--registry-fixtures", REGDIR)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lodash", r.stdout)

    def test_cli_typo_pair_exit_1_and_comment(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            comment = os.path.join(d, "comment.md")
            r = self._cli("--base-dir", os.path.join(FIX, "02-typo-pypi", "base"),
                          "--head-dir", os.path.join(FIX, "02-typo-pypi", "head"),
                          "--registry-fixtures", REGDIR,
                          "--comment-out", comment)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            with open(comment) as fh:
                self.assertIn("PhantomDep PR Gate", fh.read())

    def test_cli_json(self):
        r = self._cli("--base-dir", os.path.join(FIX, "10-requirements-clean", "base"),
                      "--head-dir", os.path.join(FIX, "10-requirements-clean", "head"),
                      "--registry-fixtures", REGDIR, "--json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["results"][0]["name"], "requests")

    def test_cli_no_mode_is_usage_error(self):
        self.assertEqual(self._cli().returncode, 2)


class SarifTests(unittest.TestCase):
    def _cli(self, *argv):
        return subprocess.run([sys.executable, os.path.join(ROOT, "phantomdep.py"), *argv],
                              capture_output=True, text=True, timeout=30)

    def _pair_args(self, scenario):
        return ("--base-dir", os.path.join(FIX, scenario, "base"),
                "--head-dir", os.path.join(FIX, scenario, "head"),
                "--registry-fixtures", REGDIR)

    def test_sarif_blocking_finding_matches_json(self):
        args = self._pair_args("02-typo-pypi")
        rj = self._cli(*args, "--json")
        rs = self._cli(*args, "--sarif")
        self.assertEqual(rs.returncode, rj.returncode)
        self.assertEqual(rs.returncode, 1, rs.stderr)
        report = json.loads(rj.stdout)
        sarif = json.loads(rs.stdout)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertIn("sarif-2.1.0", sarif["$schema"])
        run = sarif["runs"][0]
        self.assertEqual(len(run["results"]), len(report["results"]))
        rule_ids = {rule["id"] for rule in run["tool"]["driver"]["rules"]}
        for entry, res in zip(report["results"], run["results"]):
            self.assertEqual(res["ruleId"], ", ".join(entry["verdicts"]))
            self.assertIn(res["ruleId"], rule_ids)
            self.assertEqual(res["properties"]["package"], entry["name"])
            self.assertEqual(res["properties"]["ecosystem"], entry["ecosystem"])
            self.assertEqual(res["properties"]["verdicts"], entry["verdicts"])
            self.assertEqual(res["properties"]["blocking"], entry["blocking"])
            self.assertEqual(
                res["locations"][0]["physicalLocation"]["artifactLocation"]["uri"],
                entry["manifest_path"].replace("\\", "/"))
        req = next(res for res in run["results"]
                   if res["properties"]["package"] == "reqeusts")
        self.assertEqual(req["level"], "error")
        self.assertIn("NOT-FOUND", req["message"]["text"])
        self.assertEqual(run["properties"]["exit_code"], 1)

    def test_sarif_warning_and_clean_levels(self):
        args = self._pair_args("12-typo-lookalike-npm")
        rj = self._cli(*args, "--json")
        rs = self._cli(*args, "--sarif")
        self.assertEqual(rs.returncode, rj.returncode)
        self.assertEqual(rs.returncode, 0, rs.stderr)
        report = json.loads(rj.stdout)
        sarif = json.loads(rs.stdout)
        run = sarif["runs"][0]
        self.assertEqual(len(run["results"]), len(report["results"]))
        self.assertIn("warning", [res["level"] for res in run["results"]])

        args_ok = self._pair_args("10-requirements-clean")
        rj_ok = self._cli(*args_ok, "--json")
        rs_ok = self._cli(*args_ok, "--sarif")
        self.assertEqual(rs_ok.returncode, rj_ok.returncode)
        self.assertEqual(rs_ok.returncode, 0, rs_ok.stderr)
        report_ok = json.loads(rj_ok.stdout)
        sarif_ok = json.loads(rs_ok.stdout)
        results_ok = sarif_ok["runs"][0]["results"]
        self.assertEqual(len(results_ok), len(report_ok["results"]))
        self.assertEqual([res["level"] for res in results_ok], ["note"])
        self.assertEqual(results_ok[0]["ruleId"], "OK")

    def test_sarif_and_json_are_mutually_exclusive(self):
        r = self._cli(*self._pair_args("10-requirements-clean"),
                      "--json", "--sarif")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")

    def test_results_to_sarif_direct(self):
        _, results = run_pair("02-typo-pypi")
        sarif = json.loads(pd.results_to_sarif(results))
        self.assertEqual(sarif["version"], "2.1.0")
        run = sarif["runs"][0]
        self.assertEqual(len(run["results"]), len(results))
        self.assertEqual(run["results"][0]["ruleId"],
                         ", ".join(results[0].verdicts))


def _audit_one(name, eco, info, spec="^1.0.0", head=None):
    reg = pd.FakeRegistry({(eco, name): info})
    dep = pd.AddedDep(name=name, ecosystem=eco, manifest="package.json"
                      if eco == "npm" else "requirements.txt",
                      version_spec=spec)
    return pd.audit_dep(dep, reg, head, now=NOW)


OLD = "2015-01-01T00:00:00.000Z"
YOUNG = "2026-11-05T00:00:00.000Z"


class TypoGuardTests(unittest.TestCase):
    def test_established_lookalikes_never_block(self):
        cases = [("preact", "npm", 3_000_000), ("ms", "npm", 90_000_000),
                 ("pug", "npm", 1_200_000), ("uid", "npm", 400_000),
                 ("numba", "pypi", None), ("sympy", "pypi", None),
                 ("black", "pypi", None)]
        for name, eco, dl in cases:
            r = _audit_one(name, eco, pd.RegistryInfo(
                exists=True, created=OLD, weekly_downloads=dl))
            self.assertIn("TYPO-LOOKALIKE", r.verdicts, name)
            self.assertFalse(r.blocking, name)
            self.assertEqual(pd.exit_code_for([r]), 0, name)

    def test_old_age_alone_exonerates_npm_low_downloads(self):
        r = _audit_one("preact", "npm", pd.RegistryInfo(
            exists=True, created=OLD, weekly_downloads=5))
        self.assertIn("TYPO-LOOKALIKE", r.verdicts)

    def test_not_found_still_blocks(self):
        r = _audit_one("reqeusts", "pypi", pd.RegistryInfo(exists=False),
                       spec="==2.31.0")
        self.assertIn("NOT-FOUND", r.verdicts)
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertEqual(pd.exit_code_for([r]), 1)

    def test_young_low_download_near_name_blocks(self):
        r = _audit_one("lodahs", "npm", pd.RegistryInfo(
            exists=True, created=YOUNG, weekly_downloads=3))
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertEqual(pd.exit_code_for([r]), 1)

    def test_young_pypi_near_name_blocks(self):
        r = _audit_one("requets", "pypi", pd.RegistryInfo(
            exists=True, created=YOUNG, weekly_downloads=None), spec="==1.0")
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertTrue(r.blocking)

    def test_unknown_registry_typo_is_warning_only(self):
        dep = pd.AddedDep(name="reqeusts", ecosystem="pypi",
                          manifest="requirements.txt", version_spec="==2.31.0")
        r = pd.audit_dep(dep, pd._UnknownRegistry(), None, now=NOW)
        self.assertIn("TYPO-LOOKALIKE", r.verdicts)
        self.assertIn("UNKNOWN-REGISTRY", r.verdicts)
        self.assertEqual(pd.exit_code_for([r]), 0)

    def test_scoped_compare_same_form_only(self):
        for name in ("@angular/core", "@nestjs/core", "@vue/cli"):
            self.assertIsNone(pd.closest_popular(name, "npm"), name)
            r = _audit_one(name, "npm", pd.RegistryInfo(
                exists=True, created=OLD, weekly_downloads=1_000_000))
            self.assertNotIn("SUSPECT-TYPO", r.verdicts, name)
            self.assertNotIn("TYPO-LOOKALIKE", r.verdicts, name)
        # scoped near a scoped popular still matches
        self.assertEqual(pd.closest_popular("@babel/cor", "npm"),
                         ("@babel/core", 1))
        # bare names of scoped populars are not popular themselves
        self.assertNotEqual((pd.closest_popular("core", "npm") or ("",))[0],
                            "@babel/core")


class TypoEvidenceTests(unittest.TestCase):
    def test_homoglyph_substitution_noted_in_text_and_json(self):
        r = _audit_one("1odash", "npm", pd.RegistryInfo(exists=False))
        self.assertEqual(r.typo_match, "lodash")
        self.assertEqual(r.typo_distance, 1)
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertEqual(r.typo_evidence, "homoglyph substitution: 1 for l")
        self.assertIn("homoglyph substitution: 1 for l", pd.render_text([r]))
        self.assertIn("homoglyph substitution: 1 for l",
                      pd.render_comment([r]))
        data = json.loads(pd.results_to_json([r]))
        self.assertEqual(data["exit_code"], 1)
        self.assertEqual(data["results"][0]["typo_evidence"],
                         "homoglyph substitution: 1 for l")

    def test_keyboard_adjacent_substitution_noted(self):
        r = _audit_one("lodadh", "npm", pd.RegistryInfo(exists=False))
        self.assertEqual(r.typo_match, "lodash")
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertEqual(r.typo_evidence,
                         "keyboard-adjacent substitution: d for s")
        self.assertIn("keyboard-adjacent substitution: d for s",
                      pd.render_text([r]))
        r2 = _audit_one("reqyests", "pypi", pd.RegistryInfo(exists=False))
        self.assertEqual(r2.typo_match, "requests")
        self.assertEqual(r2.typo_evidence,
                         "keyboard-adjacent substitution: y for u")

    def test_plain_and_transposition_keep_plain_evidence(self):
        plain = _audit_one("lodfsh", "npm", pd.RegistryInfo(exists=False))
        self.assertEqual(plain.typo_match, "lodash")
        self.assertEqual(plain.typo_evidence, "")
        self.assertIn("typo-of: lodash (distance 1)", pd.render_text([plain]))
        self.assertNotIn("substitution", pd.render_text([plain]))
        # an adjacent swap is a transposition even when the two letters
        # (a/s) are keyboard neighbours, so it is not labelled as one.
        swapped = _audit_one("lodahs", "npm", pd.RegistryInfo(exists=False))
        self.assertEqual(swapped.typo_distance, 2)
        self.assertEqual(swapped.typo_evidence, "")
        # reqeusts vs requests (transposition) keeps its old text evidence
        req = _audit_one("reqeusts", "pypi", pd.RegistryInfo(exists=False))
        self.assertEqual(req.typo_evidence, "")
        self.assertEqual(req.verdicts, ["NOT-FOUND", "SUSPECT-TYPO"])
        self.assertIn("typo-of: requests (distance 2)", pd.render_text([req]))

    def test_verdict_policy_unchanged_for_flagged_shapes(self):
        for name, eco in (("1odash", "npm"), ("lodadh", "npm"),
                          ("reqyests", "pypi")):
            old = _audit_one(name, eco, pd.RegistryInfo(
                exists=True, created=OLD, weekly_downloads=5))
            self.assertIn("TYPO-LOOKALIKE", old.verdicts, name)
            self.assertFalse(old.blocking, name)
            self.assertTrue(old.typo_evidence, name)


class NonRegistryTests(unittest.TestCase):
    def test_all_spec_forms_skipped(self):
        forms = ["workspace:*", "workspace:^1.0.0", "file:../local",
                 "link:../local", "git+https://github.com/x/y.git",
                 "git://github.com/x/y.git", "https://example.com/y.tgz",
                 "http://example.com/y.tgz", "npm:lodash@^4.17.21",
                 "catalog:", "portal:../y"]
        for spec in forms:
            r = _audit_one("some-lib", "npm", pd.RegistryInfo(exists=False),
                           spec=spec)
            self.assertEqual(r.verdicts, ["SKIPPED-NONREGISTRY"], spec)
            self.assertEqual(pd.exit_code_for([r]), 0, spec)

    def test_pep508_direct_reference_skipped(self):
        spec = "mypkg @ https://example.com/mypkg-1.0-py3-none-any.whl"
        deps = pd.parse_requirements(spec + "\n")
        self.assertIn("mypkg", deps)
        r = _audit_one("mypkg", "pypi", pd.RegistryInfo(exists=False),
                       spec=spec)
        self.assertEqual(r.verdicts, ["SKIPPED-NONREGISTRY"])

    def test_is_nonregistry_negative(self):
        for spec in ("^4.17.21", ">=2.31", "==1.0", "latest", "~1.2.3"):
            self.assertFalse(pd.is_nonregistry_spec(spec), spec)


class DiffModeTests(unittest.TestCase):
    def test_script_and_engines_lines_never_parse(self):
        diff = (
            "diff --git a/package.json b/package.json\n"
            "--- a/package.json\n+++ b/package.json\n"
            "@@ -1,4 +1,6 @@\n"
            '   "scripts": {\n'
            '-    "build": "tsc"\n'
            '+    "build:prod": "vite build",\n'
            '+    "lodash": "echo not-a-dep"\n'
            "   },\n"
            '   "engines": {\n'
            '+    "node": ">=18"\n'
            "   }\n")
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_dep_section_line_parses_with_section(self):
        diff = (
            "diff --git a/package.json b/package.json\n"
            "--- a/package.json\n+++ b/package.json\n"
            "@@ -1,3 +1,4 @@\n"
            '   "dependencies": {\n'
            '     "express": "^4.0.0",\n'
            '+    "lodash": "^4.17.21"\n'
            "   }\n")
        added = pd.parse_diff_file(diff)
        self.assertEqual([a.name for a in added], ["lodash"])
        self.assertEqual(added[0].section_hint, "dependencies")

    def test_peer_section_line_parses(self):
        diff = (
            "diff --git a/package.json b/package.json\n"
            "--- a/package.json\n+++ b/package.json\n"
            "@@ -1,2 +1,3 @@\n"
            '   "peerDependencies": {\n'
            '+    "react": "^18.0.0"\n'
            "   }\n")
        added = pd.parse_diff_file(diff)
        self.assertEqual([(a.name, a.section_hint) for a in added],
                         [("react", "peerDependencies")])

    def test_monorepo_same_name_add_remove_do_not_cancel(self):
        diff = (
            "diff --git a/packages/a/package.json b/packages/a/package.json\n"
            "--- a/packages/a/package.json\n+++ b/packages/a/package.json\n"
            "@@ -1,3 +1,4 @@\n"
            '   "dependencies": {\n'
            '+    "lodash": "^4.17.21"\n'
            "   }\n"
            "diff --git a/packages/b/package.json b/packages/b/package.json\n"
            "--- a/packages/b/package.json\n+++ b/packages/b/package.json\n"
            "@@ -1,3 +1,2 @@\n"
            '   "dependencies": {\n'
            '-    "lodash": "^4.17.20"\n'
            "   }\n")
        added = pd.parse_diff_file(diff)
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0].manifest_path, "packages/a/package.json")

    def test_pypi_case_insensitive_bump_cancels(self):
        diff = (
            "diff --git a/requirements.txt b/requirements.txt\n"
            "--- a/requirements.txt\n+++ b/requirements.txt\n"
            "@@ -1 +1 @@\n-Requests==2.0.0\n+requests==2.1.0\n")
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_pyproject_diff_only_inside_dependencies_array(self):
        diff = (
            "diff --git a/pyproject.toml b/pyproject.toml\n"
            "--- a/pyproject.toml\n+++ b/pyproject.toml\n"
            "@@ -1,3 +1,4 @@\n"
            " [project]\n"
            '+description = "requests are great"\n'
            ' dependencies = [\n'
            '+    "flask>=3",\n'
            " ]\n")
        added = pd.parse_diff_file(diff)
        self.assertEqual([a.name for a in added], ["flask"])
        self.assertEqual(added[0].section_hint, "project.dependencies")


class SectionTests(unittest.TestCase):
    def test_package_json_all_sections_and_hint(self):
        deps = pd._parse_package_json_entries(
            '{"dependencies": {"a": "1"}, "devDependencies": {"b": "1"},'
            ' "peerDependencies": {"c": "1"}, "optionalDependencies": {"d": "1"}}')
        self.assertEqual({k: v.section for k, v in deps.items()}, {
            "a": "dependencies", "b": "devDependencies",
            "c": "peerDependencies", "d": "optionalDependencies"})

    def test_pyproject_dependency_groups_and_poetry(self):
        text = (
            '[project]\nname="x"\ndependencies=["requests>=2"]\n'
            '[dependency-groups]\ndev=["pytest>=8"]\n'
            '[tool.poetry.dependencies]\npython="^3.11"\nclick="^8"\n')
        deps = pd.parse_pyproject(text)
        self.assertEqual(set(deps), {"requests", "pytest", "click"})
        entries = pd._parse_pyproject_entries(text)
        self.assertEqual(entries["pytest"].section, "dependency-groups.dev")
        self.assertEqual(entries["click"].section, "tool.poetry.dependencies")

    def test_section_shown_in_outputs(self):
        _, results = run_pair("01-clean-npm")
        self.assertEqual(results[0].section, "dependencies")
        self.assertIn("section: dependencies", pd.render_text(results))
        self.assertIn("dependencies", pd.render_comment(results))


class SilentPassTests(unittest.TestCase):
    def _cli(self, *argv):
        return subprocess.run([sys.executable,
                               os.path.join(ROOT, "phantomdep.py"), *argv],
                              capture_output=True, text=True, timeout=30)

    def test_unparseable_head_manifest_exit_2_names_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            base, head = os.path.join(d, "b"), os.path.join(d, "h")
            os.makedirs(base); os.makedirs(head)
            with open(os.path.join(base, "package.json"), "w") as fh:
                fh.write('{"dependencies": {}}')
            with open(os.path.join(head, "package.json"), "w") as fh:
                fh.write('{not json')
            r = self._cli("--base-dir", base, "--head-dir", head,
                          "--registry-fixtures", REGDIR)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("package.json", r.stderr)

    def test_invalid_toml_exit_2_not_fallback(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "pyproject.toml"), "w") as fh:
                fh.write('[project\ndependencies=["requests"]\n')
            with self.assertRaises(pd.ManifestError):
                pd.load_manifests_from_dir(d)

    def test_oversized_manifest_exit_2(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            base, head = os.path.join(d, "b"), os.path.join(d, "h")
            os.makedirs(base); os.makedirs(head)
            with open(os.path.join(head, "package.json"), "wb") as fh:
                fh.write(b'{"dependencies": {}}' + b" " * (pd.MAX_MANIFEST_BYTES + 1))
            r = self._cli("--base-dir", base, "--head-dir", head,
                          "--registry-fixtures", REGDIR)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("oversized", r.stderr)

    def test_fallback_parser_scoped_to_dep_arrays(self):
        text = ('[project]\nname = "x"\ndescription = "uses requests heavily"\n'
                'dependencies = ["flask>=3"]\n')
        entries = pd._fallback_pyproject_entries(text)
        self.assertEqual(set(entries), {"flask"})

    def test_git_mode_absent_manifest_ok_bad_ref_exit_2(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", *a], cwd=d, check=True,
                               capture_output=True, text=True)
            git("init", "-q")
            git("config", "user.email", "t@t.t"); git("config", "user.name", "t")
            with open(os.path.join(d, "README.md"), "w") as fh:
                fh.write("x\n")
            git("add", "."); git("commit", "-qm", "one")
            with open(os.path.join(d, "requirements.txt"), "w") as fh:
                fh.write("requests==2.32.3\n")
            with open(os.path.join(d, "app.py"), "w") as fh:
                fh.write("import requests\n")
            git("add", "."); git("commit", "-qm", "two")
            r = self._cli("--base", "HEAD~1", "--head", "HEAD", "--repo", d,
                          "--registry-fixtures", REGDIR)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("requests", r.stdout)
            r2 = self._cli("--base", "no-such-ref-zzz", "--head", "HEAD",
                           "--repo", d, "--registry-fixtures", REGDIR)
            self.assertEqual(r2.returncode, 2, r2.stdout + r2.stderr)


class _FakeResp:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()
    def read(self, n=-1):
        return self._body if n is None or n < 0 else self._body[:n]
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class LiveRegistryParseTests(unittest.TestCase):
    RAW = os.path.join(ROOT, "tests", "fixtures", "registry-raw")

    def _load(self, name):
        with open(os.path.join(self.RAW, name)) as fh:
            return json.load(fh)

    def _mock(self, router, seen):
        import unittest.mock as mock
        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            seen.append(url)
            return _FakeResp(router(url))
        return mock.patch.object(pd.urllib.request, "urlopen", fake_urlopen)

    def test_npm_real_shape_and_downloads(self):
        npm, dl = self._load("npm-lodash.json"), self._load("npm-downloads-lodash.json")
        seen = []
        with self._mock(lambda u: dl if "downloads" in u else npm, seen):
            info = pd.LiveRegistry().lookup("npm", "lodash")
        self.assertTrue(info.exists)
        self.assertEqual(info.created, "2012-04-23T16:58:13.241Z")
        self.assertEqual(info.weekly_downloads, 55000000)

    def test_scoped_npm_url_percent2f(self):
        npm = dict(self._load("npm-lodash.json"), name="@babel/core")
        seen = []
        with self._mock(lambda u: {"downloads": 1} if "downloads" in u else npm, seen):
            pd.LiveRegistry().lookup("npm", "@babel/core")
        self.assertTrue(any("%2F" in u for u in seen), seen)

    def test_bool_downloads_rejected(self):
        npm = self._load("npm-lodash.json")
        with self._mock(lambda u: {"downloads": True} if "downloads" in u else npm, []):
            info = pd.LiveRegistry().lookup("npm", "lodash")
        self.assertIsNone(info.weekly_downloads)

    def test_malformed_npm_shape_is_unknown(self):
        with self._mock(lambda u: {"unexpected": 1}, []):
            info = pd.LiveRegistry().lookup("npm", "lodash")
        self.assertIsNone(info.exists)

    def test_pypi_yanked_skipped_and_upload_time_fallback(self):
        payload = self._load("pypi-requests.json")
        with self._mock(lambda u: payload, []):
            info = pd.LiveRegistry().lookup("pypi", "requests")
        self.assertTrue(info.exists)
        # 2010 file is yanked; earliest real file has only upload_time
        self.assertEqual(info.created, "2011-02-13T00:00:00")
        self.assertIsNone(info.weekly_downloads)

    def test_negative_age_is_unknown(self):
        r = _audit_one("freshpypi-lib", "pypi", pd.RegistryInfo(
            exists=True, created="2027-01-01T00:00:00.000Z"), spec=">=0.1")
        self.assertIsNone(r.age_days)
        self.assertNotIn("NEWBORN", r.verdicts)


class ImportV2Tests(unittest.TestCase):
    def _check(self, dep_name, eco, files):
        import tempfile
        d = tempfile.mkdtemp()
        for rel, content in files.items():
            p = os.path.join(d, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as fh:
                fh.write(content)
        dep = pd.AddedDep(name=dep_name, ecosystem=eco,
                          manifest="package.json" if eco == "npm" else "requirements.txt")
        return pd.check_imported(dep, d)

    def test_export_from(self):
        self.assertTrue(self._check("axios", "npm",
                                    {"a.js": "export { x } from 'axios';\n"}))

    def test_python_comma_and_semicolon_imports(self):
        self.assertTrue(self._check("requests", "pypi",
                                    {"a.py": "import os, requests\n"}))
        self.assertTrue(self._check("requests", "pypi",
                                    {"a.py": "x = 1; import requests\n"}))

    def test_dunder_import_and_importlib(self):
        self.assertTrue(self._check("requests", "pypi",
                                    {"a.py": "m = __import__('requests')\n"}))
        self.assertTrue(self._check(
            "requests", "pypi",
            {"a.py": "import importlib\nm = importlib.import_module('requests')\n"}))

    def test_new_extensions(self):
        self.assertTrue(self._check("requests", "pypi",
                                    {"a.pyi": "import requests\n"}))
        self.assertTrue(self._check("axios", "npm",
                                    {"a.mts": "import axios from 'axios';\n"}))
        self.assertTrue(self._check("requests", "pypi",
                                    {"n.ipynb": '{"cells": [{"source": ["import requests"]}]}'}))

    def test_config_reference_no_unused(self):
        self.assertEqual(self._check(
            "axios", "npm",
            {"tailwind.config.js": "module.exports = { plugins: ['axios'] };\n",
             "src/index.js": "console.log(1);\n"}), "referenced")
        self.assertEqual(self._check(
            "axios", "npm",
            {"package.json": '{"scripts": {"go": "axios --help"}}'}), "referenced")

    def test_manifest_self_listing_is_not_a_reference(self):
        self.assertFalse(self._check(
            "axios", "npm",
            {"package.json": '{"dependencies": {"axios": "^1.0.0"}}',
             "src/index.js": "console.log(1);\n"}))

    def test_new_aliases(self):
        cases = [("mysqlclient", "import MySQLdb\n"),
                 ("djangorestframework", "import rest_framework\n"),
                 ("GitPython", "import git\n"),
                 ("pyserial", "import serial\n"),
                 ("protobuf", "import google.protobuf\n"),
                 ("attrs", "import attr\n"),
                 ("opencv-python", "import cv2\n")]
        for name, src in cases:
            self.assertTrue(self._check(name, "pypi", {"a.py": src}), name)

    def test_symlink_escape_not_followed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as outside, \
                tempfile.TemporaryDirectory() as root:
            secret = os.path.join(outside, "evil.py")
            with open(secret, "w") as fh:
                fh.write("import requests\n")
            os.symlink(secret, os.path.join(root, "linked.py"))
            dep = pd.AddedDep(name="requests", ecosystem="pypi",
                              manifest="requirements.txt")
            self.assertFalse(pd.check_imported(dep, root))

    def test_audit_cap_200(self):
        deps = [pd.AddedDep(name=f"pkg-{i:03d}", ecosystem="npm",
                            manifest="package.json", version_spec="^1.0.0")
                for i in range(205)]
        results = pd.audit(deps, pd.FakeRegistry({}), None, now=NOW)
        self.assertEqual(len(results), 205)
        self.assertEqual([r.verdicts for r in results[200:]],
                         [["NOT-AUDITED"]] * 5)


class MiscFixTests(unittest.TestCase):
    def test_invalid_dep_names_filtered(self):
        self.assertIsNone(pd.parse_requirement_name("./localpkg"))
        self.assertIsNone(pd.parse_requirement_name("-"))
        deps = pd.parse_requirements("./localpkg\nrequests>=2\n")
        self.assertEqual(set(deps), {"requests"})

    def test_comment_marker_and_pipe_escaping(self):
        r = pd.DepResult(name="a|b", ecosystem="npm", manifest="package.json",
                         version_spec="1", exists=True, age_days=10,
                         weekly_downloads=None, typo_match=None,
                         typo_distance=None, imported=True, verdicts=["OK"])
        md = pd.render_comment([r])
        self.assertTrue(md.startswith(pd.COMMENT_MARKER))
        self.assertIn("a\\|b", md)

    def test_malformed_fixture_is_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "bad.json"), "w") as fh:
                json.dump({"ecosystem": "npm", "name": "x", "exists": "yes"}, fh)
            with self.assertRaises(ValueError):
                pd.FakeRegistry.from_fixture_dir(d)
            with open(os.path.join(d, "bad.json"), "w") as fh:
                json.dump({"ecosystem": "npm", "name": "x", "exists": True,
                           "weekly_downloads": True}, fh)
            with self.assertRaises(ValueError):
                pd.FakeRegistry.from_fixture_dir(d)

    def test_newborn_fixtures_never_age_out(self):
        # The newborn fixtures use relative created_days_ago, so on any
        # future run date they still resolve to a 3-day-old package —
        # the demo/CLI path used to rot with the calendar (the fixture
        # read OK once its hard-coded date passed NEWBORN_DAYS).
        future = datetime(2035, 6, 1, tzinfo=timezone.utc)
        reg = pd.FakeRegistry.from_fixture_dir(REGDIR, today=future)
        for eco, name in (("pypi", "freshpypi-lib"), ("npm", "tiny-new-lib")):
            info = reg.lookup(eco, name)
            self.assertTrue(info.exists, name)
            age = (future - pd._parse_date(info.created)).days
            self.assertEqual(age, 3, name)
            self.assertLess(age, pd.NEWBORN_DAYS, name)
        # The default load (wall clock — the CLI/demo path) resolves
        # to a newborn right now, too.
        info = pd.FakeRegistry.from_fixture_dir(REGDIR).lookup(
            "pypi", "freshpypi-lib")
        age = (datetime.now(timezone.utc) - pd._parse_date(info.created)).days
        self.assertLess(age, pd.NEWBORN_DAYS)
        # created + created_days_ago together are ambiguous: an error.
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "both.json"), "w") as fh:
                json.dump({"ecosystem": "pypi", "name": "x", "exists": True,
                           "created": "2026-01-01T00:00:00.000Z",
                           "created_days_ago": 3}, fh)
            with self.assertRaises(ValueError):
                pd.FakeRegistry.from_fixture_dir(d)

    def test_popular_list_refresh(self):
        for n in ("dayjs", "nanoid", "three"):
            self.assertIn(n, pd.POPULAR_NPM)
            self.assertIsNone(pd.closest_popular(n, "npm"))
        for n in ("typing-extensions", "packaging", "rich"):
            self.assertIn(n, pd.POPULAR_PYPI)
        self.assertNotIn("pip", pd.POPULAR_PYPI)
        self.assertNotIn("wheel", pd.POPULAR_PYPI)

    def test_action_yml_contract(self):
        with open(os.path.join(ROOT, "action.yml")) as fh:
            yml = fh.read()
        self.assertIn("if: always()", yml)
        self.assertIn('!= "0"', yml)              # enforce fails on ANY non-zero
        self.assertIn("paginate", yml)
        self.assertIn("per_page: 100", yml)
        self.assertIn("<!-- phantomdep-pr-gate -->", yml)
        self.assertIn("existsSync", yml)          # missing comment tolerated
        self.assertIn(".includes(marker)", yml)   # marker anywhere in body

class MonorepoTests(unittest.TestCase):
    def test_16_monorepo_mixed(self):
        added, results = run_pair("16-monorepo-mixed")
        self.assertEqual({(a.name, a.manifest_path) for a in added}, {
            ("lodash", "packages/web/package.json"),
            ("requests", "packages/api/requirements.txt"),
            ("flask", "services/worker/pyproject.toml")})
        for r in results:
            self.assertEqual(r.verdicts, ["OK"], r.name)
        self.assertEqual(pd.exit_code_for(results), 0)
        # node_modules manifest was excluded, base-only manifest ignored
        self.assertNotIn("evil-not-real-zzz", [a.name for a in added])

    def test_17_monorepo_peer_move_not_addition(self):
        added, _ = run_pair("17-monorepo-peer-move")
        self.assertEqual(added, [])

    def test_manifest_path_in_all_outputs(self):
        _, results = run_pair("16-monorepo-mixed")
        self.assertIn("packages/web/package.json", pd.render_text(results))
        self.assertIn("packages/web/package.json", pd.render_comment(results))
        data = json.loads(pd.results_to_json(results))
        paths = {r["name"]: r["manifest_path"] for r in data["results"]}
        self.assertEqual(paths["lodash"], "packages/web/package.json")

    def test_same_dep_in_two_manifests_both_audited(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for side in ("base", "head"):
                for pkg in ("a", "b"):
                    os.makedirs(os.path.join(d, side, pkg))
                    with open(os.path.join(d, side, pkg, "package.json"), "w") as fh:
                        fh.write('{"dependencies": {}}' if side == "base" else
                                 '{"dependencies": {"lodash": "^4"}}')
            added = pd.diff_manifests(
                pd.load_manifests_from_dir(os.path.join(d, "base")),
                pd.load_manifests_from_dir(os.path.join(d, "head")))
            self.assertEqual({a.manifest_path for a in added},
                             {"a/package.json", "b/package.json"})

    def test_unparseable_nested_manifest_exit_2_names_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "sub"))
            with open(os.path.join(d, "sub", "package.json"), "w") as fh:
                fh.write("{nope")
            with self.assertRaises(pd.ManifestError) as cm:
                pd.load_manifests_from_dir(d)
            self.assertIn(os.path.join("sub", "package.json"), str(cm.exception))

    def test_manifest_cap_truncation_not_silent(self):
        import io, tempfile
        from contextlib import redirect_stderr
        with tempfile.TemporaryDirectory() as d:
            for i in range(pd.MAX_MANIFESTS + 5):
                sub = os.path.join(d, f"pkg{i:03d}")
                os.makedirs(sub)
                with open(os.path.join(sub, "package.json"), "w") as fh:
                    fh.write('{"dependencies": {}}')
            err = io.StringIO()
            with redirect_stderr(err):
                m = pd.load_manifests_from_dir(d)
            # Loader loads all (symmetric cap is applied by diff_manifests);
            # the truncation flag is set and readable.
            self.assertTrue(m.truncated)
            self.assertEqual(len(m), pd.MAX_MANIFESTS + 5)
            added = pd.diff_manifests(pd.ManifestMap(), m)
            self.assertTrue(added.manifest_truncated)
            self.assertEqual(added.manifest_audited, pd.MAX_MANIFESTS)

    def test_diff_file_nested_paths(self):
        diff = (
            "diff --git a/packages/api/requirements.txt b/packages/api/requirements.txt\n"
            "--- a/packages/api/requirements.txt\n+++ b/packages/api/requirements.txt\n"
            "@@ -1 +1,2 @@\n flask==3.0.0\n+reqeusts==2.31.0\n"
            "diff --git a/services/w/pyproject.toml b/services/w/pyproject.toml\n"
            "--- a/services/w/pyproject.toml\n+++ b/services/w/pyproject.toml\n"
            "@@ -1,3 +1,4 @@\n [project]\n dependencies = [\n+    \"flask>=3\",\n ]\n")
        added = pd.parse_diff_file(diff)
        by_name = {a.name: a for a in added}
        self.assertEqual(by_name["reqeusts"].manifest_path,
                         "packages/api/requirements.txt")
        self.assertEqual(by_name["flask"].manifest_path, "services/w/pyproject.toml")

    def test_git_mode_monorepo(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", *a], cwd=d, check=True,
                               capture_output=True, text=True)
            git("init", "-q")
            git("config", "user.email", "t@t.t"); git("config", "user.name", "t")
            os.makedirs(os.path.join(d, "pkg", "sub"))
            with open(os.path.join(d, "pkg", "sub", "requirements.txt"), "w") as fh:
                fh.write("flask==3.0.0\n")
            git("add", "."); git("commit", "-qm", "one")
            with open(os.path.join(d, "pkg", "sub", "requirements.txt"), "w") as fh:
                fh.write("flask==3.0.0\nrequests==2.32.3\n")
            with open(os.path.join(d, "pkg", "sub", "app.py"), "w") as fh:
                fh.write("import requests\n")
            git("add", "."); git("commit", "-qm", "two")
            m_base = pd.load_manifests_from_ref("HEAD~1", d)
            m_head = pd.load_manifests_from_ref("HEAD", d)
            self.assertIn("pkg/sub/requirements.txt", m_head)
            added = pd.diff_manifests(m_base, m_head)
            self.assertEqual([(a.name, a.manifest_path) for a in added],
                             [("requests", "pkg/sub/requirements.txt")])


class PypistatsTests(unittest.TestCase):
    RAW = os.path.join(ROOT, "tests", "fixtures", "registry-raw")

    def _load(self, name):
        with open(os.path.join(self.RAW, name)) as fh:
            return json.load(fh)

    def _mock(self, router):
        import unittest.mock as mock
        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return _FakeResp(router(url))
        return mock.patch.object(pd.urllib.request, "urlopen", fake_urlopen)

    @staticmethod
    def _pypi_payload(created="2011-02-13T00:00:00"):
        return {"info": {"name": "requests"},
                "releases": {"1.0.0": [{"filename": "x.tar.gz", "yanked": False,
                                         "upload_time": created}]}}

    def test_pypistats_recent_shape_downloads(self):
        recent = self._load("pypistats-requests-recent.json")
        with self._mock(lambda u: recent if "pypistats" in u else self._pypi_payload()):
            info = pd.LiveRegistry().lookup("pypi", "requests")
        self.assertTrue(info.exists)
        self.assertEqual(info.weekly_downloads, 50000000)

    def test_pypistats_failure_degrades_to_unknown(self):
        def boom(url):
            if "pypistats" in url:
                raise OSError("network down")
            return self._pypi_payload()
        import unittest.mock as mock
        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            payload = boom(url)
            return _FakeResp(payload)
        with mock.patch.object(pd.urllib.request, "urlopen", fake_urlopen):
            info = pd.LiveRegistry().lookup("pypi", "requests")
        self.assertTrue(info.exists)
        self.assertIsNone(info.weekly_downloads)

    def test_pypistats_malformed_and_bool_rejected(self):
        for payload in (self._load("pypistats-malformed.json"),
                        {"data": {"last_week": True}, "package": "requests",
                         "type": "recent_downloads"},
                        {"data": [1, 2], "package": "requests"},
                        {"unexpected": 1}):
            with self._mock(lambda u, pl=payload: pl if "pypistats" in u
                            else self._pypi_payload()):
                info = pd.LiveRegistry().lookup("pypi", "requests")
            self.assertIsNone(info.weekly_downloads, payload)

    def test_pypistats_url_uses_pep503_name(self):
        seen = []
        recent = self._load("pypistats-requests-recent.json")
        def router(u):
            seen.append(u)
            return recent if "pypistats" in u else self._pypi_payload()
        with self._mock(router):
            pd.LiveRegistry().lookup("pypi", "My_Package.Name")
        self.assertTrue(any("pypistats.org/api/packages/my-package-name/recent" in u
                            for u in seen), seen)

    def test_young_high_downloads_pypi_exonerated_by_pypistats(self):
        recent = {"data": {"last_day": 9000, "last_week": 50000,
                           "last_month": 200000},
                  "package": "requets", "type": "recent_downloads"}
        young = self._pypi_payload("2026-11-05T00:00:00")
        young["info"] = {"name": "requets"}
        with self._mock(lambda u: recent if "pypistats" in u else young):
            info = pd.LiveRegistry().lookup("pypi", "requets")
        dep = pd.AddedDep(name="requets", ecosystem="pypi",
                          manifest="requirements.txt", version_spec="==1.0")
        reg = pd.FakeRegistry({("pypi", "requets"): info})
        r = pd.audit_dep(dep, reg, None, now=NOW)
        self.assertIn("TYPO-LOOKALIKE", r.verdicts)
        self.assertEqual(pd.exit_code_for([r]), 0)

    def test_young_low_downloads_pypi_still_blocks(self):
        recent = self._load("pypistats-young-recent.json")
        self.assertEqual(recent["package"], "requets")
        young = self._pypi_payload("2026-11-05T00:00:00")
        young["info"] = {"name": "requets"}
        with self._mock(lambda u: recent if "pypistats" in u else young):
            info = pd.LiveRegistry().lookup("pypi", "requets")
        self.assertEqual(info.weekly_downloads, 12)
        dep = pd.AddedDep(name="requets", ecosystem="pypi",
                          manifest="requirements.txt", version_spec="==1.0")
        reg = pd.FakeRegistry({("pypi", "requets"): info})
        r = pd.audit_dep(dep, reg, None, now=NOW)
        self.assertIn("SUSPECT-TYPO", r.verdicts)
        self.assertTrue(r.blocking)

    def test_fake_and_offline_registries_never_call_pypistats(self):
        import unittest.mock as mock
        with mock.patch.object(pd.urllib.request, "urlopen",
                               side_effect=AssertionError("network!")):
            self.assertTrue(registry().lookup("pypi", "requests").exists)
            self.assertIsNone(pd._UnknownRegistry().lookup("pypi", "requests").exists)


class DogfoodAndCiTests(unittest.TestCase):
    def test_dogfood_clean(self):
        added, results = run_pair("dogfood-clean")
        self.assertEqual({a.name for a in added}, {"lodash", "requests"})
        for r in results:
            self.assertEqual(r.verdicts, ["OK"], r.name)
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_dogfood_bad(self):
        added, results = run_pair("dogfood-bad")
        by = {r.name: r for r in results}
        self.assertIn("NOT-FOUND", by["reqeusts"].verdicts)
        self.assertIn("SUSPECT-TYPO", by["reqeusts"].verdicts)
        self.assertIn("NEWBORN", by["freshpypi-lib"].verdicts)
        self.assertIn("UNUSED", by["axios"].verdicts)
        self.assertEqual(pd.exit_code_for(results), 1)

    def test_dogfood_expected_comments_saved(self):
        for pair, fname in (("dogfood-clean", "dogfood-clean-comment.md"),
                            ("dogfood-bad", "dogfood-bad-comment.md")):
            _, results = run_pair(pair)
            with open(os.path.join(ROOT, "examples", fname)) as fh:
                self.assertEqual(fh.read(), pd.render_comment(results), fname)

    def test_dogfood_workflow_example_pins_tag(self):
        with open(os.path.join(ROOT, "examples", "dogfood-workflow.yml")) as fh:
            yml = fh.read()
        self.assertIn("RakTikoo/phantomdep-pr-gate@v0.1", yml)
        self.assertIn("pull_request", yml)

    def test_own_ci_workflow_contract(self):
        path = os.path.join(ROOT, ".github", "workflows", "tests.yml")
        self.assertTrue(os.path.isfile(path))
        with open(path) as fh:
            yml = fh.read()
        self.assertIn("push:", yml)
        self.assertIn("pull_request:", yml)
        self.assertIn("python3 run_tests.py", yml)
        self.assertIn('"3.11"', yml)
        self.assertIn('"3.12"', yml)
        self.assertIn("actions/checkout@v4", yml)
        self.assertIn("actions/setup-python@v5", yml)
        self.assertIn("permissions:", yml)
        self.assertIn("contents: read", yml)

    def test_release_notes_tagging_checklist(self):
        with open(os.path.join(ROOT, "RELEASE_NOTES.md")) as fh:
            txt = fh.read()
        self.assertIn("v0.1", txt)
        self.assertIn("eceb988", txt)
        self.assertIn("uses: RakTikoo/phantomdep-pr-gate@v0.1", txt)
        # Updated 2026-11-11 (staleness fix): the file is now the
        # completed release record — both tags exist, boxes ticked.
        self.assertIn("97009c0", txt)
        self.assertIn("uses: RakTikoo/phantomdep-pr-gate@v0.2", txt)
        self.assertIn("[x]", txt)
        self.assertNotIn("No tag or repo was created", txt)


class FixPassV02Tests(unittest.TestCase):
    """Regression tests for the v0.2 adversarial-review fix pass."""

    def test_git_mode_nonascii_path_not_silently_skipped(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", *a], cwd=d, check=True,
                               capture_output=True, text=True)
            git("init", "-q")
            git("config", "user.email", "t@t.t"); git("config", "user.name", "t")
            sub = os.path.join(d, "café-pkg")
            os.makedirs(sub)
            with open(os.path.join(sub, "requirements.txt"), "w") as fh:
                fh.write("flask==3.0.0\n")
            git("add", "."); git("commit", "-qm", "one")
            with open(os.path.join(sub, "requirements.txt"), "w") as fh:
                fh.write("flask==3.0.0\nrequests==2.32.3\n")
            git("add", "."); git("commit", "-qm", "two")
            added = pd.diff_manifests(
                pd.load_manifests_from_ref("HEAD~1", d),
                pd.load_manifests_from_ref("HEAD", d))
            self.assertEqual([(a.name, a.manifest_path) for a in added],
                             [("requests", "café-pkg/requirements.txt")])

    def test_git_mode_symlinked_manifest_skipped_not_parsed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", *a], cwd=d, check=True,
                               capture_output=True, text=True)
            git("init", "-q")
            git("config", "user.email", "t@t.t"); git("config", "user.name", "t")
            with open(os.path.join(d, "shared.json"), "w") as fh:
                fh.write('{"dependencies": {"lodash": "^4"}}')
            os.symlink("shared.json", os.path.join(d, "package.json"))
            git("add", "."); git("commit", "-qm", "one")
            m = pd.load_manifests_from_ref("HEAD", d)  # must not raise
            self.assertNotIn("package.json", m)

    def test_cap_asymmetry_no_false_additions(self):
        def side(names):
            m = pd.ManifestMap()
            for n in names:
                eco_entries = {"reqeusts": pd.ManifestEntry(
                    name="reqeusts", spec="==1.0", section="requirements")}
                m[f"{n}/requirements.txt"] = eco_entries if n == "m100" else {}
            return m
        all_names = [f"m{i:03d}" for i in range(101)]
        base = side(all_names)
        head = side(all_names[1:])  # PR only DELETES m000
        added = pd.diff_manifests(base, head)
        self.assertEqual(added, [])
        self.assertTrue(added.manifest_truncated)

    def test_truncation_notes_reach_outputs(self):
        notes = ["manifest cap: 101 manifests found, only the first 100 "
                 "(sorted by path, same set on both sides) were audited; "
                 "the rest were NOT audited."]
        _, results = run_pair("01-clean-npm")
        self.assertIn("Audit note", pd.render_comment(results, notes=notes))
        self.assertIn("manifest cap", pd.render_text(results, notes=notes))
        data = json.loads(pd.results_to_json(results, notes=notes))
        self.assertEqual(data["notes"], notes)

    def test_excluded_names_only_top_level_except_tool_dirs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for rel in ("packages/build/package.json",
                        "services/dist/requirements.txt",
                        "tools/venv/pyproject.toml",
                        "build/package.json",
                        "node_modules/x/package.json",
                        "pkg/node_modules/y/package.json"):
                path = os.path.join(d, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as fh:
                    fh.write('{"dependencies": {}}' if rel.endswith(".json")
                             else ("" if rel.endswith(".toml") else "#\n"))
            found = pd.discover_manifests_in_dir(d)
            self.assertIn("packages/build/package.json", found)
            self.assertIn("services/dist/requirements.txt", found)
            self.assertIn("tools/venv/pyproject.toml", found)
            self.assertNotIn("build/package.json", found)
            self.assertNotIn("node_modules/x/package.json", found)
            self.assertNotIn("pkg/node_modules/y/package.json", found)

    def test_identical_broken_manifest_both_sides_does_not_fail(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for side in ("base", "head"):
                os.makedirs(os.path.join(d, side, "fixtures"))
                with open(os.path.join(d, side, "fixtures", "package.json"), "w") as fh:
                    fh.write("not json{{{")
                with open(os.path.join(d, side, "package.json"), "w") as fh:
                    fh.write('{"dependencies": {}}' if side == "base" else
                             '{"dependencies": {"lodash": "^4"}}')
            added = pd.diff_manifests(
                pd.load_manifests_from_dir(os.path.join(d, "base"), collect_errors=True),
                pd.load_manifests_from_dir(os.path.join(d, "head"), collect_errors=True))
            self.assertEqual([a.name for a in added], ["lodash"])
            # ... but a head-side broken manifest that CHANGED raises
            with open(os.path.join(d, "head", "fixtures", "package.json"), "w") as fh:
                fh.write("different broken{{{")
            with self.assertRaises(pd.ManifestError):
                pd.diff_manifests(
                    pd.load_manifests_from_dir(os.path.join(d, "base"), collect_errors=True),
                    pd.load_manifests_from_dir(os.path.join(d, "head"), collect_errors=True))

    def test_moved_manifest_identical_not_reaudited(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for side, rel in (("base", "packages/web/package.json"),
                              ("head", "apps/web/package.json")):
                path = os.path.join(d, side, rel)
                os.makedirs(os.path.dirname(path))
                with open(path, "w") as fh:
                    fh.write('{"dependencies": {"lodash": "^4.17.21"}}')
            added = pd.diff_manifests(
                pd.load_manifests_from_dir(os.path.join(d, "base")),
                pd.load_manifests_from_dir(os.path.join(d, "head")))
            self.assertEqual(added, [])
            # moved AND one dep added: only the new dep is an addition
            with open(os.path.join(d, "head", "apps/web/package.json"), "w") as fh:
                fh.write('{"dependencies": {"lodash": "^4.17.21", "axios": "^1"}}')
            added = pd.diff_manifests(
                pd.load_manifests_from_dir(os.path.join(d, "base")),
                pd.load_manifests_from_dir(os.path.join(d, "head")))
            self.assertEqual([a.name for a in added], ["axios"])

    def test_pypistats_package_mismatch_rejected(self):
        recent = {"data": {"last_week": 999999}, "package": "requests",
                  "type": "recent_downloads"}
        reg = pd.LiveRegistry()
        import unittest.mock as mock
        def fake(req, timeout=None):
            return _FakeResp(recent)
        with mock.patch.object(pd.urllib.request, "urlopen", fake):
            self.assertIsNone(reg._pypistats_weekly_downloads("requets"))
            self.assertEqual(reg._pypistats_weekly_downloads("requests"), 999999)

    def test_pypistats_range_and_type_rejected(self):
        reg = pd.LiveRegistry()
        import unittest.mock as mock
        for payload in ({"data": {"last_week": -5}, "package": "requests",
                         "type": "recent_downloads"},
                        {"data": {"last_week": 10**30}, "package": "requests",
                         "type": "recent_downloads"},
                        {"data": {"last_week": 50000}, "package": "requests",
                         "type": "overall_downloads"}):
            with mock.patch.object(pd.urllib.request, "urlopen",
                                   lambda req, timeout=None, pl=payload: _FakeResp(pl)):
                self.assertIsNone(reg._pypistats_weekly_downloads("requests"),
                                  payload)

    def test_live_registry_caches_per_package(self):
        import unittest.mock as mock
        calls = []
        payload = PypistatsTests("test_pypistats_recent_shape_downloads")._pypi_payload()
        recent = {"data": {"last_week": 50000000}, "package": "requests",
                  "type": "recent_downloads"}
        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            calls.append(url)
            return _FakeResp(recent if "pypistats" in url else payload)
        reg = pd.LiveRegistry()
        with mock.patch.object(pd.urllib.request, "urlopen", fake):
            a = reg.lookup("pypi", "requests")
            b = reg.lookup("pypi", "Requests")
        self.assertEqual(a, b)
        self.assertEqual(len(calls), 2)  # 1x PyPI + 1x pypistats, not 4

    def test_fifo_manifest_refused_not_hung(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.mkfifo(os.path.join(d, "package.json"))
            with self.assertRaises(pd.ManifestError):
                pd.load_manifests_from_dir(d)

    def test_dir_symlink_escaping_manifest_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as outside, \
                tempfile.TemporaryDirectory() as root:
            target = os.path.join(outside, "package.json")
            with open(target, "w") as fh:
                fh.write('{"dependencies": {"lodash": "^4"}}')
            os.symlink(target, os.path.join(root, "package.json"))
            with self.assertRaises(pd.ManifestError):
                pd.load_manifests_from_dir(root)

    def test_not_audited_comment_and_header_are_honest(self):
        deps = [pd.AddedDep(name=f"pkg-{i:03d}", ecosystem="npm",
                            manifest="package.json", version_spec="^1.0.0")
                for i in range(205)]
        results = pd.audit(deps, pd.FakeRegistry({}), None, now=NOW)
        self.assertIn("Audit incomplete", pd.render_comment(results))
        header = pd.render_text(results).splitlines()[0]
        self.assertIn("200 added dep(s) audited", header)
        self.assertIn("5 not audited", header)



class CargoTests(unittest.TestCase):
    BIG = (
        '[package]\nname = "demo"\nversion = "0.1.0"\n'
        '[dependencies]\n'
        'serde = { version = "1.0", features = ["derive"] }\n'
        'tokio = "1"\n'
        'renamed = { package = "real-crate", version = "2" }\n'
        'local = { path = "../local" }\n'
        'vcs = { git = "https://github.com/x/y" }\n'
        'both = { version = "1", path = "../both" }\n'
        'alt = { version = "3", registry = "my-registry" }\n'
        '[dev-dependencies]\ncriterion = "0.5"\n'
        '[build-dependencies]\ncc = "1.0"\n'
        "[target.'cfg(unix)'.dependencies]\nlibc = \"0.2\"\n"
        '[workspace.dependencies]\nchrono = "0.4"\n'
        '[patch.crates-io]\npatched = { path = "vendor/patched" }\n')

    def test_parse_cargo_all_sections(self):
        e = pd._parse_cargo_entries(self.BIG)
        self.assertEqual(e["serde"].spec, "1.0")
        self.assertEqual(e["serde"].section, "dependencies")
        self.assertEqual(e["tokio"].spec, "1")
        # renamed dep is audited under its real crates.io name
        self.assertIn("real-crate", e)
        self.assertNotIn("renamed", e)
        self.assertEqual(e["real-crate"].spec, "2")
        # path / git / alternate-registry specs are non-registry
        for key in ("local", "vcs", "alt"):
            self.assertTrue(pd.is_nonregistry_spec(e[key].spec), key)
        # version + path: the registry version is what is audited
        self.assertEqual(e["both"].spec, "1")
        self.assertFalse(pd.is_nonregistry_spec(e["both"].spec))
        self.assertEqual(e["criterion"].section, "dev-dependencies")
        self.assertEqual(e["cc"].section, "build-dependencies")
        self.assertEqual(e["libc"].section, "target.cfg(unix).dependencies")
        self.assertEqual(e["chrono"].section, "workspace.dependencies")
        # [patch] overrides are not direct dependencies: not parsed
        self.assertNotIn("patched", e)
        # the [package] table never leaks in as deps
        self.assertNotIn("demo", e)

    def test_cargo_fallback_matches_tomllib(self):
        self.assertEqual(pd._fallback_cargo_entries(self.BIG),
                         pd._parse_cargo_entries(self.BIG))

    def test_cargo_workspace_inheritance_same_file(self):
        text = ('[workspace.dependencies]\nchrono = "0.4"\n'
                '[dependencies]\nchrono = { workspace = true }\n'
                'other = { workspace = true }\n')
        e = pd._parse_cargo_entries(text)
        # resolved against the same file's workspace table
        self.assertEqual(e["chrono"].spec, "0.4")
        self.assertEqual(e["chrono"].section, "dependencies")
        # unresolved inheritance: audited by name, empty spec, and an
        # empty spec is NOT a non-registry spec
        self.assertEqual(e["other"].spec, "")
        self.assertFalse(pd.is_nonregistry_spec(e["other"].spec))

    def test_cargo_invalid_toml_is_manifest_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "Cargo.toml"), "w") as fh:
                fh.write('[dependencies\nserde = "1"\n')
            with self.assertRaises(pd.ManifestError):
                pd.load_manifests_from_dir(d)

    def test_cargo_typo_match_and_popular_self(self):
        self.assertEqual(pd.closest_popular("serder", "cargo"), ("serde", 1))
        self.assertIsNone(pd.closest_popular("serde", "cargo"))
        self.assertIsNone(pd.closest_popular("tokio", "cargo"))

    def test_cargo_name_normalisation(self):
        info = pd.RegistryInfo(exists=True, created=OLD)
        reg = pd.FakeRegistry({("cargo", "serde-json"): info})
        self.assertIs(reg.lookup("cargo", "Serde_JSON"), info)
        self.assertIs(reg.lookup("cargo", "serde_json"), info)
        self.assertTrue(registry().lookup("cargo", "serde").exists)

    def test_cargo_import_check(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "src"))
            with open(os.path.join(d, "src", "main.rs"), "w") as fh:
                fh.write("use serde_json::Value;\nfn main() {}\n")
            used = pd.AddedDep(name="serde-json", ecosystem="cargo",
                               manifest="Cargo.toml")
            unused = pd.AddedDep(name="tokio", ecosystem="cargo",
                                 manifest="Cargo.toml")
            self.assertIs(pd.check_imported(used, d), True)
            self.assertIs(pd.check_imported(unused, d), False)
        with tempfile.TemporaryDirectory() as d:
            # no Rust sources at all: usage is unknown, never UNUSED
            dep = pd.AddedDep(name="serde", ecosystem="cargo",
                              manifest="Cargo.toml")
            self.assertIsNone(pd.check_imported(dep, d))

    def test_cargo_diff_file(self):
        diff = (
            "diff --git a/Cargo.toml b/Cargo.toml\n"
            "--- a/Cargo.toml\n+++ b/Cargo.toml\n"
            "@@ -1,4 +1,6 @@\n"
            " [package]\n"
            ' name = "demo"\n'
            " [dependencies]\n"
            '+serde = "1.0"\n'
            '+serder = { version = "1.0" }\n')
        added = pd.parse_diff_file(diff)
        self.assertEqual([a.name for a in added], ["serde", "serder"])
        self.assertTrue(all(a.ecosystem == "cargo" for a in added))
        self.assertTrue(all(a.section_hint == "dependencies" for a in added))

    def test_cargo_diff_package_section_never_parses(self):
        diff = (
            "diff --git a/Cargo.toml b/Cargo.toml\n"
            "--- a/Cargo.toml\n+++ b/Cargo.toml\n"
            "@@ -1,2 +1,3 @@\n"
            " [package]\n"
            '+description = "serde is great"\n')
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_cargo_diff_version_bump_cancels(self):
        diff = (
            "diff --git a/Cargo.toml b/Cargo.toml\n"
            "--- a/Cargo.toml\n+++ b/Cargo.toml\n"
            "@@ -1,3 +1,3 @@\n"
            " [dependencies]\n"
            '-serde = "1.0.0"\n'
            '+serde = "1.0.1"\n')
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_cargo_diff_workspace_and_multiline_table(self):
        diff = (
            "diff --git a/Cargo.toml b/Cargo.toml\n"
            "--- a/Cargo.toml\n+++ b/Cargo.toml\n"
            "@@ -1,2 +1,6 @@\n"
            " [workspace.dependencies]\n"
            '+chrono = "0.4"\n'
            " [dependencies]\n"
            "+multi = {\n"
            '+    version = "1.2",\n'
            "+}\n")
        added = pd.parse_diff_file(diff)
        by = {a.name: a for a in added}
        self.assertEqual(by["chrono"].section_hint, "workspace.dependencies")
        self.assertEqual(by["multi"].version_spec, "1.2")


class CratesLiveTests(unittest.TestCase):
    def _mock(self, router, seen=None):
        import unittest.mock as mock
        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if seen is not None:
                seen.append(url)
            return _FakeResp(router(url))
        return mock.patch.object(pd.urllib.request, "urlopen", fake_urlopen)

    @staticmethod
    def _crate_payload(name="serde", created="2015-07-01T05:00:00.000Z"):
        return {"crate": {"name": name, "created_at": created,
                          "downloads": 123456789}}

    @staticmethod
    def _downloads_payload():
        from datetime import date, timedelta
        today = date.today()
        def entry(days_ago, downloads, version_id=1):
            return {"date": (today - timedelta(days=days_ago)).isoformat(),
                    "downloads": downloads, "version_id": version_id}
        return {"version_downloads": [
            entry(0, 100), entry(3, 50, 2), entry(6, 7),
            entry(7, 1000),       # 7 days ago: outside the last-7 window
            entry(30, 5000)]}     # older: outside too

    def test_crates_real_shape_and_weekly_sum(self):
        with self._mock(lambda u: self._downloads_payload()
                        if u.endswith("/downloads") else self._crate_payload()):
            info = pd.LiveRegistry().lookup("cargo", "serde")
        self.assertTrue(info.exists)
        self.assertEqual(info.created, "2015-07-01T05:00:00.000Z")
        self.assertEqual(info.weekly_downloads, 157)

    def test_crates_name_mismatch_is_unknown(self):
        with self._mock(lambda u: self._crate_payload(name="other-crate")):
            info = pd.LiveRegistry().lookup("cargo", "serde")
        self.assertIsNone(info.exists)

    def test_crates_malformed_payload_is_unknown(self):
        with self._mock(lambda u: {"unexpected": 1}):
            info = pd.LiveRegistry().lookup("cargo", "serde")
        self.assertIsNone(info.exists)

    def test_crates_bool_downloads_degrade_to_unknown(self):
        payload = {"version_downloads": [
            {"date": "2026-12-19", "downloads": True, "version_id": 1}]}
        with self._mock(lambda u: payload if u.endswith("/downloads")
                        else self._crate_payload()):
            info = pd.LiveRegistry().lookup("cargo", "serde")
        self.assertTrue(info.exists)
        self.assertIsNone(info.weekly_downloads)

    def test_crates_downloads_failure_degrades_to_unknown(self):
        def router(u):
            if u.endswith("/downloads"):
                raise OSError("network down")
            return self._crate_payload()
        import unittest.mock as mock
        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return _FakeResp(router(url))
        with mock.patch.object(pd.urllib.request, "urlopen", fake):
            info = pd.LiveRegistry().lookup("cargo", "serde")
        self.assertTrue(info.exists)
        self.assertIsNone(info.weekly_downloads)


class BunLockTests(unittest.TestCase):
    def _audit_dirs(self, base_lock: str, head_lock: str,
                    head_files: dict[str, str] | None = None):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            bdir = os.path.join(tmp, "base")
            hdir = os.path.join(tmp, "head")
            os.makedirs(bdir)
            os.makedirs(hdir)
            with open(os.path.join(bdir, "bun.lock"), "w", encoding="utf-8") as fh:
                fh.write(base_lock)
            with open(os.path.join(hdir, "bun.lock"), "w", encoding="utf-8") as fh:
                fh.write(head_lock)
            for rel, content in (head_files or {}).items():
                full = os.path.join(hdir, rel)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as fh:
                    fh.write(content)
            base_m = pd.load_manifests_from_dir(bdir)
            head_m = pd.load_manifests_from_dir(hdir)
            added = pd.diff_manifests(base_m, head_m)
            results = pd.audit(added, registry(), head_dir=hdir)
            return added, results

    def test_parse_bun_lock_jsonc_and_direct_only(self):
        text = """{
  // Bun text lockfile with comments and trailing commas
  "lockfileVersion": 1,
  "workspaces": {
    "": {
      "name": "app",
      /* root direct dependencies */
      "dependencies": {
        "react": "^18.2.0",
        "lodash": "^4.17.21", // inline comment
        "local-pkg": "workspace:*",
        "git-pkg": "git+https://github.com/org/repo.git",
      },
      "devDependencies": {
        "eslint": "^9.0.0",
      },
    },
    "packages/sub": {
      "dependencies": {
        "axios": "^1.0.0",
      },
    },
  },
  "packages": {
    "react": ["react@18.2.0", "", {}, "sha512-aaa"],
    "lodash": ["lodash@4.17.21", "", {}, "sha512-bbb"],
    "eslint": ["eslint@9.0.0", "", {}, "sha512-ccc"],
    "ms": ["ms@2.1.3", "", {}, "sha512-ddd"],
  },
}
"""
        entries = pd._parse_bun_lock_entries(text)
        self.assertEqual(
            set(entries),
            {"react", "lodash", "local-pkg", "git-pkg", "eslint"},
        )
        self.assertEqual(entries["lodash"].section, "dependencies")
        self.assertEqual(entries["eslint"].section, "devDependencies")
        self.assertEqual(
            entries["git-pkg"].spec,
            "git+https://github.com/org/repo.git",
        )
        self.assertEqual(entries["local-pkg"].spec, "workspace:*")

    def test_parse_bun_lock_missing_workspaces_skipped(self):
        self.assertEqual(pd._parse_bun_lock_entries('{"lockfileVersion": 1}'), {})

    def test_parse_bun_lock_invalid_jsonc_raises(self):
        with self.assertRaises(ValueError):
            pd._parse_bun_lock_entries('{"workspaces": /* unterminated')
        with self.assertRaises(ValueError):
            pd._parse_bun_lock_entries("{not valid jsonc}")

    def test_diff_file_bun_lock_lines_ignored(self):
        diff = (
            "diff --git a/bun.lock b/bun.lock\n"
            "--- a/bun.lock\n"
            "+++ b/bun.lock\n"
            "@@ -1,2 +1,3 @@\n"
            '     "react": "^18.2.0",\n'
            '+    "1odash": "^4.17.21",\n'
        )
        self.assertEqual(pd.parse_diff_file(diff), [])

    def test_bun_lock_direct_dep_added_clean_ok(self):
        base = """{
  "lockfileVersion": 1,
  "workspaces": { "": { "dependencies": { "react": "^18.2.0", }, }, },
  "packages": { "react": ["react@18.2.0", "", {}, "sha512-a"], },
}
"""
        head = """{
  "lockfileVersion": 1,
  "workspaces": {
    "": {
      "dependencies": {
        "react": "^18.2.0",
        "lodash": "^4.17.21",
      },
    },
  },
  "packages": {
    "react": ["react@18.2.0", "", {}, "sha512-a"],
    "lodash": ["lodash@4.17.21", "", {}, "sha512-b"],
    "uid": ["uid@2.0.2", "", {}, "sha512-c"],
  },
}
"""
        added, results = self._audit_dirs(
            base, head, {"src/index.js": "import _ from 'lodash';\n"}
        )
        self.assertEqual([a.name for a in added], ["lodash"])
        self.assertEqual(added[0].manifest_path, "bun.lock")
        self.assertEqual(results[0].verdicts, ["OK"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_bun_lock_direct_typo_blocks(self):
        base = """{
  "lockfileVersion": 1,
  "workspaces": { "": { "dependencies": { "react": "^18.2.0", }, }, },
  "packages": { "react": ["react@18.2.0", "", {}, "sha512-a"], },
}
"""
        head = """{
  "lockfileVersion": 1,
  "workspaces": {
    "": {
      "dependencies": {
        "react": "^18.2.0",
        "1odash": "^4.17.21",
      },
    },
  },
  "packages": {
    "react": ["react@18.2.0", "", {}, "sha512-a"],
    "1odash": ["1odash@4.17.21", "", {}, "sha512-b"],
  },
}
"""
        added, results = self._audit_dirs(base, head)
        self.assertEqual([a.name for a in added], ["1odash"])
        self.assertIn("NOT-FOUND", results[0].verdicts)
        self.assertIn("SUSPECT-TYPO", results[0].verdicts)
        self.assertEqual(pd.exit_code_for(results), 1)

    def test_bun_lock_transitive_only_and_unchanged_no_findings(self):
        base = """{
  "lockfileVersion": 1,
  "workspaces": { "": { "dependencies": { "react": "^18.2.0", }, }, },
  "packages": {
    "react": ["react@18.2.0", "", {}, "sha512-a"],
    "ms": ["ms@2.1.2", "", {}, "sha512-b"],
  },
}
"""
        head_transitive = """{
  "lockfileVersion": 1,
  "workspaces": { "": { "dependencies": { "react": "^18.2.0", }, }, },
  "packages": {
    "react": ["react@18.2.0", "", {}, "sha512-a"],
    "ms": ["ms@2.1.3", "", {}, "sha512-b2"],
    "lodahs": ["lodahs@0.0.1", "", {}, "sha512-c"],
  },
}
"""
        added, results = self._audit_dirs(base, head_transitive)
        self.assertEqual(added, [])
        self.assertEqual(results, [])
        added_same, results_same = self._audit_dirs(base, base)
        self.assertEqual(added_same, [])
        self.assertEqual(results_same, [])

    def test_bun_lock_nonregistry_specs_skipped(self):
        base = """{
  "lockfileVersion": 1,
  "workspaces": { "": { "dependencies": { "react": "^18.2.0", }, }, },
}
"""
        head = """{
  "lockfileVersion": 1,
  "workspaces": {
    "": {
      "dependencies": {
        "react": "^18.2.0",
        "local-lib": "workspace:*",
        "git-lib": "git+https://github.com/org/repo.git",
      },
    },
  },
}
"""
        added, results = self._audit_dirs(base, head)
        self.assertEqual({a.name for a in added}, {"local-lib", "git-lib"})
        for r in results:
            self.assertEqual(r.verdicts, ["SKIPPED-NONREGISTRY"])
        self.assertEqual(pd.exit_code_for(results), 0)

    def test_bun_lock_git_ref_mode(self):
        import subprocess
        import tempfile
        base = '{"lockfileVersion": 1, "workspaces": {"": {"dependencies": {"react": "^18.2.0",},},},}\n'
        head = (
            '{"lockfileVersion": 1, "workspaces": {"": {"dependencies": '
            '{"react": "^18.2.0", "lodash": "^4.17.21",},},},}\n'
        )
        with tempfile.TemporaryDirectory() as repo:
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": "test",
                "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "test",
                "GIT_COMMITTER_EMAIL": "t@example.com",
            }
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=env)
            with open(os.path.join(repo, "bun.lock"), "w", encoding="utf-8") as fh:
                fh.write(base)
            subprocess.run(["git", "add", "bun.lock"], cwd=repo, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True, env=env)
            base_sha = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=repo, text=True
            ).strip()
            with open(os.path.join(repo, "bun.lock"), "w", encoding="utf-8") as fh:
                fh.write(head)
            subprocess.run(["git", "add", "bun.lock"], cwd=repo, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "-m", "head"], cwd=repo, check=True, env=env)
            base_m = pd.load_manifests_from_ref(base_sha, repo)
            head_m = pd.load_manifests_from_ref("HEAD", repo)
            added = pd.diff_manifests(base_m, head_m)
            self.assertEqual([a.name for a in added], ["lodash"])
            self.assertEqual(added[0].manifest_path, "bun.lock")

    def test_skill_md_copies_byte_identical(self):
        with open(os.path.join(ROOT, "SKILL.md"), "rb") as fh:
            root_bytes = fh.read()
        for rel in (
            os.path.join(".agents", "skills", "phantomdep-pr-gate", "SKILL.md"),
            os.path.join(".claude", "skills", "phantomdep-pr-gate", "SKILL.md"),
        ):
            with open(os.path.join(ROOT, rel), "rb") as fh:
                self.assertEqual(fh.read(), root_bytes, rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
