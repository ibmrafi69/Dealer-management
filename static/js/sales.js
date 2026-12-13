(() => {
    const finalSaveButton = document.querySelector('.save-button');
    if (finalSaveButton) {
        finalSaveButton.name = 'save_action';
        finalSaveButton.value = 'finalize';
        finalSaveButton.textContent = 'Final Save';
    }
    const dateInput = document.querySelector('#sales-date');
    const invoicePreview = document.querySelector('#invoice-number-preview');
    const routeInput = document.querySelector('#route-name');
    const routeDayInput = document.querySelector('#route-day');
    const pendingHeaderLink = document.querySelector('#header-pending-link');
    const finalizedHeaderLink = document.querySelector('#header-finalized-link');
    const dayInvoicesPanel = document.querySelector('#day-invoices-panel');
    const dayInvoicesList = document.querySelector('#day-invoices-list');
    const invoicesDateDisplay = document.querySelector('#invoices-date-display');
    const invoicesDayDisplay = document.querySelector('#invoices-day-display');
    const badgePendingCount = document.querySelector('#badge-pending-count');
    const badgeFinalizedCount = document.querySelector('#badge-finalized-count');

    const weekdays = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

    const renderInvoicesForDay = (data) => {
        if (!dayInvoicesPanel || !dayInvoicesList) return;
        if (invoicesDateDisplay) invoicesDateDisplay.textContent = data.date_display || (dateInput ? dateInput.value : '');
        if (invoicesDayDisplay) invoicesDayDisplay.textContent = data.weekday || (routeDayInput ? routeDayInput.value : '');

        if (pendingHeaderLink) {
            pendingHeaderLink.href = `/daily-sales/pending/?date=${encodeURIComponent(data.date_iso || dateInput.value)}`;
            pendingHeaderLink.textContent = data.pending_count ? `Pending (${data.pending_count})` : 'Pending';
        }
        if (finalizedHeaderLink) {
            finalizedHeaderLink.href = `/sales/summary/${encodeURIComponent(data.date_iso || dateInput.value)}/`;
            finalizedHeaderLink.textContent = data.finalized_count ? `Finalized Invoices (${data.finalized_count})` : 'Finalized Invoices';
        }

        if (badgePendingCount) {
            badgePendingCount.textContent = `${data.pending_count} Pending`;
            badgePendingCount.style.display = data.pending_count ? 'inline-flex' : 'none';
        }
        if (badgeFinalizedCount) {
            badgeFinalizedCount.textContent = `${data.finalized_count} Finalized`;
            badgeFinalizedCount.style.display = data.finalized_count ? 'inline-flex' : 'none';
        }

        if (!data.invoices || data.invoices.length === 0) {
            dayInvoicesList.innerHTML = '';
            dayInvoicesPanel.style.display = 'none';
            return;
        }

        dayInvoicesPanel.style.display = 'block';
        dayInvoicesList.innerHTML = data.invoices.map(inv => {
            const isPending = inv.status === 'PENDING';
            const cardBg = isPending ? '#fffdf5' : '#f0fdf4';
            const cardBorder = isPending ? '#fed27a' : '#bbf7d0';
            const statusClass = isPending ? 'pending' : 'active';
            const actionButtons = isPending
                ? `<a href="${inv.edit_url}" class="dark-button" style="padding: 5px 12px; font-size: 12px;">Open &amp; Complete &rarr;</a>`
                : `<a href="${inv.detail_url}" class="outline-button" style="padding: 5px 10px; font-size: 12px;">View Details</a>
                   <a href="${inv.edit_url}" class="outline-button" style="padding: 5px 10px; font-size: 12px;" title="Adjust invoice">Edit</a>
                   <a href="${inv.pdf_url}" class="outline-button" style="padding: 5px 10px; font-size: 12px;" target="_blank">PDF</a>`;

            const shortageVal = Number(inv.shortage || 0);
            const shortageDisplay = (shortageVal > 0.001)
                ? `<span style="font-size: 13px; color: #dc2626;">Shortage: <strong>-৳ ${shortageVal.toFixed(2)}</strong></span>`
                : '';

            return `
                <div class="day-invoice-card" style="display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; background: ${cardBg}; border: 1px solid ${cardBorder}; border-radius: 8px; flex-wrap: wrap; gap: 10px;">
                  <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
                    <span class="invoice-link-badge ${shortageVal > 0.001 ? 'invoice-badge-red' : 'invoice-badge-neutral'}">
                      <strong>${inv.invoice_number}</strong>
                    </span>
                    <span style="font-size: 13px; font-weight: 600; color: #334155;">${inv.route} (${inv.route_day})</span>
                    <span class="status-pill ${statusClass}">${inv.status_display}</span>
                    <span style="font-size: 13px; color: #475569;">Net Sale: <strong>৳ ${Number(inv.net_sale).toFixed(2)}</strong></span>
                    <span style="font-size: 13px; color: #047857;">Profit: <strong>+৳ ${Number(inv.total_profit).toFixed(2)}</strong></span>
                    ${shortageDisplay}
                  </div>
                  <div style="display: flex; gap: 8px; align-items: center;">
                    ${actionButtons}
                  </div>
                </div>
            `;
        }).join('');
    };

    const fetchDayStatus = async () => {
        if (!dateInput || !dateInput.value) return;
        try {
            const previewUrl = dateInput.dataset.previewUrl || '/sales/invoice-preview/';
            const response = await fetch(`${previewUrl}?date=${encodeURIComponent(dateInput.value)}`);
            if (response.ok) {
                const data = await response.json();
                if (invoicePreview && data.invoice_number) {
                    invoicePreview.value = data.invoice_number;
                }
                renderInvoicesForDay(data);
            }
        } catch (e) {
            console.error('Failed to fetch day invoices', e);
        }
    };

    if (dateInput) {
        const updateDay = () => {
            if (!dateInput.value) return;
            const dayName = weekdays[new Date(`${dateInput.value}T00:00:00`).getDay()];
            if (routeDayInput) {
                routeDayInput.value = dayName || '';
            }
        };
        dateInput.addEventListener('change', () => {
            updateDay();
            fetchDayStatus();
        });
        updateDay();
    }

    if (routeInput && routeDayInput) {
        routeInput.addEventListener('change', () => {
            const selectedOpt = routeInput.options[routeInput.selectedIndex];
            const routeWeekday = selectedOpt ? selectedOpt.dataset.weekday : '';
            if (routeWeekday) {
                routeDayInput.value = routeWeekday;
            }
        });
        routeDayInput.addEventListener('change', () => {
            const selectedDay = routeDayInput.value;
            if (selectedDay) {
                for (let i = 0; i < routeInput.options.length; i++) {
                    if (routeInput.options[i].dataset.weekday === selectedDay) {
                        routeInput.selectedIndex = i;
                        break;
                    }
                }
            }
        });
    }

    const rows = document.querySelector('#sales-rows');
    const optionTemplate = document.querySelector('#product-options');
    const addButton = document.querySelector('#add-row');
    if (!rows || !optionTemplate) return;

    const productUnits = Object.fromEntries([...document.querySelectorAll('#product-unit-data [data-product-id]')].map((item) => [item.dataset.productId, item.dataset.unit]));
    const unitForOption = (option) => (option && (option.dataset.unit || productUnits[option.value])) || 'unit';

    const showAvailableStock = (option) => {
        if (!option.dataset.stockLabel) option.dataset.stockLabel = option.textContent;
        option.textContent = `${option.dataset.stockLabel} [${option.dataset.available || 0} ${unitForOption(option)}]`;
    };
    const templateOptions = (optionTemplate.content ? optionTemplate.content : optionTemplate).querySelectorAll('option');
    templateOptions.forEach(showAvailableStock);
    rows.querySelectorAll('option[data-available]').forEach(showAvailableStock);

    // Prepare a pristine row template from the initial server-rendered row
    const firstRow = rows.querySelector('.sales-row');
    const rowTemplate = firstRow ? firstRow.cloneNode(true) : null;
    if (rowTemplate) {
        rowTemplate.classList.remove('active-row', 'active-entry-row');
        rowTemplate.removeAttribute('data-bound');
        rowTemplate.removeAttribute('data-bound-code-input');
        const codeInput = rowTemplate.querySelector('.product-code-input');
        if (codeInput) {
            codeInput.value = '';
            codeInput.className = 'product-code-input';
        }
        const select = rowTemplate.querySelector('.product-select');
        if (select) {
            select.value = '';
            select.selectedIndex = 0;
        }
        rowTemplate.querySelectorAll('input:not(.product-code-input)').forEach((input) => {
            input.value = '0';
        });
        rowTemplate.querySelectorAll('.calc').forEach((cell) => {
            cell.textContent = cell.classList.contains('category-cell') || cell.classList.contains('ctn-cell') || cell.classList.contains('dealer-price') || cell.classList.contains('trade-price') || cell.classList.contains('foc-price') || cell.classList.contains('sale-price') ? '-' : '0.00';
        });
    }

    const cleanNumber = (value) => {
        if (value === null || value === undefined) return 0;
        if (typeof value === 'number') return isNaN(value) ? 0 : value;
        const str = String(value).replace(/[^0-9.-]/g, '');
        const parsed = Number.parseFloat(str);
        return isNaN(parsed) ? 0 : parsed;
    };
    const number = cleanNumber;
    const money = (value) => cleanNumber(value).toFixed(2);

    function updateTotals() {
        const totals = { orderQty: 0, returnQty: 0, returnValue: 0, saleQty: 0, sale: 0, damageQty: 0, damage: 0, freeQty: 0, order: 0 };
        let totalProfit = 0;
        let dairySales = 0;
        let dairyProfit = 0;
        let nondairySales = 0;
        let nondairyProfit = 0;

        rows.querySelectorAll('.sales-row').forEach((row) => {
            totals.orderQty += cleanNumber(row.querySelector('.order')?.value);
            totals.returnQty += cleanNumber(row.querySelector('.returned')?.value);
            totals.returnValue += cleanNumber(row.querySelector('.return-value')?.textContent);
            totals.saleQty += cleanNumber(row.querySelector('.sale-quantity')?.textContent);
            totals.damageQty += cleanNumber(row.querySelector('.damage')?.value);
            totals.damage += cleanNumber(row.querySelector('.damage-value')?.textContent);
            totals.freeQty += cleanNumber(row.querySelector('.free-product')?.value);
            totals.order += cleanNumber(row.querySelector('.order-value')?.textContent);

            const sVal = row.dataset.saleValue !== undefined ? cleanNumber(row.dataset.saleValue) : cleanNumber(row.querySelector('.sale-value-total')?.textContent);
            totals.sale += sVal;

            const pVal = row.dataset.lineProfit !== undefined ? cleanNumber(row.dataset.lineProfit) : cleanNumber(row.querySelector('.line-profit')?.textContent);
            totalProfit += pVal;

            const isDairy = row.dataset.isDairy === '1' || row.getAttribute('data-is-dairy') === '1';
            if (isDairy) {
                dairySales += sVal;
                dairyProfit += pVal;
            } else {
                nondairySales += sVal;
                nondairyProfit += pVal;
            }
        });
        const mappings = { 'total-order-qty': totals.orderQty, 'total-return-qty': totals.returnQty, 'total-return-value': totals.returnValue, 'total-sale-qty': totals.saleQty, 'total-sale': totals.sale, 'total-damage-qty': totals.damageQty, 'total-damage': totals.damage, 'total-free-qty': totals.freeQty, 'total-order': totals.order };
        Object.entries(mappings).forEach(([id, value]) => {
            const el = document.getElementById(id);
            if (el) el.textContent = money(value);
        });
        const totalProfitEl = document.getElementById('total-profit');
        if (totalProfitEl) totalProfitEl.textContent = money(totalProfit);

        const summaryDairySales = document.getElementById('summary-dairy-sales');
        if (summaryDairySales) summaryDairySales.textContent = '৳ ' + money(dairySales);
        const summaryDairyProfit = document.getElementById('summary-dairy-profit');
        if (summaryDairyProfit) summaryDairyProfit.textContent = (dairyProfit >= 0 ? '+৳ ' : '-৳ ') + money(Math.abs(dairyProfit));

        const summaryNondairySales = document.getElementById('summary-nondairy-sales');
        if (summaryNondairySales) summaryNondairySales.textContent = '৳ ' + money(nondairySales);
        const summaryNondairyProfit = document.getElementById('summary-nondairy-profit');
        if (summaryNondairyProfit) summaryNondairyProfit.textContent = (nondairyProfit >= 0 ? '+৳ ' : '-৳ ') + money(Math.abs(nondairyProfit));

        const summaryOverallSales = document.getElementById('summary-overall-sales');
        if (summaryOverallSales) summaryOverallSales.textContent = '৳ ' + money(totals.sale);
        const summaryOverallProfit = document.getElementById('summary-overall-profit');
        if (summaryOverallProfit) summaryOverallProfit.textContent = (totalProfit >= 0 ? '+৳ ' : '-৳ ') + money(Math.abs(totalProfit));

        const expenses = cleanNumber(document.querySelector('[name="expenses"]')?.value);
        const summaryProfitExpenses = document.getElementById('summary-profit-expenses');
        if (summaryProfitExpenses) {
            summaryProfitExpenses.textContent = '-৳ ' + money(expenses);
        }
        const finalProfit = totalProfit - expenses;
        const summaryFinalProfit = document.getElementById('summary-final-profit');
        if (summaryFinalProfit) {
            if (finalProfit >= 0) {
                summaryFinalProfit.textContent = '+৳ ' + money(finalProfit);
                summaryFinalProfit.style.color = '#047857';
            } else {
                summaryFinalProfit.textContent = '-৳ ' + money(Math.abs(finalProfit));
                summaryFinalProfit.style.color = '#be123c';
            }
        }

        const summaryDairyRate = document.getElementById('summary-dairy-rate');
        if (summaryDairyRate) summaryDairyRate.textContent = '2.5%';

        const summaryNondairyRate = document.getElementById('summary-nondairy-rate');
        if (summaryNondairyRate) {
            if (nondairySales > 0.001) {
                summaryNondairyRate.textContent = ((nondairyProfit / nondairySales) * 100).toFixed(1) + '%';
            } else {
                const bodyGroup = (document.body.dataset.group || '').toLowerCase();
                summaryNondairyRate.textContent = bodyGroup.includes('gold') ? '6.0%' : '5.0%';
            }
        }

        const grossSale = totals.sale;
        const payment = (name) => cleanNumber(document.querySelector(`[name="${name}"]`)?.value);
        const discount = payment('payment_discount');
        const netSale = grossSale - discount;
        const grandTotalEl = document.getElementById('grand-total');
        if (grandTotalEl) grandTotalEl.textContent = money(netSale);
        const shortage = netSale - payment('cash') - payment('expenses') - payment('credit') - payment('others');
        const shortageEl = document.getElementById('shortage');
        if (shortageEl) {
            const shortageWrap = shortageEl.closest('.recon-output');
            const labelSpan = shortageWrap ? shortageWrap.querySelector('span') : null;
            if (shortageWrap) {
                shortageWrap.classList.remove('warning', 'shortage-danger', 'shortage-surplus');
            }
            if (shortage > 0.001) {
                shortageEl.textContent = money(shortage);
                if (labelSpan) labelSpan.textContent = 'Shortage';
                if (shortageWrap) shortageWrap.classList.add('shortage-danger');
            } else if (shortage < -0.001) {
                const surplusAmount = Math.abs(shortage);
                shortageEl.textContent = '+' + money(surplusAmount);
                if (labelSpan) labelSpan.textContent = 'Surplus Cash';
                if (shortageWrap) shortageWrap.classList.add('shortage-surplus');
            } else {
                shortageEl.textContent = '0.00';
                if (labelSpan) labelSpan.textContent = 'Balanced / Reconciled';
                if (shortageWrap) shortageWrap.classList.add('warning');
            }
        }
    }

    function updateRow(row) {
        if (!row) return;
        const select = row.querySelector('.product-select');
        const option = select ? (select.selectedOptions ? select.selectedOptions[0] : (select.options[select.selectedIndex] || null)) : null;
        const hasProduct = Boolean(option && option.value);
        const ctn = hasProduct ? (cleanNumber(option.getAttribute('data-ctn') || option.dataset?.ctn) || 1) : 1;
        const unit = hasProduct ? unitForOption(option) : '-';
        const available = hasProduct ? cleanNumber(option.getAttribute('data-available') || option.dataset?.available) : 0;
        const dealer = hasProduct ? cleanNumber(option.getAttribute('data-dealer') || option.dataset?.dealer) : 0;
        const trade = hasProduct ? cleanNumber(option.getAttribute('data-trade') || option.dataset?.trade) : 0;
        const rawSale = hasProduct ? cleanNumber(option.getAttribute('data-sale') || option.dataset?.sale) : 0;
        const sale = (rawSale > 0) ? rawSale : ((trade > 0) ? trade : dealer);
        const piecePrice = unit.toUpperCase() === 'CTN' ? sale / (ctn || 1) : sale;
        const catCell = row.querySelector('.category-cell');
        if (catCell) catCell.textContent = hasProduct ? (option.getAttribute('data-category') || option.dataset?.category || '-') : '-';
        const ctnCell = row.querySelector('.ctn-cell');
        if (ctnCell) ctnCell.textContent = hasProduct ? ctn : '-';
        const selectedUnit = document.querySelector('#selected-product-unit');
        if (selectedUnit) selectedUnit.textContent = unit;
        const dealerCell = row.querySelector('.dealer-price');
        if (dealerCell) dealerCell.textContent = (hasProduct && dealer > 0) ? money(dealer) : (hasProduct ? '0.00' : '-');
        const saleCell = row.querySelector('.sale-price');
        if (saleCell) saleCell.textContent = (hasProduct && sale > 0) ? money(sale) : (hasProduct && dealer > 0 ? money(dealer) : '-');
        const isCtn = unit.toUpperCase() === 'CTN';
        const order = cleanNumber(row.querySelector('.order')?.value);
        const returned = cleanNumber(row.querySelector('.returned')?.value);
        const damage = cleanNumber(row.querySelector('.damage')?.value);
        const free = cleanNumber(row.querySelector('.free-product')?.value);
        const damageInCtn = isCtn ? damage / (ctn || 1) : damage;
        const saleQuantity = order - returned - damageInCtn;
        // Total stock leaving godown = order (in pieces) + free product (in pieces)
        const orderPieces = isCtn ? (order * (ctn || 1)) : order;
        const totalPiecesNeeded = orderPieces + free;
        row.classList.toggle('stock-short', hasProduct && totalPiecesNeeded > available);
        const saleQtyCell = row.querySelector('.sale-quantity');
        if (saleQtyCell) saleQtyCell.textContent = money(saleQuantity);
        const damageValue = damage * piecePrice;
        const orderValue = order * sale;
        const returnValue = returned * sale;
        const saleValueTotal = isCtn ? (orderValue - returnValue - damageValue) : (saleQuantity * sale);

        const catName = hasProduct ? String(option.getAttribute('data-category') || option.dataset?.category || '').toLowerCase() : '';
        const isDairy = hasProduct && (
            option.getAttribute('data-is-dairy') === '1' ||
            (option.dataset && option.dataset.isDairy === '1') ||
            catName.includes('dairy')
        );

        let profitPct = hasProduct ? cleanNumber(option.getAttribute('data-profit-pct') || (option.dataset && option.dataset.profitPct)) : 0;
        if (hasProduct && (!profitPct || profitPct <= 0)) {
            if (isDairy) {
                profitPct = 2.5;
            } else {
                const bodyGroup = (document.body.dataset.group || '').toLowerCase();
                if (bodyGroup.includes('gold')) {
                    profitPct = 6.0;
                } else if (bodyGroup.includes('bd')) {
                    profitPct = (catName.includes('chip') || catName.includes('crack')) ? 5.0 : 6.0;
                } else {
                    profitPct = 5.0;
                }
            }
        }

        const lineProfit = saleValueTotal * (profitPct / 100);
        const dmgValCell = row.querySelector('.damage-value');
        if (dmgValCell) dmgValCell.textContent = money(damageValue);
        const freeValCell = row.querySelector('.free-product-value');
        if (freeValCell) freeValCell.textContent = '0.00';
        const orderValCell = row.querySelector('.order-value');
        if (orderValCell) orderValCell.textContent = money(orderValue);
        const retValCell = row.querySelector('.return-value');
        if (retValCell) retValCell.textContent = money(returnValue);
        const saleValCell = row.querySelector('.sale-value-total');
        if (saleValCell) saleValCell.textContent = money(saleValueTotal);
        const profitCell = row.querySelector('.line-profit');
        if (profitCell) {
            profitCell.textContent = money(lineProfit);
        }
        row.dataset.isDairy = isDairy ? '1' : '0';
        row.dataset.profitPct = String(profitPct);
        row.dataset.lineProfit = String(lineProfit);
        row.dataset.saleValue = String(saleValueTotal);
        row.setAttribute('data-is-dairy', isDairy ? '1' : '0');
        row.setAttribute('data-profit-pct', String(profitPct));
        row.setAttribute('data-line-profit', String(lineProfit));
        row.setAttribute('data-sale-value', String(saleValueTotal));
        updateTotals();
    }

    function bindRow(row) {
        if (!row || row.getAttribute('data-bound') === 'true') {
            return;
        }
        row.setAttribute('data-bound', 'true');

        const prodSelect = row.querySelector('.product-select');
        const codeInput = row.querySelector('.product-code-input');

        if (prodSelect && codeInput) {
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
                        updateRow(row);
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
                    match.selected = true;
                    prodSelect.value = match.value;
                    prodSelect.selectedIndex = match.index;
                    codeInput.classList.add('code-matched');
                    codeInput.classList.remove('code-unmatched');
                    updateRow(row);
                } else {
                    codeInput.classList.remove('code-matched');
                    if (typed.length >= 3) {
                        codeInput.classList.add('code-unmatched');
                    }
                }
            };

            ['change', 'input'].forEach((evt) => {
                prodSelect.addEventListener(evt, () => {
                    syncCodeFromSelect();
                    updateRow(row);
                });
            });

            codeInput.addEventListener('input', resolveCodeMatch);
            codeInput.addEventListener('keyup', resolveCodeMatch);
            codeInput.addEventListener('change', resolveCodeMatch);
            codeInput.addEventListener('blur', resolveCodeMatch);

            codeInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    resolveCodeMatch();
                    const orderInput = row.querySelector('.order');
                    if (orderInput) {
                        orderInput.focus();
                        orderInput.select();
                    }
                }
            });

            syncCodeFromSelect();
        } else if (prodSelect) {
            prodSelect.addEventListener('change', () => updateRow(row));
        }

        row.querySelectorAll('input:not(.product-code-input)').forEach((input) => {
            ['input', 'change', 'keyup', 'paste'].forEach((evt) => {
                input.addEventListener(evt, () => updateRow(row));
            });
        });
        const removeBtn = row.querySelector('.remove-row');
        if (removeBtn) {
            removeBtn.addEventListener('click', () => {
                if (rows.children.length > 1) {
                    row.remove();
                    updateTotals();
                }
            });
        }
        updateRow(row);
    }

    if (addButton) {
        addButton.addEventListener('click', () => {
            let row = null;
            if (rowTemplate) {
                row = rowTemplate.cloneNode(true);
            } else {
                row = rows.querySelector('.sales-row').cloneNode(true);
            }
            row.classList.remove('active-row', 'active-entry-row');
            const cInput = row.querySelector('.product-code-input');
            if (cInput) {
                cInput.value = '';
                cInput.className = 'product-code-input';
            }
            const pSelect = row.querySelector('.product-select');
            if (pSelect) {
                pSelect.value = '';
                pSelect.selectedIndex = 0;
            }
            row.querySelectorAll('input:not(.product-code-input)').forEach((input) => { input.value = '0'; });
            row.querySelectorAll('.calc').forEach((cell) => {
                cell.textContent = cell.classList.contains('category-cell') || cell.classList.contains('ctn-cell') || cell.classList.contains('dealer-price') || cell.classList.contains('trade-price') || cell.classList.contains('foc-price') || cell.classList.contains('sale-price') ? '-' : '0.00';
            });
            row.removeAttribute('data-bound');
            row.removeAttribute('data-bound-code-input');
            rows.appendChild(row);
            bindRow(row);
            const newCodeInput = row.querySelector('.product-code-input');
            if (newCodeInput) {
                newCodeInput.focus();
            } else {
                const newSelect = row.querySelector('.product-select');
                if (newSelect) {
                    newSelect.focus();
                }
            }
        });
    }

    // Event delegation on rows container ensures ANY input or code input updates profit instantly
    ['input', 'change', 'keyup', 'paste'].forEach((evtType) => {
        rows.addEventListener(evtType, (e) => {
            const row = e.target.closest('.sales-row');
            if (row) {
                if (e.target && e.target.classList.contains('product-code-input') && row.getAttribute('data-bound') !== 'true') {
                    bindRow(row);
                }
                updateRow(row);
            }
        });
    });

    const setActiveRow = (row) => {
        rows.querySelectorAll('.sales-row.active-row, .sales-row.active-entry-row').forEach((r) => {
            if (r !== row) r.classList.remove('active-row', 'active-entry-row');
        });
        if (row) {
            row.classList.add('active-row', 'active-entry-row');
        }
    };

    rows.addEventListener('focusin', (e) => {
        const row = e.target.closest && e.target.closest('.sales-row');
        if (row) {
            setActiveRow(row);
        }
    });
    rows.addEventListener('focusout', (e) => {
        const row = e.target.closest && e.target.closest('.sales-row');
        if (row && !row.contains(e.relatedTarget)) {
            row.classList.remove('active-row', 'active-entry-row');
        }
    });
    rows.addEventListener('click', (e) => {
        const row = e.target.closest && e.target.closest('.sales-row');
        if (row) {
            setActiveRow(row);
        }
        const editableCell = e.target.closest && e.target.closest('td.col-editable');
        if (editableCell && e.target.tagName !== 'INPUT') {
            const input = editableCell.querySelector('input');
            if (input) input.focus();
        }
    });
    document.addEventListener('click', (e) => {
        if (!e.target.closest('#sales-rows') && !e.target.closest('#add-row')) {
            rows.querySelectorAll('.sales-row.active-row, .sales-row.active-entry-row').forEach((r) => {
                r.classList.remove('active-row', 'active-entry-row');
            });
        }
    });

    document.querySelectorAll('.recon-input').forEach((input) => {
        ['input', 'change', 'keyup', 'paste'].forEach((evt) => {
            input.addEventListener(evt, updateTotals);
        });
    });
    rows.querySelectorAll('.sales-row').forEach((row) => {
        bindRow(row);
        updateRow(row);
    });
    updateTotals();
})();
/*
    const cashInput = document.querySelector('[name="cash"]');
    const currencyCountInputs = document.querySelectorAll('[data-currency-count]');

    function updateCashFromCurrencyCount() {
        if (!cashInput || !currencyCountInputs.length) return;
        let total = 0;
        currencyCountInputs.forEach((input) => {
            const denomination = number(input.dataset.denomination);
            const count = number(input.value);
            const amount = denomination * count;
            total += amount;
            const amountCell = document.querySelector(`.currency-amount[data-denomination="${input.dataset.denomination}"]`);
            if (amountCell) amountCell.textContent = money(amount);
        });
        const totalElement = document.querySelector('#currency-count-total');
        if (totalElement) totalElement.textContent = money(total);
        cashInput.value = money(total);
    }
        updateCashFromCurrencyCount();
    currencyCountInputs.forEach((input) => input.addEventListener('input', updateTotals));
*/
(() => { const cashInput = document.querySelector('[name="cash"]'); const inputs = [...document.querySelectorAll('[data-currency-count]')]; const activeInput = document.querySelector('[name="currency_count_active"]'); if (!cashInput || !inputs.length) return; const number = (value) => Math.max(Number.parseFloat(value) || 0, 0); const money = (value) => number(value).toFixed(2); const updateCash = () => { let total = 0; inputs.forEach((input) => { const amount = number(input.dataset.denomination) * number(input.value); total += amount; const cell = document.querySelector(`.currency-amount[data-denomination="${input.dataset.denomination}"]`); if (cell) cell.textContent = money(amount); }); const totalCell = document.querySelector('#currency-count-total'); if (totalCell) totalCell.textContent = money(total); cashInput.value = money(total); cashInput.dispatchEvent(new Event('input', { bubbles: true })); }; cashInput.readOnly = true; if (!activeInput || activeInput.value === '1') updateCash(); inputs.forEach((input) => input.addEventListener('input', () => { if (activeInput) activeInput.value = '1'; updateCash(); })); })();
