import os
import json
import base64
import zipfile
import threading
import shutil
from pathlib import Path

from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, FileResponse, Http404
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

from .models import AnswerSheet, BoundaryRegion, ProcessJob
from .processing.extract_roll import extract_roll_numbers, read_roll_number
from .processing.get_images_csv import get_images_and_csv

try:
    from pdf2image import convert_from_path
    PDF2IMAGE_AVAILABLE = True
except ImportError:
    PDF2IMAGE_AVAILABLE = False


# ─── Helpers ────────────────────────────────────────────────────────────────

def _pdf_page_count(pdf_path):
    try:
        from pdf2image.pdf2image import pdfinfo_from_path
        info = pdfinfo_from_path(pdf_path)
        return info.get('Pages', 1)
    except Exception:
        return 1


# ─── Existing views ──────────────────────────────────────────────────────────

def index(request):
    sheets = AnswerSheet.objects.all().order_by('-uploaded_at')
    return render(request, 'viewer/index.html', {'sheets': sheets})


def upload_pdf(request):
    if request.method == 'POST':
        pdf_file = request.FILES.get('pdf_file')
        if pdf_file and pdf_file.name.endswith('.pdf'):
            sheet = AnswerSheet(pdf_file=pdf_file, original_filename=pdf_file.name)
            sheet.save()
            return redirect('pdf_viewer', sheet_id=sheet.id)
    return redirect('index')


def pdf_viewer(request, sheet_id):
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    regions = BoundaryRegion.objects.filter(answer_sheet=sheet)
    page_count = 1
    if PDF2IMAGE_AVAILABLE:
        try:
            pdf_path = os.path.join(settings.MEDIA_ROOT, str(sheet.pdf_file))
            page_count = _pdf_page_count(pdf_path)
        except Exception:
            page_count = 1
    return render(request, 'viewer/pdf_viewer.html', {
        'sheet': sheet,
        'regions': regions,
        'page_count': page_count,
    })


def get_page_image(request):
    sheet_id = request.GET.get('sheet_id')
    page_number = int(request.GET.get('page', 1))
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    pdf_path = os.path.join(settings.MEDIA_ROOT, str(sheet.pdf_file))

    if not PDF2IMAGE_AVAILABLE:
        return JsonResponse({'error': 'pdf2image not available'}, status=500)

    try:
        pages = convert_from_path(pdf_path, dpi=300, first_page=page_number, last_page=page_number)
        if not pages:
            return JsonResponse({'error': 'Page not found'}, status=404)
        page_img = pages[0]

        disp_w, disp_h = page_img.size

        import io
        buffer = io.BytesIO()
        page_img.save(buffer, format='PNG')
        img_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

        return JsonResponse({
            'image': f'data:image/png;base64,{img_base64}',
            'width': disp_w,
            'height': disp_h,
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@csrf_exempt
def compute_boundary(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        x1, y1 = int(data.get('x1', 0)), int(data.get('y1', 0))
        x2, y2 = int(data.get('x2', 0)), int(data.get('y2', 0))
        x, y = min(x1, x2), min(y1, y2)
        w, h = abs(x2 - x1), abs(y2 - y1)
        return JsonResponse({'x': x, 'y': y, 'w': w, 'h': h})
    return JsonResponse({'error': 'POST only'}, status=405)


@csrf_exempt
def save_region(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        sheet = get_object_or_404(AnswerSheet, id=data.get('sheet_id'))
        region = BoundaryRegion(
            answer_sheet=sheet,
            label=data.get('label', 'Unnamed'),
            region_type=data.get('region_type', 'custom'),
            x=int(data.get('x', 0)), y=int(data.get('y', 0)),
            w=int(data.get('w', 0)), h=int(data.get('h', 0)),
            page_number=int(data.get('page_number', 1)),
        )
        region.save()
        return JsonResponse({
            'id': region.id, 'label': region.label,
            'region_type': region.region_type,
            'x': region.x, 'y': region.y,
            'w': region.w, 'h': region.h,
            'page_number': region.page_number,
        })
    return JsonResponse({'error': 'POST only'}, status=405)

@csrf_exempt
def delete_sheet(request, sheet_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    # Clean up media files and job folders
    if sheet.pdf_file and os.path.exists(sheet.pdf_file.path):
        os.remove(sheet.pdf_file.path)
    job_dir = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{sheet_id}_roll')
    if os.path.exists(job_dir):
        shutil.rmtree(job_dir)
    images_dir = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{sheet_id}_images')
    if os.path.exists(images_dir):
        shutil.rmtree(images_dir)
    images_zip = images_dir + '.zip'
    if os.path.exists(images_zip):
        os.remove(images_zip)
    sheet.delete()
    return JsonResponse({'success': True})


@csrf_exempt
def delete_region(request, region_id):
    if request.method == 'DELETE':
        region = get_object_or_404(BoundaryRegion, id=region_id)
        region.delete()
        return JsonResponse({'success': True})
    return JsonResponse({'error': 'DELETE only'}, status=405)


def get_regions(request, sheet_id):
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    regions = BoundaryRegion.objects.filter(answer_sheet=sheet).values(
        'id', 'label', 'region_type', 'x', 'y', 'w', 'h', 'page_number'
    )
    return JsonResponse({'regions': list(regions)})


def regions_summary(request, sheet_id):
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    regions = BoundaryRegion.objects.filter(answer_sheet=sheet).order_by('page_number', 'created_at')
    return render(request, 'viewer/regions_summary.html', {'sheet': sheet, 'regions': regions})


# ─── NEW: Process page ───────────────────────────────────────────────────────

def process_page(request, sheet_id):
    """Landing page for Step 2 and Step 3 of the pipeline."""
    sheet = get_object_or_404(AnswerSheet, id=sheet_id)

    roll_region = BoundaryRegion.objects.filter(
        answer_sheet=sheet, region_type='roll_no'
    ).first()

    answer_regions = BoundaryRegion.objects.filter(
        answer_sheet=sheet
    ).exclude(region_type__in=['roll_no', 'name']).order_by('page_number', 'created_at')

    # Latest jobs — passed to template so JS can restore state on reload
    latest_extract_job = ProcessJob.objects.filter(
        answer_sheet=sheet, job_type='extract_rolls'
    ).order_by('-created_at').first()

    latest_images_job = ProcessJob.objects.filter(
        answer_sheet=sheet, job_type='get_images_csv'
    ).order_by('-created_at').first()

    # Serialize as proper JSON so the template injection is always valid JS
    if latest_extract_job:
        _r = latest_extract_job.get_result() or {}
        extract_job_json = json.dumps({
            'id': latest_extract_job.id,
            'status': latest_extract_job.status,
            'results': _r.get('results', []),
        })
    else:
        extract_job_json = 'null'

    if latest_images_job:
        images_job_json = json.dumps({
            'id': latest_images_job.id,
            'status': latest_images_job.status,
            'download_url': (
                f'/api/download-job/{latest_images_job.id}/'
                if latest_images_job.status == 'done' else ''
            ),
        })
    else:
        images_job_json = 'null'

    return render(request, 'viewer/process.html', {
        'sheet': sheet,
        'roll_region': roll_region,
        'answer_regions': answer_regions,
        'latest_extract_job': latest_extract_job,
        'latest_images_job': latest_images_job,
        'extract_job_json': extract_job_json,
        'images_job_json': images_job_json,
    })


def _parse_answer_region(region_type):
    """Parse 'answer_Q' or 'answer_Q_S' → (q_int, sub_int) or (None, None)."""
    if not region_type.startswith('answer_'):
        return None, None
    parts = region_type[7:].split('_')
    try:
        q = int(parts[0])
        sub = int(parts[1]) if len(parts) >= 2 else None
        return q, sub
    except (ValueError, IndexError):
        return None, None


# ─── NEW: API — upload batch folder + run ExtractRollNumber ─────────────────

@csrf_exempt
def api_extract_roll_numbers(request, sheet_id):
    """
    POST multipart: field 'pdfs' (multiple PDF files).
    Uses the roll_no region from the DB for this sheet.
    Calls ExtractRollNumber.extract_roll_numbers() directly.
    Returns job_id for polling.
    """


    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)

    sheet = get_object_or_404(AnswerSheet, id=sheet_id)

    roll_region = BoundaryRegion.objects.filter(
        answer_sheet=sheet, region_type='roll_no'
    ).first()
    if not roll_region:
        return JsonResponse({'error': 'No roll_no region defined for this sheet. Mark it in the viewer first.'}, status=400)

    uploaded_files = request.FILES.getlist('pdfs')
    if not uploaded_files:
        return JsonResponse({'error': 'No PDF files uploaded.'}, status=400)

    # Save uploads to a temp input folder
    job_dir = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{sheet_id}_roll')
    input_folder = os.path.join(job_dir, 'input')
    output_folder = os.path.join(job_dir, 'renamed')
    os.makedirs(input_folder, exist_ok=True)
    os.makedirs(output_folder, exist_ok=True)

    for f in uploaded_files:
        dest = os.path.join(input_folder, f.name)
        with open(dest, 'wb') as out:
            for chunk in f.chunks():
                out.write(chunk)

    job = ProcessJob.objects.create(
        answer_sheet=sheet,
        job_type='extract_rolls',
        status='running',
        output_folder=output_folder,
    )

    x, y, w, h = roll_region.x, roll_region.y, roll_region.w, roll_region.h

    def run():
        if os.path.exists(output_folder):
          shutil.rmtree(output_folder)
        os.makedirs(output_folder, exist_ok=True)
        try:
            results = extract_roll_numbers(input_folder, x, y, w, h, output_folder)
            job.status = 'done'
            job.set_result({'results': results, 'output_folder': output_folder})
        except Exception as e:
            job.status = 'error'
            job.set_result({'error': str(e)})
        finally:
            job.save()

    threading.Thread(target=run, daemon=True).start()

    return JsonResponse({'job_id': job.id, 'status': 'running'})


# ─── NEW: API — run GetImagesAndCSV on the renamed folder ───────────────────

@csrf_exempt
def api_get_images_and_csv(request, sheet_id):
    """
    POST JSON:
    {
      "renamed_job_id": <int>,   // job id from extract_rolls step
      "question_boundaries": {   // matches GetImagesAndCSV signature
        "1": {                   // page number (string key from JSON)
          "1": [x, y, w, h],    // question number → boundary
          "2": {                 // question with subquestions
            "1": [x, y, w, h],
            "2": [x, y, w, h]
          }
        }
      },
      "question_to_page": {      // "(q,sub)" → page, encoded as "q_sub"
        "1_": 1,
        "2_1": 1,
        "2_2": 2
      }
    }
    If renamed_job_id is omitted, uses the boundary regions already in the DB
    and builds question_boundaries automatically from answer_* regions.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)

    sheet = get_object_or_404(AnswerSheet, id=sheet_id)
    data = json.loads(request.body)

    # --- Resolve input folder (renamed PDFs) ---
    renamed_job_id = data.get('renamed_job_id')
    if renamed_job_id:
        renamed_job = get_object_or_404(ProcessJob, id=renamed_job_id, job_type='extract_rolls')
        if renamed_job.status != 'done':
            return JsonResponse({'error': 'Roll extraction job not finished yet.'}, status=400)
        input_folder = renamed_job.output_folder
    else:
        return JsonResponse({'error': 'renamed_job_id is required.'}, status=400)

    # --- Build question_boundaries from payload or DB regions ---
    raw_qb = data.get('question_boundaries')
    raw_qtp = data.get('question_to_page')

    if raw_qb and raw_qtp:
        # Convert JSON keys (strings) to ints and tuples as GetImagesAndCSV expects
        question_boundaries = {}
        for page_str, questions in raw_qb.items():
            page = int(page_str)
            question_boundaries[page] = {}
            for q_str, q_data in questions.items():
                q = int(q_str)
                if isinstance(q_data, dict):
                    question_boundaries[page][q] = {}
                    for sub_str, coords in q_data.items():
                        question_boundaries[page][q][int(sub_str)] = tuple(coords)
                else:
                    question_boundaries[page][q] = tuple(q_data)

        question_to_page = {}
        for key_str, page in raw_qtp.items():
            parts = key_str.split('_', 1)
            q = int(parts[0])
            sub = parts[1] if len(parts) > 1 else ''
            question_to_page[(q, sub)] = int(page)
    else:
        # Build automatically from answer_* regions saved in the DB
        answer_regions = BoundaryRegion.objects.filter(
            answer_sheet=sheet
        ).exclude(region_type__in=['roll_no', 'name']).order_by('page_number', 'created_at')

        if not answer_regions.exists():
            return JsonResponse({'error': 'No answer regions defined. Mark them in the viewer first.'}, status=400)

        question_boundaries = {}
        question_to_page = {}
        q_counter = 1

        for region in answer_regions:
            page = region.page_number
            q, sub = _parse_answer_region(region.region_type)
            if q is None:
                q = q_counter
                sub = None
            q_counter = max(q_counter, q + 1)

            question_boundaries.setdefault(page, {})
            if sub is not None:
                if not isinstance(question_boundaries[page].get(q), dict):
                    question_boundaries[page][q] = {}
                question_boundaries[page][q][sub] = (region.x, region.y, region.w, region.h)
                question_to_page[(q, str(sub))] = page
            else:
                question_boundaries[page][q] = (region.x, region.y, region.w, region.h)
                question_to_page[(q, '')] = page

    output_folder = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{sheet_id}_images')
    if os.path.exists(output_folder):
        shutil.rmtree(output_folder)
    os.makedirs(output_folder)

    job = ProcessJob.objects.create(
        answer_sheet=sheet,
        job_type='get_images_csv',
        status='running',
        output_folder=output_folder,
    )

    def run():
        print("DEBUG input_folder:", input_folder)
        import os
        print("DEBUG files:", os.listdir(input_folder))
        try:
            out_folder, csv_path = get_images_and_csv(
                input_folder, question_boundaries, question_to_page, output_folder
            )

            for f in os.listdir(out_folder):
             if '_page' in f and f.endswith('.png'):
              os.remove(os.path.join(out_folder, f))
            # Zip the output folder for download
            zip_path = output_folder.rstrip('/') + '.zip'
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(out_folder):
                    for file in files:
                        full = os.path.join(root, file)
                        arcname = os.path.relpath(full, os.path.dirname(out_folder))
                        zf.write(full, arcname)
            job.status = 'done'
            job.set_result({'output_folder': out_folder, 'csv_path': csv_path, 'zip_path': zip_path})
        except Exception as e:
            job.status = 'error'
            job.set_result({'error': str(e)})
        finally:
            job.save()

    threading.Thread(target=run, daemon=True).start()

    return JsonResponse({'job_id': job.id, 'status': 'running'})


# ─── NEW: API — poll job status ──────────────────────────────────────────────

def api_job_status(request, job_id):
    job = get_object_or_404(ProcessJob, id=job_id)
    result = job.get_result()
    response = {'job_id': job.id, 'status': job.status, 'job_type': job.job_type}
    if job.status == 'done':
        response['result'] = result
        if job.job_type == 'extract_rolls':
            response['results'] = result.get('results', [])
        if job.job_type == 'get_images_csv':
            response['download_url'] = f'/api/download-job/{job.id}/'
    elif job.status == 'error':
        response['error'] = result.get('error', 'Unknown error')
    return JsonResponse(response)


# ─── NEW: Manual roll correction page ───────────────────────────────────────

def roll_correction_page(request, job_id):
    """
    Shows every renamed PDF from an extract_rolls job.
    The user can see the crop image, the OCR result, and correct it inline.
    """
    job = get_object_or_404(ProcessJob, id=job_id, job_type='extract_rolls')
    if job.status != 'done':
        return redirect('process_page', sheet_id=job.answer_sheet.id)

    results = job.get_result().get('results', [])

    # Sort: uncertain (has '_') first so they appear at the top
    results_sorted = sorted(results, key=lambda r: (0 if '_' in r['roll'] else 1, r['original']))

    # Roll region for the sheet (used by the crop image API)
    roll_region = BoundaryRegion.objects.filter(
        answer_sheet=job.answer_sheet, region_type='roll_no'
    ).first()

    roll_region_json = json.dumps(
        {'x': roll_region.x, 'y': roll_region.y, 'w': roll_region.w, 'h': roll_region.h}
        if roll_region else {}
    )

    return render(request, 'viewer/roll_correction.html', {
        'job': job,
        'results_json': json.dumps(results_sorted),
        'roll_region_json': roll_region_json,
    })


# ─── NEW: API — serve roll-number crop image for a PDF ──────────────────────

def api_roll_crop_image(request, job_id):
    """
    GET ?filename=<original_pdf_filename>
    Reads the original PDF from the job's input folder, crops the roll-number
    region, and returns it as a base64-encoded PNG.
    """
    job = get_object_or_404(ProcessJob, id=job_id, job_type='extract_rolls')

    filename = request.GET.get('filename', '')
    if not filename:
        return JsonResponse({'error': 'filename required'}, status=400)

    # Sanitise — no path traversal
    filename = os.path.basename(filename)
    job_dir     = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{job.answer_sheet.id}_roll')
    input_folder = os.path.join(job_dir, 'input')
    pdf_path     = os.path.join(input_folder, filename)

    if not os.path.exists(pdf_path):
        return JsonResponse({'error': 'File not found'}, status=404)

    roll_region = BoundaryRegion.objects.filter(
        answer_sheet=job.answer_sheet, region_type='roll_no'
    ).first()
    if not roll_region:
        return JsonResponse({'error': 'No roll region defined'}, status=400)

    try:
        import cv2, numpy as np, io
        from pdf2image import convert_from_path

        pages    = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=1)
        page_img = pages[0]

        # PIL → OpenCV
        img_cv   = cv2.cvtColor(np.array(page_img), cv2.COLOR_RGB2BGR)
        x, y, w, h = roll_region.x, roll_region.y, roll_region.w, roll_region.h
        crop     = img_cv[y:y+h, x:x+w]

        # Scale up for visibility (min 300px wide)
        scale = max(1, 300 // max(w, 1))
        if scale > 1:
            crop = cv2.resize(crop, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)

        _, buf = cv2.imencode('.png', crop)
        b64    = base64.b64encode(buf.tobytes()).decode('utf-8')
        return JsonResponse({'image': f'data:image/png;base64,{b64}'})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# ─── NEW: API — save a manual roll correction ────────────────────────────────

@csrf_exempt
def api_correct_roll(request, job_id):
    """
    POST JSON: { original, renamed, new_roll }
    Renames the file in the renamed folder and updates the job result_json.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)

    job = get_object_or_404(ProcessJob, id=job_id, job_type='extract_rolls')
    data = json.loads(request.body)

    original  = data.get('original', '')
    old_renamed = os.path.basename(data.get('renamed', ''))
    new_roll  = data.get('new_roll', '').strip().upper()




    job_dir       = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{job.answer_sheet.id}_roll')
    renamed_folder = os.path.join(job_dir, 'renamed')
    old_path      = os.path.join(renamed_folder, old_renamed)

    if not os.path.exists(old_path):
        return JsonResponse({'error': f'File not found: {old_renamed}'}, status=404)

    # Build new filename, avoid collisions
    new_pdf_name = f'{new_roll}.pdf'
    new_path     = os.path.join(renamed_folder, new_pdf_name)
    counter = 1
    while os.path.exists(new_path) and new_path != old_path:
        new_pdf_name = f'{new_roll}.{counter}.pdf'
        new_path     = os.path.join(renamed_folder, new_pdf_name)
        counter += 1

    os.rename(old_path, new_path)

    # Update result_json
    result = job.get_result()
    for item in result.get('results', []):
        if item.get('original') == original:
            item['roll']    = new_roll
            item['renamed'] = new_pdf_name
            break
    job.set_result(result)
    job.save()

    return JsonResponse({'success': True, 'new_renamed': new_pdf_name})


# ─── NEW: API — download zip output ─────────────────────────────────────────

def api_download_job(request, job_id):
    job = get_object_or_404(ProcessJob, id=job_id, job_type='get_images_csv')
    if job.status != 'done':
        raise Http404('Job not ready')
    result = job.get_result()
    zip_path = result.get('zip_path', '')
    if not zip_path or not os.path.exists(zip_path):
        raise Http404('Output zip not found')
    return FileResponse(open(zip_path, 'rb'), as_attachment=True, filename=os.path.basename(zip_path))


# ─── NEW: API — re-run OCR on a single file ─────────────────────────────────

@csrf_exempt
def api_recheck_roll(request, job_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST only'}, status=405)
    job = get_object_or_404(ProcessJob, id=job_id, job_type='extract_rolls')
    data = json.loads(request.body)
    filename = os.path.basename(data.get('filename', ''))
    if not filename:
        return JsonResponse({'error': 'filename required'}, status=400)
    roll_region = BoundaryRegion.objects.filter(
        answer_sheet=job.answer_sheet, region_type='roll_no'
    ).first()
    if not roll_region:
        return JsonResponse({'error': 'No roll region defined'}, status=400)
    job_dir = os.path.join(settings.MEDIA_ROOT, 'jobs', f'sheet_{job.answer_sheet.id}_roll')
    pdf_path = os.path.join(job_dir, 'input', filename)
    if not os.path.exists(pdf_path):
        return JsonResponse({'error': f'{filename} not found'}, status=404)
    try:
        import cv2, numpy as np
        from pdf2image import convert_from_path
        pages  = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=1)
        img_cv = cv2.cvtColor(np.array(pages[0]), cv2.COLOR_RGB2BGR)
        x, y, w, h = roll_region.x, roll_region.y, roll_region.w, roll_region.h
        roll, confidence = read_roll_number(img_cv[y:y+h, x:x+w])
        return JsonResponse({'roll': roll, 'confidence': round(confidence, 1)})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
