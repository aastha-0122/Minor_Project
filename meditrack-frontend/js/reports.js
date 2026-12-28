/**
 * MediTrack - Reports & Analytics Module
 * Generates stock summaries, expiry exposure reports, low-stock reports,
 * monthly consumption trends, and CSV/Print export utilities.
 */

let reportBatches = [];
let reportMedicines = [];
let reportTransactions = [];
let reportDisposals = [];
let consumptionChartInstance = null;
let categoryDistributionChart = null;
let forecastChartInstance = null;

async function loadReportsData() {
  try {
    reportMedicines = await api.getMedicines();
    reportBatches = await api.getBatches();
    reportTransactions = await api.getTransactions();
    reportDisposals = await api.getDisposals();

    await populateReportFilters();
    renderReportMetrics();
    renderReportTables();
    renderDisposalRegister();
    initReportCharts();
    initForecastUI();
  } catch (error) {
    console.error("Failed to load reports:", error);
    showToast("Failed to load reporting data.", "danger");
  }
}

function renderDisposalRegister() {
  const tbody = document.getElementById('reportDisposalTableBody');
  if (!tbody) return;
  if (!reportDisposals.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="text-center text-secondary py-4">No disposal events recorded.</td></tr>';
    return;
  }
  tbody.innerHTML = reportDisposals.map(event => `<tr><td>${event.batch_number || ''}</td><td>${event.medicine_name || ''}</td><td>${event.pharmacy_name || ''}</td><td>${Number(event.quantity_at_action || 0)}</td><td>${formatCurrency(event.disposed_value || 0)}</td><td>${event.created_at || ''}<div class="small text-secondary">${event.user_name || 'System'} · ${event.reason || ''}</div></td></tr>`).join('');
}

async function populateReportFilters() {
  const medSelect = document.getElementById('reportMedicineFilter');
  if (medSelect) {
    medSelect.innerHTML = '<option value="All">All Medicines</option>' +
      reportMedicines.map(m => `<option value="${m.id}">${m.name}</option>`).join('');
  }
  const pharmacies = await api.getPharmacies(true);
  const forecastMedicine = document.getElementById('forecastMedicine');
  const forecastPharmacy = document.getElementById('forecastPharmacy');
  if (forecastMedicine) forecastMedicine.innerHTML = '<option value="">Select medicine</option>' + reportMedicines.map(m => `<option value="${m.raw_id || String(m.id).replace('MED-','')}">${m.name}</option>`).join('');
  if (forecastPharmacy) forecastPharmacy.innerHTML = '<option value="">All pharmacies</option>' + pharmacies.map(p => `<option value="${p.id}">${p.name} · ${p.city}</option>`).join('');
  const user = auth.getUser();
  if (user?.pharmacy_id && forecastPharmacy) forecastPharmacy.value = String(user.pharmacy_id);
}

async function runDemandForecast() {
  const medicineId = document.getElementById('forecastMedicine')?.value;
  const pharmacyId = document.getElementById('forecastPharmacy')?.value || '';
  const horizon = Number(document.getElementById('forecastHorizon')?.value || 30);
  const message = document.getElementById('forecastMessage');
  const metrics = document.getElementById('forecastMetrics');
  if (!medicineId) { message.className='alert alert-warning'; message.textContent='Select a medicine to forecast demand.'; return; }
  message.className='alert alert-info'; message.textContent='Analyzing dispense history…'; metrics.classList.add('d-none');
  try {
    const result = await api.getForecast(medicineId, pharmacyId, horizon);
    if (!result.forecast_available) {
      message.className='alert alert-warning';
      message.textContent=result.message || 'Historical data is insufficient for a reliable forecast.';
      if (forecastChartInstance) { forecastChartInstance.destroy(); forecastChartInstance=null; }
      return;
    }
    message.className='alert alert-success';
    message.textContent=`Based on ${result.days_with_demand} dispense dates across ${result.history_days} days of history. Confidence intervals are not supported by this model.`;
    metrics.classList.remove('d-none');
    document.getElementById('forecastDemand').textContent=`${result.estimated_demand_units} units / ${result.horizon_days} days`;
    document.getElementById('forecastStock').textContent=`${result.current_eligible_stock} units`;
    document.getElementById('forecastDays').textContent=result.estimated_days_remaining == null ? 'Not projected' : `${result.estimated_days_remaining} days`;
    document.getElementById('forecastStockout').textContent=result.predicted_stockout_date || 'Not projected';
    const ctx=document.getElementById('forecastChart');
    if(forecastChartInstance)forecastChartInstance.destroy();
    forecastChartInstance=new Chart(ctx,{type:'line',data:{labels:result.daily_forecast.map(row=>row.date),datasets:[{label:'Estimated daily demand (units)',data:result.daily_forecast.map(row=>row.demand_units),borderColor:'#0d9488',backgroundColor:'rgba(13,148,136,.12)',fill:true,tension:.25,pointRadius:2}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:true}},scales:{y:{beginAtZero:true,title:{display:true,text:'Units'}}}}});
  } catch(error) { message.className='alert alert-danger'; message.textContent=error.message || 'Could not load forecast.'; }
}

function initForecastUI() {
  const button=document.getElementById('runForecastBtn');
  if(button && !button.dataset.bound){button.dataset.bound='true';button.addEventListener('click',runDemandForecast);}
}

function renderReportMetrics() {
  const totalValuation = reportBatches.reduce((sum, b) => sum + ((Number(b.quantity) || 0) * (Number(b.purchasePrice) || 0)), 0);
  const totalStockUnits = reportBatches.reduce((sum, b) => sum + (Number(b.quantity) || 0), 0);
  
  const expiredStock = reportBatches.filter(b => b.expiryStatus === 'Expired');
  const expiredUnits = expiredStock.reduce((sum, b) => sum + (Number(b.quantity) || 0), 0);
  const expiredLoss = expiredStock.reduce((sum, b) => sum + (b.quantity * b.purchasePrice), 0);

  const nearExpiryStock = reportBatches.filter(b => b.expiryStatus === 'Near Expiry');
  const nearExpiryUnits = nearExpiryStock.reduce((sum, b) => sum + (Number(b.quantity) || 0), 0);

  const lowStockCount = reportMedicines.filter(m => m.status === 'Low Stock' || m.status === 'Out of Stock').length;

  if (document.getElementById('reportTotalValuation')) {
    document.getElementById('reportTotalValuation').textContent = formatCurrency(totalValuation);
  }
  if (document.getElementById('reportTotalUnits')) {
    document.getElementById('reportTotalUnits').textContent = totalStockUnits.toLocaleString() + ' Units';
  }
  if (document.getElementById('reportExpiredLoss')) {
    document.getElementById('reportExpiredLoss').textContent = formatCurrency(expiredLoss);
  }
  if (document.getElementById('reportNearExpiryUnits')) {
    document.getElementById('reportNearExpiryUnits').textContent = `${nearExpiryUnits} Units (${nearExpiryStock.length} batches)`;
  }
  if (document.getElementById('reportLowStockCount')) {
    document.getElementById('reportLowStockCount').textContent = `${lowStockCount} Products`;
  }
}

function renderReportTables() {
  // 1. Expiry Risk Table
  const expiryTbody = document.getElementById('reportExpiryTableBody');
  if (expiryTbody) {
    const criticalBatches = reportBatches.filter(b => b.expiryStatus === 'Expired' || b.expiryStatus === 'Near Expiry');
    if (criticalBatches.length === 0) {
      expiryTbody.innerHTML = `<tr><td colspan="7" class="text-center py-3 text-muted">No expired or near-expiry batches detected.</td></tr>`;
    } else {
      expiryTbody.innerHTML = criticalBatches.map(b => `
        <tr>
          <td><strong class="font-monospace">${b.batchNumber}</strong></td>
          <td>${b.medicineName}</td>
          <td>${b.pharmacy}</td>
          <td>${formatDate(b.expiryDate)}</td>
          <td class="text-center fw-bold">${b.quantity}</td>
          <td><span class="${b.badgeClass}">${b.expiryStatus}</span></td>
          <td class="text-end fw-semibold text-danger">${formatCurrency(b.quantity * b.purchasePrice)}</td>
        </tr>
      `).join('');
    }
  }

  // 2. Low-Stock Summary Table
  const lowStockTbody = document.getElementById('reportLowStockTableBody');
  if (lowStockTbody) {
    const lowStockMeds = reportMedicines.filter(m => m.status === 'Low Stock' || m.status === 'Out of Stock');
    if (lowStockMeds.length === 0) {
      lowStockTbody.innerHTML = `<tr><td colspan="6" class="text-center py-3 text-muted">All medicines are above minimum safety threshold.</td></tr>`;
    } else {
      lowStockTbody.innerHTML = lowStockMeds.map(m => `
        <tr>
          <td><span class="badge bg-slate-100 text-slate-800 font-monospace">${m.id}</span></td>
          <td><strong>${m.name}</strong></td>
          <td>${m.category}</td>
          <td class="text-center fw-bold text-danger">${m.totalStock || 0}</td>
          <td class="text-center text-slate-600">${m.minStock}</td>
          <td>
            <span class="badge ${m.status === 'Out of Stock' ? 'badge-out-of-stock' : 'badge-low-stock'}">
              ${m.status}
            </span>
          </td>
        </tr>
      `).join('');
    }
  }
}

function initReportCharts() {
  const medicineByName = new Map(reportMedicines.map(m => [String(m.name).toLowerCase(), m]));
  const monthKey = (date) => `${date.getFullYear()}-${date.getMonth()}`;
  const now = new Date();
  const previousMonth = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const currentKey = monthKey(now);
  const previousKey = monthKey(previousMonth);
  const categories = [...new Set(reportMedicines.map(m => m.category || 'Uncategorized'))].sort();
  const consumption = { current: Object.fromEntries(categories.map(c => [c, 0])), previous: Object.fromEntries(categories.map(c => [c, 0])) };
  reportTransactions.filter(t => t.type === 'DISPENSE').forEach(t => {
    const medicine = medicineByName.get(String(t.medicine_name || t.medicineName || '').toLowerCase());
    if (!medicine) return;
    const date = new Date(t.created_at || t.date);
    if (Number.isNaN(date.getTime())) return;
    const bucket = monthKey(date) === currentKey ? 'current' : monthKey(date) === previousKey ? 'previous' : null;
    if (bucket) consumption[bucket][medicine.category || 'Uncategorized'] += Math.abs(Number(t.quantity) || 0);
  });

  // Chart 1: Monthly consumption derived from the transaction ledger.
  const ctx1 = document.getElementById('monthlyConsumptionChart');
  if (ctx1) {
    if (consumptionChartInstance) consumptionChartInstance.destroy();
    consumptionChartInstance = new Chart(ctx1, {
      type: 'bar',
      data: {
        labels: categories,
        datasets: [
          {
            label: 'Previous Month (Units)',
            data: categories.map(c => consumption.previous[c]),
            backgroundColor: '#94a3b8',
            borderRadius: 4
          },
          {
            label: 'Current Month (Units)',
            data: categories.map(c => consumption.current[c]),
            backgroundColor: '#0d9488',
            borderRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'top' }
        },
        scales: {
          y: { beginAtZero: true, grid: { color: '#f1f5f9' } },
          x: { grid: { display: false } }
        }
      }
    });
  }

  // Chart 2: Current eligible stock valuation by medicine category.
  const ctx2 = document.getElementById('categoryValuationChart');
  if (ctx2) {
    if (categoryDistributionChart) categoryDistributionChart.destroy();
    categoryDistributionChart = new Chart(ctx2, {
      type: 'pie',
      data: {
        labels: categories,
        datasets: [{
          data: categories.map(category => reportBatches.filter(b => {
            const medicine = medicineByName.get(String(b.medicineName || '').toLowerCase());
            return medicine?.category === category && b.expiryStatus !== 'Expired' && b.status !== 'Quarantined' && b.status !== 'Disposed';
          }).reduce((sum, b) => sum + Math.max(0, Number(b.quantity) || 0) * Math.max(0, Number(b.purchasePrice) || 0), 0)),
          backgroundColor: ['#0d9488', '#0284c7', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899'],
          borderWidth: 1
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'right' }
        }
      }
    });
  }
}

// --------------------------------------------------------------------------
// EXPORT UTILITIES: CSV & PRINT
// --------------------------------------------------------------------------
function exportReportCSV(type = 'stock') {
  let csvContent = "data:text/csv;charset=utf-8,";
  let filename = `MediTrack_${type}_report_${new Date().toISOString().split('T')[0]}.csv`;

  if (type === 'expiry') {
    csvContent += "Batch Number,Medicine Name,Pharmacy,Expiry Date,Days Remaining,Quantity,Purchase Price,Status,Estimated Value Loss\r\n";
    reportBatches.forEach(b => {
      const loss = b.expiryStatus === 'Expired' ? (b.quantity * b.purchasePrice) : 0;
      csvContent += `"${b.batchNumber}","${b.medicineName}","${b.pharmacy}","${b.expiryDate}","${b.daysRemaining}","${b.quantity}","${b.purchasePrice}","${b.expiryStatus}","${loss}"\r\n`;
    });
  } else if (type === 'transactions') {
    csvContent += "Transaction ID,Medicine Name,Batch Number,Type,Quantity,Date,User,Remarks\r\n";
    reportTransactions.forEach(t => {
      csvContent += `"${t.id}","${t.medicineName}","${t.batchNumber}","${t.type}","${t.quantity}","${t.date}","${t.user}","${t.remarks}"\r\n`;
    });
  } else {
    csvContent += "Medicine ID,Medicine Name,Generic Name,Category,Strength,Current Stock,Min Stock,Status\r\n";
    reportMedicines.forEach(m => {
      csvContent += `"${m.id}","${m.name}","${m.genericName}","${m.category}","${m.strength}","${m.totalStock || 0}","${m.minStock}","${m.status}"\r\n`;
    });
  }

  const encodedUri = encodeURI(csvContent);
  const link = document.createElement("a");
  link.setAttribute("href", encodedUri);
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  showToast(`Exported ${filename} successfully.`, "success");
}

function printCurrentReport() {
  window.print();
}

function initReportsUI() {
  document.getElementById('exportStockCsvBtn')?.addEventListener('click', () => exportReportCSV('stock'));
  document.getElementById('exportExpiryCsvBtn')?.addEventListener('click', () => exportReportCSV('expiry'));
  document.getElementById('exportTxnCsvBtn')?.addEventListener('click', () => exportReportCSV('transactions'));
  document.getElementById('printReportBtn')?.addEventListener('click', printCurrentReport);

  document.getElementById('reportDateFilter')?.addEventListener('change', () => {
    showToast("Date filter applied.", "info");
  });
}

document.addEventListener('DOMContentLoaded', () => {
  if (document.getElementById('reportTotalValuation')) {
    initReportsUI();
    loadReportsData();
  }
});
