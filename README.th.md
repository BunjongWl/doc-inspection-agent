# doc-inspection-agent

[English](README.md) · **ไทย**

ตัวช่วยตรวจสอบเอกสารที่ปรับแต่งได้ อ่านเอกสาร ตรวจเทียบกับกฎของแต่ละโปรไฟล์ แล้วส่งผลให้บุคคลตรวจทานและยืนยันก่อนบันทึก

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)

## เกี่ยวกับโปรเจกต์

`doc-inspection-agent` เป็นผู้ช่วยตรวจสอบเอกสาร สร้างขึ้นเป็นโปรเจกต์ส่งท้ายรายวิชา "Mini AI Agent Engineering"
โดยแยกการอ่านเอกสาร การวิเคราะห์ตามกฎ และการยืนยันโดยมนุษย์ออกจากกันชัดเจน และรองรับสามโหมดการทำงาน

| โหมด | ข้อมูลนำเข้า | สิ่งที่ระบบทำ |
|---|---|---|
| `IMAGE_VS_IMAGE` | เอกสาร `Bill` + `Inv` + `PO` หรือชุดใบแจ้งหนี้/ใบสั่งซื้อสองฉบับ (PDF หรือ PNG) | เทียบเลขที่เอกสาร รายการ สินค้า จำนวน และยอดรวมทั้งชุด |
| `IMAGE_VS_API` | เอกสารหนึ่งฉบับพร้อมเลขอ้างอิงสัญญา | ดึงข้อมูลอ้างอิงจาก Mock Reference API แล้วเทียบกับเอกสาร |
| `IMAGE_TO_RECORD` | แบบฟอร์มที่กรอกแล้วหนึ่งฉบับ (PDF หรือ PNG) | สกัดฟิลด์ออกมาเป็นเรกคอร์ดสำหรับให้บุคคลตรวจทานและส่งออก CSV |

อัปโหลดเอกสารได้ทั้ง `.pdf` และ `.png` ระบบจะแปลง PDF เป็น PNG ของหน้าแรกในหน่วยความจำด้วย `pypdfium2`
และไม่เก็บไฟล์ต้นฉบับไว้

โมเดลภาษาช่วยตีความข้อมูลที่ไม่มีโครงสร้างและจับคู่ความหมาย แต่ระบบจะบันทึกหรือส่งออกเฉพาะรายการที่บุคคลยืนยันแล้วเท่านั้น
AI ไม่เคยอนุมัติสิ่งใดด้วยตัวเอง เวอร์ชันสาธารณะนี้ใช้ข้อมูลตัวอย่างและบริการจำลองเท่านั้น

## การรับประกัน Human-in-the-Loop

- การตรวจทุกครั้งจบที่สถานะ `NEEDS_REVIEW` หรือ `READY_TO_APPROVE` ซึ่งทั้งสองสถานะยังไม่บันทึกข้อมูลใดด้วยตัวเอง
- คำขอยืนยันที่ยังมีฟิลด์บังคับหรือรายการตรวจที่ไม่ผ่านจะถูกปฏิเสธด้วย `409 Conflict` ผู้ตรวจต้องแก้ไขฟิลด์ (หรือสั่งตรวจซ้ำ) ก่อน
- การยืนยันเป็นการกระทำที่ระบุผู้กระทำ (actor) และเหตุผล และถูกบันทึกลง audit trail แบบ append-only พร้อมทุกการแก้ไขและการตรวจซ้ำก่อนหน้า
- เฉพาะเรกคอร์ดสถานะ `CONFIRMED` เท่านั้นที่ถูกส่งออกในไฟล์ CSV และ JSON โดยสร้างไฟล์เมื่อมีการร้องขอ ไม่มีเรกคอร์ดที่ยังไม่ยืนยันหลุดออกจากระบบ

## สถาปัตยกรรม

- **Frontend** — Next.js (App Router) + Tailwind CSS ให้บริการที่พอร์ต `3098` และ proxy `/api/*` กับ `/backend-health` ไปยังแบ็กเอนด์ผ่าน `next.config.mjs`
- **Backend** — FastAPI + Pydantic ให้บริการที่พอร์ต `8098` ดูแล inspection services, profile registry, review service, export service และ provider adapter
- **Storage** — SQLite จัดเก็บ inspection ที่รอตรวจในตารางหนึ่ง และทุกการกระทำของมนุษย์ในตาราง `audit_events` ไฟล์ฐานข้อมูลอยู่ที่ `backend/data/inspection.sqlite3` ตามค่าเริ่มต้น
- **Providers** — ค่าเริ่มต้นเป็น `mock` หรือใช้ `live` ผ่าน endpoint แบบ OpenAI-compatible ทั้ง Vision OCR และ Reasoning LLM โดยตั้งค่าจาก environment variable ทั้งหมด
- **Profiles** — ไฟล์ JSON ใต้ `backend/data/profiles/` แก้ไขได้ผ่าน Profile Studio ที่ `/profiles` หรือผ่าน profile API และโปรไฟล์ยังประกาศนโยบายภาษาธรรมชาติ `ai_policies` ได้ ซึ่ง review service จะประเมินเป็นรายการตรวจเพิ่มเติม
- **Evaluation** — ชุดทดสอบสังเคราะห์ 22 เคส ที่วิ่งทั้งโหมดการทำงานและสิบ agentic case ผ่าน HTTP route จริงด้วย `TestClient` และตรวจผลการจับคู่ สมาชิกใน CSV และการป้องกันการยืนยันก่อนกำหนด รวมถึงสองเคสที่รันด้วย `locale="th"`

```text
backend/
  app/            FastAPI app, routes, services, providers, profiles registry, SQLite access
  data/           profiles, fixtures และฐานข้อมูล SQLite (ไฟล์ฐานข้อมูลถูก gitignore)
  tests/          ชุดทดสอบ pytest รวมถึง benchmark ประเมินผล Phase 3
frontend/
  src/app/        หน้า Next.js: / (รับเอกสาร ตรวจทานและยืนยันที่มี 3 มุมมอง ประวัติล่าสุด),
                  /exports (ตาราง CSV ฟีด JSON API) และ /profiles (Profile Studio)
  src/components/ InfoTooltip และแถบเมนูย่อยที่ใช้ร่วมกัน พร้อมคอมโพเนนต์รับเอกสาร ตรวจทาน ส่งออก และแก้ไขโปรไฟล์
  src/lib/        ไคลเอนต์แบ็กเอนด์แบบมีชนิดข้อมูล และตัวช่วยจัดการเอกสาร
  src/styles/     ดีไซน์โทเคนที่ใช้ร่วมกัน
```

พอร์ตคงที่ของโปรเจกต์: Frontend `3098` และ Backend `8098` ทั้งตอนพัฒนาและตอนใช้งานจริง ห้ามแก้พอร์ตในที่เดียวโดยไม่แก้ที่อื่นด้วย

## สิ่งที่ต้องเตรียม

- **Python 3.10+** (`backend/pyproject.toml` กำหนด `>=3.10`)
- **Node.js 20+** และ npm
- Git

โหมด `mock` ไม่ต้องใช้บริการ OCR หรือ LLM ใด ๆ

## เริ่มต้นอย่างรวดเร็วจาก Clean Clone

ทุกคำสั่งรันจากโฟลเดอร์รากของรีโป บน Windows ใช้รูปแบบ `backend\.venv\Scripts\...` ส่วน macOS และ Linux ใช้ `backend/.venv/bin/...` แทน

### 1. โคลนและเข้าโฟลเดอร์โปรเจกต์

```bash
git clone <your-fork-url> doc-inspection-agent
cd doc-inspection-agent
```

### 2. แบ็กเอนด์

```bash
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

สร้างไฟล์ environment ของแบ็กเอนด์จาก template ที่ track ไว้

```bash
copy .env.example .env
```

(บน macOS และ Linux ใช้ `cp .env.example .env`) template ตั้งค่าให้แบ็กเอนด์ผูกกับ `127.0.0.1:8098`
ให้ frontend origin เป็น `http://localhost:3098` และโหมดผู้ให้บริการเป็น `mock` ไว้แล้ว
แก้ไฟล์สำเนานี้เฉพาะเมื่อจะใช้ผู้ให้บริการแบบ live และห้าม commit ไฟล์นี้

เริ่ม API จากโฟลเดอร์รากของรีโป

```bash
backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8098 --reload
```

ไฟล์ SQLite และตารางจะถูกสร้างเมื่อใช้งานครั้งแรกใต้ `backend/data/` ไฟล์ฐานข้อมูลถูก gitignore ลบไฟล์ทิ้งได้เพื่อเริ่มประวัติการตรวจใหม่

### 3. Frontend

```bash
copy frontend\.env.example frontend\.env.local
npm --prefix frontend install
npm --prefix frontend run dev
```

(บน macOS และ Linux ใช้ `cp frontend/.env.example frontend/.env.local`) frontend ฟังที่ `http://localhost:3098`
และ proxy API ไปยัง `BACKEND_BASE_URL` ซึ่งค่าเริ่มต้นคือ `http://127.0.0.1:8098`

### 4. ตรวจสอบว่าใช้งานได้

```bash
curl http://127.0.0.1:8098/health
curl http://127.0.0.1:8098/api/runtime
```

`/health` ตอบ `{"status":"ok"}` และ `/api/runtime` รายงานโหมดผู้ให้บริการที่ใช้งานอยู่ พร้อมสถานะว่าตั้งค่า OCR และ LLM endpoint ไว้หรือไม่
เปิด `http://localhost:3098` สำหรับหน้าตรวจสอบเอกสาร `http://localhost:3098/exports` สำหรับส่งออก CSV และ JSON ที่ยืนยันแล้ว และ `http://localhost:3098/profiles` สำหรับ Profile Studio

## การตั้งค่า — โหมด mock กับ live

แบ็กเอนด์อ่าน `.env` จากโฟลเดอร์ที่รันคำสั่ง (โฟลเดอร์รากของรีโปเมื่อทำตาม quickstart)
`INSPECTION_PROVIDER_MODE=mock` เป็นค่าเริ่มต้นที่ปลอดภัยและไม่ต้องใช้บริการภายนอก ตั้งเป็น `live`
เพื่อใช้ OCR endpoint และ reasoning endpoint แบบ OpenAI-compatible

| ตัวแปร | หน้าที่ | ค่าเริ่มต้น |
|---|---|---|
| `BACKEND_HOST` | อินเทอร์เฟซที่ API ผูกอยู่ | `127.0.0.1` |
| `BACKEND_PORT` | พอร์ตแบ็กเอนด์ | `8098` |
| `FRONTEND_PORT` | พอร์ตที่ใช้สร้าง allowed origins | `3098` |
| `ALLOWED_ORIGINS` | CORS origins คั่นด้วยจุลภาค | `http://localhost:3098,http://127.0.0.1:3098` |
| `DATABASE_PATH` | ที่อยู่ไฟล์ SQLite | `backend/data/inspection.sqlite3` |
| `INSPECTION_PROVIDER_MODE` | `mock` หรือ `live` | `mock` |
| `OCR_API_BASE` | Base URL ของ Vision OCR เช่น `https://your-ocr-gateway.example/v1` | ว่าง |
| `OCR_API_KEY` | API key ของ Vision OCR | ว่าง |
| `OCR_MODEL` | ชื่อโมเดล Vision OCR | ว่าง |
| `OCR_API_STYLE` | รูปแบบการส่งข้อมูล OCR: `auto`, `openai`, `openai_markdown` หรือ `ollama_markdown` | `auto` |
| `AI_API_BASE` | Base URL สำรองสำหรับทั้งสองผู้ให้บริการ เมื่อ `OCR_API_BASE` หรือ `LLM_API_BASE` ว่าง | ว่าง |
| `AI_API_KEY` | API key สำรองสำหรับทั้งสองผู้ให้บริการ | ว่าง |
| `AI_MODEL` | ชื่อโมเดลสำรองสำหรับทั้งสองผู้ให้บริการ | ว่าง |
| `LLM_API_BASE` | Base URL ของ reasoning endpoint เช่น `https://your-llm-gateway.example/v1` | ว่าง |
| `LLM_API_KEY` | API key ของ Reasoning LLM | ว่าง |
| `LLM_MODEL` | ชื่อโมเดล Reasoning LLM | ว่าง |
| `PROVIDER_TIMEOUT_SEC` | เวลาหมดอายุต่อคำขอของผู้ให้บริการ live ทั้งสองตัว | `30` |

`OCR_API_STYLE` เลือกวิธีอ่านหน้าของผู้ให้บริการ OCR แบบ live

- `openai` ใช้เส้นทาง OpenAI Vision ขั้นเดียว ส่งภาพหน้าไปที่ `OCR_API_BASE` เป็นคำขอ `chat/completions` แล้วรับ JSON สุดท้ายในคำตอบเดียว
- `openai_markdown` ใช้เส้นทางสองขั้นสำหรับโมเดล OCR แบบ Markdown ที่ให้บริการหลัง API แบบ OpenAI-compatible ที่มีการยืนยันตัวตน (เช่น Typhoon OCR ที่โฮสต์ไว้ หรือ vLLM ที่ให้บริการโมเดล OCR Markdown) ขั้นที่ 1 ส่งภาพหน้าและ prompt v1.5 ฉบับเต็มไปที่ route `chat/completions` ของ `OCR_API_BASE` พร้อม `Authorization: Bearer <OCR_API_KEY>` แล้วอ่านคำตอบ Markdown เก็บเป็นข้อความดิบ ขั้นที่ 2 ส่ง Markdown นั้นไปที่ `LLM_API_BASE` เพื่อขอ JSON ตามโปรไฟล์
- `ollama_markdown` ใช้เส้นทางสองขั้นเดียวกันกับโมเดล OCR ที่ Ollama ให้บริการ ขั้นที่ 1 ส่งภาพหน้าและ prompt v1.5 ฉบับเต็มไปที่ route `/api/chat` ของโฮสต์ใน `OCR_API_BASE` แล้วอ่านคำตอบ Markdown ขั้นที่ 2 ส่ง Markdown นั้นไปที่ `LLM_API_BASE` โดยปิด thinking ผ่าน `/no_think` และ `chat_template_kwargs` เพื่อขอ JSON ตามโปรไฟล์ หาก LLM ปฏิเสธ `chat_template_kwargs` ด้วย HTTP `400` ระบบจะลองใหม่หนึ่งครั้งโดยไม่ส่งค่านั้น
- `auto` ซึ่งเป็นค่าเริ่มต้น จะเลือก `openai_markdown` เมื่อ `OCR_API_BASE` มี `opentyphoon.ai` หรือ `OCR_MODEL` มี `ocr-markdown`; เลือก `ollama_markdown` เมื่อ `OCR_MODEL` มี `typhoon-ocr` เป็นโมเดลตระกูล `scb10x/`, base URL มี `11434` หรือไม่ได้ตั้ง key; เลือก `openai_markdown` สำหรับโมเดล `typhoon-ocr` อื่นที่มี key; และเลือก `openai` ในกรณีอื่น

`AI_API_BASE`, `AI_API_KEY` และ `AI_MODEL` จะเติมค่าที่ว่างให้กับตัวแปรรายผู้ให้บริการ จึงใช้ endpoint เดียวและ key เดียวขับเคลื่อนทั้ง OCR และ reasoning หรือทั้งสองอย่างได้
เมื่อรูปแบบ OCR เป็น `openai` และไม่ได้ตั้ง `LLM_API_BASE` หรือ `LLM_MODEL` ระบบจะใช้ VLM ขั้นเดียวตัวเดียวกันกับงาน reasoning

สูตรตั้งค่าที่คัดลอกไปใช้ได้ทันที

**Preset A** — ไม่มี GPU ใช้บริการจำลอง (ค่าเริ่มต้นที่ปลอดภัย)

```bash
INSPECTION_PROVIDER_MODE=mock
```

**Preset B** — ใช้ VLM โลคอลตัวเดียว หรือ cloud API key ตัวเดียว

```bash
INSPECTION_PROVIDER_MODE=live
AI_API_BASE=https://your-single-model-gateway.example/v1
AI_API_KEY=your-api-key-here
AI_MODEL=your-vision-model
```

`/api/runtime` จะรายงาน `"topology": "single_model"` สำหรับรูปแบบนี้ และทั้งสามโหมดทำงานได้

**Preset C** — แยก OCR และ reasoning โดยใช้โมเดล Ollama Markdown OCR ในเครื่อง

```bash
INSPECTION_PROVIDER_MODE=live
OCR_API_STYLE=auto
OCR_API_BASE=http://your-ollama-host.example:11434
OCR_MODEL=scb10x/typhoon-ocr1.5-3b
OCR_API_KEY=
LLM_API_BASE=https://your-llm-gateway.example/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=your-reasoning-model
```

**Preset C** — ใช้ cloud หรือ vLLM Markdown OCR endpoint ที่มีการยืนยันตัวตนแทน Ollama

```bash
INSPECTION_PROVIDER_MODE=live
OCR_API_STYLE=openai_markdown
OCR_API_BASE=https://your-ocr-gateway.example/v1
OCR_API_KEY=your-api-key-here
OCR_MODEL=your-ocr-markdown-model
LLM_API_BASE=https://your-llm-gateway.example/v1
LLM_API_KEY=your-api-key-here
LLM_MODEL=your-reasoning-model
```

`GET /api/runtime` รายงาน `provider_mode`, `topology` (`mock`, `unconfigured`, `ocr_only`, `llm_only`, `single_model` หรือ `split_ocr_llm`), `ocr_api_style` ที่เลือกใช้, `ocr_configured`, `llm_configured`, `ocr_auth_configured` และ `llm_auth_configured` โดยไม่ส่งคืน URL, API key หรือชื่อโมเดล

รูปแบบสองขั้นทั้งสองแบบต้องมี endpoint ขั้นที่ 2 เมื่อ `LLM_API_BASE`/`LLM_MODEL` และ `AI_*` ว่างทั้งหมด หรือเมื่อขั้นใดขั้นหนึ่งล้มเหลว การตรวจจะยังถูกจัดเก็บเป็น `NEEDS_REVIEW` พร้อม WARNING

ความล้มเหลวในโหมด live ไม่ทำให้ข้อมูลเสียหาย หากการเรียก OCR หมดเวลาหรือเชื่อมต่อไม่ได้ การตรวจจะถูกเก็บเป็น `NEEDS_REVIEW` พร้อม `ocr_provider_status` WARNING และเหตุผล หากการเรียก reasoning ล้มเหลวหรือยังไม่ได้ตั้ง endpoint checklist จะถอยกลับไปใช้กฎที่กำหนดไว้ในโปรไฟล์ ซึ่งให้ผลแน่นอนทุกครั้ง

ไฟล์ `frontend/.env.local` เก็บ `PORT`, `BACKEND_BASE_URL`, `NEXT_PUBLIC_BACKEND_PORT`, `NEXT_PUBLIC_FRONTEND_PORT` และ `ALLOWED_DEV_ORIGINS` แบบไม่บังคับ (รายชื่อโฮสต์คั่นด้วยจุลภาคที่ Next.js dev server ยอมรับสำหรับคำขอข้ามต้นกำเนิด โดย `localhost` และ `127.0.0.1` ได้รับอนุญาตเสมอ) โดย commit เฉพาะ template `frontend/.env.example`

## การใช้งานเว็บ

เมนูหลักด้านบนมีสามหมวด:

| เมนูหลัก | เส้นทาง | เมนูย่อย |
|---|---|---|
| `Document inspection` | `/` | `Document intake`, `Review & Confirm` และ `Recent History` |
| `Exports` | `/exports` | `CSV Table` และ `JSON API Feed` |
| `Profile Studio` | `/profiles` | `General & Fields`, `Rules & Focus`, `Warnings & API`, `Schema & Status Guide` และ `AI Rule Assistant` |

แต่ละหน้าแสดงเมนูย่อยเป็นแถบแท็บแนวนอน จึงเห็นงานทีละส่วนอย่างชัดเจน

คำอธิบายวิธีใช้ย้ายไปอยู่ในไอคอน `InfoTooltip` (`ⓘ`) แทนย่อหน้าอธิบายในหน้า: ไอคอนจะเปิดข้อความเมื่อวางเมาส์ เมื่อโฟกัสด้วยคีย์บอร์ด และเมื่อแตะบนมือถือ และปิดด้วย `Escape` หรือคลิกนอกไอคอน หน้าจอเริ่มต้นเป็นภาษาไทย (`lang="th"`) และทุก tooltip เปลี่ยนตามภาษาที่เลือก การย่อหน้าแบบเดียวกันนี้ทำให้ `/`, `/exports` และ `/profiles` จบในหนึ่งหน้าจอเดสก์ท็อป โดยหน้า `Review & Confirm` แบ่งเป็นสามมุมมองย่อย คือ `Summary & Confirm`, `Fields & Edit` และ `AI Memo & Copilot` ส่วน `Profile Studio` แสดงการ์ดเดียวและใช้แถบเลือกโปรไฟล์แนวนอนในการ์ดนั้นแทนตารางการ์ดหลายใบ

1. เปิด `Document inspection` (`/`) แล้วเลือกหนึ่งในสามโปรไฟล์ตัวอย่างในเมนูย่อย `Document intake` ป้าย runtime จะบอกว่าแบ็กเอนด์อยู่ในโหมด `mock` หรือ `live`
2. เพิ่มเอกสารที่ต้องใช้เป็นไฟล์ PDF หรือ PNG หรือถ่ายภาพจากกล้องสำหรับ PNG โปรไฟล์ `IMAGE_VS_IMAGE` ยังรับเอกสาร `Bill`/`Inv`/`PO` ฉบับที่สามเพิ่มได้สำหรับชุดวางบิลสามฉบับ
3. รันการตรวจสอบ หน้าจะย้ายไปเมนูย่อย `Review & Confirm` และเปิดมุมมองย่อย `Summary & Confirm` โดยแท็บแสดงอัตราการผ่าน ผลลัพธ์จะแสดงแต่ละกฎพร้อม `PASS`, `FAIL` หรือ `WARNING` ค่าที่สกัดได้ และเหตุผลเบื้องหลังทุกการตรวจ
4. เปิด `Fields & Edit` เพื่อแก้ไขฟิลด์ใดก็ได้พร้อมระบุผู้แก้และเหตุผล แล้วสั่งตรวจซ้ำ และดู audit trail ได้ในมุมมองย่อยเดียวกัน ส่วน `AI Memo & Copilot` รวม agent step trace, `anomalies`, ร่างบันทึกถึงผู้ขาย และ Copilot การแก้ไขและการตรวจซ้ำถูกบันทึกใน audit trail
5. ยืนยันใน `Summary & Confirm` เมื่อการตรวจทานครบถ้วนแล้วเท่านั้น การยืนยันก่อนกำหนดจะถูกปฏิเสธด้วย `409` ตราบใดที่ยังมีค่าบังคับหรือรายการตรวจที่ยังไม่ผ่าน
6. เปิดเมนูย่อย `Recent History` เพื่อเปิดผลตรวจที่จัดเก็บไว้หรือยืนยันแล้วอีกครั้งโดยไม่ต้องอัปโหลดเอกสารใหม่
7. เปิด `Exports` (`/exports`) แล้วใช้เมนูย่อย `CSV Table` หรือ `JSON API Feed` การส่งออกทั้งสองแบบมีเฉพาะแถว `CONFIRMED`
8. เปิด `Profile Studio` (`/profiles`) เลือกโปรไฟล์จากแถบเลือกแนวนอนในการ์ด Studio เดียว แล้วสลับระหว่าง `General & Fields`, `Rules & Focus`, `Warnings & API`, `Schema & Status Guide` และ `AI Rule Assistant` การแก้ไขที่ยังไม่บันทึกจะอยู่ใน draft ร่วมกัน และทุกการบันทึกจะถูกตรวจสอบโดยแบ็กเอนด์ก่อนแทนที่โปรไฟล์เดิม รวมถึงสวิตช์ตรวจทีละกฎ (per-rule focus checks), การตรวจลายเซ็น (signature presence) และ integration endpoint เช่น `export_endpoint` กับ `lookup_api`

### งานเอเจนต์ (Agentic workflows)

- **Smart Agent Dropzone** (ที่ `/` เมนูย่อย `Document intake`): ลากไฟล์ PDF หรือ PNG ที่ยังไม่ติดป้าย 1–5 ไฟล์ แล้ว `POST /api/agent/triage` จะจำแนกบทบาทของแต่ละเอกสาร เลือกโปรไฟล์ `IMAGE_VS_IMAGE`, `IMAGE_VS_API` หรือ `IMAGE_TO_RECORD` ดึงใบสั่งซื้อที่ขาดจาก Mock PO ETL lookup และจัดเก็บผลตรวจ ผลที่จัดเก็บยังหยุดที่ `NEEDS_REVIEW` หรือ `READY_TO_APPROVE` และต้องมีคนกดยืนยัน
- **Agent Step Trace และ `anomalies`** (ที่ `Review & Confirm`): ผลตรวจทุกครั้งเก็บลำดับ `agent_steps` ได้แก่ classify, ค้นหา PO หรือสัญญา, สแกนเลขเอกสารซ้ำ, ตรวจคณิตศาสตร์ของบรรทัด, ตรวจ `ai_policies` และสังเคราะห์บันทึก พร้อม `anomalies` ที่เครื่องมือพบ เช่น `duplicate_document_history`, `line_math_discrepancy` และ `unsigned_document` เครื่องมือเพียงรายงาน ผลการยืนยันยังขึ้นกับ checklist และคนตรวจ
- **นโยบาย AI ภาษาธรรมชาติ** (`Profile Studio`, `Rules & Focus`): โปรไฟล์ประกาศรายการ `ai_policies` ได้ แต่ละข้อกลายเป็นรายการตรวจ `ai_policy_<n>` ที่ผ่าน เตือน หรือไม่ผ่าน และนโยบายที่ไม่ผ่านจะบล็อกการยืนยันด้วย `409`
- **ร่างบันทึกถึงผู้ขาย** (`Review & Confirm`): `POST /api/inspections/{id}/draft-memo` เปลี่ยนข้อค้นพบเป็นบันทึกขอแก้ไขถึงผู้ขายหรือบันทึกส่งต่อภายใน เป็นภาษาไทยหรืออังกฤษ และเพิ่มเหตุการณ์ `memo_drafted` ใน audit trail
- **Agent Copilot** (`Review & Confirm`): `POST /api/inspections/{id}/copilot` ตอบคำถามของผู้ตรวจจากค่าที่จัดเก็บ checklist และผลจากเครื่องมือ และเพิ่มเหตุการณ์ `agent_copilot` ทั้งบันทึกและ Copilot ยืนยันหรือส่งออกเรกคอร์ดเองไม่ได้

ชั้นเอเจนต์แบ่งเป็นสามเสาหลัก:

- **Cross-Document Root-Cause Analyst + Auto-Draft Vendor Email** — เมื่อ `total_match` หรือ `billing_total_match` ไม่ผ่าน `investigate_root_causes_tool` จะคำนวณส่วนต่างเป็นตัวเลขและตามรอยไปยังบันทึกบนเอกสาร เช่นค่าขนส่ง `+450.00` บาทบนใบวางบิล แล้วบันทึก `anomalies` ชนิด `cross_doc_root_cause` พร้อม `remediation` ที่ลงมือได้ `POST /api/inspections/{id}/draft-memo` เปลี่ยนข้อค้นพบนั้นเป็นอีเมลขอแก้ไขหรือปฏิเสธถึงผู้ขายพร้อมหัวเรื่องที่คนกดคัดลอกไปส่งเอง ระบบไม่ส่งอีเมลเอง
- **AI Rule Assistant: Prompt-to-Profile Generator + Learn from Past Corrections** — ที่ `Profile Studio` เมนูย่อย `AI Rule Assistant` ส่งคำสั่งภาษาธรรมชาติไปที่ `POST /api/profiles/{profile_id}/synthesize` แล้วได้ `draft_profile` ที่ผ่านการตรวจสอบ โดย `ai_policies` กลายเป็นรายการตรวจ `ai_policy_<n>` และคนต้องตรวจการเปลี่ยนแปลงก่อนกดบันทึก ส่วน `GET /api/profiles/{profile_id}/learn-corrections` ขุดเหตุการณ์ `field_edited` ใน audit trail แล้วเสนอ `item_aliases`, นโยบาย AI และเงื่อนไขเตือน ซึ่งคนเป็นผู้เลือกใช้
- **Chronological Anomaly Reasoning + 3-Line Executive Risk Brief** — ใบแจ้งหนี้ที่ลงวันที่ย้อนหลังทำให้เกิด `anomalies` ชนิด `chronological_order_violation` ที่ระบุทั้งสองวันที่ แม้ checklist ปกติจะผ่านทั้งหมด ผลตรวจทุกครั้งยังมี `risk_level` (`LOW`, `MEDIUM` หรือ `HIGH`) และ `executive_brief_lines` สามบรรทัดพอดี ได้แก่ความเสี่ยงและเอกสาร ข้อค้นพบหลัก และสิ่งที่ผู้อนุมัติต้องทำต่อ

**สลับภาษาไทย / อังกฤษ:** ที่มุมขวาบนของทุกหน้าในเว็บมีปุ่ม `TH` / `EN` อยู่ในแถบ header ใช้สลับภาษาของหน้าจอทันทีโดยไม่ต้องโหลดใหม่
ตัวเลือกจะถูกจำไว้ในเบราว์เซอร์ และใช้กับทั้งหน้าตรวจสอบเอกสาร หน้า `Exports` และ Profile Studio

## เอกสารอ้างอิง API

ทุก route ให้บริการโดยแบ็กเอนด์ที่พอร์ต `8098` และถูก proxy ด้วย path เดียวกันผ่าน frontend ที่พอร์ต `3098`

| Method | Path | หน้าที่ |
|---|---|---|
| `GET` | `/health` | ตรวจสอบว่าเซิร์ฟเวอร์ยังทำงาน |
| `GET` | `/api/runtime` | โหมดผู้ให้บริการที่ใช้งานและสถานะการตั้งค่า endpoint |
| `POST` | `/api/inspections/image-vs-image` | ตรวจชุดวางบิลสองหรือสามฉบับ |
| `POST` | `/api/inspections/image-vs-api` | ตรวจเอกสารเทียบกับข้อมูลอ้างอิงจำลอง |
| `POST` | `/api/inspections/image-to-record` | ตรวจเอกสาร PDF หรือ PNG หนึ่งฉบับจาก raw body |
| `GET` | `/api/inspections` | แสดงรายการผลตรวจล่าสุดที่จัดเก็บไว้และยืนยันแล้ว เรียงจากใหม่ที่สุด จำกัดด้วย `limit` |
| `GET` | `/api/inspections/{inspection_id}` | อ่านผลตรวจที่จัดเก็บไว้และค่าที่มีผลจริง |
| `PATCH` | `/api/inspections/{inspection_id}/fields` | แก้ไขหนึ่งฟิลด์ด้วย `field`, `value`, `actor`, `reason` |
| `POST` | `/api/inspections/{inspection_id}/recheck` | คำนวณ checklist และสถานะรวมใหม่ |
| `POST` | `/api/inspections/{inspection_id}/confirm` | ยืนยันด้วย `action`, `actor`, `reason` |
| `POST` | `/api/agent/triage` | จำแนกเอกสารที่ยังไม่ติดป้าย 1–5 ไฟล์ เลือกโปรไฟล์ และจัดเก็บผลตรวจ |
| `POST` | `/api/inspections/{id}/copilot` | ถาม Agent Copilot เกี่ยวกับผลตรวจหนึ่งรายการ |
| `POST` | `/api/inspections/{id}/draft-memo` | ร่างบันทึกขอแก้ไขถึงผู้ขายหรือบันทึกส่งต่อภายใน |
| `GET` | `/api/exports/confirmed.csv` | ส่งออก CSV ของเรกคอร์ดที่ยืนยันแล้วเท่านั้น |
| `GET` | `/api/exports/confirmed.json` | JSON pull feed ของเรกคอร์ดที่ยืนยันแล้วเท่านั้น |
| `GET` | `/api/mock-etl/purchase-orders` | แสดงรายการใบสั่งซื้ออ้างอิงสังเคราะห์ทั้งหมด |
| `GET` | `/api/mock-etl/purchase-orders/{po_number}` | ค้นหาใบสั่งซื้อสังเคราะห์หนึ่งรายการ และตอบ `404` เมื่อไม่พบ |
| `GET` | `/api/profiles` | แสดงโปรไฟล์ทั้งหมด |
| `GET` | `/api/profiles/{profile_id}` | อ่านโปรไฟล์หนึ่งรายการ |
| `PUT` | `/api/profiles/{profile_id}` | ตรวจสอบและบันทึกโปรไฟล์หนึ่งรายการ |
| `POST` | `/api/profiles/{profile_id}/synthesize` | แปลงคำสั่งภาษาธรรมชาติเป็น `draft_profile` ที่ผ่านการตรวจสอบ |
| `GET` | `/api/profiles/{profile_id}/learn-corrections` | ขุดเหตุการณ์ `field_edited` เดิมเพื่อเสนอการปรับโปรไฟล์ |

`IMAGE_TO_RECORD` รับไฟล์เป็น raw request body พร้อม `Content-Type: image/png` หรือ `application/pdf`
ส่วน `IMAGE_VS_IMAGE` และ `IMAGE_VS_API` รับ JSON ที่มีฟิลด์เอกสารแบบ base64 (`invoice_image_base64`, `purchase_order_image_base64` แบบไม่บังคับ, `billing_note_image_base64` แบบไม่บังคับ, `image_base64`, `contract_no` แบบไม่บังคับ และ `fixture_id`)
`POST /api/inspections/image-vs-image` รับ `purchase_order_number` แบบไม่บังคับ เมื่อไม่ส่ง `purchase_order_image_base64` ระบบจะใช้ Mock PO ETL lookup ดึงใบสั่งซื้ออ้างอิงจากไฟล์สังเคราะห์ `backend/data/fixtures/mock_po_etl.json` และหมายเลขที่ไม่รู้จักจะยังถูกจัดเก็บเป็น `NEEDS_REVIEW` พร้อม WARNING
ชนิดไฟล์ที่ไม่รองรับตอบ `415` ส่วนเอกสารที่ถอดรหัสไม่ได้หรือเสียหายตอบ `400`

`GET /api/exports/confirmed.json` ตอบ `{"count": <n>, "records": [...]}` และใช้การป้องกันการยืนยันชุดเดียวกับ CSV ดังนั้นเรกคอร์ดที่ยังเป็น `NEEDS_REVIEW` หรือ `READY_TO_APPROVE` จะไม่ปรากฏ
แต่ละเรกคอร์ดมี `inspection_id`, `profile_id`, `mode`, `confirmed_values` ที่แก้ไขแล้วในรูป JSON ซ้อน, `decision_time`, `confirmation_actor` และ `confirmation_reason`
โปรไฟล์สามารถประกาศ `export_endpoint` (เช่น `/api/exports/confirmed.json`) และ `lookup_api` แบบ template เช่น `/api/mock-etl/purchase-orders/{purchase_order_number}` ได้ โดย route Mock PO ETL อ่านไฟล์สังเคราะห์ `backend/data/fixtures/mock_po_etl.json` และเป็นแบบอ่านอย่างเดียว ไม่มีการเรียกออกนอกโปรเซส

`POST /api/agent/triage` รับ `{"documents": [{"filename", "content_type", "data_base64"}], "hint_text", "fixture_id"}` หนึ่งถึงห้าไฟล์ และตอบผลตรวจที่จัดเก็บพร้อม `triage` (`detected_profile_id`, `classified_documents`, `auto_lookup_used`, `routing_reason`) และ `agent_steps` base64 ที่ผิด เอกสารเสียหาย หรือไฟล์เกินห้าฉบับตอบ `400` และไม่จัดเก็บอะไร
`POST /api/inspections/{id}/copilot` รับ `actor`, `message`, `locale` ส่วน `/draft-memo` รับ `actor`, `tone` (`polite_vendor` หรือ `internal_escalation`) และ `locale`

ตัวอย่างการเชื่อมต่อระบบภายนอก (ใช้ค่าตัวอย่างเท่านั้น):

```bash
curl http://127.0.0.1:8098/api/exports/confirmed.json
curl http://127.0.0.1:8098/api/mock-etl/purchase-orders/SYN-PO-4500101
```

## การทดสอบและประเมินผล

รันชุดทดสอบแบ็กเอนด์จากโฟลเดอร์รากของรีโปด้วย virtual environment ของโปรเจกต์

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests -q
```

รัน benchmark ประเมินผล Phase 3 แยกต่างหาก

```bash
backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider backend/tests/test_phase3_evaluation.py -q
```

benchmark สร้างเอกสารสังเคราะห์เอง รันทั้ง 22 เคสผ่าน HTTP route จริงกับฐานข้อมูลชั่วคราว และตรวจว่าได้ `matched 22/22`
มีแถว CSV ที่ยืนยันแล้ว 9 แถว และไม่มีแถวที่ยังไม่ยืนยัน 0 แถว สิบเคส `EVAL-AGT-*` ยังพิสูจน์ Smart Auto-Triage พร้อม PO lookup อัตโนมัติ การละเมิด `ai_policies` ภาษาธรรมชาติพร้อมแนวกัน `409` การพบ `anomalies` เอกสารซ้ำพร้อมการร่างบันทึกถึงผู้ขาย การถามตอบกับ Copilot การตามรอยค่าขนส่ง `+450.00` พร้อมอีเมลถึงผู้ขาย วันที่ย้อนหลังแบบ `chronological_order_violation` การสังเคราะห์โปรไฟล์จากคำสั่งภาษาธรรมชาติที่บันทึกลงสำเนาโปรไฟล์ชั่วคราว และการเรียนรู้จาก audit trail ที่เปลี่ยนการแก้ซ้ำให้เป็น `item_aliases` โดยสองเคสสุดท้าย (`EVAL-AGT-09` และ `EVAL-AGT-10`) ทำซ้ำขั้นตอน root cause และการสังเคราะห์โปรไฟล์ด้วย `locale="th"` เพื่อยืนยันว่า brief, anomalies, เหตุผลใน checklist, memo, คำตอบ Copilot และ `ai_policies` ที่สังเคราะห์ได้เป็นภาษาไทย รวมถึงตรวจว่าการยืนยันก่อนกำหนดตอบ `409` และ PDF ที่เสียหายตอบ `400` โดยไม่บันทึกเรกคอร์ด

รันการตรวจฝั่ง frontend

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

## การแก้ไขปัญหา

- **พอร์ตถูกใช้งานอยู่** — `8098` และ `3098` เป็นพอร์ตคงที่ของโปรเจกต์ ตรวจว่าอะไรถือพอร์ตอยู่ด้วย `netstat -ano | findstr :8098` (หรือ `:3098`) หยุดโปรเซสนั้น แล้วเริ่ม dev server ใหม่ และห้ามแก้พอร์ตในที่เดียวเท่านั้น
- **frontend บอกว่าเชื่อมต่อแบ็กเอนด์ไม่ได้** — ตรวจว่า `http://127.0.0.1:8098/health` ตอบ และ `frontend/.env.local` ชี้ `BACKEND_BASE_URL` ไปยังโฮสต์และพอร์ตเดียวกัน
- **เกิด CORS error ใน console ของเบราว์เซอร์** — เพิ่ม frontend origin ลงใน `ALLOWED_ORIGINS` ใน `.env` แล้วรีสตาร์ตแบ็กเอนด์
- **อัปโหลดแล้วได้ `400`** — ไบต์ไม่ตรงกับลายเซ็น PNG หรือ PDF, PDF เสียหาย, PDF ไม่มีหน้า หรือ PNG ไม่ผ่านการตรวจแบบเข้ม (ลายเซ็น โครงสร้าง chunk, CRC, ขนาดข้อมูลภาพ) ให้ส่งออกเอกสารใหม่เป็น PDF หน้าเดียวหรือ PNG ที่ถูกต้อง
- **อัปโหลดแล้วได้ `415`** — `Content-Type` ของคำขอไม่ใช่ `image/png` หรือ `application/pdf` สำหรับ route `IMAGE_TO_RECORD`
- **ยืนยันแล้วได้ `409`** — ยังมีค่าบังคับหรือรายการตรวจที่ไม่ผ่าน แก้ฟิลด์ที่รายงาน (หรือสั่งตรวจซ้ำ) จนทุกการตรวจเป็น `PASS` แล้วยืนยันอีกครั้ง
- **การตรวจโหมด live ได้ `NEEDS_REVIEW` พร้อมคำเตือน `ocr_provider_status`** — OCR endpoint หมดเวลาหรือล้มเหลว ตรวจ `OCR_API_BASE`, `OCR_API_KEY`, `OCR_MODEL` และ `PROVIDER_TIMEOUT_SEC` แล้วดู `/api/runtime` ว่าตั้งค่า endpoint ไว้แล้ว
- **ตัวอย่าง PDF หรือหน้าแรกดูผิด** — ระบบแปลงเฉพาะหน้าแรก ให้แยกเอกสารให้หน้าที่ต้องการเป็นหน้าแรก
- **ปุ่ม `TH` / `EN` ไม่เปลี่ยนภาษา** — ตรวจว่าเปิดผ่านเบราว์เซอร์ที่รัน JavaScript ได้ และล้างค่าที่เก็บไว้ในเบราว์เซอร์หากเคยบันทึกภาษาเดิมไว้

## เดโมและพอร์ตโฟลิโอ

ดู [DEMO_PORTFOLIO.md](DEMO_PORTFOLIO.md) สำหรับสคริปต์เดินชม 7 ขั้นตอนใน Demo Day ไดอะแกรมสถาปัตยกรรมและ Human-in-the-Loop ตาราง benchmark `matched 22/22` ที่ทำซ้ำได้ รายการขอบเขตคอมโพเนนต์ และข้อจำกัดที่รู้ของต้นแบบ

## แผนงาน

- Development & Build Sprint — 12 ธันวาคม 2026
- Integration, Evaluation & Polish — 13–18 ธันวาคม 2026
- Demo Day & Portfolio Packaging — 19 ธันวาคม 2026

## การมีส่วนร่วม

ดู [CONTRIBUTING.md](CONTRIBUTING.md)

## สัญญาอนุญาต

โปรเจกต์นี้ใช้สัญญาอนุญาต [MIT License](LICENSE)
