# สรุปผลงานการพัฒนา Shopify Automation Tools

**สำหรับ:** ประกอบการประเมินผลงาน  
**ช่วงงานที่สรุป:** สิงหาคม–กันยายน 2026  
**วันที่จัดทำ:** 8 ตุลาคม 2026  
**Repository:** `Sonthep/shopify-automation-tools`

## 1. บทสรุปผู้บริหาร

พัฒนาและปรับปรุงชุดเครื่องมืออัตโนมัติสำหรับบริหารข้อมูลบน Shopify และ Google Sheets
ให้รองรับงานแบบเป็นระบบมากขึ้น ครอบคลุมการจัดการสินค้า ราคา สต็อก รูปภาพ PDF เมนู
และข้อมูลประกอบสินค้า โดยเน้นการลดงาน manual, จัดลำดับขั้นตอนการทำงานให้ชัดเจน,
รองรับการประมวลผลแบบ bulk และมี log สำหรับตรวจสอบย้อนหลัง

ผลงานเด่นในรอบนี้คือการเพิ่มระบบ export คำอธิบายสินค้าแบบภาษาอังกฤษและภาษาไทย
ลง Excel, จัดระเบียบ Google Apps Script ตามกระบวนการใช้งาน, เพิ่ม workflow แบบ
sequential สำหรับงานอัปเดตราคาและสต็อก และเพิ่มความพร้อมของโครงสร้าง repository
สำหรับการดูแลต่อและใช้งานซ้ำ

## 2. วัตถุประสงค์ของงาน

- ลดขั้นตอนการคัดลอกและอัปเดตข้อมูลสินค้าด้วยมือ
- เชื่อมโยงข้อมูลระหว่าง Shopify, Google Sheets และข้อมูลจากเว็บไซต์
- รองรับการทำงานกับข้อมูลจำนวนมากด้วย Bulk API และการประมวลผลเป็นชุด
- ทำให้ workflow ของราคาและสต็อกทำงานตามลำดับที่ถูกต้อง
- จัดเก็บผลลัพธ์ในรูปแบบที่ทีมสามารถตรวจสอบ แก้ไข และนำไปใช้ต่อได้
- จัดระเบียบโค้ดและเอกสารให้รองรับการบำรุงรักษาในระยะยาว

## 3. ขอบเขตงานและผลงานที่ดำเนินการ

### 3.1 ระบบ export คำอธิบายสินค้า EN/TH

เพิ่มสคริปต์ [`bulk_product/products/get_description.py`](./bulk_product/products/get_description.py)
สำหรับดึงคำอธิบายสินค้าออกจาก Shopify โดยมีความสามารถดังนี้

- เรียก Shopify Bulk Query เพื่อดึงข้อมูลสินค้าและ variant จำนวนมากในครั้งเดียว
- คัดเฉพาะสินค้าที่มี `custom.spapart_or_product` เป็น “สินค้า”
- ดึง `good_id`, SKU, Product GID และ Variant GID
- เก็บคำอธิบายภาษาอังกฤษจาก `descriptionHtml`
- ดึงคำแปลภาษาไทยจาก `translatableResource` แบบแบ่ง batch ละ 50 รายการ
- รวมข้อมูลภาษาไทยกลับเข้ากับแถวของสินค้าเดิม
- ส่งออกเป็น Excel พร้อมคอลัมน์มาตรฐาน 6 คอลัมน์
- รองรับ `--out` เพื่อกำหนดไฟล์ปลายทาง และ `--no-thai` เพื่อข้ามการดึงภาษาไทย

ตัวอย่างการใช้งาน:

```bash
py bulk_product/products/get_description.py
py bulk_product/products/get_description.py --out output/description_export.xlsx
py bulk_product/products/get_description.py --no-thai
```

ผลลัพธ์หลัก:

| คอลัมน์ | รายละเอียด |
|---|---|
| `custom.good_id` | รหัสสินค้า |
| `Variant SKU` | SKU ของ variant |
| `Product GID` | Shopify Product ID |
| `Variant GID` | Shopify Variant ID |
| `Body (HTML)` | คำอธิบายภาษาอังกฤษ |
| `Body (HTML) TH` | คำอธิบายภาษาไทย |

### 3.2 ปรับปรุง workflow อัปเดตสต็อก

เพิ่มการประมวลผลใน [`appscript/update inventory auto/get_inventory_web_stock_new.js`](./appscript/update%20inventory%20auto/get_inventory_web_stock_new.js)
เพื่อเตรียมข้อมูลจากชีตต้นทางไปยังชีต `Inventory` โดยอัตโนมัติ

- อ่าน Good ID, Variant SKU และ Inventory Item ID จากชีตต้นทาง
- สร้างหรือเตรียมชีตปลายทางให้มีจำนวนแถวและคอลัมน์เพียงพอ
- เขียนข้อมูลแบบ bulk แทนการเขียนทีละเซลล์
- เติมสูตร `XLOOKUP`, `VLOOKUP` และการตรวจสอบค่า update
- freeze header และล้างสูตร/ข้อมูลเก่าก่อนสร้างชุดข้อมูลใหม่
- บันทึกจำนวนแถวและสถานะการทำงานลงชีต log

### 3.3 จัดลำดับงานอัปเดตราคาและสต็อกแบบ Synchronous

เพิ่ม runner ใน [`appscript/update inventory auto/synchronous_update.js`](./appscript/update%20inventory%20auto/synchronous_update.js)
เพื่อควบคุมขั้นตอนที่ต้องทำต่อเนื่องกัน

**Price workflow**

1. ดึงข้อมูล stock/product export
2. แยกราคาอะไหล่ตามประเภทส่วนลด
3. รอให้สูตรใน Google Sheets คำนวณเสร็จ
4. ส่งคำสั่งอัปเดตราคาแบบ Bulk Mutation ขึ้น Shopify

**Inventory workflow**

1. ดึงข้อมูล inventory จากเว็บไซต์
2. เตรียมข้อมูลลงชีต `Inventory`
3. อัปเดตสต็อกขึ้น Shopify

ระบบมีการตรวจสอบว่าฟังก์ชันที่ต้องใช้มีอยู่จริง, บันทึกเวลาเริ่ม/จบ,
แสดงสถานะรายขั้นตอน และบันทึก error ลง log เมื่อเกิดข้อผิดพลาด

### 3.4 จัดระเบียบโครงสร้างสคริปต์และเอกสาร

ปรับโครงสร้างโฟลเดอร์ Google Apps Script ให้แยกตามวัตถุประสงค์การใช้งาน
เช่น inventory, price, SKU, status และ metafield รวมถึงปรับ README ให้สะท้อน
โครงสร้างจริงของ repository

เอกสาร [`README.md`](./README.md) และ
[`bulk_product/README.md`](./bulk_product/README.md) อธิบายภาพรวมโมดูล,
วิธีติดตั้ง, environment variables, คำสั่งใช้งาน และ workflow ที่เกี่ยวข้อง

## 4. แนวทางด้านเทคนิคและคุณภาพ

- ใช้ Shopify Admin GraphQL Bulk API สำหรับงานข้อมูลปริมาณมาก
- ใช้ batch query สำหรับคำแปลภาษาไทย เพื่อลดจำนวน request
- แยก configuration และ token ออกจาก source code ผ่าน environment variables
- ใช้ shared Shopify client และ utility ที่มีอยู่ใน repository
- รองรับ dry-run และ mutation audit log สำหรับสคริปต์ Python ที่เชื่อมต่อ Shopify
- ใช้ `pandas` และ `openpyxl` สำหรับจัดรูปแบบและส่งออก Excel
- มีการตรวจสอบ error ของ bulk operation และ user errors จาก GraphQL
- มี log ระดับ workflow เพื่อให้ตรวจสอบสถานะและปัญหาย้อนหลังได้
- จัดแยกสคริปต์ production ออกจากสคริปต์ทดลอง/debug

## 5. ผลลัพธ์และประโยชน์ต่อการทำงาน

### ต่อผู้ใช้งาน

- ได้ไฟล์ Excel คำอธิบายสินค้า EN/TH ที่พร้อมนำไปตรวจสอบหรือแก้ไขต่อ
- ลดงาน manual ในการรวบรวมข้อมูลสินค้าและคำแปล
- ลดความผิดพลาดจากการรันขั้นตอนราคา/สต็อกผิดลำดับ
- เห็นสถานะและผลการทำงานจาก log ได้ชัดเจนขึ้น

### ต่อทีมพัฒนาและการดูแลระบบ

- โครงสร้างไฟล์ค้นหาและส่งต่องานได้ง่ายขึ้น
- workflow สามารถนำกลับมาใช้ซ้ำและตั้งเวลาให้ทำงานอัตโนมัติได้
- แยกหน้าที่ของแต่ละสคริปต์ชัดเจน ลดการแก้ไขกระทบกัน
- มีเอกสารและตัวอย่างคำสั่งสำหรับ onboarding หรือส่งต่องาน
- รองรับการขยายไปยังงาน bulk อื่น ๆ โดยใช้แนวทางเดียวกัน

## 6. หลักฐานอ้างอิง

| รายการ | หลักฐาน |
|---|---|
| เพิ่มระบบ export คำอธิบายสินค้า | `bulk_product/products/get_description.py` |
| เพิ่ม workflow inventory | `appscript/update inventory auto/get_inventory_web_stock_new.js` |
| เพิ่ม workflow synchronous price/inventory | `appscript/update inventory auto/synchronous_update.js` |
| ปรับปรุงเอกสารโครงการ | `README.md`, `bulk_product/README.md` |
| Commit หลักของงานรอบล่าสุด | `83ae089 Organize automation scripts and add description export` |
| งานต่อเนื่องด้าน automation | commits `fc7a529`, `15a358a`, `11ac038` |

## 7. ข้อเสนอแนะสำหรับการพัฒนาต่อ

- เพิ่ม automated tests สำหรับการ parse JSONL, การ merge คำแปล และการจัดลำดับ workflow
- เพิ่มรายงานสรุปจำนวนสำเร็จ/ล้มเหลวแยกตามขั้นตอนในทุก workflow
- เพิ่มการตรวจสอบข้อมูลก่อนส่ง mutation เช่น SKU ซ้ำ, GID ไม่พบ และค่าราคาไม่ถูกต้อง
- กำหนด owner และคู่มือการตั้งค่า trigger สำหรับ Google Apps Script ให้ชัดเจน
- เก็บตัวชี้วัดก่อน/หลังใช้งานจริง เช่น เวลาที่ลดลง จำนวนรายการที่ประมวลผล
  และอัตราความผิดพลาด เพื่อวัดผลเชิงตัวเลขในรอบประเมินถัดไป

## 8. สรุปสำหรับการประเมิน

งานในรอบนี้มุ่งเน้นการเปลี่ยนงานที่ต้องทำซ้ำและมีหลายขั้นตอนให้เป็นระบบอัตโนมัติ
ที่ตรวจสอบได้ โดยเชื่อมต่อ Shopify กับ Google Sheets และระบบข้อมูลที่เกี่ยวข้อง
ผลลัพธ์ช่วยลดภาระงาน manual, เพิ่มความสม่ำเสมอของข้อมูล และวางโครงสร้างสำหรับ
การขยาย automation ในอนาคต ทั้งยังมีเอกสารและหลักฐานใน repository ที่สามารถตรวจสอบ
ย้อนกลับได้
