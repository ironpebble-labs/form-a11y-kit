#!/usr/bin/env python3
"""FormA11y Audit CLI — Zero-Dependency WCAG 2.2 HTML & Contact Form 7 Template Auditor.

License: MIT — IronPebble Labs (https://ironpebblelabs.com/p/form-a11y-kit)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

CF7_TAG_RE = re.compile(
    r"\[(?P<type>text|email|url|tel|number|date|textarea|select|checkbox|radio|acceptance|file|quiz|submit)"
    r"(?P<req>\*)?(?P<body>[^\]]*)\]",
    re.I,
)

AUTOCOMPLETE_HINTS = {
    "email": "email",
    "your-email": "email",
    "user_email": "email",
    "name": "name",
    "your-name": "name",
    "full-name": "name",
    "fullname": "name",
    "first-name": "given-name",
    "last-name": "family-name",
    "tel": "tel",
    "phone": "tel",
    "your-phone": "tel",
    "url": "url",
    "website": "url",
    "address": "street-address",
    "street": "street-address",
    "city": "address-level2",
    "zip": "postal-code",
    "postal": "postal-code",
    "company": "organization",
    "organization": "organization",
}


@dataclass(frozen=True)
class AuditFinding:
    rule_id: str
    wcag: str
    severity: str  # "error" | "warning"
    file: str
    line: int
    field: str
    message: str
    remediation: str


class _FormHTMLParser(HTMLParser):
    """Collect forms, labels, fieldsets, and controls from an HTML document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_form = 0
        self.label_depth = 0
        self.fieldset_stack: list[dict[str, object]] = []
        self.labels_for: set[str] = set()
        self.controls: list[dict[str, object]] = []
        self.non_native_buttons: list[dict[str, object]] = []
        self.positive_tabindex: list[dict[str, object]] = []
        self.unclosed_fieldset_errors: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        line, _ = self.getpos()

        if tag == "form":
            self.in_form += 1
        elif tag == "label":
            self.label_depth += 1
            if "for" in attr_map and attr_map["for"].strip():
                self.labels_for.add(attr_map["for"].strip())
        elif tag == "fieldset" and self.in_form > 0:
            self.fieldset_stack.append({"has_legend": False, "line": line})
        elif tag == "legend" and self.fieldset_stack:
            self.fieldset_stack[-1]["has_legend"] = True

        if self.in_form > 0:
            tabindex = attr_map.get("tabindex", "").strip()
            if tabindex:
                try:
                    if int(tabindex) > 0:
                        self.positive_tabindex.append({"tag": tag, "tabindex": tabindex, "line": line})
                except ValueError:
                    pass

            if tag in ("div", "span", "a") and attr_map.get("role", "").lower() == "button":
                self.non_native_buttons.append({"tag": tag, "line": line, "id": attr_map.get("id", "")})

            if tag in ("input", "select", "textarea"):
                input_type = attr_map.get("type", "text").lower() if tag == "input" else tag
                if input_type in ("hidden", "submit", "button", "reset", "image"):
                    return
                self.controls.append(
                    {
                        "tag": tag,
                        "type": input_type,
                        "id": attr_map.get("id", "").strip(),
                        "name": attr_map.get("name", "").strip(),
                        "placeholder": attr_map.get("placeholder", "").strip(),
                        "aria_label": attr_map.get("aria-label", "").strip(),
                        "aria_labelledby": attr_map.get("aria-labelledby", "").strip(),
                        "autocomplete": attr_map.get("autocomplete", "").strip(),
                        "wrapped_in_label": self.label_depth > 0,
                        "in_fieldset_with_legend": bool(
                            self.fieldset_stack and self.fieldset_stack[-1]["has_legend"]
                        ),
                        "line": line,
                    }
                )

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "form" and self.in_form > 0:
            self.in_form -= 1
        elif tag == "label" and self.label_depth > 0:
            self.label_depth -= 1
        elif tag == "fieldset" and self.fieldset_stack:
            fs = self.fieldset_stack.pop()
            if not fs["has_legend"]:
                self.unclosed_fieldset_errors.append({"line": fs["line"]})


def _infer_autocomplete(field_type: str, field_name: str) -> str | None:
    norm_name = field_name.lower().strip("[] ")
    if norm_name in AUTOCOMPLETE_HINTS:
        return AUTOCOMPLETE_HINTS[norm_name]
    for key, ac in AUTOCOMPLETE_HINTS.items():
        if key in norm_name:
            return ac
    if field_type in ("email", "tel", "url"):
        return field_type
    return None


def audit_html_text(html_text: str, filename: str = "<input>") -> list[AuditFinding]:
    """Audit HTML form markup against WCAG 2.2 accessibility rules."""
    parser = _FormHTMLParser()
    parser.feed(html_text)
    parser.close()

    findings: list[AuditFinding] = []
    group_counts: dict[str, list[dict[str, object]]] = {}

    for ctrl in parser.controls:
        ctrl_id = str(ctrl["id"])
        ctrl_name = str(ctrl["name"])
        ctrl_type = str(ctrl["type"])
        label_name = ctrl_id or ctrl_name or f"<{ctrl['tag']}>"
        line = int(ctrl["line"])  # type: ignore[arg-type]

        has_label = bool(
            ctrl["wrapped_in_label"]
            or (ctrl_id and ctrl_id in parser.labels_for)
            or ctrl["aria_label"]
            or ctrl["aria_labelledby"]
        )

        if not has_label:
            findings.append(
                AuditFinding(
                    rule_id="WCAG-1.3.1-MISSING-LABEL",
                    wcag="1.3.1 / 3.3.2 (Level A)",
                    severity="error",
                    file=filename,
                    line=line,
                    field=label_name,
                    message=f"Form control '{label_name}' has no accessible <label>, aria-label, or aria-labelledby.",
                    remediation=f'Wrap in <label> or add <label for="{ctrl_id or "field-id"}">...</label>.',
                )
            )
        if ctrl["placeholder"] and not (ctrl["wrapped_in_label"] or (ctrl_id and ctrl_id in parser.labels_for)):
            findings.append(
                AuditFinding(
                    rule_id="WCAG-3.3.2-PLACEHOLDER-ONLY",
                    wcag="3.3.2 (Level A)",
                    severity="warning",
                    file=filename,
                    line=line,
                    field=label_name,
                    message=f"Control '{label_name}' uses placeholder without a visible <label>.",
                    remediation="Placeholders disappear on input; pair with a persistent visible <label>.",
                )
            )

        expected_ac = _infer_autocomplete(ctrl_type, ctrl_name or ctrl_id)
        if expected_ac and not ctrl["autocomplete"]:
            findings.append(
                AuditFinding(
                    rule_id="WCAG-1.3.5-MISSING-AUTOCOMPLETE",
                    wcag="1.3.5 (Level AA)",
                    severity="warning",
                    file=filename,
                    line=line,
                    field=label_name,
                    message=f"Personal field '{label_name}' is missing autocomplete=\"{expected_ac}\".",
                    remediation=f'Add autocomplete="{expected_ac}" so browsers and assistive tools identify input purpose.',
                )
            )

        if ctrl_type in ("radio", "checkbox") and ctrl_name:
            group_counts.setdefault(ctrl_name, []).append(ctrl)

    for group_name, members in group_counts.items():
        if len(members) >= 2 and any(not m["in_fieldset_with_legend"] for m in members):
            first_line = int(members[0]["line"])  # type: ignore[arg-type]
            findings.append(
                AuditFinding(
                    rule_id="WCAG-1.3.1-MISSING-FIELDSET",
                    wcag="1.3.1 (Level A)",
                    severity="error",
                    file=filename,
                    line=first_line,
                    field=group_name,
                    message=f"Grouped {members[0]['type']} controls '{group_name}' ({len(members)} items) must be wrapped in <fieldset> with <legend>.",
                    remediation="Wrap the group in <fieldset><legend>Group Question</legend>...</fieldset>.",
                )
            )

    for fs_err in parser.unclosed_fieldset_errors:
        findings.append(
            AuditFinding(
                rule_id="WCAG-1.3.1-FIELDSET-NO-LEGEND",
                wcag="1.3.1 (Level A)",
                severity="error",
                file=filename,
                line=int(fs_err["line"]),  # type: ignore[arg-type]
                field="<fieldset>",
                message="<fieldset> is missing a <legend> child element.",
                remediation="Add a descriptive <legend> as the first child of <fieldset>.",
            )
        )

    for tab_err in parser.positive_tabindex:
        findings.append(
            AuditFinding(
                rule_id="WCAG-2.4.3-POSITIVE-TABINDEX",
                wcag="2.4.3 (Level A)",
                severity="error",
                file=filename,
                line=int(tab_err["line"]),  # type: ignore[arg-type]
                field=f"<{tab_err['tag']} tabindex=\"{tab_err['tabindex']}\">",
                message=f"Positive tabindex=\"{tab_err['tabindex']}\" disrupts natural keyboard focus order.",
                remediation="Remove positive tabindex values and order elements naturally in DOM order.",
            )
        )

    for btn_err in parser.non_native_buttons:
        findings.append(
            AuditFinding(
                rule_id="WCAG-4.1.2-NON-NATIVE-BUTTON",
                wcag="4.1.2 (Level A)",
                severity="error",
                file=filename,
                line=int(btn_err["line"]),  # type: ignore[arg-type]
                field=f"<{btn_err['tag']} role=\"button\">",
                message="Non-native button element inside <form> lacks native Enter/Space submit semantics.",
                remediation='Replace with native <button type="submit"> or <input type="submit">.',
            )
        )

    return findings


def _strip_tags_around_span(text: str, pos: int) -> tuple[bool, bool, bool]:
    """Return (in_label, in_fieldset, has_legend) around character offset pos in CF7 template."""
    prefix = text[:pos].lower()
    in_label = prefix.rfind("<label") > prefix.rfind("</label>")
    last_fs_open = prefix.rfind("<fieldset")
    last_fs_close = prefix.rfind("</fieldset>")
    in_fieldset = last_fs_open > last_fs_close
    has_legend = False
    if in_fieldset:
        fs_slice = prefix[last_fs_open:]
        has_legend = "<legend" in fs_slice and "</legend>" in fs_slice
    return in_label, in_fieldset, has_legend


def audit_cf7_template(template_text: str, filename: str = "<cf7-template>") -> list[AuditFinding]:
    """Audit raw Contact Form 7 shortcode template markup."""
    findings: list[AuditFinding] = []
    explicit_labels = set(re.findall(r'<label[^>]+for=["\']([^"\']+)["\']', template_text, re.I))

    for m in CF7_TAG_RE.finditer(template_text):
        tag_type = m.group("type").lower()
        body = m.group("body").strip()
        line = template_text[: m.start()].count("\n") + 1
        tokens = body.split()

        if tag_type == "submit":
            continue

        field_name = tokens[0] if tokens and not tokens[0].startswith(('"', "'")) and ":" not in tokens[0] else tag_type
        opts = [t for t in tokens[1:] if ":" in t or t in ("use_label_element", "label_first", "exclusive")]
        id_opt = next((t.split(":", 1)[1] for t in opts if t.startswith("id:")), "")
        has_ac = any(t.startswith("autocomplete:") for t in opts)
        has_placeholder = "placeholder" in tokens
        has_use_label = "use_label_element" in opts

        in_label, in_fieldset, has_legend = _strip_tags_around_span(template_text, m.start())
        has_explicit_for = bool(id_opt and id_opt in explicit_labels)

        if tag_type in ("checkbox", "radio"):
            if not has_use_label:
                findings.append(
                    AuditFinding(
                        rule_id="CF7-MISSING-USE-LABEL-ELEMENT",
                        wcag="1.3.1 / 4.1.2 (Level A)",
                        severity="error",
                        file=filename,
                        line=line,
                        field=field_name,
                        message=f"CF7 [{tag_type} {field_name}] is missing `use_label_element` (labels are non-clickable spans).",
                        remediation=f"Add `use_label_element` to [{tag_type} {field_name} use_label_element ...].",
                    )
                )
            if not (in_fieldset and has_legend):
                findings.append(
                    AuditFinding(
                        rule_id="CF7-GROUP-NEEDS-FIELDSET",
                        wcag="1.3.1 (Level A)",
                        severity="error",
                        file=filename,
                        line=line,
                        field=field_name,
                        message=f"CF7 [{tag_type} {field_name}] should be wrapped in <fieldset><legend>...</legend>...</fieldset>.",
                        remediation="Wrap the group in <fieldset><legend>Question</legend>...</fieldset>.",
                    )
                )
        else:
            if not in_label and not has_explicit_for:
                findings.append(
                    AuditFinding(
                        rule_id="CF7-MISSING-LABEL",
                        wcag="1.3.1 / 3.3.2 (Level A)",
                        severity="error",
                        file=filename,
                        line=line,
                        field=field_name,
                        message=f"CF7 tag [{tag_type} {field_name}] has no enclosing <label> or matching <label for=\"...\">.",
                        remediation=f'Add id:cf7-{field_name} and <label for="cf7-{field_name}">Field Label</label>, or wrap in <label>.',
                    )
                )
            if has_placeholder and not in_label and not has_explicit_for:
                findings.append(
                    AuditFinding(
                        rule_id="CF7-PLACEHOLDER-WITHOUT-LABEL",
                        wcag="3.3.2 (Level A)",
                        severity="warning",
                        file=filename,
                        line=line,
                        field=field_name,
                        message=f"CF7 tag [{tag_type} {field_name}] relies on placeholder without a visible label.",
                        remediation="Add a persistent visible <label> outside the input.",
                    )
                )
            expected_ac = _infer_autocomplete(tag_type, field_name)
            if expected_ac and not has_ac:
                findings.append(
                    AuditFinding(
                        rule_id="CF7-MISSING-AUTOCOMPLETE",
                        wcag="1.3.5 (Level AA)",
                        severity="warning",
                        file=filename,
                        line=line,
                        field=field_name,
                        message=f"CF7 tag [{tag_type} {field_name}] is missing `autocomplete:{expected_ac}`.",
                        remediation=f"Add `autocomplete:{expected_ac}` inside the CF7 tag options.",
                    )
                )

    return findings


def fix_cf7_template(template_text: str) -> str:
    """Return a remediated WCAG 2.2 accessible Contact Form 7 template."""
    lines_out: list[str] = []
    for raw_line in template_text.splitlines():
        line = raw_line
        m = CF7_TAG_RE.search(line)
        if not m:
            lines_out.append(line)
            continue
        tag_type = m.group("type").lower()
        req = m.group("req") or ""
        body = m.group("body").strip()
        tokens = body.split()
        if tag_type == "submit":
            lines_out.append(line)
            continue

        field_name = tokens[0] if tokens and ":" not in tokens[0] else tag_type
        opts = list(tokens[1:])

        if tag_type in ("checkbox", "radio"):
            if "use_label_element" not in opts:
                opts.insert(0, "use_label_element")
            rebuilt = f"[{tag_type}{req} {field_name} {' '.join(opts)}]"
            new_line = line[: m.start()] + rebuilt + line[m.end() :]
            if "<fieldset" not in template_text.lower():
                pretty_name = field_name.replace("-", " ").replace("_", " ").title()
                lines_out.append(f"<fieldset>\n  <legend>{pretty_name}</legend>\n  {new_line.strip()}\n</fieldset>")
            else:
                lines_out.append(new_line)
            continue

        expected_ac = _infer_autocomplete(tag_type, field_name)
        if expected_ac and not any(t.startswith("autocomplete:") for t in opts):
            opts.append(f"autocomplete:{expected_ac}")
        if not any(t.startswith("id:") for t in opts):
            opts.insert(0, f"id:cf7-{field_name}")
        field_id = next(t.split(":", 1)[1] for t in opts if t.startswith("id:"))
        rebuilt = f"[{tag_type}{req} {field_name} {' '.join(opts)}]"
        new_line = line[: m.start()] + rebuilt + line[m.end() :]

        in_label = "<label" in line.lower() or f'for="{field_id}"' in template_text
        if not in_label:
            pretty_name = field_name.replace("-", " ").replace("_", " ").title()
            req_mark = ' <span aria-hidden="true">*</span>' if req else ""
            lines_out.append(f'<p>\n  <label for="{field_id}">{pretty_name}{req_mark}</label>\n  {new_line.strip()}\n</p>')
        else:
            lines_out.append(new_line)

    return "\n".join(lines_out) + "\n"


def _collect_files(target: Path, extensions: tuple[str, ...]) -> Iterable[Path]:
    if target.is_file():
        return [target]
    return sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in extensions)


def _format_report(findings: list[AuditFinding], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(
            {
                "total_findings": len(findings),
                "errors": sum(1 for f in findings if f.severity == "error"),
                "warnings": sum(1 for f in findings if f.severity == "warning"),
                "findings": [asdict(f) for f in findings],
            },
            indent=2,
        )
    if fmt == "markdown":
        if not findings:
            return "## FormA11y Audit — PASS (0 findings)\n"
        lines = [
            f"## FormA11y Audit — {len(findings)} finding(s)",
            "",
            "| Severity | Rule | WCAG | Location | Field | Issue |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for f in findings:
            lines.append(
                f"| {f.severity.upper()} | `{f.rule_id}` | {f.wcag} | `{f.file}:{f.line}` | `{f.field}` | {f.message} |"
            )
        return "\n".join(lines) + "\n"

    if not findings:
        return "FormA11y Audit: PASS (0 findings)"
    lines = [f"FormA11y Audit: {len(findings)} finding(s)"]
    for f in findings:
        lines.append(f"  [{f.severity.upper()}] {f.file}:{f.line} {f.rule_id} ({f.wcag}) -> {f.message}")
        lines.append(f"     Fix: {f.remediation}")
    return "\n".join(lines)


def _run_self_test() -> int:
    bad_html = """
    <form class="wpcf7-form">
      <input type="text" name="your-name" placeholder="Name" tabindex="2" />
      <input type="email" name="your-email" required />
      <input type="radio" name="plan" value="a" />
      <input type="radio" name="plan" value="b" />
      <div role="button">Send</div>
    </form>
    """
    html_findings = audit_html_text(bad_html, "fixture.html")
    rule_ids = {f.rule_id for f in html_findings}
    assert "WCAG-1.3.1-MISSING-LABEL" in rule_ids
    assert "WCAG-1.3.5-MISSING-AUTOCOMPLETE" in rule_ids
    assert "WCAG-1.3.1-MISSING-FIELDSET" in rule_ids
    assert "WCAG-2.4.3-POSITIVE-TABINDEX" in rule_ids
    assert "WCAG-4.1.2-NON-NATIVE-BUTTON" in rule_ids

    good_html = """
    <form class="wpcf7-form">
      <label for="f-name">Full Name</label>
      <input id="f-name" type="text" name="your-name" autocomplete="name" required />
      <label for="f-email">Email</label>
      <input id="f-email" type="email" name="your-email" autocomplete="email" required />
      <fieldset>
        <legend>Plan</legend>
        <label><input type="radio" name="plan" value="a" /> Starter</label>
        <label><input type="radio" name="plan" value="b" /> Agency</label>
      </fieldset>
      <button type="submit">Send</button>
    </form>
    """
    assert audit_html_text(good_html, "good.html") == []

    bad_cf7 = "[text* your-name placeholder \"Name\"]\n[email* your-email]\n[radio topic \"Sales\" \"Support\"]\n[submit \"Send\"]\n"
    cf7_findings = audit_cf7_template(bad_cf7, "bad.cf7")
    cf7_ids = {f.rule_id for f in cf7_findings}
    assert "CF7-MISSING-LABEL" in cf7_ids
    assert "CF7-MISSING-AUTOCOMPLETE" in cf7_ids
    assert "CF7-MISSING-USE-LABEL-ELEMENT" in cf7_ids
    assert "CF7-GROUP-NEEDS-FIELDSET" in cf7_ids

    fixed = fix_cf7_template(bad_cf7)
    assert "use_label_element" in fixed
    assert "autocomplete:email" in fixed
    assert "<fieldset>" in fixed
    assert audit_cf7_template(fixed, "fixed.cf7") == []

    print("SELF_TEST_OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="forma11y-audit",
        description="WCAG 2.2 HTML & Contact Form 7 template accessibility auditor (IronPebble Labs).",
    )
    parser.add_argument("--self-test", action="store_true", help="Run built-in deterministic verification tests.")
    sub = parser.add_subparsers(dest="command")

    p_html = sub.add_parser("audit", help="Audit HTML files or directories for WCAG 2.2 form issues.")
    p_html.add_argument("path", type=Path, help="HTML file or directory to scan.")
    p_html.add_argument("--format", choices=["text", "json", "markdown"], default="text")
    p_html.add_argument("--strict", action="store_true", help="Exit 2 if any errors are found.")

    p_cf7 = sub.add_parser("audit-cf7", help="Audit Contact Form 7 shortcode template markup.")
    p_cf7.add_argument("path", type=Path, help="CF7 template file (.txt/.cf7/.html) or directory.")
    p_cf7.add_argument("--format", choices=["text", "json", "markdown"], default="text")
    p_cf7.add_argument("--fix", action="store_true", help="Output remediated WCAG 2.2 CF7 template.")
    p_cf7.add_argument("--strict", action="store_true", help="Exit 2 if any errors are found.")

    args = parser.parse_args(argv)
    if args.self_test:
        return _run_self_test()

    if args.command == "audit":
        findings: list[AuditFinding] = []
        for fpath in _collect_files(args.path, (".html", ".htm")):
            findings.extend(audit_html_text(fpath.read_text(encoding="utf-8", errors="ignore"), str(fpath)))
        print(_format_report(findings, args.format))
        if args.strict and any(f.severity == "error" for f in findings):
            return 2
        return 0

    if args.command == "audit-cf7":
        if args.fix:
            if not args.path.is_file():
                print("--fix requires a single template file", file=sys.stderr)
                return 1
            print(fix_cf7_template(args.path.read_text(encoding="utf-8", errors="ignore")), end="")
            return 0
        findings = []
        for fpath in _collect_files(args.path, (".txt", ".cf7", ".html", ".htm")):
            findings.extend(audit_cf7_template(fpath.read_text(encoding="utf-8", errors="ignore"), str(fpath)))
        print(_format_report(findings, args.format))
        if args.strict and any(f.severity == "error" for f in findings):
            return 2
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
