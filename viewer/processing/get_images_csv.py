# GetImagesAndCSV.py — From CS348-Scripts repo by PragathiGyara
# Adapted to accept question_boundaries dict (obtained from Django web UI)
# instead of interactive CLI input.

import os
import cv2
import numpy as np
from pdf2image import convert_from_path
import csv


def get_images_and_csv(input_folder, question_boundaries, question_to_page, output_folder=None):
    """
    input_folder: folder of renamed PDFs (from ExtractRollNumber step)
    question_boundaries: dict like:
        {
          1: {  # page number
            1: (x, y, w, h),        # question without subquestions
            2: {                     # question with subquestions
              1: (x, y, w, h),
              2: (x, y, w, h),
            }
          }
        }
    question_to_page: dict like { (q_num, sub): page_num }
        e.g. { (1, ""): 1, (2, "1"): 1, (2, "2"): 2 }
    """
    
    if output_folder is None:
        output_folder = os.path.join(os.path.dirname(input_folder), "images")
    os.makedirs(output_folder, exist_ok=True)

    output_csv = os.path.join(output_folder, "submissions.csv")
    rows = []

    pdf_files = sorted(f for f in os.listdir(input_folder) if f.lower().endswith('.pdf'))

    for count, pdf_file in enumerate(pdf_files):
        pdf_path = os.path.join(input_folder, pdf_file)
        pages = convert_from_path(pdf_path, dpi=300)
        roll_number = os.path.splitext(pdf_file)[0]

        for page_index, page in enumerate(pages, start=1):
            if page_index not in question_boundaries:
                continue

            img_cv = cv2.cvtColor(np.array(page), cv2.COLOR_RGB2BGR)

            for q_num, q_data in question_boundaries[page_index].items():
                if isinstance(q_data, dict):
                    for subq_num, (x, y, w, h) in q_data.items():
                        crop = img_cv[y:y+h, x:x+w]
                        out = os.path.join(output_folder, f"{roll_number}_{q_num}_{subq_num}.png")
                        cv2.imwrite(out, crop)
                else:
                    x, y, w, h = q_data
                    crop = img_cv[y:y+h, x:x+w]
                    out = os.path.join(output_folder, f"{roll_number}_{q_num}.png")
                    cv2.imwrite(out, crop)

        print(f"Processed {count+1}: {pdf_file}")

    # Generate CSV
    valid_ext = {".png", ".jpg", ".jpeg"}
    for filename in sorted(os.listdir(output_folder)):
        name, ext = os.path.splitext(filename)
        if ext.lower() not in valid_ext:
            continue
        parts = name.split("_")
        roll_number = parts[0].strip()
        question_number = parts[1].strip() if len(parts) > 1 else ""
        sub_question = parts[2].strip() if len(parts) > 2 else ""

        rows.append([roll_number, question_number, sub_question, "", filename])

    with open(output_csv, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["roll_num", "ques_num", "sub_ques", "reason_text", "response"])
        writer.writerows(rows)

    print(f"CSV saved: {output_csv}")
    return output_folder, output_csv

