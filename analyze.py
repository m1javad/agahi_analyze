import time 
import re
import json
import csv
import os
from typing import Dict, Optional, List, Tuple

# ========== توابع کمکی (همانند قبل) ==========
def normalize_text(text: str) -> str:
    return text.replace("مدیرعامل", "مدیر عامل")

def convert_to_yyyymmdd(date_str: str) -> Optional[str]:
    clean = re.sub(r'[^\d/-]', '', date_str)
    if '/' in clean or '-' in clean:
        parts = re.split(r'[/-]', clean)
        if len(parts) == 3:
            if len(parts[0]) == 4:
                return f"{parts[0]}{parts[1].zfill(2)}{parts[2].zfill(2)}"
            else:
                return f"{parts[2]}{parts[1].zfill(2)}{parts[0].zfill(2)}"
    elif len(clean) == 8 and clean.isdigit():
        return clean
    return None

def add_years_to_date(date_str: str, years: int) -> Optional[str]:
    if not date_str or years == 0:
        return date_str
    parts = re.split(r'[/-]', date_str)
    if len(parts) != 3:
        return None
    if len(parts[0]) == 4:
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        ny = y + years
        sep = '/' if '/' in date_str else '-'
        return f"{ny:04d}{sep}{m:02d}{sep}{d:02d}"
    else:
        d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
        ny = y + years
        sep = '/' if '/' in date_str else '-'
        return f"{d:02d}{sep}{m:02d}{sep}{ny:04d}"

def extract_duration_years(text: str, context_start: int, context_end: int) -> int:
    search_text = text[context_start:context_end] if context_start is not None else text
    num_words = {
        "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5,
        "شش": 6, "هفت": 7, "هشت": 8, "نه": 9, "ده": 10
    }
    pattern = r'(?:به\s*)?مدت\s*(?:(\d+)|(یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده))\s*سال'
    match = re.search(pattern, search_text)
    if match:
        if match.group(1):
            return int(match.group(1))
        elif match.group(2):
            return num_words[match.group(2)]
    return 0

def extract_first_date_before_position(text: str, pos: int) -> Optional[str]:
    before = text[:pos]
    date_pattern = re.compile(r'\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{8}')
    matches = list(date_pattern.finditer(before))
    if not matches:
        return None
    first_match = min(matches, key=lambda m: m.start())
    return first_match.group(0)

def clean_name_block(block: str) -> str:
    stopwords = {"به", "شماره", "ملی", "سمت", "رئیس", "هیئت", "مدیره", "تا", "تاریخ", "و"}
    block = re.sub(r'[،،,.;:()\[\]{}]', ' ', block)
    tokens = block.split()
    cleaned = [t for t in tokens if t not in stopwords and not re.search(r'\d', t)]
    return ' '.join(cleaned)

# ========== استخراج اطلاعات مدیرعامل برای یک آگهی ==========
def extract_managing_director_info(ad_text: str) -> Dict[str, Optional[str]]:
    text = normalize_text(ad_text)
    pattern_md = re.compile(r'مدیر\s*عامل')
    matches = list(pattern_md.finditer(text))
    if not matches:
        return {"مدیر عامل": None, "کد ملی مدیر عامل": None, "تاریخ اعتبار شرکت": None}
    
    candidates = []
    for match in matches:
        md_pos = match.start()
        md_end = match.end()
        
        prev_pattern = re.compile(r'(آقای|خانم)')
        prev_matches = list(prev_pattern.finditer(text[:md_pos]))
        if not prev_matches:
            continue
        last_title = prev_matches[-1]
        title_start = last_title.start()
        
        block = text[title_start:md_end]
        block = re.sub(r'^(آقای|خانم)\s*', '', block)
        block = re.sub(r'به\s*سمت\s*(مدیر\s*عامل|رئیس\s*هیات\s*مدیره|عضو\s*اصلی\s*هیات\s*مدیره)\s*', '', block)
        
        national_code_match = re.search(r'به\s*شماره\s*ملی\s*(\d+)', block)
        if not national_code_match:
            continue
        national_code = national_code_match.group(1)
        block = re.sub(r'به\s*شماره\s*ملی\s*\d+', '', block)
        
        managing_director_name = clean_name_block(block)
        if not managing_director_name:
            continue
        
        remainder = text[md_pos:]
        stop_match = re.search(r'(.*?)(?:و|انتخاب)', remainder)
        relevant_part = stop_match.group(1) if stop_match else remainder
        direct_date = re.search(r'\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{8}', relevant_part)
        
        final_original_date = None
        final_normalized_date = None
        if direct_date:
            final_original_date = direct_date.group(0)
            final_normalized_date = convert_to_yyyymmdd(final_original_date)
        else:
            context_start = max(0, md_pos - 200)
            context_end = min(len(text), md_pos + 300)
            years = extract_duration_years(text, context_start, context_end)
            base_date = extract_first_date_before_position(text, md_pos)
            if base_date:
                if years > 0:
                    final_original_date = add_years_to_date(base_date, years)
                else:
                    final_original_date = base_date
                final_normalized_date = convert_to_yyyymmdd(final_original_date) if final_original_date else None
        
        candidates.append((final_normalized_date, final_original_date, managing_director_name, national_code))
    
    if not candidates:
        return {"مدیر عامل": None, "کد ملی مدیر عامل": None, "تاریخ اعتبار شرکت": None}
    
    valid = [c for c in candidates if c[0] is not None]
    best = max(valid, key=lambda x: x[0]) if valid else candidates[0]
    return {
        "مدیر عامل": best[2],
        "کد ملی مدیر عامل": best[3],
        "تاریخ اعتبار شرکت": best[1]
    }

# ========== پردازش یک فایل JSONL و بازگرداندن بهترین رکورد ==========
def process_single_jsonl(file_path: str, text_field: str = "متن آگهی") -> Optional[Dict]:
    """
    یک فایل JSONL را پردازش کرده و در صورت وجود رکورد معتبر با تاریخ،
    دیکشنری شامل شش فیلد (مدیرعامل، کدملی، تاریخ، نام شرکت، شناسه ملی، شماره ثبت) را
    که بزرگترین تاریخ را دارد برمی‌گرداند. در غیر این صورت None.
    """
    all_records = []  # (normalized_date, full_dict)
    try:
        with open(file_path, 'r', encoding='utf-8') as inf:
            for line in inf:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                ad_text = record.get(text_field, "")
                if not ad_text:
                    extracted = {"مدیر عامل": None, "کد ملی مدیر عامل": None, "تاریخ اعتبار شرکت": None}
                else:
                    extracted = extract_managing_director_info(ad_text)
                
                # فیلدهای ثابت شرکت
                company_name = record.get("نام شرکت", None)
                national_id = record.get("شناسه ملی شرکت", None)
                reg_number = record.get("شماره ثبت", None)
                
                date_valid = extracted["تاریخ اعتبار شرکت"] is not None
                if date_valid:
                    date_str = extracted["تاریخ اعتبار شرکت"]
                    # بررسی فرمت
                    if re.match(r'^\d{4}/\d{2}/\d{2}$|^\d{2}/\d{2}/\d{4}$', date_str):
                        norm = convert_to_yyyymmdd(date_str)
                        if norm:
                            full = {
                                "مدیر عامل": extracted["مدیر عامل"],
                                "کد ملی مدیر عامل": extracted["کد ملی مدیر عامل"],
                                "تاریخ اعتبار شرکت": date_str,
                                "نام شرکت": company_name,
                                "شناسه ملی شرکت": national_id,
                                "شماره ثبت": reg_number
                            }
                            all_records.append((norm, full))
    except Exception as e:
        print(f"خطا در پردازش فایل {file_path}: {e}")
        return None
    
    if not all_records:
        return None
    # انتخاب رکورد با بزرگترین تاریخ
    best = max(all_records, key=lambda x: x[0])[1]
    return best

# ========== پردازش کل پوشه و نوشتن خروجی CSV ==========
def process_folder(input_folder: str, output_csv: str, text_field: str = "متن آگهی"):
    """
    تمام فایل‌های JSONL داخل input_folder را پردازش کرده و نتیجه را در output_csv (یک فایل CSV)
    ذخیره می‌کند. ستون‌ها به ترتیب: مدیر عامل, کد ملی مدیر عامل, تاریخ اعتبار شرکت, نام شرکت, شناسه ملی شرکت, شماره ثبت
    """
    # لیست فایل‌های JSONL در پوشه
    jsonl_files = [f for f in os.listdir(input_folder) if f.endswith('.jsonl')]
    if not jsonl_files:
        print("هیچ فایل JSONL در پوشه یافت نشد.")
        return
    
    # برای نوشتن CSV، ابتدا هدر را می‌نویسیم (یکبار)
    header_written = False
    with open(output_csv, 'w', newline='', encoding='utf-8-sig') as csvfile:
        writer = None
        for filename in jsonl_files:
            file_path = os.path.join(input_folder, filename)
            print(f"در حال پردازش: {filename} ...")
            best_record = process_single_jsonl(file_path, text_field)
            if best_record is None:
                print(f"  - هیچ رکورد معتبری در {filename} یافت نشد.")
                continue
            # اگر رکورد معتبر داریم
            if not header_written:
                writer = csv.DictWriter(csvfile, fieldnames=best_record.keys())
                writer.writeheader()
                header_written = True
            writer.writerow(best_record)
            print(f"  - یک رکورد با تاریخ {best_record['تاریخ اعتبار شرکت']} اضافه شد.")
    
    if header_written:
        print(f"\nپردازش کامل شد. خروجی در {output_csv} ذخیره گردید.")
    else:
        print("هیچ رکورد معتبری در هیچ فایلی یافت نشد. فایل CSV ایجاد نشد.")

# ========== اجرا ==========
if __name__ == "__main__":
    s = time.time()
    starttime = s-s
    # مسیر پوشه ورودی و فایل خروجی CSV را تنظیم کنید
    INPUT_FOLDER = "input"      # پوشه حاوی فایل‌های JSONL
    OUTPUT_CSV = "output.csv"   # نام فایل CSV خروجی
    process_folder(INPUT_FOLDER, OUTPUT_CSV)
    f = time.time()
    finishtime =f-s
    print(f"finished in {finishtime} seconds ")
