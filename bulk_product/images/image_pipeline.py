
import os
import queue
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
from PIL import Image, ImageFile
from rembg import remove, new_session
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

# ===== Safety for partially downloaded / large images =====
ImageFile.LOAD_TRUNCATED_IMAGES = True

SUPPORTED_EXT = ('.png', '.jpg', '.jpeg', '.webp')

def list_images(folder):
    files = []
    for root, _, filenames in os.walk(folder):
        for f in filenames:
            if f.lower().endswith(SUPPORTED_EXT):
                files.append(os.path.join(root, f))
    return files

def work_size(product_size):
    """ขนาดสูงสุดที่ต้องใช้ระหว่างประมวลผล
    - ผลลัพธ์สุดท้ายถูกย่อเหลือ product_size อยู่แล้ว เก็บไว้ 2 เท่าก็พอสำหรับ LANCZOS
    - ไม่ต่ำกว่า 1024 เพราะ isnet-general-use รับอินพุต 1024 -> mask เท่าเดิม"""
    return max(1024, product_size * 2)

def open_image_any(path, max_side):
    """เปิดรูป ย่อให้เหลือ max_side (ถ้าใหญ่กว่า) และแปลงเป็น RGBA"""
    with Image.open(path) as im:
        # JPEG: ให้ decoder ถอดรหัสที่ความละเอียดต่ำลง (1/2,1/4,1/8) แต่ไม่ต่ำกว่า max_side -> เร็วมาก
        if im.format == "JPEG":
            im.draft("RGB", (max_side, max_side))
        img = im.convert("RGBA")
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    # คงพฤติกรรมเดิม: เวอร์ชันเก่าส่ง PNG bytes ให้ rembg ซึ่งไม่มี EXIF จึงไม่หมุนรูปตาม EXIF
    img.info.pop("exif", None)
    return img

# ===== โมเดลลบพื้นหลัง =====
# isnet-general-use: ทำงานที่ 1024px เก็บชิ้นงานเส้นเล็ก (ท่อ, สาย) ได้ครบ ~1.3 วิ/รูป
# u2net: เร็วกว่า (~0.5 วิ/รูป) แต่ย่อเหลือ 320px ชิ้นงานเส้นเล็กจะจางหาย; ดีกับสินค้าสีขาวบนพื้นขาว
# (ไม่ใช้ค่าเริ่มต้นของ rembg รุ่นใหม่ = bria-rmbg เพราะช้ามาก ~18 วิ/รูป และกิน RAM จนเครื่องไม่พอ)
MODELS = ("isnet-general-use", "u2net")
# ช่วง alpha ที่ใช้ลบส่วนจาง (เช่น รอยขีดข่วนบนพื้นที่ isnet ติดมาบางๆ): <LO = โปร่งใส, >HI = ทึบ
ALPHA_CLEANUP = {"isnet-general-use": (60, 200)}

_sessions = {}
_sessions_lock = threading.Lock()

def get_session(model):
    """สร้าง rembg session ครั้งเดียวต่อโมเดล (ครั้งแรกอาจต้องดาวน์โหลดโมเดล)"""
    with _sessions_lock:
        if model not in _sessions:
            _sessions[model] = new_session(model)
        return _sessions[model]

def clean_alpha(img_rgba, lo, hi):
    """ยืด alpha: ค่าต่ำกว่า lo -> 0, สูงกว่า hi -> 255, ระหว่างนั้นไล่ระดับ (ขอบยังนุ่ม)"""
    a = np.asarray(img_rgba.getchannel("A"), dtype=np.float32)
    a = np.clip((a - lo) / (hi - lo), 0.0, 1.0) * 255.0
    img_rgba.putalpha(Image.fromarray(a.astype(np.uint8)))
    return img_rgba

def remove_bg(img_rgba, model):
    """ลบพื้นหลังด้วย rembg (ส่ง PIL Image ตรงๆ ไม่ต้อง encode/decode PNG)"""
    out = remove(img_rgba, session=get_session(model)).convert("RGBA")
    if model in ALPHA_CLEANUP:
        out = clean_alpha(out, *ALPHA_CLEANUP[model])
    return out

def place_on_canvas(img_rgba, canvas_size, product_size, bg_color=(255, 255, 255)):
    """ย่อภาพ (longest side = product_size) แล้ววางกึ่งกลางบน canvas สี่เหลี่ยม"""
    # ย่อโดยรักษาสัดส่วน
    img = img_rgba.copy()
    img.thumbnail((product_size, product_size), Image.LANCZOS)

    canvas = Image.new("RGB", (canvas_size, canvas_size), bg_color)
    px = (canvas_size - img.width) // 2
    py = (canvas_size - img.height) // 2
    canvas.paste(img, (px, py), img.split()[3])  # ใช้ alpha เป็น mask
    return canvas

def process_one_inplace(input_path, canvas_size, product_size, jpg_quality=85, model=MODELS[0]):
    """ประมวลผลทีละไฟล์และบันทึกทับไฟล์เดิมอย่างปลอดภัย"""
    src = open_image_any(input_path, work_size(product_size))
    no_bg = remove_bg(src, model)
    result = place_on_canvas(no_bg, canvas_size, product_size)

    ext = os.path.splitext(input_path)[1].lower()
    temp_path = input_path + ".tmp"

    if ext in (".jpg", ".jpeg"):
        result.save(temp_path, "JPEG", quality=jpg_quality, optimize=True)
    elif ext == ".png":
        result.save(temp_path, "PNG", optimize=True)
    elif ext == ".webp":
        result.save(temp_path, "WEBP", quality=jpg_quality, method=6)
    else:
        result.save(temp_path, "JPEG", quality=jpg_quality, optimize=True)

    os.replace(temp_path, input_path)

def run_pipeline(src_folder, canvas_size, product_size, jpg_quality, workers, model,
                 log_widget, progressbar, lbl_status, start_button):
    files = list_images(src_folder)
    total = len(files)
    if total == 0:
        messagebox.showwarning("ไม่พบไฟล์", "ไม่พบรูปภาพในโฟลเดอร์ต้นทาง")
        return

    progressbar["maximum"] = total
    progressbar["value"] = 0
    start_button.config(state="disabled")
    events = queue.Queue()

    def worker():
        try:
            get_session(model)  # โหลด/ดาวน์โหลดโมเดลก่อนเริ่ม จะได้ไม่ error ทุกไฟล์
        except Exception as e:
            events.put(("fatal", f"ไม่สามารถโหลดโมเดล {model} ได้\n{e}"))
            return
        # onnxruntime session ใช้ร่วมกันหลาย thread ได้; PIL decode/resize/save ปล่อย GIL
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(process_one_inplace, p, canvas_size, product_size, jpg_quality, model): p
                    for p in files}
            for fut in as_completed(futs):
                rel = os.path.relpath(futs[fut], src_folder)
                try:
                    fut.result()
                    events.put((True, f"✅ {rel}"))
                except Exception as e:
                    events.put((False, f"❌ {rel} | {e}"))
        events.put(None)

    state = {"done": 0, "errors": 0}

    def poll():
        # อัปเดต UI จาก main thread เท่านั้น (tkinter ไม่ thread-safe)
        try:
            while True:
                ev = events.get_nowait()
                if ev is None:
                    finish()
                    return
                if ev[0] == "fatal":
                    lbl_status.config(text="ผิดพลาด: โหลดโมเดลไม่สำเร็จ")
                    start_button.config(state="normal")
                    messagebox.showerror("rembg error", ev[1])
                    return
                ok, msg = ev
                state["done"] += 1
                state["errors"] += 0 if ok else 1
                log_widget.insert(tk.END, msg + "\n")
        except queue.Empty:
            pass
        progressbar["value"] = state["done"]
        lbl_status.config(text=f"กำลังประมวลผล {state['done']}/{total} ไฟล์ ({model})")
        log_widget.see(tk.END)
        root.after(100, poll)

    def finish():
        done, errors = state["done"], state["errors"]
        progressbar["value"] = done
        lbl_status.config(text=f"เสร็จสิ้น {done}/{total} ไฟล์")
        log_widget.see(tk.END)
        start_button.config(state="normal")
        summary = f"🎉 เสร็จสิ้น: {done - errors}/{total} ไฟล์สำเร็จ, ผิดพลาด {errors} ไฟล์\n\nโฟลเดอร์ที่ทำงาน:\n{src_folder}\n(บันทึกทับไฟล์เดิมทั้งหมด)"
        messagebox.showinfo("สรุปผล", summary)

    threading.Thread(target=worker, daemon=True).start()
    root.after(100, poll)

# ========================= GUI =========================
root = tk.Tk()
root.title("BG Remover → 800x800 Canvas (with Progress)")
root.geometry("760x500")

# เลือกโฟลเดอร์ต้นทาง
frm_sel = tk.Frame(root)
frm_sel.pack(fill="x", padx=12, pady=(12, 6))

src_var = tk.StringVar(value=r"U:\25.WEBSITE\Sp_Website\รูปภาพอะไหล่ 09-07-69\รูปภาพอะไหล่ 09-07-69")

def pick_src():
    p = filedialog.askdirectory(title="📂 เลือกโฟลเดอร์ต้นทาง")
    if p:
        src_var.set(p)

tk.Label(frm_sel, text="โฟลเดอร์ต้นทาง:").grid(row=0, column=0, sticky="w")
tk.Entry(frm_sel, textvariable=src_var, width=70).grid(row=0, column=1, padx=6)
tk.Button(frm_sel, text="เลือก...", command=pick_src).grid(row=0, column=2)

# ตั้งค่า Canvas/Product size
frm_cfg = tk.Frame(root)
frm_cfg.pack(fill="x", padx=12, pady=6)

canvas_var = tk.IntVar(value=800)
product_var = tk.IntVar(value=500)
quality_var = tk.IntVar(value=85)
workers_var = tk.IntVar(value=2)
model_var = tk.StringVar(value=MODELS[0])
MAX_WORKERS = 4  # rembg ใช้ทุก core อยู่แล้ว + แต่ละ thread กิน RAM ~1GB: เกินนี้ช้าลงและเสี่ยง RAM ไม่พอ

tk.Label(frm_cfg, text="Canvas (px):").grid(row=0, column=0, sticky="w")
tk.Entry(frm_cfg, textvariable=canvas_var, width=8).grid(row=0, column=1, padx=(6,18))

tk.Label(frm_cfg, text="Product (px):").grid(row=0, column=2, sticky="w")
tk.Entry(frm_cfg, textvariable=product_var, width=8).grid(row=0, column=3, padx=(6,18))

tk.Label(frm_cfg, text="JPEG quality:").grid(row=0, column=4, sticky="w")
tk.Entry(frm_cfg, textvariable=quality_var, width=6).grid(row=0, column=5, padx=(6,18))

tk.Label(frm_cfg, text="Threads:").grid(row=0, column=6, sticky="w")
tk.Entry(frm_cfg, textvariable=workers_var, width=4).grid(row=0, column=7, padx=(6,18))

tk.Label(frm_cfg, text="Model:").grid(row=1, column=0, sticky="w", pady=(6,0))
ttk.Combobox(frm_cfg, textvariable=model_var, values=MODELS, state="readonly", width=20).grid(
    row=1, column=1, columnspan=3, sticky="w", padx=6, pady=(6,0))
tk.Label(frm_cfg, text="isnet = แม่นกว่า (ชิ้นงานเส้นเล็ก) | u2net = เร็วกว่า (ลองใช้ถ้าสินค้าสีขาวขาดหาย)",
         fg="gray").grid(row=1, column=4, columnspan=4, sticky="w", pady=(6,0))

# Log + Progress
frm_prog = tk.Frame(root)
frm_prog.pack(fill="both", expand=True, padx=12, pady=6)

log = tk.Text(frm_prog, height=14)
log.pack(fill="both", expand=True)

status = tk.Label(root, text="พร้อมเริ่มทำงาน", anchor="w")
status.pack(fill="x", padx=12)

pb = ttk.Progressbar(root, mode="determinate")
pb.pack(fill="x", padx=12, pady=(2,12))

# ปุ่มเริ่ม
def start():
    src = src_var.get().strip()
    if not src or not os.path.isdir(src):
        messagebox.showerror("Error", "กรุณาเลือกโฟลเดอร์ต้นทางที่ถูกต้อง")
        return
    if not messagebox.askyesno("ยืนยัน", "สคริปต์จะประมวลผลทุก sub folder และบันทึกทับไฟล์เดิมทั้งหมด\nต้องการดำเนินการต่อหรือไม่?"):
        return
    try:
        csize = int(canvas_var.get())
        psize = int(product_var.get())
        q = int(quality_var.get())
        w = max(1, int(workers_var.get()))
    except:
        messagebox.showerror("Error", "ค่าที่กรอกต้องเป็นตัวเลข")
        return
    if w > MAX_WORKERS:
        messagebox.showwarning(
            "Threads",
            f"Threads สูงสุด {MAX_WORKERS} (แนะนำ 2)\nใช้มากกว่านี้จะช้าลงและเสี่ยง RAM ไม่พอ\nจะใช้ {MAX_WORKERS} threads แทน")
        w = MAX_WORKERS
        workers_var.set(w)
    if psize > csize:
        if not messagebox.askyesno("ยืนยัน", "ขนาด Product ใหญ่กว่า Canvas — ต้องการดำเนินการต่อหรือไม่?"):
            return
    run_pipeline(src, csize, psize, q, w, model_var.get(), log, pb, status, btn)

btn = tk.Button(root, text="▶ เริ่มประมวลผล", command=start)
btn.pack(pady=(0,10))

root.mainloop()

