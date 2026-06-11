const input = document.getElementById('pdfInput');
const uploadBtn = document.getElementById('uploadBtn');
const selectedFile = document.getElementById('selectedFile');
const uploadZone = document.getElementById('uploadZone');
const uploadForm = document.getElementById('uploadForm');
const progressBar = document.getElementById('progressBar');

input.addEventListener('change', () => {
  if (input.files[0]) {
    selectedFile.textContent = '✅ ' + input.files[0].name;
    uploadBtn.disabled = false;
  }
});

uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
uploadZone.addEventListener('drop', e => {
  e.preventDefault(); uploadZone.classList.remove('drag-over');
  if (e.dataTransfer.files[0]) {
    input.files = e.dataTransfer.files;
    selectedFile.textContent = '✅ ' + e.dataTransfer.files[0].name;
    uploadBtn.disabled = false;
  }
});

uploadForm.addEventListener('submit', () => {
  uploadBtn.disabled = true;
  uploadBtn.textContent = 'Uploading...';
  progressBar.style.display = 'block';
});

async function deleteSheet(id, btn) {
  if (!confirm('Delete this answer sheet and all its data?')) return;
  btn.disabled = true;
  const resp = await fetch(`/api/delete-sheet/${id}/`, {
    method: 'POST',
    headers: { 'X-CSRFToken': document.cookie.match(/csrftoken=([\w-]+)/)?.[1] || '' }
  });
  if (resp.ok) {
    btn.closest('.sheet-card').remove();
  } else {
    alert('Delete failed.');
    btn.disabled = false;
  }
}
