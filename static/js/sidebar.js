(() => {
    const storageKey = 'aafia-sidebar-collapsed';
    const body = document.body;
    const toggle = document.querySelector('.sidebar-toggle');
    if (!toggle) return;

    const isNarrowScreen = () => window.matchMedia('(max-width: 900px)').matches;
    const savedState = (() => {
        try {
            return localStorage.getItem(storageKey);
        } catch (_) {
            return null;
        }
    })();

    const setCollapsed = (collapsed, persist = false) => {
        body.classList.toggle('sidebar-collapsed', collapsed);
        body.classList.toggle('sidebar-expanded', !collapsed);
        toggle.setAttribute('aria-expanded', String(!collapsed));
        toggle.setAttribute('aria-label', collapsed ? 'Expand sidebar' : 'Collapse sidebar');
        toggle.setAttribute('title', collapsed ? 'Expand sidebar' : 'Collapse sidebar');
        toggle.querySelector('span').textContent = collapsed ? '\u00bb' : '\u00ab';
        if (persist) {
            try {
                localStorage.setItem(storageKey, String(collapsed));
            } catch (_) {
                // The control remains usable when browser storage is disabled.
            }
        }
    };

    setCollapsed(savedState === null ? isNarrowScreen() : savedState === 'true');
    toggle.addEventListener('click', () => setCollapsed(!body.classList.contains('sidebar-collapsed'), true));
})();


// Intelligent Dirty Form Protection with sleek in-app modal
(() => {
    let formSubmitted = false;
    let allowNavigation = false;

    document.addEventListener('submit', (e) => {
        const form = e.target;
        if (!form.classList.contains('sidebar-logout-form') && !form.classList.contains('sidebar-delete-group-form')) {
            formSubmitted = true;
        }
    });

    const hasSubstantiveUnsavedData = () => {
        if (formSubmitted) return false;

        // 1. Daily Sales Sheet
        const salesForm = document.querySelector('#sales-form');
        if (salesForm) {
            let hasData = false;
            salesForm.querySelectorAll('.sales-row').forEach((row) => {
                const order = parseFloat(row.querySelector('.order')?.value || 0) || 0;
                const ret = parseFloat(row.querySelector('.returned')?.value || 0) || 0;
                const dmg = parseFloat(row.querySelector('.damage')?.value || 0) || 0;
                const free = parseFloat(row.querySelector('.free-product')?.value || 0) || 0;
                if (order > 0 || ret > 0 || dmg > 0 || free > 0) {
                    hasData = true;
                }
            });
            const cash = parseFloat(salesForm.querySelector('[name="cash"]')?.value || 0) || 0;
            const credit = parseFloat(salesForm.querySelector('[name="credit"]')?.value || 0) || 0;
            const expenses = parseFloat(salesForm.querySelector('[name="expenses"]')?.value || 0) || 0;
            if (cash > 0 || credit > 0 || expenses > 0) {
                hasData = true;
            }
            return hasData;
        }

        // 2. Godown Stock Receipt
        const godownRows = document.querySelectorAll('.godown-stock-row');
        if (godownRows.length > 0) {
            for (const row of godownRows) {
                const ctn = parseFloat(row.querySelector('[data-field="received_ctn"]')?.value || 0) || 0;
                const pcs = parseFloat(row.querySelector('[data-field="received_pcs"]')?.value || 0) || 0;
                if (ctn > 0 || pcs > 0) return true;
            }
            return false;
        }

        // 3. Pending Sales Edit
        const pendingForm = document.querySelector('#pending-sales-form');
        if (pendingForm) {
            let hasPendingData = false;
            pendingForm.querySelectorAll('.pending-sales-row').forEach((row) => {
                const ret = parseFloat(row.querySelector('.pending-ret')?.value || 0) || 0;
                const dmg = parseFloat(row.querySelector('.pending-dmg')?.value || 0) || 0;
                const free = parseFloat(row.querySelector('.pending-free')?.value || 0) || 0;
                if (ret > 0 || dmg > 0 || free > 0) hasPendingData = true;
            });
            if (hasPendingData) return true;
        }

        // 4. Other POST content forms (e.g. creating/editing product, shop, partner)
        const postForms = Array.from(document.querySelectorAll('form[method="post"], form[method="POST"]')).filter(
            f => !f.classList.contains('sidebar-logout-form') && !f.classList.contains('sidebar-delete-group-form')
        );
        for (const form of postForms) {
            const inputs = form.querySelectorAll('input:not([type="hidden"]):not([type="submit"]):not([type="button"]), textarea, select');
            for (const input of inputs) {
                if (input.type === 'checkbox' || input.type === 'radio') {
                    if (input.checked !== input.defaultChecked) return true;
                } else if (input.tagName === 'SELECT') {
                    const defaultOpt = Array.from(input.options).find(o => o.defaultSelected);
                    if (defaultOpt && input.value !== defaultOpt.value) return true;
                } else {
                    const defVal = (input.defaultValue || '').trim();
                    const curVal = (input.value || '').trim();
                    if (curVal !== defVal) {
                        if ((curVal === '0' || curVal === '0.00' || curVal === '') && (defVal === '0' || defVal === '0.00' || defVal === '')) {
                            continue;
                        }
                        return true;
                    }
                }
            }
        }
        return false;
    };

    // Lazy create in-app confirmation modal
    let dialogEl = null;
    let pendingNavCallback = null;

    const getDialog = () => {
        if (!dialogEl) {
            dialogEl = document.createElement('dialog');
            dialogEl.id = 'aafia-unsaved-dialog';
            dialogEl.className = 'aafia-confirm-dialog';
            dialogEl.innerHTML = `
                <div class="aafia-confirm-card">
                    <div class="aafia-confirm-icon-wrap">
                        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#d97706" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path>
                            <line x1="12" y1="9" x2="12" y2="13"></line>
                            <line x1="12" y1="17" x2="12.01" y2="17"></line>
                        </svg>
                    </div>
                    <div class="aafia-confirm-body">
                        <h3 class="aafia-confirm-title">Unsaved Changes</h3>
                        <p class="aafia-confirm-desc">You have entered data that has not been saved yet. Leaving this page will discard these changes.</p>
                    </div>
                    <div class="aafia-confirm-footer">
                        <button type="button" class="aafia-btn aafia-btn-secondary" id="aafia-confirm-stay">Stay on Page</button>
                        <button type="button" class="aafia-btn aafia-btn-danger" id="aafia-confirm-leave">Discard &amp; Leave</button>
                    </div>
                </div>
            `;
            document.body.appendChild(dialogEl);

            dialogEl.querySelector('#aafia-confirm-stay').addEventListener('click', () => {
                if (typeof dialogEl.close === 'function') {
                    dialogEl.close();
                } else {
                    dialogEl.removeAttribute('open');
                }
                pendingNavCallback = null;
            });

            dialogEl.querySelector('#aafia-confirm-leave').addEventListener('click', () => {
                allowNavigation = true;
                if (typeof dialogEl.close === 'function') {
                    dialogEl.close();
                } else {
                    dialogEl.removeAttribute('open');
                }
                if (typeof pendingNavCallback === 'function') {
                    pendingNavCallback();
                }
                pendingNavCallback = null;
            });
        }
        return dialogEl;
    };

    const confirmLeave = (onConfirm) => {
        const dialog = getDialog();
        pendingNavCallback = onConfirm;
        if (typeof dialog.showModal === 'function') {
            dialog.showModal();
        } else {
            dialog.setAttribute('open', '');
        }
    };

    // Logout form
    const logoutForm = document.querySelector('.sidebar-logout-form');
    if (logoutForm) {
        logoutForm.addEventListener('submit', (e) => {
            if (!allowNavigation && hasSubstantiveUnsavedData()) {
                e.preventDefault();
                confirmLeave(() => logoutForm.submit());
            }
        });
    }

    // Change Group link
    document.querySelectorAll('.change-group-link, a[href*="groups"]').forEach((link) => {
        link.addEventListener('click', (e) => {
            if (!allowNavigation && hasSubstantiveUnsavedData()) {
                e.preventDefault();
                confirmLeave(() => {
                    window.location.href = link.href;
                });
            }
        });
    });

    // Navigation links
    document.querySelectorAll('.side-nav a, .back-home, .app-brand').forEach((link) => {
        link.addEventListener('click', (e) => {
            if (!allowNavigation && hasSubstantiveUnsavedData()) {
                e.preventDefault();
                confirmLeave(() => {
                    window.location.href = link.href;
                });
            }
        });
    });

    // Browser navigation / close tab: Only block if substantive data exists
    window.addEventListener('beforeunload', (e) => {
        if (!allowNavigation && hasSubstantiveUnsavedData()) {
            e.preventDefault();
            e.returnValue = '';
        }
    });
})();
