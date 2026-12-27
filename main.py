import os
import uuid
import subprocess
from pathlib import Path
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
from PIL import Image
from docx import Document
from docx2pdf import convert as docx2pdf_convert

app = FastAPI(title="Converter API")

UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = Path("outputs")
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

SUPPORTED_DOCX = {".docx"}
SUPPORTED_IMAGE = {".png", ".jpg", ".jpeg"}

@app.get("/")
def root():
    return {"message": "Converter API is running. Use /docs to see endpoints."}

@app.post("/convert/docx-to-pdf")
async def convert_docx_to_pdf(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_DOCX:
        raise HTTPException(status_code=400, detail=f"Поддерживается только DOCX. Получено: {ext}")
    
    file_id = str(uuid.uuid4())
    input_path = UPLOAD_DIR / f"{file_id}{ext}"
    output_path = OUTPUT_DIR / f"{file_id}.pdf"
    
    with open(input_path, "wb") as f:
        f.write(await file.read())
    
    # 1. Пробуем LibreOffice (если установлен)
    libreoffice_paths = [
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]
    soffice = None
    for p in libreoffice_paths:
        if os.path.exists(p):
            soffice = p
            break
    
    converted = False
    
    if soffice:
        try:
            result = subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(OUTPUT_DIR), str(input_path)],
                capture_output=True, text=True, timeout=60
            )
            if result.returncode == 0 and output_path.exists():
                converted = True
        except Exception:
            pass
    
    # 2. Если LibreOffice не сработал — пробуем Word (docx2pdf)
    if not converted:
        try:
            docx2pdf_convert(str(input_path), str(output_path))
            if output_path.exists():
                converted = True
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Не удалось конвертировать: {str(e)}")
    
    if not converted:
        raise HTTPException(status_code=500, detail="PDF не был создан. Установите LibreOffice или Microsoft Word.")
    
    return {"file_id": file_id, "download_url": f"/download/{file_id}"}

@app.post("/convert/image")
async def convert_image(file: UploadFile = File(...), target_format: str = "JPEG"):
    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_IMAGE:
        raise HTTPException(status_code=400, detail=f"Поддерживаются только PNG/JPEG. Получено: {ext}")
    
    target_format = target_format.upper()
    if target_format not in {"PNG", "JPEG", "JPG"}:
        raise HTTPException(status_code=400, detail="target_format должен быть PNG или JPEG")
    
    file_id = str(uuid.uuid4())
    input_path = UPLOAD_DIR / f"{file_id}{ext}"
    out_ext = ".jpg" if target_format in {"JPEG", "JPG"} else ".png"
    output_path = OUTPUT_DIR / f"{file_id}{out_ext}"
    
    with open(input_path, "wb") as f:
        f.write(await file.read())
    
    try:
        img = Image.open(input_path)
        if target_format in {"JPEG", "JPG"} and img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.save(output_path, format="JPEG" if target_format in {"JPEG", "JPG"} else "PNG")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка обработки изображения: {e}")
    
    return {"file_id": file_id, "download_url": f"/download/{file_id}"}

@app.get("/download/{file_id}")
def download(file_id: str):
    for ext in (".pdf", ".jpg", ".png"):
        path = OUTPUT_DIR / f"{file_id}{ext}"
        if path.exists():
            return FileResponse(path, filename=path.name)
    raise HTTPException(status_code=404, detail="Файл не найден")
