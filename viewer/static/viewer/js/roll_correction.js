// JOB_ID, SHEET_ID, CSRF, RESULTS are injected as globals from roll_correction.html

const grid = document.getElementById('grid');
let savedCount = 0;

function rollHTML(roll) {
  return (roll || '').split('').map(c =>
    c === '_' ? `<span class="blank">_</span>` : c
  ).join('');
}

/* ── build cards ─────────────────────────────────────────────── */
function makeCard(item, idx) {
  const card = document.createElement('div');
  card.className = 'card';
  card.dataset.idx = idx;

  card.innerHTML = `
    <div class="crop-wrap" id="crop-${idx}">
      <div class="crop-loading"><div class="spinner"></div><span>Loading…</span></div>
    </div>
    <div class="card-body">
      <div class="filename" title="${item.original}">${item.original}</div>
      <div class="ocr-label">OCR read</div>
      <div class="ocr-val">${rollHTML(item.roll)}</div>
      <div class="input-row">
        <input class="roll-input" type="text"
               value="${item.roll || ''}"
               placeholder="Enter correct roll number"
               data-original="${item.original}"
               data-renamed="${item.renamed}"
               id="input-${idx}"
               tabindex="${idx + 1}"
               autocomplete="off" spellcheck="false"
        >
        <button class="btn-save" data-idx="${idx}">Save</button>
      </div>
      <div class="save-status" id="status-${idx}"></div>
    </div>
  `;
  return card;
}

RESULTS.forEach((item, idx) => grid.appendChild(makeCard(item, idx)));
updateProgress();

/* ── lazy-load crop images ───────────────────────────────────── */
const imgObserver = new IntersectionObserver((entries) => {
  entries.forEach(e => {
    if (!e.isIntersecting) return;
    const wrap = e.target;
    const idx  = wrap.id.replace('crop-', '');
    imgObserver.unobserve(wrap);
    fetch(`/api/roll-crop-image/${JOB_ID}/?filename=${encodeURIComponent(RESULTS[idx].original)}`)
      .then(r => r.json())
      .then(d => {
        wrap.innerHTML = d.image
          ? `<img src="${d.image}" alt="roll crop">`
          : `<div class="crop-loading">🚫 Not found</div>`;
      })
      .catch(() => { wrap.innerHTML = `<div class="crop-loading">⚠ Error</div>`; });
  });
}, { rootMargin: '200px' });

document.querySelectorAll('[id^="crop-"]').forEach(el => imgObserver.observe(el));

/* ── save ────────────────────────────────────────────────────── */
function saveCard(idx) {
  const input    = document.getElementById(`input-${idx}`);
  const statusEl = document.getElementById(`status-${idx}`);
  const card     = document.querySelector(`.card[data-idx="${idx}"]`);
  const btn      = card.querySelector('.btn-save');
  const newRoll  = input.value.trim().toUpperCase();

  if (!newRoll) {
    statusEl.textContent = '✗ Roll number cannot be empty';
    statusEl.className   = 'save-status err';
    return;
  }

  btn.textContent = '…';
  btn.classList.add('saving');
  statusEl.textContent = '';

  const item = RESULTS[idx];

  fetch(`/api/correct-roll/${JOB_ID}/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF },
    body: JSON.stringify({ original: item.original, renamed: item.renamed, new_roll: newRoll })
  })
  .then(r => r.json())
  .then(d => {
    btn.textContent = 'Save';
    btn.classList.remove('saving');
    if (d.success) {
      item.renamed = d.new_renamed;
      input.dataset.renamed = d.new_renamed;
      statusEl.textContent  = '✓ Saved';
      statusEl.className    = 'save-status ok';

      savedCount++;
      updateProgress();

      card.classList.add('saved-flash');
      setTimeout(() => card.classList.remove('saved-flash'), 800);

      const next = document.getElementById(`input-${idx + 1}`);
      if (next) next.focus();
    } else {
      statusEl.textContent = '✗ ' + (d.error || 'Save failed');
      statusEl.className   = 'save-status err';
    }
  })
  .catch(() => {
    btn.textContent = 'Save'; btn.classList.remove('saving');
    statusEl.textContent = '✗ Network error'; statusEl.className = 'save-status err';
  });
}

/* ── events ──────────────────────────────────────────────────── */
grid.addEventListener('click', e => {
  const btn = e.target.closest('.btn-save');
  if (btn) saveCard(parseInt(btn.dataset.idx));
});
grid.addEventListener('keydown', e => {
  if (e.target.classList.contains('roll-input') && e.key === 'Enter') {
    e.preventDefault();
    saveCard(parseInt(e.target.id.replace('input-', '')));
  }
});

/* ── progress ────────────────────────────────────────────────── */
function updateProgress() {
  const total = RESULTS.length;
  const pct   = total ? Math.round(savedCount / total * 100) : 0;
  document.getElementById('progressText').textContent = `${savedCount} / ${total} saved`;
  document.getElementById('progressFill').style.width = pct + '%';
}

/* ── proceed ─────────────────────────────────────────────────── */
document.getElementById('proceedBtn').addEventListener('click', () => {
  window.location.href = `/process/${SHEET_ID}/`;
});
