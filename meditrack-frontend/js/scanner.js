const MediTrackScanner = (() => {
  let modal;
  let stream;
  let callback;
  let detector;
  let scanning = false;

  function init() {
    if (document.getElementById('batchScannerModal')) return;
    document.body.insertAdjacentHTML('beforeend', `<div class="modal fade" id="batchScannerModal" tabindex="-1"><div class="modal-dialog modal-dialog-centered"><div class="modal-content"><div class="modal-header"><h5 class="modal-title">Scan medicine batch</h5><button type="button" class="btn-close" data-bs-dismiss="modal"></button></div><div class="modal-body"><video id="batchScannerVideo" class="w-100 rounded bg-dark" playsinline></video><div id="batchScannerMessage" class="small text-secondary my-2">Allow camera access, or enter a printed batch number / QR payload below.</div><div class="input-group"><input id="batchScannerCode" class="form-control" placeholder="Batch number or MEDITRACK token"><button id="batchScannerLookup" class="btn btn-outline-primary" type="button">Look up</button></div></div></div></div></div>`);
    const el = document.getElementById('batchScannerModal');
    modal = new bootstrap.Modal(el);
    el.addEventListener('hidden.bs.modal', stop);
    document.getElementById('batchScannerLookup').addEventListener('click', lookup);
    document.getElementById('batchScannerCode').addEventListener('keydown', e => { if (e.key === 'Enter') lookup(); });
  }

  async function open(onResult) {
    init(); callback = onResult; document.getElementById('batchScannerCode').value=''; modal.show();
    const message = document.getElementById('batchScannerMessage');
    if (!navigator.mediaDevices?.getUserMedia) { message.textContent='Camera access is unavailable. Enter the batch number or QR payload manually.'; return; }
    if (!('BarcodeDetector' in window)) { message.textContent='This browser does not support camera barcode detection. Enter the batch number or QR payload manually.'; return; }
    try {
      detector = new BarcodeDetector({formats:['qr_code','code_128','ean_13','ean_8','upc_a','upc_e']});
      stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      const video = document.getElementById('batchScannerVideo'); video.srcObject=stream; await video.play();
      scanning=true; message.textContent='Point the camera at the batch QR code or barcode.'; scanFrame(video);
    } catch (error) { message.textContent=`Camera unavailable (${error.message}). Enter the code manually.`; }
  }

  async function scanFrame(video) {
    if (!scanning) return;
    try { const codes=await detector.detect(video); if (codes.length && codes[0].rawValue) { document.getElementById('batchScannerCode').value=codes[0].rawValue; await lookup(); return; } }
    catch (_) { /* Continue scanning; user can still enter the code manually. */ }
    requestAnimationFrame(() => scanFrame(video));
  }

  async function lookup() {
    const code=document.getElementById('batchScannerCode').value.trim();
    if (!code) { showToast('Scan or enter a batch code first.','warning'); return; }
    try { const batch=await api.identifyBatch(code); stop(); modal.hide(); if(callback) callback(batch); }
    catch(error) { document.getElementById('batchScannerMessage').textContent=error.message; }
  }

  function stop() { scanning=false; if(stream)stream.getTracks().forEach(track=>track.stop()); stream=null; const video=document.getElementById('batchScannerVideo'); if(video)video.srcObject=null; }
  return {open};
})();
