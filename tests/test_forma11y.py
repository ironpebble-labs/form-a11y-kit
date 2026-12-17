"""Automated tests for FormA11y Kit Stage-1 CLI and plugin assets."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import forma11y_audit as fa  # noqa: E402


def test_self_test_flag() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "forma11y_audit.py"), "--self-test"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "SELF_TEST_OK" in proc.stdout


def test_audit_html_detects_wcag_violations() -> None:
    html = """
    <form class="wpcf7-form">
      <input type="text" name="your-name" placeholder="Name" tabindex="3" />
      <input type="email" name="your-email" required />
      <input type="checkbox" name="topics[]" value="a" />
      <input type="checkbox" name="topics[]" value="b" />
      <div role="button">Submit</div>
    </form>
    """
    findings = fa.audit_html_text(html, "bad.html")
    ids = {f.rule_id for f in findings}
    assert "WCAG-1.3.1-MISSING-LABEL" in ids
    assert "WCAG-3.3.2-PLACEHOLDER-ONLY" in ids
    assert "WCAG-1.3.5-MISSING-AUTOCOMPLETE" in ids
    assert "WCAG-1.3.1-MISSING-FIELDSET" in ids
    assert "WCAG-2.4.3-POSITIVE-TABINDEX" in ids
    assert "WCAG-4.1.2-NON-NATIVE-BUTTON" in ids


def test_audit_html_passes_accessible_fixture() -> None:
    sample = (ROOT / "examples" / "sample-page.html").read_text(encoding="utf-8")
    assert fa.audit_html_text(sample, "sample-page.html") == []


def test_audit_cf7_and_fix_roundtrip() -> None:
    bad_cf7 = (ROOT / "examples" / "inaccessible-cf7-form.txt").read_text(encoding="utf-8")
    findings = fa.audit_cf7_template(bad_cf7, "inaccessible.txt")
    assert len(findings) >= 5

    fixed = fa.fix_cf7_template(bad_cf7)
    assert "autocomplete:email" in fixed
    assert "use_label_element" in fixed
    assert "<fieldset>" in fixed
    assert fa.audit_cf7_template(fixed, "fixed.txt") == []

    good_cf7 = (ROOT / "examples" / "accessible-cf7-form.txt").read_text(encoding="utf-8")
    assert fa.audit_cf7_template(good_cf7, "accessible.txt") == []


def test_cli_json_and_strict_exit_code() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "forma11y_audit.py"),
            "audit-cf7",
            str(ROOT / "examples" / "inaccessible-cf7-form.txt"),
            "--format",
            "json",
            "--strict",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    data = json.loads(proc.stdout)
    assert data["errors"] >= 1


def test_wp_plugin_assets_exist_and_contain_required_hooks() -> None:
    plugin_php = (ROOT / "wp-plugin" / "forma11y-cf7-kit" / "forma11y-cf7-kit.php").read_text(encoding="utf-8")
    assert "wpcf7_load_css" in plugin_php
    assert "FormA11yCF7Config" in plugin_php

    js_src = (ROOT / "wp-plugin" / "forma11y-cf7-kit" / "assets" / "forma11y-cf7.js").read_text(encoding="utf-8")
    assert "wpcf7invalid" in js_src
    assert "aria-invalid" in js_src
    assert "aria-describedby" in js_src
    assert "forma11y-error-summary" in js_src
