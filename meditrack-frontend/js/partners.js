let pharmacies = [];
let suppliers = [];

function h(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

async function loadPartners() {
  if (api.isMock()) document.getElementById('mockNotice').classList.remove('d-none');
  try {
    [pharmacies, suppliers] = await Promise.all([api.getPharmacies(), api.getSuppliers()]);
    renderPharmacies(); renderSuppliers();
  } catch (error) {
    showToast(error.message || 'Could not load partner records.', 'danger');
    document.getElementById('pharmaciesBody').innerHTML = `<tr><td colspan="6" class="text-center text-danger py-4">${h(error.message)}</td></tr>`;
    document.getElementById('suppliersBody').innerHTML = `<tr><td colspan="6" class="text-center text-danger py-4">${h(error.message)}</td></tr>`;
  }
}

function renderPharmacies() {
  const body = document.getElementById('pharmaciesBody');
  if (!pharmacies.length) { body.innerHTML = '<tr><td colspan="6" class="text-center text-secondary py-4">No pharmacy records returned. Use Live API mode to view the database.</td></tr>'; return; }
  body.innerHTML = pharmacies.map(p => `<tr><td class="fw-semibold">${h(p.name)}</td><td>${h([p.address,p.city,p.state,p.pincode].filter(Boolean).join(', '))}</td><td>${h(p.contact || '—')}</td><td>${p.latitude == null || p.longitude == null ? '—' : `${h(p.latitude)}, ${h(p.longitude)}`}</td><td><span class="badge ${p.is_active ? 'text-bg-success' : 'text-bg-secondary'}">${p.is_active ? 'Active' : 'Inactive'}</span></td><td class="text-end text-nowrap"><button class="btn btn-sm btn-outline-primary me-1" onclick="editPharmacy(${p.id})" aria-label="Edit ${h(p.name)}"><i class="bi bi-pencil"></i></button><button class="btn btn-sm btn-outline-danger" onclick="removePharmacy(${p.id})" aria-label="Deactivate ${h(p.name)}"><i class="bi bi-archive"></i></button></td></tr>`).join('');
}

function renderSuppliers() {
  const body = document.getElementById('suppliersBody');
  if (!suppliers.length) { body.innerHTML = '<tr><td colspan="6" class="text-center text-secondary py-4">No suppliers found.</td></tr>'; return; }
  body.innerHTML = suppliers.map(s => `<tr><td class="fw-semibold">${h(s.name)}</td><td>${h(s.email || '—')}</td><td>${h(s.contact || '—')}</td><td>${h(s.address || '—')}</td><td>${Number(s.batch_count || 0)}</td><td class="text-end text-nowrap"><button class="btn btn-sm btn-outline-primary me-1" onclick="editSupplier(${s.id})" aria-label="Edit ${h(s.name)}"><i class="bi bi-pencil"></i></button><button class="btn btn-sm btn-outline-danger" onclick="removeSupplier(${s.id})" aria-label="Delete ${h(s.name)}"><i class="bi bi-trash"></i></button></td></tr>`).join('');
}

function pharmacyPayload() { return {name:pharmacyName.value.trim(),address:pharmacyAddress.value.trim(),city:pharmacyCity.value.trim(),state:pharmacyState.value.trim(),pincode:pharmacyPincode.value.trim(),contact:pharmacyContact.value.trim(),latitude:pharmacyLat.value || null,longitude:pharmacyLon.value || null}; }
function supplierPayload() { return {name:supplierName.value.trim(),email:supplierEmail.value.trim(),contact:supplierContact.value.trim(),address:supplierAddress.value.trim()}; }
function editPharmacy(id) { const p=pharmacies.find(x=>x.id===id); if(!p)return; pharmacyId.value=p.id; pharmacyName.value=p.name; pharmacyAddress.value=p.address||''; pharmacyCity.value=p.city; pharmacyState.value=p.state||''; pharmacyPincode.value=p.pincode; pharmacyContact.value=p.contact||''; pharmacyLat.value=p.latitude??''; pharmacyLon.value=p.longitude??''; pharmacySave.textContent='Save changes'; pharmacyCancel.classList.remove('d-none'); window.scrollTo({top:0,behavior:'smooth'}); }
function editSupplier(id) { const s=suppliers.find(x=>x.id===id); if(!s)return; supplierId.value=s.id; supplierName.value=s.name; supplierEmail.value=s.email||''; supplierContact.value=s.contact||''; supplierAddress.value=s.address||''; supplierSave.textContent='Save changes'; supplierCancel.classList.remove('d-none'); window.scrollTo({top:document.getElementById('supplierForm').offsetTop,behavior:'smooth'}); }
function clearPharmacy() { pharmacyForm.reset(); pharmacyId.value=''; pharmacySave.innerHTML='<i class="bi bi-plus-lg me-1"></i>Add pharmacy'; pharmacyCancel.classList.add('d-none'); }
function clearSupplier() { supplierForm.reset(); supplierId.value=''; supplierSave.innerHTML='<i class="bi bi-plus-lg me-1"></i>Add supplier'; supplierCancel.classList.add('d-none'); }
async function removePharmacy(id) { const p=pharmacies.find(x=>x.id===id); if(!p||!confirm(`Deactivate or delete ${p.name}? Linked history will be preserved.`))return; try{const r=await api.deletePharmacy(id);showToast(r.message,'success');await loadPartners();}catch(e){showToast(e.message,'danger');} }
async function removeSupplier(id) { const s=suppliers.find(x=>x.id===id); if(!s||!confirm(`Delete supplier ${s.name}? Suppliers with linked batches are protected.`))return; try{const r=await api.deleteSupplier(id);showToast(r.message,'success');await loadPartners();}catch(e){showToast(e.message,'danger');} }

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('usePharmacyLocation').addEventListener('click', () => {
    if (!navigator.geolocation) { showToast('Location is not supported by this browser. Enter coordinates manually.', 'warning'); return; }
    showToast('Waiting for location permission…', 'info');
    navigator.geolocation.getCurrentPosition(position => {
      pharmacyLat.value = position.coords.latitude.toFixed(6);
      pharmacyLon.value = position.coords.longitude.toFixed(6);
      showToast('Coordinates filled in. Confirm they match the pharmacy address before saving.', 'success');
    }, error => {
      const message = error.code === error.PERMISSION_DENIED ? 'Location permission was denied. You can enter coordinates manually.' : 'Could not get location. Check device location settings or enter coordinates manually.';
      showToast(message, 'warning');
    }, {enableHighAccuracy:true,timeout:10000,maximumAge:60000});
  });
  pharmacyForm.addEventListener('submit', async e => { e.preventDefault(); if(!pharmacyForm.reportValidity())return; try{const id=pharmacyId.value;if(id)await api.updatePharmacy(id,pharmacyPayload());else await api.createPharmacy(pharmacyPayload());showToast(id?'Pharmacy updated.':'Pharmacy added.','success');clearPharmacy();await loadPartners();}catch(err){showToast(err.message,'danger');} });
  supplierForm.addEventListener('submit', async e => { e.preventDefault(); if(!supplierForm.reportValidity())return; try{const id=supplierId.value;if(id)await api.updateSupplier(id,supplierPayload());else await api.createSupplier(supplierPayload());showToast(id?'Supplier updated.':'Supplier added.','success');clearSupplier();await loadPartners();}catch(err){showToast(err.message,'danger');} });
  pharmacyCancel.addEventListener('click',clearPharmacy); supplierCancel.addEventListener('click',clearSupplier); loadPartners();
});
