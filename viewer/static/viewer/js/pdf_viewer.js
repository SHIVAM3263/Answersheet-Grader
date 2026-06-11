// SHEET_ID, PAGE_COUNT, and CSRF_TOKEN are injected as global vars from the template.

let currentPage = 1;
let zoomFactor = 1.0;
let mode = 'select'; // 'select' or 'pan'

// Image data
let pageImage = null;
let pageW = 0, pageH = 0;

// Click state
let clickState = 0; // 0=waiting, 1=first point set
let pt1 = null, pt2 = null;

// Current computed boundary (in real coords)
let currentBoundary = null;

// Regions from server
let allRegions = {};

const canvas = document.getElementById('mainCanvas');
const ctx = canvas.getContext('2d');
const loadingOverlay = document.getElementById('loadingOverlay');

// ─── Load page ──────────────────────────────────────────────────────
async function loadPage(page) {
  loadingOverlay.style.display = 'flex';
  clearSelection();

  try {
    const resp = await fetch(`/api/get-page-image/?sheet_id=${SHEET_ID}&page=${page}`);
    const data = await resp.json();
    if (data.error) {
      showToast('Error: ' + data.error, true);
      loadingOverlay.style.display = 'none';
      return;
    }

    pageW = data.width;
    pageH = data.height;
    const container = document.getElementById('canvasContainer');
    const availableW = container.clientWidth - 40;
    zoomFactor = Math.min(availableW / pageW, 1.0);
    document.getElementById('zoomLevel').textContent = Math.round(zoomFactor * 100) + '%';

    const img = new Image();
    img.onload = () => {
      pageImage = img;
      loadingOverlay.style.display = 'none';
      redraw();
    };
    img.onerror = () => {
      showToast('Failed to decode image', true);
      loadingOverlay.style.display = 'none';
    };
    img.src = data.image;
  } catch(e) {
    showToast('Failed to load page: ' + e, true);
    loadingOverlay.style.display = 'none';
  }
}

// ─── Draw ────────────────────────────────────────────────────────────
function redraw() {
  if (!pageImage) return;
  const w = Math.round(pageW * zoomFactor);
  const h = Math.round(pageH * zoomFactor);
  canvas.width = w;
  canvas.height = h;

  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(pageImage, 0, 0, w, h);

  // Scale factor: page px to canvas px (just zoom)
  const sx = zoomFactor;
  const sy = zoomFactor;

  // Draw saved regions for current page
  Object.values(allRegions).forEach(r => {
    if (r.page_number !== currentPage) return;
    const cx = r.x * sx;
    const cy = r.y * sy;
    const cw = r.w * sx;
    const ch = r.h * sy;

    ctx.strokeStyle = r._highlighted ? '#ffd54f' : '#1565c0';
    ctx.lineWidth = r._highlighted ? 3 : 2;
    ctx.strokeRect(cx, cy, cw, ch);

    // Semi-transparent fill
    ctx.fillStyle = r._highlighted ? 'rgba(255,213,79,0.15)' : 'rgba(21,101,192,0.12)';
    ctx.fillRect(cx, cy, cw, ch);

    // Label
    ctx.fillStyle = r._highlighted ? '#ffd54f' : '#90caf9';
    ctx.font = `bold ${Math.max(11, 13 * sx)}px Segoe UI`;
    ctx.fillText(r.label, cx + 4, cy + 16 * sy);
  });

  // Draw current selection
  if (pt1 && !pt2) {
    // Just a dot
    const cx = pt1.realX * sx;
    const cy = pt1.realY * sy;
    ctx.fillStyle = '#ef5350';
    ctx.beginPath();
    ctx.arc(cx, cy, 5, 0, Math.PI*2);
    ctx.fill();
  }
  if (pt1 && pt2) {
    const x1 = Math.min(pt1.realX, pt2.realX) * sx;
    const y1 = Math.min(pt1.realY, pt2.realY) * sy;
    const w2 = Math.abs(pt2.realX - pt1.realX) * sx;
    const h2 = Math.abs(pt2.realY - pt1.realY) * sy;
    ctx.strokeStyle = '#ef5350';
    ctx.lineWidth = 2;
    ctx.setLineDash([6, 3]);
    ctx.strokeRect(x1, y1, w2, h2);
    ctx.fillStyle = 'rgba(239,83,80,0.15)';
    ctx.fillRect(x1, y1, w2, h2);
    ctx.setLineDash([]);
  }
}

// ─── Canvas click ────────────────────────────────────────────────────
canvas.addEventListener('click', (e) => {
  if (mode !== 'select') return;
  if (!pageImage) return;

  const rect = canvas.getBoundingClientRect();
  const canvasX = e.clientX - rect.left;
  const canvasY = e.clientY - rect.top;

  // Canvas coords → page coords (just undo zoom)
  const realX = Math.round(canvasX / zoomFactor);
  const realY = Math.round(canvasY / zoomFactor);

  if (clickState === 0) {
    pt2 = null;
    currentBoundary = null;
    document.getElementById('saveBtn').disabled = true;
    pt1 = { realX, realY };
    clickState = 1;
    setStatus('point1');
    redraw();
  } else if (clickState === 1) {
    pt2 = { realX, realY };
    clickState = 0;
    computeBoundary();
  }
});

// ─── Compute boundary via API (replicates GetBoundaries.py) ──────────
async function computeBoundary() {
  const resp = await fetch('/api/compute-boundary/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
    body: JSON.stringify({ x1: pt1.realX, y1: pt1.realY, x2: pt2.realX, y2: pt2.realY })
  });
  const data = await resp.json();
  currentBoundary = data;

  document.getElementById('cX').textContent = data.x;
  document.getElementById('cY').textContent = data.y;
  document.getElementById('cW').textContent = data.w;
  document.getElementById('cH').textContent = data.h;

  document.getElementById('saveBtn').disabled = false;
  setStatus('ready');
  redraw();
  showToast(`Boundary computed: x=${data.x} y=${data.y} w=${data.w} h=${data.h}`);
}

// ─── Type label helper ───────────────────────────────────────────────
function getTypeLabel(regionType) {
  if (regionType === 'roll_no') return 'Roll Number';
  if (regionType === 'name') return 'Student Name';
  if (regionType === 'custom') return 'Custom';
  if (regionType.startsWith('answer_')) {
    const parts = regionType.slice(7).split('_');
    return parts.length >= 2 ? `Answer ${parts[0]} · Sub ${parts[1]}` : `Answer ${parts[0]}`;
  }
  return regionType;
}

function onTypeChange() {
  const isAnswer = document.getElementById('regionTypeBase').value === 'answer';
  document.getElementById('answerInputs').style.display = isAnswer ? 'block' : 'none';
}

// ─── Save region ────────────────────────────────────────────────────
async function saveRegion() {
  if (!currentBoundary) return;
  const label = document.getElementById('regionLabel').value.trim() || 'Unnamed';
  const baseType = document.getElementById('regionTypeBase').value;
  let regionType = baseType;
  if (baseType === 'answer') {
    const q = parseInt(document.getElementById('questionNum').value) || 1;
    const subVal = document.getElementById('subQuestionNum').value.trim();
    regionType = subVal ? `answer_${q}_${parseInt(subVal)}` : `answer_${q}`;
  }

  const resp = await fetch('/api/save-region/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
    body: JSON.stringify({
      sheet_id: SHEET_ID,
      label,
      region_type: regionType,
      page_number: currentPage,
      ...currentBoundary
    })
  });
  const data = await resp.json();

  allRegions[data.id] = { ...data, _highlighted: false };
  addRegionToList(data);
  document.getElementById('regionCount').textContent = Object.keys(allRegions).length;

  clearSelection();
  redraw();
  showToast(`✅ Region "${label}" saved!`);
  const noR = document.getElementById('noRegions');
  if (noR) noR.remove();
}

// ─── Delete region ───────────────────────────────────────────────────
async function deleteRegion(id) {
  await fetch(`/api/delete-region/${id}/`, { method: 'DELETE', headers: { 'X-CSRFToken': CSRF_TOKEN } });
  delete allRegions[id];
  const el = document.getElementById(`ri-${id}`);
  if (el) el.remove();
  document.getElementById('regionCount').textContent = Object.keys(allRegions).length;
  redraw();
  showToast('Region deleted');
}

// ─── Highlight region ────────────────────────────────────────────────
function highlightRegion(id) {
  Object.values(allRegions).forEach(r => r._highlighted = false);
  document.querySelectorAll('.region-item').forEach(el => el.classList.remove('highlighted'));

  if (allRegions[id]) {
    allRegions[id]._highlighted = true;
    document.getElementById(`ri-${id}`)?.classList.add('highlighted');
    if (allRegions[id].page_number !== currentPage) {
      currentPage = allRegions[id].page_number;
      loadPage(currentPage);
    } else {
      redraw();
    }
  }
}

// ─── Add region to sidebar list ──────────────────────────────────────
function addRegionToList(r) {
  const list = document.getElementById('regionsList');
  const div = document.createElement('div');
  div.className = 'region-item';
  div.id = `ri-${r.id}`;
  div.dataset.id = r.id;
  div.innerHTML = `
    <div class="region-label">${r.label}</div>
    <div class="region-type">${getTypeLabel(r.region_type)} · Page ${r.page_number}</div>
    <div class="region-coords">x=${r.x} y=${r.y} w=${r.w} h=${r.h}</div>
    <div class="region-actions">
      <button class="btn-highlight-region" onclick="highlightRegion(${r.id})">👁 Show</button>
      <button class="btn-delete-region" onclick="deleteRegion(${r.id})">🗑 Delete</button>
    </div>`;
  list.appendChild(div);
}

// ─── Clear selection ─────────────────────────────────────────────────
function clearSelection(redrawCanvas = true) {
  pt1 = pt2 = null;
  clickState = 0;
  currentBoundary = null;
  document.getElementById('cX').textContent = '—';
  document.getElementById('cY').textContent = '—';
  document.getElementById('cW').textContent = '—';
  document.getElementById('cH').textContent = '—';
  document.getElementById('saveBtn').disabled = true;
  setStatus('idle');
  if (redrawCanvas) redraw();
}

// ─── Mode ────────────────────────────────────────────────────────────
function setMode(m) {
  mode = m;
  document.getElementById('modeSelect').classList.toggle('active', m === 'select');
  document.getElementById('modePan').classList.toggle('active', m === 'pan');
  canvas.classList.toggle('pan-mode', m === 'pan');
  if (m === 'pan') clearSelection();
}

// ─── Zoom ─────────────────────────────────────────────────────────────
function zoom(delta) {
  zoomFactor = Math.max(0.3, Math.min(3.0, zoomFactor + delta));
  document.getElementById('zoomLevel').textContent = Math.round(zoomFactor * 100) + '%';
  redraw();
}
function resetZoom() { zoomFactor = 1.0; document.getElementById('zoomLevel').textContent = '100%'; redraw(); }

// ─── Page navigation ─────────────────────────────────────────────────
function changePage(delta) {
  const newPage = currentPage + delta;
  if (newPage < 1 || newPage > PAGE_COUNT) return;
  currentPage = newPage;
  document.getElementById('pageIndicator').textContent = `Page ${currentPage} / ${PAGE_COUNT}`;
  document.getElementById('prevPage').disabled = currentPage === 1;
  document.getElementById('nextPage').disabled = currentPage === PAGE_COUNT;
  loadPage(currentPage);
}

// ─── Status ──────────────────────────────────────────────────────────
function setStatus(s) {
  const el = document.getElementById('statusIndicator');
  const labels = { idle: 'Idle — Click to start', point1: '1st point set — click 2nd', ready: 'Boundary ready — save it!', selecting: 'Select mode active' };
  el.className = `status-indicator ${s}`;
  el.textContent = labels[s] || s;
}

// ─── Toast ────────────────────────────────────────────────────────────
function showToast(msg, isError = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show' + (isError ? ' error' : '');
  setTimeout(() => t.className = 'toast', 2800);
}

// ─── Init: load existing regions into allRegions dict ────────────────
(function initRegions() {
  document.querySelectorAll('.region-item[data-id]').forEach(el => {
    const id = parseInt(el.dataset.id);
    allRegions[id] = {
      id, page_number: parseInt(el.dataset.page),
      x: parseInt(el.dataset.x), y: parseInt(el.dataset.y),
      w: parseInt(el.dataset.w), h: parseInt(el.dataset.h),
      label: el.querySelector('.region-label')?.textContent || '',
      _highlighted: false
    };
  });
})();

// ─── Start ────────────────────────────────────────────────────────────
loadPage(1);
setStatus('idle');
