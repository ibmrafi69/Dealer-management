(() => {
    const form = document.querySelector('#pending-sales-form');
    const rowsContainer = document.querySelector('#pending-sales-rows');
    const productOptions = document.querySelector('#pending-product-options');
    const rowTemplate = document.querySelector('#pending-row-template');
    const addButton = document.querySelector('#add-pending-row');
    if (!form || !rowsContainer) return;

    const cleanNumber = (value) => {
        if (value === null || value === undefined) return 0;
        if (typeof value === 'number') return isNaN(value) ? 0 : value;
        const str = String(value).replace(/[^0-9.-]/g, '');
        const parsed = Number.parseFloat(str);
        return isNaN(parsed) ? 0 : parsed;
    };
    const parseNonNegative = (value) => Math.max(cleanNumber(value), 0);
    const parseNumber = cleanNumber;
    const formatMoney = (value) => cleanNumber(value).toFixed(2);
    const rows = () => [...rowsContainer.querySelectorAll('.pending-sales-row')];
    const payment = (name) => parseNonNegative(document.querySelector(`[name="${name}"]`)?.value);

    function updateTotals() {
        let totalSale = 0;
        let totalProfit = 0;
        let dairySales = 0;
        let dairyProfit = 0;
        let nondairySales = 0;
        let nondairyProfit = 0;
        let totalOrderQty = 0;
        let totalReturnQty = 0;
        let totalReturnValue = 0;
        let totalDamageQty = 0;
        let totalDamageValue = 0;
        let totalFreeQty = 0;
        let totalSaleQty = 0;
        let totalLineDiscount = 0;

        rows().forEach((row) => {
            const orderEditor = row.querySelector('.pending-order-editor');
            const orderHidden = row.querySelector('[name="order_quantity"]');
            const orderDisplay = row.querySelector('.pending-order-display');
            const orderVal = parseNonNegative(row.classList.contains('is-editing') && orderEditor ? orderEditor.value : (orderHidden ? orderHidden.value : orderDisplay?.textContent));
            const returnQty = parseNonNegative(row.querySelector('.pending-return')?.value);
            const returnVal = cleanNumber(row.querySelector('.pending-return-value')?.textContent);
            const damageQty = parseNonNegative(row.querySelector('.pending-damage')?.value);
            const damageVal = cleanNumber(row.querySelector('.pending-damage-value')?.textContent);
            const freeQty = parseNonNegative(row.querySelector('.pending-free-product')?.value);
            const saleQty = cleanNumber(row.querySelector('.pending-sale-quantity')?.textContent);
            const lineDisc = parseNonNegative(row.querySelector('[name="line_discount"]')?.value);

            totalOrderQty += orderVal;
            totalReturnQty += returnQty;
            totalReturnValue += returnVal;
            totalDamageQty += damageQty;
            totalDamageValue += damageVal;
            totalFreeQty += freeQty;
            totalSaleQty += saleQty;
            totalLineDiscount += lineDisc;

            const saleVal = row.dataset.saleValue !== undefined ? cleanNumber(row.dataset.saleValue) : cleanNumber(row.querySelector('.pending-sale-value')?.textContent);
            totalSale += saleVal;
            const lineProfit = row.dataset.lineProfit !== undefined ? cleanNumber(row.dataset.lineProfit) : cleanNumber(row.querySelector('.pending-profit-cell')?.textContent);
            totalProfit += lineProfit;
            const isDairy = row.dataset.isDairy === '1' || row.getAttribute('data-is-dairy') === '1';
            if (isDairy) {
                dairySales += saleVal;
                dairyProfit += lineProfit;
            } else {
                nondairySales += saleVal;
                nondairyProfit += lineProfit;
            }
        });

        // Update Sheet Footer Totals
        const elOrderQty = document.getElementById('pending-total-order-qty');
        if (elOrderQty) elOrderQty.textContent = Number.isInteger(totalOrderQty) ? totalOrderQty : formatMoney(totalOrderQty);

        const elReturnQty = document.getElementById('pending-total-return-qty');
        if (elReturnQty) elReturnQty.textContent = Number.isInteger(totalReturnQty) ? totalReturnQty : formatMoney(totalReturnQty);

        const elReturnValue = document.getElementById('pending-total-return-value');
        if (elReturnValue) elReturnValue.textContent = formatMoney(totalReturnValue);

        const elDamageQty = document.getElementById('pending-total-damage-qty');
        if (elDamageQty) elDamageQty.textContent = Number.isInteger(totalDamageQty) ? totalDamageQty : formatMoney(totalDamageQty);

        const elDamageValue = document.getElementById('pending-total-damage-value');
        if (elDamageValue) elDamageValue.textContent = formatMoney(totalDamageValue);

        const elFreeQty = document.getElementById('pending-total-free-qty');
        if (elFreeQty) elFreeQty.textContent = Number.isInteger(totalFreeQty) ? totalFreeQty : formatMoney(totalFreeQty);

        const elSaleQty = document.getElementById('pending-total-sale-qty');
        if (elSaleQty) elSaleQty.textContent = Number.isInteger(totalSaleQty) ? totalSaleQty : formatMoney(totalSaleQty);

        const elSaleVal = document.getElementById('pending-total-sale-value');
        if (elSaleVal) elSaleVal.textContent = formatMoney(totalSale);

        const elTotalProfit = document.getElementById('pending-total-profit');
        if (elTotalProfit) elTotalProfit.textContent = (totalProfit >= 0 ? '+৳ ' : '-৳ ') + formatMoney(Math.abs(totalProfit));

        const elLineDisc = document.getElementById('pending-total-line-discount');
        if (elLineDisc) elLineDisc.textContent = Number.isInteger(totalLineDiscount) ? totalLineDiscount : formatMoney(totalLineDiscount);

        // Update Market Return & Damage Summary Bar
        const barRetVal = document.getElementById('pending-summary-bar-return-value');
        if (barRetVal) barRetVal.textContent = '৳ ' + formatMoney(totalReturnValue);
        const barDamVal = document.getElementById('pending-summary-bar-damage-value');
        if (barDamVal) barDamVal.textContent = '৳ ' + formatMoney(totalDamageValue);
        const barCombined = document.getElementById('pending-summary-bar-combined-returns');
        if (barCombined) barCombined.textContent = '৳ ' + formatMoney(totalReturnValue + totalDamageValue);

        // Update Reconciliation Return & Damage outputs
        const reconRetVal = document.getElementById('pending-recon-return-value');
        if (reconRetVal) reconRetVal.textContent = formatMoney(totalReturnValue);
        const reconDamVal = document.getElementById('pending-recon-damage-value');
        if (reconDamVal) reconDamVal.textContent = formatMoney(totalDamageValue);

        const grandTotalEl = document.getElementById('pending-grand-total');

        const summaryDairySales = document.getElementById('pending-summary-dairy-sales');
        if (summaryDairySales) summaryDairySales.textContent = '৳ ' + formatMoney(dairySales);
        const summaryDairyProfit = document.getElementById('pending-summary-dairy-profit');
        if (summaryDairyProfit) summaryDairyProfit.textContent = (dairyProfit >= 0 ? '+৳ ' : '-৳ ') + formatMoney(Math.abs(dairyProfit));

        const summaryNondairySales = document.getElementById('pending-summary-nondairy-sales');
        if (summaryNondairySales) summaryNondairySales.textContent = '৳ ' + formatMoney(nondairySales);
        const summaryNondairyProfit = document.getElementById('pending-summary-nondairy-profit');
        if (summaryNondairyProfit) summaryNondairyProfit.textContent = (nondairyProfit >= 0 ? '+৳ ' : '-৳ ') + formatMoney(Math.abs(nondairyProfit));

        const summaryOverallSales = document.getElementById('pending-summary-overall-sales');
        if (summaryOverallSales) summaryOverallSales.textContent = '৳ ' + formatMoney(totalSale);
        const summaryOverallProfit = document.getElementById('pending-summary-overall-profit');
        if (summaryOverallProfit) summaryOverallProfit.textContent = (totalProfit >= 0 ? '+৳ ' : '-৳ ') + formatMoney(Math.abs(totalProfit));

        const exp = payment('expenses');
        const expEl = document.getElementById('pending-summary-profit-expenses');
        if (expEl) expEl.textContent = '-৳ ' + formatMoney(exp);
        const finalProfit = totalProfit - exp;
        const finalProfitEl = document.getElementById('pending-summary-final-profit');
        if (finalProfitEl) {
            if (finalProfit >= 0) {
                finalProfitEl.textContent = '+৳ ' + formatMoney(finalProfit);
                finalProfitEl.style.color = '#047857';
            } else {
                finalProfitEl.textContent = '-৳ ' + formatMoney(Math.abs(finalProfit));
                finalProfitEl.style.color = '#be123c';
            }
        }

        const summaryDairyRate = document.getElementById('pending-summary-dairy-rate');
        if (summaryDairyRate) summaryDairyRate.textContent = '2.5%';
        const summaryNondairyRate = document.getElementById('pending-summary-nondairy-rate');
        if (summaryNondairyRate) {
            if (nondairySales > 0.001) {
                summaryNondairyRate.textContent = ((nondairyProfit / nondairySales) * 100).toFixed(1) + '%';
            } else {
                const bodyGroup = (document.body.dataset.group || '').toLowerCase();
                summaryNondairyRate.textContent = bodyGroup.includes('gold') ? '6.0%' : '5.0%';
            }
        }

        const disc = payment('discount');
        const netSale = totalSale - disc;
        if (grandTotalEl) grandTotalEl.textContent = formatMoney(netSale);
        const totalPayments = payment('cash') + exp + payment('credit') + payment('others');
        const shortage = netSale - totalPayments;
        const shortageEl = document.getElementById('pending-shortage');
        if (shortageEl) {
            const shortageWrap = shortageEl.closest('.recon-output');
            const labelSpan = shortageWrap ? shortageWrap.querySelector('span') : null;
            if (shortageWrap) {
                shortageWrap.classList.remove('warning', 'shortage-danger', 'shortage-surplus');
            }
            if (shortage > 0.001) {
                shortageEl.textContent = formatMoney(shortage);
                if (labelSpan) labelSpan.textContent = 'Shortage';
                if (shortageWrap) shortageWrap.classList.add('shortage-danger');
            } else if (shortage < -0.001) {
                const surplusAmount = Math.abs(shortage);
                shortageEl.textContent = '+' + formatMoney(surplusAmount);
                if (labelSpan) labelSpan.textContent = 'Surplus Cash';
                if (shortageWrap) shortageWrap.classList.add('shortage-surplus');
            } else {
                shortageEl.textContent = '0.00';
                if (labelSpan) labelSpan.textContent = 'Balanced / Reconciled';
                if (shortageWrap) shortageWrap.classList.add('warning');
            }
        }

        const invInput = document.getElementById('pending-invoice-input');
        if (invInput) {
            invInput.classList.remove('invoice-input-shortage', 'invoice-input-surplus');
            if (shortage > 0.001) {
                invInput.classList.add('invoice-input-shortage');
                invInput.title = 'Market Shortage: ' + formatMoney(shortage) + ' Tk';
            } else if (shortage < -0.001) {
                invInput.classList.add('invoice-input-surplus');
                invInput.title = 'Surplus Cash: +' + formatMoney(Math.abs(shortage)) + ' Tk';
            }
        }

        const pill = document.getElementById('pending-invoice-status-pill');
        if (pill) {
            if (shortage > 0.001) {
                pill.style.display = 'inline-block';
                pill.className = 'status-pill danger';
                pill.textContent = 'SHORTAGE: ' + formatMoney(shortage) + ' TK';
            } else if (shortage < -0.001) {
                pill.style.display = 'inline-block';
                pill.className = 'status-pill success';
                pill.textContent = 'SURPLUS CASH: +' + formatMoney(Math.abs(shortage)) + ' TK';
            } else {
                pill.style.display = 'none';
            }
        }
    }

    function updateRow(row) {
        const orderEditor = row.querySelector('.pending-order-editor');
        const orderHidden = row.querySelector('[name="order_quantity"]');
        if (orderEditor && row.classList.contains('is-editing')) {
            if (orderHidden) {
                orderHidden.value = orderEditor.value;
            }
        }
        const order = parseNonNegative(orderEditor && row.classList.contains('is-editing') ? orderEditor.value : orderHidden?.value);
        const price = parseNonNegative(row.dataset.price);
        const ctn = parseNonNegative(row.dataset.ctn) || 1;
        const isCtn = String(row.dataset.unit || '').toUpperCase() === 'CTN';
        const piecePrice = isCtn ? price / ctn : price;
        const returned = parseNonNegative(row.querySelector('.pending-return')?.value);
        const damage = parseNonNegative(row.querySelector('.pending-damage')?.value);
        const freeProduct = parseNonNegative(row.querySelector('.pending-free-product')?.value);
        const damageInCtn = isCtn ? damage / ctn : damage;
        const saleQuantity = order - returned - damageInCtn;

        // Market returns and damages for previously sent or un-ordered products are valid
        const retValEl = row.querySelector('.pending-return-value');
        if (retValEl) retValEl.textContent = formatMoney(returned * price);

        const saleQtyEl = row.querySelector('.pending-sale-quantity');
        if (saleQtyEl) saleQtyEl.textContent = Number.isInteger(saleQuantity) ? saleQuantity : formatMoney(saleQuantity);

        const damValEl = row.querySelector('.pending-damage-value');
        const damVal = damage * piecePrice;
        if (damValEl) damValEl.textContent = formatMoney(damVal);

        const freeValEl = row.querySelector('.pending-free-product-value');
        if (freeValEl) freeValEl.textContent = '0.00';

        const saleValEl = row.querySelector('.pending-sale-value');
        const saleVal = isCtn ? ((order * price) - (returned * price) - damVal) : (saleQuantity * price);
        if (saleValEl) saleValEl.textContent = formatMoney(saleVal);

        let profitPct = cleanNumber(row.dataset.profitPct || row.getAttribute('data-profit-pct') || 0);
        const isDairy = row.dataset.isDairy === '1' || row.getAttribute('data-is-dairy') === '1';
        if (!profitPct || profitPct <= 0) {
            if (isDairy) {
                profitPct = 2.5;
            } else {
                const bodyGroup = (document.body.dataset.group || '').toLowerCase();
                profitPct = bodyGroup.includes('gold') ? 6.0 : 5.0;
            }
            row.dataset.profitPct = String(profitPct);
            row.setAttribute('data-profit-pct', String(profitPct));
        }

        const lineProfit = saleVal * (profitPct / 100);
        const profitCell = row.querySelector('.pending-profit-cell');
        if (profitCell) {
            profitCell.textContent = (lineProfit >= 0 ? '+৳ ' : '-৳ ') + formatMoney(Math.abs(lineProfit));
            profitCell.style.color = lineProfit >= 0 ? '#059669' : '#dc2626';
        }
        row.dataset.lineProfit = String(lineProfit);
        row.dataset.saleValue = String(saleVal);
        row.setAttribute('data-line-profit', String(lineProfit));
        row.setAttribute('data-sale-value', String(saleVal));

        updateTotals();
    }

    function setEditing(row, editing) {
        row.classList.toggle('is-editing', editing);
        row.querySelectorAll('.pending-row-editor').forEach((element) => {
            element.hidden = !editing;
        });
        const nameDisplay = row.querySelector('.pending-product-name');
        if (nameDisplay) nameDisplay.hidden = editing;
        const orderDisplay = row.querySelector('.pending-order-display');
        if (orderDisplay) orderDisplay.hidden = editing;
        const editBtn = row.querySelector('.pending-row-edit');
        if (editBtn) editBtn.hidden = editing;
        const saveBtn = row.querySelector('.pending-row-save');
        if (saveBtn) saveBtn.hidden = !editing;
        const cancelBtn = row.querySelector('.pending-row-cancel');
        if (cancelBtn) cancelBtn.hidden = !editing;
    }

    function applySelectedProduct(row, opt) {
        const prodIdInput = row.querySelector('[name="product_id"]');
        if (opt && opt.value) {
            if (prodIdInput) prodIdInput.value = opt.value;
            const price = opt.getAttribute('data-price') || (opt.dataset && opt.dataset.price) || '0';
            const cat = opt.getAttribute('data-category') || (opt.dataset && opt.dataset.category) || '-';
            const ctn = opt.getAttribute('data-ctn') || (opt.dataset && opt.dataset.ctn) || '-';
            const profitPct = opt.getAttribute('data-profit-pct') || (opt.dataset && opt.dataset.profitPct) || '0';
            const isDairy = opt.getAttribute('data-is-dairy') || (opt.dataset && opt.dataset.isDairy) || '0';
            row.dataset.ctn = ctn;
            row.dataset.unit = opt.getAttribute('data-unit') || (opt.dataset && opt.dataset.unit) || 'PCS';
            row.dataset.price = price;
            row.dataset.profitPct = profitPct;
            row.dataset.isDairy = isDairy;
            row.setAttribute('data-profit-pct', profitPct);
            row.setAttribute('data-is-dairy', isDairy);
            const nameEl = row.querySelector('.pending-product-name');
            if (nameEl) nameEl.innerHTML = `<strong>${opt.textContent}</strong>`;
            const catCell = row.querySelector('.pending-category-cell');
            if (catCell) catCell.textContent = cat;
            const ctnCell = row.querySelector('.pending-ctn-cell');
            if (ctnCell) ctnCell.textContent = ctn;
            const priceCell = row.querySelector('.pending-price-cell');
            if (priceCell) priceCell.textContent = formatMoney(price);
        } else {
            if (prodIdInput) prodIdInput.value = '';
            row.dataset.price = '0';
            row.dataset.profitPct = '0';
            row.dataset.isDairy = '0';
            row.setAttribute('data-profit-pct', '0');
            row.setAttribute('data-is-dairy', '0');
            const catCell = row.querySelector('.pending-category-cell');
            if (catCell) catCell.textContent = '-';
            const ctnCell = row.querySelector('.pending-ctn-cell');
            if (ctnCell) ctnCell.textContent = '-';
            const priceCell = row.querySelector('.pending-price-cell');
            if (priceCell) priceCell.textContent = '0.00';
            const profitCell = row.querySelector('.pending-profit-cell');
            if (profitCell) profitCell.textContent = '+৳ 0.00';
        }
        updateRow(row);
    }

    function setupCodeMatching(row) {
        const prodSelect = row.querySelector('.pending-product-select');
        const codeInput = row.querySelector('.pending-code-input');
        if (!prodSelect || !codeInput) return;

        const syncCodeFromSelect = () => {
            const opt = prodSelect.selectedOptions ? prodSelect.selectedOptions[0] : (prodSelect.options[prodSelect.selectedIndex] || null);
            let code = (opt && (opt.getAttribute('data-code') || (opt.dataset && opt.dataset.code))) ? (opt.getAttribute('data-code') || opt.dataset.code) : '';
            if (!code && opt && opt.textContent) {
                const m = opt.textContent.match(/^\[\s*([A-Za-z0-9_-]+)\s*\]/);
                if (m) code = m[1];
            }
            codeInput.value = (code || '').trim();
            if (code) {
                codeInput.classList.add('code-matched');
                codeInput.classList.remove('code-unmatched');
            } else {
                codeInput.classList.remove('code-matched', 'code-unmatched');
            }
        };

        const resolveCodeMatch = () => {
            const raw = (codeInput.value || '').trim();
            const typed = raw.toLowerCase();
            if (!typed) {
                if (prodSelect.value) {
                    prodSelect.value = '';
                    prodSelect.selectedIndex = 0;
                    applySelectedProduct(row, null);
                }
                codeInput.classList.remove('code-matched', 'code-unmatched');
                return;
            }
            const options = Array.from(prodSelect.options);
            // 1. Exact string match on data-code attribute
            let match = options.find((o) => {
                const c = (o.getAttribute('data-code') || (o.dataset && o.dataset.code) || '').trim().toLowerCase();
                return c && c === typed;
            });
            // 2. Numeric match (handles '0121' vs '121')
            if (!match && !isNaN(typed) && typed !== '') {
                const numTyped = parseInt(typed, 10);
                match = options.find((o) => {
                    const c = (o.getAttribute('data-code') || (o.dataset && o.dataset.code) || '').trim();
                    return c && !isNaN(c) && parseInt(c, 10) === numTyped;
                });
            }
            // 3. Match brackets in option text e.g. [121]
            if (!match) {
                match = options.find((o) => {
                    const text = (o.textContent || '').trim().toLowerCase();
                    return text.startsWith('[' + typed + ']') || text.startsWith('[' + typed + ' ');
                });
            }
            // 4. Regex match on bracketed number in text
            if (!match && !isNaN(typed) && typed !== '') {
                const numTyped = parseInt(typed, 10);
                match = options.find((o) => {
                    const text = (o.textContent || '').trim();
                    const m = text.match(/^\[\s*0*(\d+)\s*\]/);
                    return m && parseInt(m[1], 10) === numTyped;
                });
            }

            if (match && match.value) {
                if (prodSelect.value !== match.value) {
                    match.selected = true;
                    prodSelect.value = match.value;
                    prodSelect.selectedIndex = match.index;
                }
                const prodIdInput = row.querySelector('[name="product_id"]');
                if (prodIdInput) prodIdInput.value = match.value;
                applySelectedProduct(row, match);
                codeInput.classList.add('code-matched');
                codeInput.classList.remove('code-unmatched');
            } else {
                codeInput.classList.remove('code-matched');
                if (typed.length >= 3) {
                    codeInput.classList.add('code-unmatched');
                } else {
                    codeInput.classList.remove('code-unmatched');
                }
            }
        };

        prodSelect.addEventListener('change', () => {
            syncCodeFromSelect();
            const opt = prodSelect.selectedOptions ? prodSelect.selectedOptions[0] : (prodSelect.options[prodSelect.selectedIndex] || null);
            applySelectedProduct(row, opt);
        });

        codeInput.addEventListener('input', resolveCodeMatch);
        codeInput.addEventListener('keyup', resolveCodeMatch);
        codeInput.addEventListener('change', resolveCodeMatch);
        codeInput.addEventListener('blur', resolveCodeMatch);

        codeInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                resolveCodeMatch();
                const orderEditor = row.querySelector('.pending-order-editor');
                if (orderEditor && row.classList.contains('is-editing')) {
                    orderEditor.focus();
                    orderEditor.select();
                } else {
                    const returnInput = row.querySelector('.pending-return');
                    if (returnInput) {
                        returnInput.focus();
                        returnInput.select();
                    }
                }
            }
        });

        const orderEditor = row.querySelector('.pending-order-editor');
        if (orderEditor) {
            orderEditor.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    const returnInput = row.querySelector('.pending-return');
                    if (returnInput) {
                        returnInput.focus();
                        returnInput.select();
                    }
                }
            });
        }

        syncCodeFromSelect();
    }

    function commitRow(row) {
        const prodSelect = row.querySelector('.pending-product-select');
        const prodIdHidden = row.querySelector('[name="product_id"]');
        let opt = prodSelect?.selectedOptions ? prodSelect.selectedOptions[0] : null;
        if ((!opt || !opt.value) && prodIdHidden && prodIdHidden.value && prodSelect) {
            prodSelect.value = prodIdHidden.value;
            opt = prodSelect.selectedOptions ? prodSelect.selectedOptions[0] : null;
        }
        if (!opt?.value) {
            prodSelect?.focus();
            return false;
        }
        const orderEditor = row.querySelector('.pending-order-editor');
        const orderHidden = row.querySelector('[name="order_quantity"]');
        const order = parseNonNegative(orderEditor ? orderEditor.value : orderHidden?.value);
        if (orderHidden) orderHidden.value = order;
        if (prodIdHidden) prodIdHidden.value = opt.value;

        applySelectedProduct(row, opt);
        const orderDisplay = row.querySelector('.pending-order-display');
        if (orderDisplay) orderDisplay.textContent = Number.isInteger(order) ? order : formatMoney(order);

        setEditing(row, false);
        updateRow(row);
        return true;
    }

    function cancelEdit(row) {
        if (!row.querySelector('[name="item_id"]')?.value) {
            row.remove();
            updateTotals();
            return;
        }
        const select = row.querySelector('.pending-product-select');
        if (select) {
            select.value = row.querySelector('[name="product_id"]')?.value || '';
            const opt = select.selectedOptions ? select.selectedOptions[0] : null;
            applySelectedProduct(row, opt);
        }
        setEditing(row, false);
    }

    function bindRow(row) {
        if (!row || row.getAttribute('data-bound') === 'true') return;
        row.setAttribute('data-bound', 'true');

        row.querySelectorAll('.pending-return, .pending-damage, .pending-free-product, [name="line_discount"], .pending-order-editor').forEach((input) => {
            ['input', 'change', 'keyup'].forEach((evt) => {
                input.addEventListener(evt, () => {
                    const orderEditor = row.querySelector('.pending-order-editor');
                    const orderHidden = row.querySelector('[name="order_quantity"]');
                    if (orderEditor && orderHidden && row.classList.contains('is-editing')) {
                        orderHidden.value = orderEditor.value;
                    }
                    updateRow(row);
                });
            });
        });

        setupCodeMatching(row);

        const editBtn = row.querySelector('.pending-row-edit');
        if (editBtn) {
            editBtn.addEventListener('click', () => {
                const prodId = row.querySelector('[name="product_id"]')?.value;
                const select = row.querySelector('.pending-product-select');
                if (select && prodId) {
                    select.value = prodId;
                    const opt = select.selectedOptions ? select.selectedOptions[0] : null;
                    const codeIn = row.querySelector('.pending-code-input');
                    if (codeIn && opt) {
                        codeIn.value = opt.getAttribute('data-code') || (opt.dataset && opt.dataset.code) || '';
                        codeIn.classList.toggle('code-matched', Boolean(codeIn.value));
                    }
                }
                const orderVal = row.querySelector('[name="order_quantity"]')?.value || '0';
                const orderEdit = row.querySelector('.pending-order-editor');
                if (orderEdit) orderEdit.value = orderVal;

                setEditing(row, true);
                const codeIn = row.querySelector('.pending-code-input');
                if (codeIn) {
                    codeIn.focus();
                    codeIn.select();
                } else if (select) {
                    select.focus();
                }
            });
        }

        const saveBtn = row.querySelector('.pending-row-save');
        if (saveBtn) {
            saveBtn.addEventListener('click', () => {
                commitRow(row);
            });
        }

        const cancelBtn = row.querySelector('.pending-row-cancel');
        if (cancelBtn) {
            cancelBtn.addEventListener('click', () => cancelEdit(row));
        }

        const removeBtn = row.querySelector('.remove-pending-row');
        if (removeBtn) {
            removeBtn.addEventListener('click', () => {
                row.remove();
                updateTotals();
            });
        }

        updateRow(row);
    }

    function addRow() {
        if (!rowTemplate) return;
        const row = rowTemplate.content.firstElementChild.cloneNode(true);
        const select = row.querySelector('.pending-product-select');
        if (select && select.options.length <= 1 && productOptions) {
            select.innerHTML = '<option value="">Select product</option>' + productOptions.innerHTML;
        }
        rowsContainer.appendChild(row);
        bindRow(row);
        setEditing(row, true);
        const codeInput = row.querySelector('.pending-code-input');
        if (codeInput) {
            codeInput.focus();
        } else if (select) {
            select.focus();
        }
    }

    // Container-level delegation ensures real-time updates for any quantity or product change
    ['input', 'change', 'keyup', 'paste'].forEach((evtType) => {
        rowsContainer.addEventListener(evtType, (e) => {
            const row = e.target.closest('.pending-sales-row');
            if (row) {
                const orderEditor = row.querySelector('.pending-order-editor');
                const orderHidden = row.querySelector('[name="order_quantity"]');
                if (orderEditor && orderHidden && row.classList.contains('is-editing')) {
                    orderHidden.value = orderEditor.value;
                }
                updateRow(row);
            }
        });
    });

    rows().forEach((row) => {
        bindRow(row);
        setEditing(row, false);
        updateRow(row);
    });
    updateTotals();

    if (addButton) {
        addButton.addEventListener('click', addRow);
    }

    form.addEventListener('submit', (event) => {
        for (const row of rows()) {
            if (row.classList.contains('is-editing')) {
                const select = row.querySelector('.pending-product-select');
                const prodIdInput = row.querySelector('[name="product_id"]');
                const prodId = (select && select.value) || (prodIdInput && prodIdInput.value);
                const orderEditor = row.querySelector('.pending-order-editor');
                const orderVal = parseNonNegative(orderEditor ? orderEditor.value : row.querySelector('[name="order_quantity"]')?.value);
                const returnVal = parseNonNegative(row.querySelector('.pending-return')?.value);
                const damageVal = parseNonNegative(row.querySelector('.pending-damage')?.value);
                const freeVal = parseNonNegative(row.querySelector('.pending-free-product')?.value);
                const hasQuantities = (orderVal > 0 || returnVal > 0 || damageVal > 0 || freeVal > 0);

                if (prodId) {
                    if (select && !select.value) {
                        select.value = prodId;
                    }
                    commitRow(row);
                } else if (!hasQuantities) {
                    // Empty unused row, remove so backend validation passes
                    row.remove();
                } else {
                    event.preventDefault();
                    const codeIn = row.querySelector('.pending-code-input');
                    if (codeIn) {
                        codeIn.focus();
                        codeIn.select();
                    } else if (select) {
                        select.focus();
                    }
                    alert('Please select a product for the new row or clear its quantities.');
                    return;
                }
            }
        }
    });

    document.querySelectorAll('.pending-payment').forEach((input) => {
        input.addEventListener('input', updateTotals);
        input.addEventListener('change', updateTotals);
    });

    const cashInput = document.querySelector('[name="cash"]');
    const currencyInputs = [...document.querySelectorAll('[data-currency-count]')];
    const updateCash = () => {
        let total = 0;
        currencyInputs.forEach((input) => {
            const amount = parseNonNegative(input.dataset.denomination) * parseNonNegative(input.value);
            total += amount;
            const cell = document.querySelector(`.currency-amount[data-denomination="${input.dataset.denomination}"]`);
            if (cell) cell.textContent = formatMoney(amount);
        });
        const totalCell = document.getElementById('currency-count-total');
        if (totalCell) totalCell.textContent = formatMoney(total);
        if (cashInput) cashInput.value = formatMoney(total);
        updateTotals();
    };
    if (cashInput && currencyInputs.length) {
        cashInput.readOnly = true;
        currencyInputs.forEach((input) => {
            input.addEventListener('input', updateCash);
            input.addEventListener('change', updateCash);
        });
        updateCash();
    }
})();
