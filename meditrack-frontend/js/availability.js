/**
 * MediTrack - Public Medicine Availability Module
 * Provides citizen and healthcare network search for nearby medicine availability
 * without exposing internal margins or sensitive supply chain data.
 */

let availabilityResults = [];
let pharmacyMap = null;
let pharmacyMarkers = null;

function escapeAvailability(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}

function initializePharmacyMap() {
  const element = document.getElementById('pharmacyMap');
  if (!element || !window.L) return;
  pharmacyMap = L.map(element).setView([20.5937, 78.9629], 5);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom:19, attribution:'&copy; OpenStreetMap contributors'}).addTo(pharmacyMap);
  pharmacyMarkers = L.featureGroup().addTo(pharmacyMap);
}

function renderPharmacyMap(items) {
  if (!pharmacyMap || !pharmacyMarkers) return;
  pharmacyMarkers.clearLayers();
  items.filter(item => Number.isFinite(Number(item.latitude)) && Number.isFinite(Number(item.longitude))).forEach(item => {
    const marker = L.marker([Number(item.latitude), Number(item.longitude)]);
    const distance = item.distance_km == null ? '' : `<br>${escapeAvailability(item.distance_km)} km away`;
    marker.bindPopup(`<strong>${escapeAvailability(item.pharmacyName)}</strong><br>${escapeAvailability(item.status)} · ${escapeAvailability(item.approxQuantity)}${distance}`);
    marker.addTo(pharmacyMarkers);
  });
  if (pharmacyMarkers.getLayers().length) pharmacyMap.fitBounds(pharmacyMarkers.getBounds().pad(0.15), {maxZoom:13});
  else pharmacyMap.setView([20.5937, 78.9629], 5);
  setTimeout(() => pharmacyMap.invalidateSize(), 80);
}

async function performAvailabilitySearch() {
  const medicineName = document.getElementById('searchMedicineInput')?.value || '';
  const city = document.getElementById('searchCityInput')?.value || '';
  const pincode = document.getElementById('searchPincodeInput')?.value || '';
  const latitudeText = document.getElementById('searchLatitude')?.value || '';
  const longitudeText = document.getElementById('searchLongitude')?.value || '';
  const activeFilterBtn = document.querySelector('.filter-status-btn.active');
  const statusFilter = activeFilterBtn ? activeFilterBtn.getAttribute('data-status') : 'All';

  const resultsContainer = document.getElementById('availabilityResultsContainer');
  const countDisplay = document.getElementById('resultsCountBadge');

  if (resultsContainer) {
    resultsContainer.innerHTML = `
      <div class="col-12 text-center py-5">
        <div class="spinner-border text-teal" role="status"></div>
        <div class="text-slate-500 mt-2">Searching live pharmacy inventories...</div>
      </div>
    `;
  }

  try {
    if ((latitudeText && !longitudeText) || (!latitudeText && longitudeText)) throw new Error('Enter both latitude and longitude, or use the location button.');
    availabilityResults = await api.getAvailability(medicineName, city, pincode, statusFilter, latitudeText ? {latitude:Number(latitudeText),longitude:Number(longitudeText)} : {});
    renderAvailabilityResults(availabilityResults);
    if (countDisplay) {
      countDisplay.textContent = `${availabilityResults.length} Pharmacies Found`;
    }
  } catch (error) {
    console.error("Availability search error:", error);
    showToast("Error searching medicine availability.", "danger");
  }
}

function renderAvailabilityResults(items) {
  const container = document.getElementById('availabilityResultsContainer');
  if (!container) return;
  renderPharmacyMap(items);

  if (items.length === 0) {
    container.innerHTML = `
      <div class="col-12 text-center py-5">
        <div class="card card-custom p-5">
          <i class="bi bi-geo-alt-fill display-4 text-slate-300 d-block mb-3"></i>
          <h5 class="fw-bold text-slate-700">No Pharmacy Matches Found</h5>
          <p class="text-slate-500 max-w-md mx-auto mb-4">
            We couldn't find any pharmacy with this medicine in the specified area. Try broadening your location search or checking alternative brand names.
          </p>
          <div>
            <button class="btn btn-outline-teal" onclick="clearAvailabilityFilters()">
              <i class="bi bi-arrow-counterclockwise me-1"></i>Reset Search
            </button>
          </div>
        </div>
      </div>
    `;
    return;
  }

  container.innerHTML = items.map(item => {
    let statusBadge = '';
    let cardBorder = '';
    if (item.status === 'Available') {
      statusBadge = '<span class="badge badge-valid"><span class="status-dot success"></span>Available</span>';
      cardBorder = 'border-start-success';
    } else if (item.status === 'Limited Stock') {
      statusBadge = '<span class="badge badge-near-expiry"><span class="status-dot warning"></span>Limited Stock</span>';
      cardBorder = 'border-start-warning';
    } else {
      statusBadge = '<span class="badge badge-expired"><span class="status-dot danger"></span>Out of Stock</span>';
      cardBorder = 'border-start-danger';
    }

    return `
      <div class="col-lg-6 col-md-12 mb-4">
        <div class="card card-custom h-100 p-4 ${cardBorder}" style="border-left-width: 5px !important;">
          <div class="d-flex align-items-start justify-content-between mb-3">
            <div>
              <h5 class="fw-bold text-slate-800 mb-1">${escapeAvailability(item.medicineName)}</h5>
              <div class="text-slate-500 small">
                Generic: <span class="fw-semibold text-teal">${escapeAvailability(item.genericName)}</span> &bull;
                Strength: <span class="fw-semibold">${escapeAvailability(item.strength)}</span>
              </div>
            </div>
            <div>${statusBadge}</div>
          </div>

          <div class="bg-light p-3 rounded-3 mb-3 border">
            <div class="d-flex align-items-center gap-2 mb-2">
              <i class="bi bi-hospital fs-5 text-teal"></i>
              <div class="fw-bold text-slate-800">${escapeAvailability(item.pharmacyName)}</div>
            </div>
            <div class="small text-slate-600 mb-1">
              <i class="bi bi-geo-alt me-1 text-slate-400"></i>${escapeAvailability(item.address)}, <strong>${escapeAvailability(item.city)} - ${escapeAvailability(item.pincode)}</strong>
            </div>
            <div class="small text-slate-600">
              <i class="bi bi-clock me-1 text-slate-400"></i>${escapeAvailability(item.operatingHours || 'Normal Hours')}
            </div>
          </div>

          <div class="d-flex align-items-center justify-content-between mt-auto pt-2 border-top">
            <div>
              <div class="small text-slate-400">Approx. Stock Availability</div>
              <div class="fw-bold text-slate-700">${escapeAvailability(item.approxQuantity)}</div>
              ${item.distance_km == null ? '' : `<div class="small text-teal">${escapeAvailability(item.distance_km)} km away</div>`}
              ${item.latitude != null && item.longitude != null ? `<div class="small text-slate-500">Map: ${escapeAvailability(Number(item.latitude).toFixed(5))}, ${escapeAvailability(Number(item.longitude).toFixed(5))}</div>` : ''}
            </div>
            <div class="text-end">
              <div class="small text-slate-400">Last Verified</div>
              <div class="small fw-semibold text-slate-600">${item.lastUpdated}</div>
            </div>
          </div>

          <div class="d-flex gap-2 mt-3 pt-2">
            <a href="tel:${escapeAvailability(item.contactPhone)}" class="btn btn-outline-teal btn-sm flex-grow-1">
              <i class="bi bi-telephone-fill me-1"></i>${escapeAvailability(item.contactPhone)}
            </a>
            ${item.latitude != null && item.longitude != null ? `<a class="btn btn-teal btn-sm px-3" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(item.latitude+','+item.longitude)}"><i class="bi bi-sign-turn-right me-1"></i>Directions</a>` : `<span class="btn btn-outline-secondary btn-sm px-3 disabled">No map coordinates</span>`}
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function requestUserLocation() {
  if (!navigator.geolocation) { showToast('Location services are not available in this browser.', 'warning'); return; }
  navigator.geolocation.getCurrentPosition(position => {
    document.getElementById('searchLatitude').value = position.coords.latitude.toFixed(6);
    document.getElementById('searchLongitude').value = position.coords.longitude.toFixed(6);
    performAvailabilitySearch();
  }, error => showToast(error.message || 'Location permission was not granted. You can enter coordinates or search by city/postal code.', 'warning'), {enableHighAccuracy:true,timeout:10000,maximumAge:60000});
}

function requestHoldModal(medName, pharmacyName) {
  showConfirm(
    "Pharmacy Inquiry / Reservation",
    `Contact ${pharmacyName} regarding available reserves of ${medName}? A reservation voucher can be held for up to 2 hours at the counter.`,
    () => {
      showToast(`Reservation request sent to ${pharmacyName}. Please present your ID and prescription upon arrival.`, "success");
    }
  );
}

function clearAvailabilityFilters() {
  if (document.getElementById('searchMedicineInput')) document.getElementById('searchMedicineInput').value = '';
  if (document.getElementById('searchCityInput')) document.getElementById('searchCityInput').value = '';
  if (document.getElementById('searchPincodeInput')) document.getElementById('searchPincodeInput').value = '';
  if (document.getElementById('searchLatitude')) document.getElementById('searchLatitude').value = '';
  if (document.getElementById('searchLongitude')) document.getElementById('searchLongitude').value = '';

  document.querySelectorAll('.filter-status-btn').forEach(b => {
    b.classList.remove('active', 'btn-teal');
    b.classList.add('btn-outline-secondary');
  });

  const allBtn = document.querySelector('.filter-status-btn[data-status="All"]');
  if (allBtn) {
    allBtn.classList.add('active', 'btn-teal');
    allBtn.classList.remove('btn-outline-secondary');
  }

  performAvailabilitySearch();
}

function initAvailabilityUI() {
  const searchBtn = document.getElementById('executeSearchBtn');
  document.getElementById('useMyLocationBtn')?.addEventListener('click', requestUserLocation);
  if (searchBtn) {
    searchBtn.addEventListener('click', (e) => {
      e.preventDefault();
      performAvailabilitySearch();
    });
  }

  // Real-time search on enter
  ['searchMedicineInput', 'searchCityInput', 'searchPincodeInput'].forEach(id => {
    document.getElementById(id)?.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') {
        performAvailabilitySearch();
      }
    });
  });

  // Filter status pills
  document.querySelectorAll('.filter-status-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.filter-status-btn').forEach(b => {
        b.classList.remove('active', 'btn-teal');
        b.classList.add('btn-outline-secondary');
      });
      btn.classList.add('active', 'btn-teal');
      btn.classList.remove('btn-outline-secondary');
      performAvailabilitySearch();
    });
  });

  // Initial search load
  initializePharmacyMap();
  performAvailabilitySearch();
}

document.addEventListener('DOMContentLoaded', () => {
  if (document.getElementById('availabilityResultsContainer')) {
    initAvailabilityUI();
  }
});
