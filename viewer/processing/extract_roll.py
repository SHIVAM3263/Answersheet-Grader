from pdf2image import convert_from_path
import cv2
import os
import shutil
import numpy as np
import warnings
warnings.filterwarnings("ignore")


# ─── Lazy-loaded TrOCR singleton ─────────────────────────────────────────────

_trocr_processor = None
_trocr_model     = None

def _get_trocr():
    global _trocr_processor, _trocr_model
    if _trocr_processor is None:
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        print("  [TrOCR] Loading microsoft/trocr-large-handwritten (first run, ~1.3GB)…")
        _trocr_processor = TrOCRProcessor.from_pretrained("microsoft/trocr-large-handwritten")
        _trocr_model     = VisionEncoderDecoderModel.from_pretrained("microsoft/trocr-large-handwritten")
        print("  [TrOCR] Loaded.")
    return _trocr_processor, _trocr_model


# ─── Image preprocessing ─────────────────────────────────────────────────────

def _clean(text):
    return ''.join(c for c in text.upper() if c.isalnum())


def _upscale(img, target_height=200):
    h, w = img.shape[:2]
    if h >= target_height:
        return img
    scale = target_height / h
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)


def _deskew(gray):
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 10:
        return gray
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.5:
        return gray
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def _enhance(crop_bgr):
    """Upscale, deskew, boost contrast, pad — then return BGR for TrOCR."""
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    gray = _upscale(gray, target_height=200)
    gray = _deskew(gray)
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4))
    gray  = clahe.apply(gray)
    gray  = cv2.copyMakeBorder(gray, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


# ─── OCR ─────────────────────────────────────────────────────────────────────

def read_roll_number(crop_bgr):
    """Run TrOCR on one crop. Returns (text, confidence)."""
    try:
        from PIL import Image
        processor, model = _get_trocr()

        rgb      = cv2.cvtColor(_enhance(crop_bgr), cv2.COLOR_BGR2RGB)
        pil_img  = Image.fromarray(rgb)

        pixel_values = processor(images=pil_img, return_tensors="pt").pixel_values
        outputs = model.generate(pixel_values, num_beams=4, early_stopping=True)
        text = _clean(processor.batch_decode(outputs, skip_special_tokens=True)[0])

        conf = 85.0 if len(text) >= 4 else 40.0
        print(f"    TrOCR: '{text}' (conf {conf:.0f})")
        return text or "UNKNOWN", conf

    except Exception as e:
        print(f"    [TrOCR ERROR] {e}")
        return "UNKNOWN", 0.0


# ─── Public entry point ───────────────────────────────────────────────────────

def extract_roll_numbers(input_folder, x, y, w, h, output_folder=None):
    """
    Extract roll numbers from all PDFs in input_folder using boundary (x,y,w,h).
    Renames each PDF to <roll_number>.pdf in output_folder.
    Returns list of dicts: [{original, roll, confidence, renamed}, ...]
    """
    if output_folder is None:
        output_folder = input_folder + "_renamed"

    temp_folder = os.path.join(os.path.dirname(input_folder), "temp_crops")
    os.makedirs(temp_folder,   exist_ok=True)
    os.makedirs(output_folder, exist_ok=True)

    pdf_files = sorted(f for f in os.listdir(input_folder) if f.lower().endswith('.pdf'))
    results   = []

    for count, pdf_file in enumerate(pdf_files, 1):
        pdf_path = os.path.join(input_folder, pdf_file)
        print(f"\n[{count}/{len(pdf_files)}] {pdf_file}")

        try:
            pages  = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=1)
            img_cv = cv2.cvtColor(np.array(pages[0]), cv2.COLOR_RGB2BGR)
            crop   = img_cv[y:y+h, x:x+w]

            cv2.imwrite(os.path.join(temp_folder,
                        f"{os.path.splitext(pdf_file)[0]}_crop.png"), crop)

            roll, confidence = read_roll_number(crop)
            print(f"  → FINAL: '{roll}'  confidence: {confidence:.0f}")

        except Exception as e:
            print(f"  ERROR: {e}")
            roll, confidence = "UNKNOWN", 0.0

        safe_roll    = roll if roll else "UNKNOWN"
        new_pdf_name = f"{safe_roll}.pdf"
        new_pdf_path = os.path.join(output_folder, new_pdf_name)
        counter = 1
        while os.path.exists(new_pdf_path):
            new_pdf_name = f"{safe_roll}.{counter}.pdf"
            new_pdf_path = os.path.join(output_folder, new_pdf_name)
            counter += 1

        shutil.copy(pdf_path, new_pdf_path)
        results.append({
            'original':   pdf_file,
            'roll':       safe_roll,
            'confidence': round(confidence, 1),
            'renamed':    new_pdf_name,
        })

    print(f"\nDone. {len(results)} files processed → {output_folder}")
    return results
