/**
 * FormA11y Kit for Contact Form 7 — WCAG 2.2 Accessibility & Error-Handling Runtime
 * Zero dependencies. Safe for multiple CF7 forms per page.
 * License: MIT — IronPebble Labs (https://ironpebblelabs.com/p/form-a11y-kit)
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.FormA11yCF7 = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var FIELD_SELECTOR = 'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]):not([type="image"]), select, textarea';

  var defaultConfig = {
    focusTarget: 'summary', // 'summary' | 'first_invalid'
    summaryHeading: 'Please fix the following errors before submitting:',
    singleErrorText: 'There is 1 error in this form:',
    multiErrorText: 'There are %d errors in this form:',
    successFallback: 'Form submitted successfully.',
    announceDelayMs: 500
  };

  function mergeConfig(custom) {
    var cfg = {};
    var k;
    for (k in defaultConfig) {
      if (Object.prototype.hasOwnProperty.call(defaultConfig, k)) {
        cfg[k] = defaultConfig[k];
      }
    }
    if (custom && typeof custom === 'object') {
      for (k in custom) {
        if (Object.prototype.hasOwnProperty.call(custom, k) && custom[k] !== undefined && custom[k] !== '') {
          cfg[k] = custom[k];
        }
      }
    }
    return cfg;
  }

  function safeMatches(el, selector) {
    if (!el || typeof el.matches !== 'function') return false;
    try {
      return el.matches(selector);
    } catch (_err) {
      return false;
    }
  }

  function getOrCreateLiveRegion(doc) {
    var existing = doc.getElementById('forma11y-cf7-live-announcer');
    if (existing) return existing;
    var region = doc.createElement('div');
    region.id = 'forma11y-cf7-live-announcer';
    region.className = 'forma11y-visually-hidden';
    region.setAttribute('aria-live', 'polite');
    region.setAttribute('aria-atomic', 'true');
    doc.body.appendChild(region);
    return region;
  }

  function escapeCssIdent(str) {
    if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') {
      return CSS.escape(str);
    }
    return String(str).replace(/([!"#$%&'()*+,.\/:;<=>?@[\\\]^`{|}~])/g, '\\$1');
  }

  function resolveFieldLabel(form, field) {
    if (field.id) {
      try {
        var explicitLabel = form.querySelector('label[for="' + escapeCssIdent(field.id) + '"]');
        if (explicitLabel) {
          return explicitLabel.textContent.replace(/\s*\*\s*$/, '').replace(/\s+/g, ' ').trim();
        }
      } catch (_err) {
        // Fallback to parent label / aria-label if selector cannot match
      }
    }
    var parentLabel = field.closest ? field.closest('label') : null;
    if (parentLabel) {
      var clone = parentLabel.cloneNode(true);
      var controls = clone.querySelectorAll('input, select, textarea, .wpcf7-not-valid-tip');
      for (var i = 0; i < controls.length; i++) {
        controls[i].remove();
      }
      var txt = clone.textContent.replace(/\s*\*\s*$/, '').replace(/\s+/g, ' ').trim();
      if (txt) return txt;
    }
    var ariaLabel = field.getAttribute('aria-label');
    if (ariaLabel) return ariaLabel.trim();
    if (field.name) return field.name.replace(/[-_]+/g, ' ').trim();
    return 'Field';
  }

  function findErrorTipForField(field) {
    var wrap = field.closest ? field.closest('.wpcf7-form-control-wrap') : null;
    if (wrap) {
      var tip = wrap.querySelector('.wpcf7-not-valid-tip');
      if (tip) return tip;
    }
    if (field.dataset && field.dataset.error) {
      var doc = field.ownerDocument || document;
      return doc.getElementById(field.dataset.error);
    }
    return null;
  }

  function linkErrorDescribedBy(field, errorId, attach) {
    if (!errorId) return;
    var current = (field.getAttribute('aria-describedby') || '').split(/\s+/).filter(function (id) {
      return id && id !== errorId;
    });
    if (attach) {
      current.push(errorId);
    }
    if (current.length) {
      field.setAttribute('aria-describedby', current.join(' '));
    } else {
      field.removeAttribute('aria-describedby');
    }
  }

  function ensureFieldId(field, formIndex, fieldIndex) {
    if (!field.id) {
      var base = (field.name || 'field').replace(/[^a-zA-Z0-9_-]/g, '-').replace(/^-+|-+$/g, '') || 'field';
      field.id = 'forma11y-' + formIndex + '-' + base + '-' + fieldIndex;
    }
    return field.id;
  }

  function initForm(form, formIndex, rawConfig, doc) {
    if (!form || form.dataset.forma11yInitialized === '1') return null;
    form.dataset.forma11yInitialized = '1';

    var cfg = mergeConfig(rawConfig);
    var announcer = getOrCreateLiveRegion(doc);
    var announceTimer = null;
    var lastAnnouncedField = null;
    var flagged = new WeakSet();
    var announced = new WeakSet();

    function scheduleAnnouncement(message, field) {
      clearTimeout(announceTimer);
      announcer.textContent = '';
      lastAnnouncedField = field || null;
      announceTimer = setTimeout(function () {
        announcer.textContent = message;
      }, cfg.announceDelayMs);
    }

    function syncField(field, shouldAnnounce) {
      if (!safeMatches(field, FIELD_SELECTOR)) return false;
      var fieldId = ensureFieldId(field, formIndex, Array.prototype.indexOf.call(form.querySelectorAll(FIELD_SELECTOR), field));
      var tip = findErrorTipForField(field);
      var tipId = null;
      if (tip) {
        if (!tip.id) tip.id = fieldId + '-error';
        tipId = tip.id;
      } else if (field.dataset && field.dataset.error) {
        tipId = field.dataset.error;
      }

      var cf7Invalid = field.classList.contains('wpcf7-not-valid') || field.getAttribute('aria-invalid') === 'true';
      var nativeUserInvalid = safeMatches(field, ':user-invalid');
      var hasVisibleTip = !!(tip && tip.textContent.trim());
      var isInvalid = cf7Invalid || nativeUserInvalid || (hasVisibleTip && field.classList.contains('wpcf7-not-valid'));

      if (isInvalid) {
        field.setAttribute('aria-invalid', 'true');
        if (tipId) linkErrorDescribedBy(field, tipId, true);
        flagged.add(field);

        if (shouldAnnounce && !announced.has(field)) {
          var label = resolveFieldLabel(form, field);
          var msg = tip && tip.textContent.trim()
            ? tip.textContent.trim()
            : (field.validationMessage || 'Please check this field.');
          scheduleAnnouncement(label + ': ' + msg, field);
          announced.add(field);
        }
        return true;
      }

      if (flagged.has(field) || field.getAttribute('aria-invalid') !== 'true') {
        field.setAttribute('aria-invalid', 'false');
        if (tipId) linkErrorDescribedBy(field, tipId, false);
        flagged.delete(field);
        announced.delete(field);
        if (lastAnnouncedField === field) {
          clearTimeout(announceTimer);
          announcer.textContent = '';
        }
      }
      return false;
    }

    function clearErrorSummary() {
      var existing = form.querySelector('.forma11y-error-summary');
      if (existing) existing.remove();
    }

    function buildErrorSummary(invalidItems) {
      clearErrorSummary();
      if (!invalidItems.length) return null;

      var summary = doc.createElement('div');
      summary.className = 'forma11y-error-summary';
      summary.setAttribute('role', 'alert');
      summary.setAttribute('tabindex', '-1');
      var summaryId = 'forma11y-summary-' + formIndex;
      summary.id = summaryId;

      var heading = doc.createElement('h2');
      heading.className = 'forma11y-error-summary__title';
      var countText = invalidItems.length === 1
        ? cfg.singleErrorText
        : cfg.multiErrorText.replace('%d', String(invalidItems.length));
      heading.textContent = cfg.summaryHeading ? (countText + ' ' + cfg.summaryHeading) : countText;
      summary.setAttribute('aria-labelledby', summaryId + '-title');
      heading.id = summaryId + '-title';
      summary.appendChild(heading);

      var list = doc.createElement('ul');
      list.className = 'forma11y-error-summary__list';

      invalidItems.forEach(function (item) {
        var li = doc.createElement('li');
        var link = doc.createElement('a');
        link.href = '#' + item.field.id;
        link.textContent = item.label + ': ' + item.message;
        link.addEventListener('click', function (evt) {
          evt.preventDefault();
          if (typeof item.field.scrollIntoView === 'function') {
            item.field.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }
          item.field.focus();
        });
        li.appendChild(link);
        list.appendChild(li);
      });

      summary.appendChild(list);
      form.insertBefore(summary, form.firstChild);
      return summary;
    }

    function handleValidationFailure() {
      var fields = form.querySelectorAll(FIELD_SELECTOR);
      var invalidItems = [];

      Array.prototype.forEach.call(fields, function (field, idx) {
        var fieldId = ensureFieldId(field, formIndex, idx);
        var tip = findErrorTipForField(field);
        if (tip && !tip.id) tip.id = fieldId + '-error';

        var markedInvalid =
          field.classList.contains('wpcf7-not-valid') ||
          field.getAttribute('aria-invalid') === 'true' ||
          (field.validity && !field.validity.valid);

        if (markedInvalid) {
          field.classList.add('wpcf7-not-valid');
          field.setAttribute('aria-invalid', 'true');
          flagged.add(field);
          announced.add(field);
          if (tip && tip.id) linkErrorDescribedBy(field, tip.id, true);

          var label = resolveFieldLabel(form, field);
          var msg = (tip && tip.textContent.trim()) || field.validationMessage || 'Invalid value.';
          invalidItems.push({ field: field, label: label, message: msg });
        } else {
          field.setAttribute('aria-invalid', 'false');
        }
      });

      if (!invalidItems.length) {
        clearErrorSummary();
        return null;
      }

      var summary = buildErrorSummary(invalidItems);
      if (cfg.focusTarget === 'first_invalid') {
        invalidItems[0].field.focus();
      } else if (summary) {
        summary.focus();
      }
      return summary;
    }

    function resetAllFields() {
      clearErrorSummary();
      var fields = form.querySelectorAll(FIELD_SELECTOR);
      Array.prototype.forEach.call(fields, function (field, idx) {
        ensureFieldId(field, formIndex, idx);
        field.classList.remove('wpcf7-not-valid');
        field.setAttribute('aria-invalid', 'false');
        flagged.delete(field);
        announced.delete(field);
        var tip = findErrorTipForField(field);
        if (tip && tip.id) linkErrorDescribedBy(field, tip.id, false);
      });
    }

    // Initialize every control at aria-invalid="false" on load
    var initialFields = form.querySelectorAll(FIELD_SELECTOR);
    Array.prototype.forEach.call(initialFields, function (field, idx) {
      ensureFieldId(field, formIndex, idx);
      if (!field.classList.contains('wpcf7-not-valid')) {
        field.setAttribute('aria-invalid', 'false');
      }
    });

    form.addEventListener('blur', function (e) {
      syncField(e.target, true);
    }, true);

    form.addEventListener('change', function (e) {
      syncField(e.target, true);
    }, true);

    form.addEventListener('input', function (e) {
      var target = e.target;
      if (!safeMatches(target, FIELD_SELECTOR)) return;
      if (target.classList.contains('wpcf7-not-valid') && target.validity && target.validity.valid) {
        target.classList.remove('wpcf7-not-valid');
      }
      if (target.getAttribute('aria-invalid') === 'true') {
        syncField(target, false);
      }
    });

    form.addEventListener('invalid', function (e) {
      announced.add(e.target);
      syncField(e.target, false);
    }, true);

    form.addEventListener('reset', function () {
      setTimeout(resetAllFields, 0);
    });

    var wrapper = form.closest ? (form.closest('.wpcf7') || form) : form;

    wrapper.addEventListener('wpcf7invalid', function () {
      setTimeout(handleValidationFailure, 20);
    });

    wrapper.addEventListener('wpcf7mailsent', function (e) {
      resetAllFields();
      var respMsg = (e && e.detail && e.detail.apiResponse && e.detail.apiResponse.message)
        ? String(e.detail.apiResponse.message)
        : cfg.successFallback;
      scheduleAnnouncement(respMsg, null);
    });

    wrapper.addEventListener('wpcf7mailfailed', function (e) {
      var respMsg = (e && e.detail && e.detail.apiResponse && e.detail.apiResponse.message)
        ? String(e.detail.apiResponse.message)
        : 'Form submission failed. Please try again.';
      scheduleAnnouncement(respMsg, null);
    });

    return {
      form: form,
      handleValidationFailure: handleValidationFailure,
      resetAllFields: resetAllFields,
      syncField: syncField
    };
  }

  function initAll(rootDoc, customConfig) {
    var doc = rootDoc || (typeof document !== 'undefined' ? document : null);
    if (!doc) return [];
    var cfg = customConfig || (typeof window !== 'undefined' && window.FormA11yCF7Config) || {};
    var forms = doc.querySelectorAll('form.wpcf7-form, form[data-forma11y-cf7="1"]');
    var controllers = [];
    Array.prototype.forEach.call(forms, function (form, idx) {
      var ctrl = initForm(form, idx + 1, cfg, doc);
      if (ctrl) controllers.push(ctrl);
    });
    return controllers;
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', function () { initAll(document); });
    } else {
      initAll(document);
    }
  }

  return {
    initAll: initAll,
    initForm: initForm,
    resolveFieldLabel: resolveFieldLabel,
    mergeConfig: mergeConfig
  };
});
