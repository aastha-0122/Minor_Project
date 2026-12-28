let transferPharmacies=[];
let transferMedicines=[];
let transferRows=[];
const transferEscape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

async function initTransferPage(){
  const mock=document.getElementById('mockTransferNotice');
  if(api.isMock()){mock.classList.remove('d-none');document.getElementById('transferList').innerHTML='<div class="alert alert-info">Connect the live backend to load or create transfer requests.</div>';return;}
  try{
    [transferPharmacies,transferMedicines]=await Promise.all([api.getPharmacies(true),api.getMedicines()]);
    const user=auth.getUser()||{};
    const source=document.getElementById('transferSource'), destination=document.getElementById('transferDestination');
    source.innerHTML='<option value="">Choose sending pharmacy</option>'+transferPharmacies.map(p=>`<option value="${p.id}">${transferEscape(p.name)} · ${transferEscape(p.city)}</option>`).join('');
    destination.innerHTML='<option value="">Choose receiving pharmacy</option>'+transferPharmacies.map(p=>`<option value="${p.id}">${transferEscape(p.name)} · ${transferEscape(p.city)}</option>`).join('');
    if(user.pharmacy_id) destination.value=String(user.pharmacy_id);
    if(user.role?.toLowerCase()!=='admin'&&user.pharmacy_id){destination.disabled=true;}
    document.getElementById('transferMedicine').innerHTML='<option value="">Choose medicine</option>'+transferMedicines.map(m=>`<option value="${m.raw_id||String(m.id).replace('MED-','')}">${transferEscape(m.name)} (${transferEscape(m.strength||'')})</option>`).join('');
    await loadTransfers();
  }catch(error){showToast(error.message,'danger');}
}

async function loadTransfers(){
  try{transferRows=await api.getTransfers();renderTransfers();}catch(error){showToast(error.message,'danger');}
}

function renderTransfers(){
  const root=document.getElementById('transferList');
  if(!transferRows.length){root.innerHTML='<div class="card border-0"><div class="card-body text-center text-secondary py-5">No transfer requests found.</div></div>';return;}
  root.innerHTML=transferRows.map(t=>{
    const actions=[];
    if(t.status==='Requested'){
      actions.push(`<button class="btn btn-sm btn-success" onclick="actTransfer(${t.id},'approve')">Approve & allocate FEFO</button>`);
      actions.push(`<button class="btn btn-sm btn-outline-danger" onclick="rejectTransfer(${t.id})">Reject</button>`);
    } else if(t.status==='Approved') actions.push(`<button class="btn btn-sm btn-primary" onclick="actTransfer(${t.id},'dispatch')">Mark in transit</button>`);
    else if(t.status==='In Transit') actions.push(`<button class="btn btn-sm btn-primary" onclick="actTransfer(${t.id},'receive')">Confirm receipt</button>`);
    const lines=t.lines.map(line=>`<div class="small mb-2"><strong>${transferEscape(line.medicine_name)}</strong>: ${line.requested_quantity} requested · ${line.received_quantity} received${line.allocations.map(a=>`<div class="text-secondary ms-3">Lot ${transferEscape(a.batch_number)} · ${a.quantity} units · expires ${a.expiry_date}</div>`).join('')}</div>`).join('');
    const history=(t.history||[]).map(e=>`<span class="badge text-bg-light border me-1" title="${transferEscape(e.details)}">${transferEscape(e.status)} · ${transferEscape(e.user_name)}</span>`).join('');
    return `<article class="card border-0 shadow-sm"><div class="card-body p-4"><div class="d-flex flex-wrap justify-content-between gap-2"><div><div class="h6 mb-1">Transfer TR-${t.id}: ${transferEscape(t.source_pharmacy)} <i class="bi bi-arrow-right mx-1"></i> ${transferEscape(t.destination_pharmacy)}</div><div class="small text-secondary">Requested by ${transferEscape(t.requested_by_name)} · ${transferEscape(t.requested_at||'')}</div></div><span class="badge ${t.status==='Received'?'text-bg-success':t.status==='Rejected'?'text-bg-danger':'text-bg-primary'} align-self-start">${transferEscape(t.status)}</span></div><hr>${lines}<div class="small text-secondary mb-3">${transferEscape(t.request_note||'')}${t.rejection_reason?` · Rejected: ${transferEscape(t.rejection_reason)}`:''}</div><div class="mb-3">${history}</div><div class="d-flex gap-2 justify-content-end">${actions.join('')}</div></div></article>`;
  }).join('');
}

async function actTransfer(id,action,data={}){try{const result=await api.transferAction(id,action,data);showToast(result.message,'success');await loadTransfers();}catch(error){showToast(error.message,'danger');}}
function rejectTransfer(id){const reason=prompt('Reason for rejecting this transfer:');if(reason?.trim())actTransfer(id,'reject',{reason:reason.trim()});}

document.addEventListener('DOMContentLoaded',()=>{
  document.getElementById('transferForm').addEventListener('submit',async e=>{
    e.preventDefault();const sourceId=Number(document.getElementById('transferSource').value);const destinationId=Number(document.getElementById('transferDestination').value);const medicineId=Number(document.getElementById('transferMedicine').value);const quantity=Number(document.getElementById('transferQuantity').value);
    if(!sourceId||!destinationId||!medicineId||!Number.isInteger(quantity)||quantity<=0){showToast('Choose the branches and medicine, and enter a positive whole quantity.','warning');return;}
    const requestKey=crypto.randomUUID?crypto.randomUUID():`${Date.now()}-${Math.random()}`;
    try{const result=await api.createTransferRequest({sourcePharmacyId:sourceId,destinationPharmacyId:destinationId,lines:[{medicine_id:medicineId,quantity}],note:document.getElementById('transferNote').value.trim(),requestKey});showToast(result.message,'success');e.target.reset();await initTransferPage();}catch(error){showToast(error.message,'danger');}
  });
  document.getElementById('refreshTransfers').addEventListener('click',loadTransfers);
  initTransferPage();
});
