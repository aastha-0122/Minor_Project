const rescueEscape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let rescueData=null;

async function loadRescue(){
  if(api.isMock())document.getElementById('rescueMockNotice').classList.remove('d-none');
  try{rescueData=await api.getExpiryRescue();renderRescue();}
  catch(error){showToast(error.message,'danger');}
}

function renderRescue(){
  const data=rescueData||{};
  const reduction=data.potential_wastage_reduction||{};
  document.getElementById('rescuedUnits').textContent=`${Number(reduction.units||0).toLocaleString()} units`;
  document.getElementById('rescuedValue').textContent=`Estimated acquisition value protected: ${formatCurrency(reduction.value||0)}`;
  document.getElementById('riskBatchCount').textContent=(data.high_risk_batches||[]).length;
  document.getElementById('rescueRecommendationCount').textContent=(data.recommendations||[]).filter(r=>['Suggested','TransferRequested','Accepted'].includes(r.status)).length;
  const riskBody=document.getElementById('riskBatchesBody');
  riskBody.innerHTML=data.high_risk_batches?.length?data.high_risk_batches.map(b=>`<tr><td><strong>${rescueEscape(b.medicine_name)}</strong><div class="small text-secondary">${rescueEscape(b.batch_number)} · ${Number(b.quantity||0)} units</div></td><td>${rescueEscape(b.pharmacy)}</td><td>${rescueEscape(b.expiry_date)}<div class="small text-secondary">${b.days_remaining} days</div></td><td><span class="badge ${b.risk_score>=70?'text-bg-danger':'text-bg-warning'}">${b.risk_score}/100</span></td><td>${b.estimated_waste_units}</td><td class="small">${rescueEscape(b.explanation)}<div class="text-secondary">Confidence: ${rescueEscape(b.confidence)}</div></td></tr>`).join(''):'<tr><td colspan="6" class="text-center text-secondary py-4">No batches currently exceed the risk threshold.</td></tr>';
  const list=document.getElementById('rescueRecommendations');
  list.innerHTML=data.recommendations?.length?data.recommendations.map(r=>`<article class="border rounded p-3"><div class="d-flex flex-wrap justify-content-between gap-2"><div><div class="fw-bold">${rescueEscape(r.medicine_name)} · batch ${rescueEscape(r.batch_number)}</div><div class="small text-secondary">${rescueEscape(r.source_pharmacy)} → ${rescueEscape(r.destination_pharmacy)}${r.distance_km==null?'':` · ${r.distance_km} km`}</div></div><span class="badge ${r.status==='Completed'?'text-bg-success':'text-bg-primary'}">${rescueEscape(r.status)}</span></div><p class="small my-2">${rescueEscape(r.explanation)}</p><div class="d-flex flex-wrap align-items-center justify-content-between gap-2"><span class="small">Recommend ${r.recommended_quantity} units · estimated value ${formatCurrency(r.estimated_waste_value)} · ${rescueEscape(r.confidence)} confidence</span>${r.status==='Suggested'?`<button class="btn btn-sm btn-teal" onclick="createRescueTransfer(${r.id})"><i class="bi bi-arrow-left-right me-1"></i>Create transfer request</button>`:r.transfer_id?`<a class="btn btn-sm btn-outline-primary" href="transfers.html">View transfer TR-${r.transfer_id}</a>`:''}</div></article>`).join(''):'<div class="alert alert-info mb-0">No suitable destination has enough projected demand and shelf-life capacity yet. Recommendations update as batches and dispense history change.</div>';
}

async function createRescueTransfer(id){try{const result=await api.createRescueTransfer(id);showToast(result.message,'success');await loadRescue();}catch(error){showToast(error.message,'danger');}}
document.addEventListener('DOMContentLoaded',()=>{document.getElementById('refreshRescue').addEventListener('click',loadRescue);loadRescue();});
