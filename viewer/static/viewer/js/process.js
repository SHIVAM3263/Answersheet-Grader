// SHEET_ID, CSRF_TOKEN, EXISTING_EXTRACT_JOB, EXISTING_IMAGES_JOB
// are injected as globals from process.html

// ─── Shared utilities ─────────────────────────────────────────────────────────

function showToast(msg, isError = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show' + (isError ? ' error' : '');
  setTimeout(() => t.className = 'toast', 3200);
}

function pollJob(jobId, onDone, onError) {
  const interval = setInterval(async () => {
    const resp = await fetch(`/api/job-status/${jobId}/`);
    const data = await resp.json();
    if (data.status === 'done') {
      clearInterval(interval);
      onDone(data);
    } else if (data.status === 'error') {
      clearInterval(interval);
      onError(data.error || 'Unknown error');
    }
  }, 1500);
}

// ─── Step 2 elements ──────────────────────────────────────────────────────────

const pdfInput     = document.getElementById('pdfInput');
const dropZone     = document.getElementById('dropZone');
const fileList     = document.getElementById('fileList');
const extractBtn   = document.getElementById('extractBtn');
const step2Progress = document.getElementById('step2Progress');
const step2Results  = document.getElementById('step2Results');
const step2Error    = document.getElementById('step2Error');
const step3Card     = document.getElementById('step3Card');

let extractedJobId = null;

// ─── Restore state from previous session ─────────────────────────────────────

function restoreStep2(job) {
  // Called when the page loads and a previous extract_rolls job exists
  extractedJobId = job.id;

  if (job.status === 'running') {
    // Job was still running when user left — resume polling
    step2Progress.style.display = 'block';
    extractBtn.disabled = true;
    showToast('Resuming extraction poll…');
    pollJob(job.id, onExtractDone, onExtractError);
    return;
  }

  if (job.status === 'done') {
    renderExtractResults(Array.isArray(job.results) ? job.results : [], job.id);
  }
}

function restoreStep3(job) {
  // Called when page loads and a previous get_images_csv job exists
  step3Card.style.display = 'block';

  if (job.status === 'running') {
    step3Progress.style.display = 'block';
    document.getElementById('getImagesBtn').disabled = true;
    showToast('Resuming image extraction poll…');
    pollJob(job.id, onImagesDone, onImagesError);
    return;
  }

  if (job.status === 'done' && job.download_url) {
    document.getElementById('downloadLink').href = job.download_url;
    document.getElementById('step3Download').style.display = 'flex';
  }
}

// Restore on page load
window.addEventListener('DOMContentLoaded', () => {
  if (EXISTING_EXTRACT_JOB) restoreStep2(EXISTING_EXTRACT_JOB);
  if (EXISTING_IMAGES_JOB)  restoreStep3(EXISTING_IMAGES_JOB);
});

// ─── File picker ──────────────────────────────────────────────────────────────

if (pdfInput) {
  pdfInput.addEventListener('change', () => updateFileList(pdfInput.files));
}

if (dropZone) {
  dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag-over'); });
  dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
  dropZone.addEventListener('drop', e => {
    e.preventDefault(); dropZone.classList.remove('drag-over');
    if (e.dataTransfer.files.length) updateFileList(e.dataTransfer.files);
  });
}

function updateFileList(files) {
  const pdfs = Array.from(files).filter(f => f.name.toLowerCase().endsWith('.pdf'));
  fileList.innerHTML = pdfs.map(f => `<span class="file-chip">📄 ${f.name}</span>`).join('');
  extractBtn.disabled = pdfs.length === 0;
}

// ─── Run Step 2 ───────────────────────────────────────────────────────────────

if (extractBtn) {
  extractBtn.addEventListener('click', async () => {
    const files = Array.from(pdfInput.files).filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (!files.length) { showToast('Select at least one PDF.', true); return; }

    extractBtn.disabled = true;
    step2Progress.style.display = 'block';
    step2Results.style.display  = 'none';
    step2Error.style.display    = 'none';

    const formData = new FormData();
    files.forEach(f => formData.append('pdfs', f));

    try {
      const resp = await fetch(`/api/extract-roll-numbers/${SHEET_ID}/`, {
        method: 'POST',
        headers: { 'X-CSRFToken': CSRF_TOKEN },
        body: formData,
      });
      const data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || 'Request failed');

      extractedJobId = data.job_id;
      showToast('Extraction running — this may take a minute…');
      pollJob(data.job_id, onExtractDone, onExtractError);

    } catch (e) {
      step2Progress.style.display = 'none';
      step2Error.textContent = '❌ ' + e.message;
      step2Error.style.display = 'block';
      extractBtn.disabled = false;
    }
  });
}

function renderExtractResults(results, jobId) {
  const tbody = document.getElementById('resultsTableBody');
  tbody.innerHTML = results.map(r => {
    const uncertain = !r.roll || r.roll === 'UNKNOWN' || r.roll.includes('_');
    return `<tr>
      <td>${r.original}</td>
      <td><span class="roll-badge ${uncertain ? 'unknown' : ''}">${r.roll}</span></td>
      <td>${r.renamed}</td>
    </tr>`;
  }).join('');

  const fixLink = document.getElementById('fixRollsLink');
  if (fixLink && jobId) fixLink.href = `/roll-correction/${jobId}/`;

  step2Results.style.display = 'block';
  step3Card.style.display    = 'block';
}

function onExtractDone(data) {
  step2Progress.style.display = 'none';
  extractBtn.disabled = false;
  extractedJobId = data.job_id || extractedJobId;

  const results = data.results || [];
  renderExtractResults(results, extractedJobId);
  showToast(`✅ ${results.length} files processed.`);
  step3Card.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function onExtractError(msg) {
  step2Progress.style.display = 'none';
  step2Error.textContent = '❌ ' + msg;
  step2Error.style.display = 'block';
  extractBtn.disabled = false;
  showToast('Extraction failed.', true);
}

// ─── Run Step 3 ───────────────────────────────────────────────────────────────

const getImagesBtn  = document.getElementById('getImagesBtn');
const step3Progress = document.getElementById('step3Progress');
const step3Error    = document.getElementById('step3Error');
const step3Download = document.getElementById('step3Download');
const downloadLink  = document.getElementById('downloadLink');

if (getImagesBtn) {
  getImagesBtn.addEventListener('click', async () => {
    if (!extractedJobId) { showToast('Run Step 2 first.', true); return; }

    getImagesBtn.disabled = true;
    step3Progress.style.display = 'block';
    step3Error.style.display    = 'none';
    step3Download.style.display = 'none';

    try {
      const resp = await fetch(`/api/get-images-and-csv/${SHEET_ID}/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
        body: JSON.stringify({ renamed_job_id: extractedJobId }),
      });
      const data = await resp.json();
      if (!resp.ok || data.error) throw new Error(data.error || 'Request failed');

      showToast('Processing images & CSV…');
      pollJob(data.job_id, onImagesDone, onImagesError);

    } catch (e) {
      step3Progress.style.display = 'none';
      step3Error.textContent = '❌ ' + e.message;
      step3Error.style.display = 'block';
      getImagesBtn.disabled = false;
    }
  });
}

function onImagesDone(data) {
  step3Progress.style.display = 'none';
  getImagesBtn.disabled = false;
  downloadLink.href = data.download_url;
  step3Download.style.display = 'flex';
  showToast('✅ Done! Your zip is ready to download.');
}

function onImagesError(msg) {
  step3Progress.style.display = 'none';
  step3Error.textContent = '❌ ' + msg;
  step3Error.style.display = 'block';
  getImagesBtn.disabled = false;
  showToast('Image extraction failed.', true);
}
