# FormA11y Kit — WCAG 2.2 Accessibility & Error-Handling Add-On for Contact Form 7

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![WordPress 6.0+](https://img.shields.io/badge/WordPress-6.0%2B-3b82f6.svg)](wp-plugin/forma11y-cf7-kit/forma11y-cf7-kit.php)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-10b981.svg)](pyproject.toml)

**Fix Contact Form 7's WCAG 2.2 accessibility gaps without touching core plugin files: clickable ARIA error summary, focus-to-first-invalid-field, deferred per-field screen-reader announcements, optional default CF7 stylesheet disable, and a zero-dependency template auditor CLI.**

Built by [IronPebble Labs](https://ironpebblelabs.com/p/form-a11y-kit).

---

## Why FormA11y Kit?

1. **No Premature Screen-Reader Noise:** Initializes controls at `aria-invalid="false"` and synchronizes `aria-invalid="true"` + `aria-describedby` **only** after interaction or failed submission — avoiding premature "invalid entry" announcements on empty required fields in Safari and Firefox.
2. **Clickable ARIA Error Summary + Focus Routing:** On `wpcf7invalid`, renders a semantic `<div class="forma11y-error-summary" role="alert" tabindex="-1">` at the top of the form with field jump links, and routes focus to either the summary banner or the first invalid field.
3. **Deferred Live-Region Announcements:** Uses one centralized `aria-live="polite"` region with configurable delay (`500ms` default) so field validation tips never talk over screen-reader focus speech.
4. **Optional Default Stylesheet Disable (`wpcf7_load_css`):** Cleanly disables Contact Form 7's default stylesheet in one checkbox or filter hook so your agency theme keeps full CSS control.
5. **Zero-Dependency WCAG 2.2 Auditor CLI (`forma11y_audit.py`):** Scans both HTML pages and raw Contact Form 7 shortcode templates (`[email* your-email]`, `[radio ...]`) in CI or locally — and auto-fixes common CF7 markup gaps (`--fix`).

---

## Quick Start

### 1. WordPress Plugin (`wp-plugin/forma11y-cf7-kit/`)

Copy `wp-plugin/forma11y-cf7-kit/` into `wp-content/plugins/` and activate **FormA11y Kit for Contact Form 7**, then configure under **Settings → FormA11y CF7** (or via WordPress filters):

```php
// Optional: force-disable CF7 default CSS from your theme's functions.php
add_filter( 'forma11y_cf7_disable_default_css', '__return_true' );

// Optional: focus directly on the first invalid field instead of the error summary banner
add_filter( 'forma11y_cf7_focus_target', fn() => 'first_invalid' );
```

### 2. WCAG 2.2 Template & HTML Auditor CLI

```bash
# Audit an HTML page containing Contact Form 7 forms
python3 forma11y_audit.py audit examples/sample-page.html --strict

# Audit a raw Contact Form 7 form template
python3 forma11y_audit.py audit-cf7 examples/inaccessible-cf7-form.txt --format markdown

# Auto-remediate a raw Contact Form 7 template (adds <label>, autocomplete:*, use_label_element, <fieldset>)
python3 forma11y_audit.py audit-cf7 examples/inaccessible-cf7-form.txt --fix
```

### 3. Interactive Offline Browser Studio

Open [`app/index.html`](app/index.html) locally in any browser (zero server, zero tracking) to test FormA11y Kit ON vs OFF and audit CF7 shortcodes interactively.

---

## Pro Agency Kit ($19 One-Time)

Need the **Must-Use (MU-Plugin) Multisite Enforcer + WP-CLI commands**, **5 production WCAG 2.2 CF7 form templates**, **4 zero-conflict theme CSS packs** (Unstyled Tokens, Block Theme FSE, Tailwind `@layer`, AAA High-Contrast/Forced Colors), **multi-site agency compliance report generator**, **32-point client QA checklist**, and **Playwright keyboard/ARIA CI test spec**?

👉 **[Get the FormA11y Pro Agency Kit ($19 one-time)](https://ironpebblelabs.com/p/form-a11y-kit)**

---

## License

MIT License — see [`LICENSE`](LICENSE).  
Note: FormA11y Kit is an independent open-source tool by IronPebble Labs and is not affiliated with or endorsed by Contact Form 7 or Rock Lobster, LLC.
