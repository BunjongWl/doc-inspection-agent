"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type Locale = "en" | "th";

export type Translate = (en: string, vars?: Record<string, string | number>) => string;

const storageKey = "doc-inspection-lang";

const thaiMessages: Record<string, string> = {
  "Skip to content": "ข้ามไปที่เนื้อหา",
  "Remove": "ลบ",
  "Doc Inspection home": "หน้าหลัก Doc Inspection",
  "Sample workspace": "พื้นที่ทำงานตัวอย่าง",
  "Primary": "เมนูหลัก",
  "Document inspection": "ตรวจสอบเอกสาร",
  "Exports": "ส่งออก",
  "Profile Studio": "สตูดิโอโปรไฟล์",
  "Export workspace": "พื้นที่ส่งออก",
  "CSV and JSON API exports": "การส่งออก CSV และ JSON API",
  "Download the confirmed records as a CSV table or pull them as a JSON API feed. Only records a person confirmed appear here.":
    "ดาวน์โหลดบันทึกที่ยืนยันแล้วเป็นตาราง CSV หรือดึงเป็นฟีด JSON API เฉพาะบันทึกที่บุคคลยืนยันแล้วเท่านั้นที่ปรากฏที่นี่",
  "CSV Table": "ตาราง CSV",
  "JSON API Feed": "ฟีด JSON API",
  "Export views": "มุมมองการส่งออก",
  "Inspection views": "มุมมองการตรวจสอบ",
  "Review & Confirm": "ตรวจทานและยืนยัน",
  "Recent History": "ประวัติล่าสุด",
  "Needs review": "ต้องตรวจสอบ",
  "Open Document Intake": "เปิดรับเอกสาร",
  "About: {topic}": "เกี่ยวกับ: {topic}",
  "Smart agent triage": "การคัดแยกด้วย AI Agent",
  "Billing documents": "เอกสารวางบิล",
  "Summary & Confirm": "สรุปผลและอนุมัติ",
  "Fields & Edit": "ฟิลด์ข้อมูลและแก้ไข",
  "AI Memo & Copilot": "ผู้ช่วย AI และร่างอีเมล",
  "Review sub-views": "มุมมองการตรวจทาน",
  "Edit fields": "แก้ไขฟิลด์",
  "Inspection metadata": "ข้อมูลเมตาการตรวจ",
  "Export safety": "ความปลอดภัยของการส่งออก",
  "Download help": "คำแนะนำการดาวน์โหลด",
  "Preview size": "ขนาดตัวอย่าง",
  "Passing checks": "รายการที่ผ่าน",
  "Final decision": "ผลการตัดสินใจ",
  "Overall status, mode, checks passing, processing node, latency, and edited field count for this inspection.":
    "สถานะโดยรวม โหมด จำนวนรายการที่ผ่าน โหนดประมวลผล เวลาตอบสนอง และจำนวนฟิลด์ที่แก้ไขของการตรวจนี้",
  "Review summary, field edits, and the AI memo in separate sub-views; the checklist and decision stay in one screen.":
    "สรุปการตรวจ การแก้ไขฟิลด์ และบันทึก AI แยกเป็นมุมมองย่อย โดยตารางตรวจและคำตัดสินอยู่ในหน้าจอเดียว",
  "{rows} {rowLabel} · {cols} columns": "{rows} {rowLabel} · {cols} คอลัมน์",
  "{count} columns": "{count} คอลัมน์",
  "The preview scrolls inside its own frame and keeps the header in view.":
    "ตัวอย่างเลื่อนภายในกรอบของตัวเองและคงหัวตารางไว้ให้เห็น",
  "No events yet.": "ยังไม่มีเหตุการณ์",
  "Scroll to read all": "เลื่อนเพื่อดูทั้งหมด",
  "Refresh list": "รีเฟรชรายการ",
  "Open Recent History": "เปิดประวัติล่าสุด",
  "Open Exports": "เปิดหน้าส่งออก",
  "Select": "เลือก",
  "Select field {field}": "เลือกฟิลด์ {field}",
  "The review workspace appears here once an inspection is staged or reopened.":
    "พื้นที่ตรวจทานจะปรากฏที่นี่เมื่อมีผลตรวจที่รอตรวจทานหรือถูกเปิดขึ้นมาใหม่",
  "Review and confirm a staged inspection, or open Document Intake to stage a new one.":
    "ตรวจทานและยืนยันผลตรวจที่รออยู่ หรือเปิดรับเอกสารเพื่อสร้างผลตรวจใหม่",
  "Pull feed": "ฟีดแบบดึงข้อมูล",
  "The mock backend serves the confirmed records as JSON at GET /api/exports/confirmed.json for a downstream system to pull.":
    "แบ็กเอนด์จำลองให้บริการบันทึกที่ยืนยันแล้วเป็น JSON ที่ GET /api/exports/confirmed.json สำหรับระบบปลายทางดึงไปใช้",
  "Only CONFIRMED records appear in this API feed. A staged record that still needs review is never served: a person must confirm it in the review step on the inspection workspace first.":
    "เฉพาะบันทึกที่ยืนยันแล้วเท่านั้นที่ปรากฏในฟีด API นี้ บันทึกที่ยังรอตรวจทานจะไม่ถูกให้บริการ บุคคลต้องยืนยันในขั้นตอนตรวจทานบนพื้นที่ตรวจสอบก่อน",
  "JSON API feed preview": "ตัวอย่างฟีด JSON API",
  "Confirmed-only JSON API feed": "ฟีด JSON API เฉพาะที่ยืนยันแล้ว",
  "Pull the exact JSON the backend serves at GET /api/exports/confirmed.json.":
    "ดึงข้อมูล JSON จริงที่แบ็กเอนด์ให้บริการที่ GET /api/exports/confirmed.json",
  "The feed holds no confirmed records yet. ": "ฟีดยังไม่มีบันทึกที่ยืนยันแล้ว ",
  "Staged inspections stay out of this feed until a person confirms one on the inspection workspace.":
    "ผลตรวจที่รอตรวจทานจะไม่ถูกให้บริการในฟีดนี้จนกว่าบุคคลจะยืนยันบนพื้นที่ตรวจสอบ",
  "Downloads the exact JSON served by the confirmed.json endpoint.":
    "ดาวน์โหลดข้อมูล JSON จริงที่ให้บริการโดยปลายทาง confirmed.json",
  "Checking": "กำลังตรวจสอบ",
  "Online": "ออนไลน์",
  "Offline": "ออฟไลน์",
  "Backend": "แบ็กเอนด์",
  "Backend health: {state}": "สถานะแบ็กเอนด์: {state}",
  "Retry": "ลองอีกครั้ง",
  "Sample data and mock services only. No real documents or credentials.":
    "ข้อมูลตัวอย่างและบริการจำลองเท่านั้น ไม่มีเอกสารหรือข้อมูลรับรองจริง",
  "Public demo build": "เวอร์ชันสาธิตสาธารณะ",
  "AI runtime topology": "โทโพโลยีรันไทม์ AI",
  "Single model": "โมเดลเดียว",
  "Split OCR + LLM": "แยก OCR + LLM",
  "OCR only": "OCR เท่านั้น",
  "LLM only": "LLM เท่านั้น",
  "Unconfigured": "ยังไม่ได้ตั้งค่า",
  "Language": "ภาษา",
  "Switch interface language": "สลับภาษาของหน้าจอ",
  "Thai": "ไทย",
  "English": "อังกฤษ",

  "PASS": "ผ่าน",
  "FAIL": "ไม่ผ่าน",
  "WARNING": "คำเตือน",
  "NEEDS_REVIEW": "ต้องตรวจสอบ",
  "READY_TO_APPROVE": "พร้อมอนุมัติ",
  "CONFIRMED": "ยืนยันแล้ว",
  "MOCK / DEMO": "จำลอง / สาธิต",
  "LIVE MODE": "โหมดจริง",

  "Inspection workspace": "พื้นที่ตรวจสอบ",
  "Pick a sample profile, add a document as a PDF or PNG file or a camera shot, and send every field to a person for review. This preview uses sample profiles and mock services only.":
    "เลือกโปรไฟล์ตัวอย่าง เพิ่มเอกสารเป็นไฟล์ PDF หรือ PNG หรือภาพจากกล้อง แล้วส่งทุกฟิลด์ให้ผู้ตรวจสอบ ตัวอย่างนี้ใช้โปรไฟล์ตัวอย่างและบริการจำลองเท่านั้น",
  "Document intake": "รับเอกสาร",
  "Documents are reviewed one at a time; nothing is recorded until a person confirms it.":
    "เอกสารจะถูกตรวจทีละฉบับ ระบบจะไม่บันทึกข้อมูลจนกว่าบุคคลจะยืนยัน",
  "Inspection staged": "ผลตรวจพร้อมตรวจทาน",
  "No document run": "ยังไม่ได้รันเอกสาร",
  "Loading the sample profiles…": "กำลังโหลดโปรไฟล์ตัวอย่าง…",
  "No profiles available": "ไม่มีโปรไฟล์ที่ใช้ได้",
  "Add a sample profile to the backend profile folder, then retry.":
    "เพิ่มโปรไฟล์ตัวอย่างในโฟลเดอร์โปรไฟล์ของแบ็กเอนด์ แล้วลองอีกครั้ง",
  "Latest inspection": "ผลตรวจล่าสุด",
  "The result of the last run appears here.": "ผลลัพธ์ของการรันล่าสุดจะแสดงที่นี่",
  "No inspection yet": "ยังไม่มีผลตรวจ",
  "Nothing run yet": "ยังไม่ได้รัน",
  "Choose a profile above, add a PDF or PNG from a file or the camera, then run the inspection. Every result stays staged until a person reviews it below.":
    "เลือกโปรไฟล์ด้านบน เพิ่มไฟล์ PDF หรือ PNG จากไฟล์หรือกล้อง แล้วรันการตรวจสอบ ผลลัพธ์ทั้งหมดจะรอการตรวจทานจากบุคคลด้านล่าง",
  "{count} checks from the mock services": "{count} รายการตรวจจากบริการจำลอง",
  "Inspection ID": "รหัสการตรวจ",
  "Checks passing": "รายการที่ผ่าน",
  "Processing": "การประมวลผล",
  "Confirmed by a person": "ยืนยันโดยบุคคลแล้ว",
  "Staged for review": "รอการตรวจทาน",
  "Confirmed": "ยืนยันแล้ว",
  "Not confirmed": "ยังไม่ยืนยัน",
  "In the confirmed export": "อยู่ในไฟล์ส่งออกที่ยืนยันแล้ว",
  "Not exported": "ยังไม่ส่งออก",
  "Action": "การดำเนินการ",
  "Fields": "ฟิลด์",
  "Warnings watched": "คำเตือนที่เฝ้าระวัง",
  "Available profiles": "โปรไฟล์ที่ใช้ได้",
  "{count} sample profiles loaded from the mock backend":
    "โหลดโปรไฟล์ตัวอย่าง {count} รายการจากแบ็กเอนด์จำลอง",
  "{count} sample profile loaded from the mock backend":
    "โหลดโปรไฟล์ตัวอย่าง {count} รายการจากแบ็กเอนด์จำลอง",
  "{count} profile from the mock backend": "{count} โปรไฟล์จากแบ็กเอนด์จำลอง",
  "Mock backend unavailable": "แบ็กเอนด์จำลองไม่พร้อมใช้งาน",
  "Checking the mock backend": "กำลังตรวจสอบแบ็กเอนด์จำลอง",
  "Read-only preview": "ตัวอย่างอ่านอย่างเดียว",
  "Loading profiles": "กำลังโหลดโปรไฟล์",
  "Profiles could not be loaded": "ไม่สามารถโหลดโปรไฟล์ได้",
  "The mock backend did not answer. Check that the FastAPI service is running on port 8098, then retry. Inspection stays available once the connection returns.":
    "แบ็กเอนด์จำลองไม่ตอบสนอง ตรวจสอบว่าบริการ FastAPI ทำงานที่พอร์ต 8098 แล้วลองอีกครั้ง การตรวจสอบจะกลับมาใช้งานได้เมื่อเชื่อมต่อสำเร็จ",
  "Status key": "คำอธิบายสถานะ",
  "Every inspection status pairs a hue with an icon and a word. Source chips stay neutral so they cannot be mistaken for a result.":
    "สถานะการตรวจทุกแบบใช้สี ไอคอน และคำกำกับคู่กัน ป้ายแหล่งที่มาจะเป็นสีกลางเพื่อไม่ให้สับสนกับผลตรวจ",

  "Purchase order source": "แหล่งที่มาของใบสั่งซื้อ",
  "Choose where the purchase order comes from. A Mock PO ETL lookup needs no PO file.":
    "เลือกแหล่งที่มาของใบสั่งซื้อ การค้นหาด้วย Mock PO ETL ไม่ต้องใช้ไฟล์ใบสั่งซื้อ",
  "Upload PO document": "อัปโหลดเอกสารใบสั่งซื้อ",
  "Look up PO from Mock ETL": "ค้นหาใบสั่งซื้อจาก Mock ETL",
  "Purchase order number": "เลขที่ใบสั่งซื้อ",
  "Optional. Leave it blank to use the PO number read from the invoice.":
    "ไม่บังคับ เว้นว่างเพื่อใช้เลขที่ใบสั่งซื้อที่อ่านได้จากใบแจ้งหนี้",
  "Mock PO ETL": "Mock PO ETL",

  "Recent inspections": "รายการตรวจล่าสุด",
  "Reopen a staged or confirmed inspection without uploading its documents again.":
    "เปิดผลตรวจที่รอตรวจทานหรือยืนยันแล้วอีกครั้งโดยไม่ต้องอัปโหลดเอกสารใหม่",
  "Loading recent inspections…": "กำลังโหลดรายการตรวจล่าสุด…",
  "No inspections staged yet": "ยังไม่มีผลตรวจที่รอตรวจทาน",
  "Run an inspection above and it will appear here.":
    "รันการตรวจสอบด้านบน แล้วรายการจะปรากฏที่นี่",
  "Recent inspections could not be loaded": "ไม่สามารถโหลดรายการตรวจล่าสุดได้",
  "The mock backend did not answer. Retry to read the recent inspections.":
    "แบ็กเอนด์จำลองไม่ตอบสนอง ลองอีกครั้งเพื่ออ่านรายการตรวจล่าสุด",
  "Open": "เปิด",
  "Active": "กำลังเปิด",
  "Opening…": "กำลังเปิด…",
  "Updated {time}": "อัปเดต {time}",
  "{count} recent inspections": "ผลตรวจล่าสุด {count} รายการ",
  "{count} recent inspection": "ผลตรวจล่าสุด {count} รายการ",
  "The recent inspection could not be reopened": "ไม่สามารถเปิดผลตรวจล่าสุดอีกครั้งได้",
  "The mock backend did not answer. Try again.": "แบ็กเอนด์จำลองไม่ตอบสนอง ลองอีกครั้ง",

  "Edit the metadata, fields, rules, warning conditions, and integration endpoints of the three sample profiles. Every save is checked by the mock backend before it replaces the stored profile, and the saved action label appears on the inspection page.":
    "แก้ไขข้อมูลเมตา ฟิลด์ กฎ เงื่อนไขคำเตือน และปลายทางเชื่อมต่อของโปรไฟล์ตัวอย่างทั้งสาม ทุกการบันทึกจะถูกตรวจสอบโดยแบ็กเอนด์จำลองก่อนแทนที่โปรไฟล์ที่จัดเก็บไว้ และป้ายการดำเนินการที่บันทึกจะแสดงบนหน้าตรวจสอบ",
  "Inspection profiles": "โปรไฟล์การตรวจสอบ",
  "Sample profiles": "โปรไฟล์ตัวอย่าง",
  "{count} profiles from the mock backend": "{count} โปรไฟล์จากแบ็กเอนด์จำลอง",
  "Editable sample data": "ข้อมูลตัวอย่างที่แก้ไขได้",
  "The mock backend did not answer. Check that the FastAPI service is running on port 8098, then retry. The page keeps working without data until the connection returns.":
    "แบ็กเอนด์จำลองไม่ตอบสนอง ตรวจสอบว่าบริการ FastAPI ทำงานที่พอร์ต 8098 แล้วลองอีกครั้ง หน้าจะยังใช้งานได้โดยไม่มีข้อมูลจนกว่าจะเชื่อมต่อสำเร็จ",
  "Profile editor": "ตัวแก้ไขโปรไฟล์",
  "No sample profiles were loaded, so there is nothing to edit yet.":
    "ยังไม่ได้โหลดโปรไฟล์ตัวอย่าง จึงยังไม่มีอะไรให้แก้ไข",
  "Choose a profile": "เลือกโปรไฟล์",
  "Pick one of the three sample profiles to edit. Its saved version loads before any change is made.":
    "เลือกหนึ่งในสามโปรไฟล์ตัวอย่างเพื่อแก้ไข ระบบจะโหลดเวอร์ชันที่บันทึกไว้ก่อนเริ่มแก้ไข",
  "{count} sample profiles": "{count} โปรไฟล์ตัวอย่าง",
  "Inspection profile": "โปรไฟล์การตรวจสอบ",
  "Selected": "เลือกแล้ว",
  "Discard unsaved changes?": "ละทิ้งการแก้ไขที่ยังไม่บันทึกหรือไม่",
  "Your edits to {current} are not saved. Switching to {target} reloads its saved version and discards them.":
    "การแก้ไข {current} ของคุณยังไม่ถูกบันทึก การสลับไป {target} จะโหลดเวอร์ชันที่บันทึกไว้และละทิ้งการแก้ไข",
  "Keep editing": "แก้ไขต่อ",
  "Discard and switch": "ละทิ้งและสลับ",
  "Edit profile": "แก้ไขโปรไฟล์",
  "Saving checks the profile with the mock backend before it replaces the stored file.":
    "การบันทึกจะตรวจสอบโปรไฟล์กับแบ็กเอนด์จำลองก่อนแทนที่ไฟล์ที่จัดเก็บไว้",
  "Profile studio sections": "ส่วนต่าง ๆ ของสตูดิโอโปรไฟล์",
  "General & Fields": "ทั่วไปและฟิลด์",
  "Rules & Focus": "กฎและการตรวจ",
  "Warnings & API": "คำเตือนและ API",
  "Schema & Status Guide": "สคีมาและคู่มือสถานะ",
  "{count} to fix": "ต้องแก้ {count} จุด",
  "{count} fields need attention on another section. Open {tab} to fix them.":
    "มี {count} ฟิลด์ที่ต้องแก้ไขในส่วนอื่น เปิด {tab} เพื่อแก้ไข",
  "{count} fields": "{count} ฟิลด์",
  "{count} warnings": "คำเตือน {count} รายการ",
  "Edit the three sample profiles across five sections: general and fields, rules and focus, warnings and API, the AI rule assistant, and schema and status. Unsaved edits stay in memory while you move between sections, and every save is checked by the mock backend before it replaces the stored profile.":
    "แก้ไขโปรไฟล์ตัวอย่างทั้งสามผ่านห้าส่วน ได้แก่ ทั่วไปและฟิลด์ กฎและการตรวจ คำเตือนและ API ผู้ช่วยกฎ AI และสคีมาและคู่มือสถานะ การแก้ไขที่ยังไม่บันทึกจะยังอยู่ในหน่วยความจำขณะสลับส่วน และทุกการบันทึกจะถูกตรวจสอบโดยแบ็กเอนด์จำลองก่อนแทนที่โปรไฟล์ที่จัดเก็บไว้",
  "Profile saved": "บันทึกโปรไฟล์แล้ว",
  "Unsaved changes": "การแก้ไขที่ยังไม่บันทึก",
  "No changes yet": "ยังไม่มีการเปลี่ยนแปลง",
  "Loading the profile": "กำลังโหลดโปรไฟล์",
  "This profile could not be loaded": "ไม่สามารถโหลดโปรไฟล์นี้ได้",
  "Mode and ID stay locked": "โหมดและรหัสไม่สามารถเปลี่ยนได้",
  "Mode and ID": "โหมดและรหัส",
  "Profile switcher": "แถบเลือกโปรไฟล์",
  "Pick one of the three sample profiles to edit. This profile belongs to {department}. Its saved version loads before any change is made, and switching with unsaved edits asks first.":
    "เลือกหนึ่งในสามโปรไฟล์ตัวอย่างเพื่อแก้ไข โปรไฟล์นี้อยู่ภายใต้ {department} ระบบจะโหลดเวอร์ชันที่บันทึกไว้ก่อนเริ่มแก้ไข และจะถามก่อนหากยังมีการแก้ไขที่ไม่ได้บันทึก",
  "Saving a profile": "การบันทึกโปรไฟล์",
  "Example policies": "ตัวอย่างนโยบาย",
  "Save and revert": "บันทึกและย้อนกลับ",
  "Each rule is one check in the reviewer checklist. Required-field lists name the fields a document must contain. Scroll inside this list to reach all {count} rules.":
    "แต่ละกฎคือหนึ่งรายการตรวจในรายการตรวจของผู้ตรวจสอบ รายการฟิลด์ที่จำเป็นระบุฟิลด์ที่เอกสารต้องมี เลื่อนภายในรายการนี้เพื่อดูกฎทั้งหมด {count} ข้อ",
  "One field needs attention before this profile can be saved. Fix the highlighted field below.":
    "มีหนึ่งฟิลด์ที่ต้องแก้ไขก่อนบันทึกโปรไฟล์ กรุณาแก้ไขฟิลด์ที่ไฮไลต์ด้านล่าง",
  "{count} fields need attention before this profile can be saved. Fix the highlighted fields below.":
    "มี {count} ฟิลด์ที่ต้องแก้ไขก่อนบันทึกโปรไฟล์ กรุณาแก้ไขฟิลด์ที่ไฮไลต์ด้านล่าง",
  "Profile name": "ชื่อโปรไฟล์",
  "Department": "แผนก",
  "Action label": "ป้ายการดำเนินการ",
  "Input types": "ประเภทอินพุต",
  "What each document provides to this inspection, in the form name:type.":
    "สิ่งที่เอกสารแต่ละฉบับมอบให้การตรวจสอบนี้ ในรูปแบบชื่อ:ประเภท",
  "Add input type": "เพิ่มประเภทอินพุต",
  "At least one input type is required.": "ต้องมีประเภทอินพุตอย่างน้อยหนึ่งรายการ",
  "The values this profile extracts or compares. Each name appears once.":
    "ค่าที่โปรไฟล์นี้ดึงออกมาหรือเปรียบเทียบ แต่ละชื่อจะปรากฏเพียงครั้งเดียว",
  "Add field": "เพิ่มฟิลด์",
  "At least one field is required, and no two fields may share a name.":
    "ต้องมีฟิลด์อย่างน้อยหนึ่งรายการ และห้ามมีสองฟิลด์ใช้ชื่อเดียวกัน",
  "Rules": "กฎ",
  "Each rule is one check in the reviewer checklist. Required-field lists name the fields a document must contain.":
    "แต่ละกฎคือหนึ่งรายการตรวจในรายการตรวจของผู้ตรวจสอบ รายการฟิลด์ที่จำเป็นระบุฟิลด์ที่เอกสารต้องมี",
  "{enabled} of {total} checks enabled": "เปิดใช้ {enabled} จาก {total} รายการตรวจ",
  "Scroll inside this list to reach all {count} rules.":
    "เลื่อนภายในรายการนี้เพื่อดูกฎทั้งหมด {count} ข้อ",
  "No rules yet. Add one if this profile needs a check.":
    "ยังไม่มีกฎ เพิ่มกฎหากโปรไฟล์นี้ต้องการรายการตรวจ",
  "Focus check enabled": "เปิดใช้การตรวจ",
  "Focus check enabled: {name}": "เปิดใช้การตรวจ: {name}",
  "Enabled": "เปิดใช้",
  "Skipped": "ข้าม",
  "Rule {number} name": "ชื่อกฎ {number}",
  "Remove rule": "ลบกฎ",
  "Remove rule {number}": "ลบกฎ {number}",
  "Add required field": "เพิ่มฟิลด์ที่จำเป็น",
  "Required fields": "ฟิลด์ที่จำเป็น",
  "A document missing any of these fields is checked as incomplete.":
    "เอกสารที่ขาดฟิลด์ใดฟิลด์หนึ่งเหล่านี้จะถูกตรวจว่าไม่สมบูรณ์",
  "Read-only rule settings: {settings}": "การตั้งค่ากฎแบบอ่านอย่างเดียว: {settings}",
  "Add rule": "เพิ่มกฎ",
  "Warning conditions": "เงื่อนไขคำเตือน",
  "Situations the reviewer should see as a warning rather than a clean result.":
    "สถานการณ์ที่ผู้ตรวจสอบควรเห็นเป็นคำเตือนแทนผลลัพธ์ที่ผ่าน",
  "Add warning condition": "เพิ่มเงื่อนไขคำเตือน",
  "Each condition is one warning name, such as signature_unclear.":
    "แต่ละเงื่อนไขคือชื่อคำเตือนหนึ่งชื่อ เช่น signature_unclear",
  "Integration endpoints": "ปลายทางเชื่อมต่อ",
  "Optional service paths this workflow can call, shared with the downstream system that pulls confirmed records.":
    "เส้นทางบริการเพิ่มเติมที่เวิร์กโฟลว์นี้เรียกได้ ใช้ร่วมกับระบบปลายทางที่ดึงข้อมูลที่ยืนยันแล้ว",
  "Add lookup endpoint": "เพิ่มปลายทางการค้นหา",
  "Lookup API endpoints": "ปลายทาง API สำหรับค้นหา",
  "0 or more templates, such as /api/mock-etl/purchase-orders/{purchase_order_number}.":
    "เทมเพลต 0 รายการขึ้นไป เช่น /api/mock-etl/purchase-orders/{purchase_order_number}",
  "Confirmed export endpoint": "ปลายทางส่งออกข้อมูลที่ยืนยันแล้ว",
  "Optional. The downstream system pulls confirmed records from GET /api/exports/confirmed.json; leave this blank when the workflow stands alone.":
    "ไม่บังคับ ระบบปลายทางดึงข้อมูลที่ยืนยันแล้วจาก GET /api/exports/confirmed.json เว้นว่างไว้หากเวิร์กโฟลว์นี้ทำงานเดี่ยว",
  "Read-only schema preview": "ตัวอย่างสคีมาอ่านอย่างเดียว",
  "The profile exactly as the mock backend stores it. This preview is read-only.":
    "โปรไฟล์ตามที่แบ็กเอนด์จำลองจัดเก็บไว้จริง ตัวอย่างนี้เป็นแบบอ่านอย่างเดียว",
  "Saving profile": "กำลังบันทึกโปรไฟล์",
  "Save profile": "บันทึกโปรไฟล์",
  "Revert to saved": "ย้อนกลับเป็นเวอร์ชันที่บันทึก",
  "The stored profile now matches this form.": "โปรไฟล์ที่จัดเก็บตรงกับแบบฟอร์มนี้แล้ว",
  "Unsaved changes stay here until you save or revert.":
    "การแก้ไขที่ยังไม่บันทึกจะอยู่ที่นี่จนกว่าจะบันทึกหรือย้อนกลับ",
  "This form matches the stored profile.": "แบบฟอร์มนี้ตรงกับโปรไฟล์ที่จัดเก็บไว้",
  "Remove {label} {number}": "ลบ{label} {number}",

  "Choosing a profile switches the inputs below to the documents it compares and the checks it runs. All profiles use sample data only.":
    "การเลือกโปรไฟล์จะสลับอินพุตด้านล่างเป็นเอกสารที่โปรไฟล์นั้นเปรียบเทียบและรายการตรวจที่รัน โปรไฟล์ทั้งหมดใช้ข้อมูลตัวอย่างเท่านั้น",
  "No document chosen yet.": "ยังไม่ได้เลือกเอกสาร",
  "PDF document": "เอกสาร PDF",
  "Preview of {name}": "ตัวอย่าง {name}",
  "Choose PDF or PNG": "เลือก PDF หรือ PNG",
  "Use MOCK / DEMO sample": "ใช้ตัวอย่างจำลอง / สาธิต",
  "Billing note — Bill (optional)": "ใบวางบิล — Bill (ไม่บังคับ)",
  "Step 1 of 3: the supplier billing note. Leave it empty for a two-document comparison.":
    "ขั้นที่ 1 จาก 3: ใบวางบิลของผู้ขาย เว้นว่างไว้สำหรับการเปรียบเทียบสองเอกสาร",
  "Tax invoice — Inv": "ใบกำกับภาษี — Inv",
  "Step 2 of 3: the tax invoice whose header, totals and items are checked.":
    "ขั้นที่ 2 จาก 3: ใบกำกับภาษีที่ตรวจหัวเอกสาร ยอดรวม และรายการสินค้า",
  "Purchase order — PO": "ใบสั่งซื้อ — PO",
  "Step 3 of 3: the purchase order the invoice and billing note are checked against.":
    "ขั้นที่ 3 จาก 3: ใบสั่งซื้อที่ใช้ตรวจเทียบใบแจ้งหนี้และใบวางบิล",
  "Return form document": "เอกสารแบบฟอร์มคืนสินค้า",
  "Document": "เอกสาร",
  "The scanned return form, as a PDF or PNG, compared against the contract reference.":
    "แบบฟอร์มคืนสินค้าที่สแกนแล้วเป็น PDF หรือ PNG เปรียบเทียบกับข้อมูลอ้างอิงสัญญา",
  "One PDF or PNG file read by the mock OCR service.":
    "ไฟล์ PDF หรือ PNG หนึ่งไฟล์ที่อ่านโดยบริการ OCR จำลอง",
  "Compare three billing documents: Bill is optional for a two-document comparison. Invoice and purchase order are required unless the purchase order comes from the Mock PO ETL lookup. Each slot accepts a PDF or a PNG.":
    "เปรียบเทียบเอกสารวางบิลสามฉบับ: Bill ไม่บังคับสำหรับการเปรียบเทียบสองเอกสาร ต้องมีใบแจ้งหนี้และใบสั่งซื้อ เว้นแต่ใบสั่งซื้อจะมาจากการค้นหา Mock PO ETL แต่ละช่องรับไฟล์ PDF หรือ PNG",
  "Load 3-doc demo PDF set": "โหลดชุด PDF ตัวอย่าง 3 ฉบับ",
  "Camera capture": "ถ่ายภาพด้วยกล้อง",
  "Three shots in order: billing note, invoice, then purchase order. A missing camera never blocks the file upload.":
    "ถ่ายสามภาพตามลำดับ: ใบวางบิล ใบแจ้งหนี้ แล้วใบสั่งซื้อ การไม่มีกล้องจะไม่ขัดขวางการอัปโหลดไฟล์",
  "One shot from this device's camera. A missing camera never blocks the file upload.":
    "ถ่ายหนึ่งภาพจากกล้องของอุปกรณ์นี้ การไม่มีกล้องจะไม่ขัดขวางการอัปโหลดไฟล์",
  "Live camera preview": "ภาพตัวอย่างจากกล้อง",
  "Waiting for the camera…": "กำลังรอกล้อง…",
  "The camera is off.": "กล้องปิดอยู่",
  "Capture billing note image (step 1 of 3)": "ถ่ายภาพใบวางบิล (ขั้นที่ 1 จาก 3)",
  "Capture invoice image (step 2 of 3)": "ถ่ายภาพใบแจ้งหนี้ (ขั้นที่ 2 จาก 3)",
  "Capture purchase order image (step 3 of 3)": "ถ่ายภาพใบสั่งซื้อ (ขั้นที่ 3 จาก 3)",
  "Capture billing note image (step 1 of 2)": "ถ่ายภาพใบวางบิล (ขั้นที่ 1 จาก 2)",
  "Capture invoice image (step 2 of 2)": "ถ่ายภาพใบแจ้งหนี้ (ขั้นที่ 2 จาก 2)",
  "Two shots in order: billing note, then invoice. A missing camera never blocks the file upload.":
    "ถ่ายสองภาพตามลำดับ: ใบวางบิล แล้วใบแจ้งหนี้ การไม่มีกล้องจะไม่ขัดขวางการอัปโหลดไฟล์",
  "Capture document image": "ถ่ายภาพเอกสาร",
  "Stop camera": "ปิดกล้อง",
  "Start camera": "เปิดกล้อง",
  "Contract number": "หมายเลขสัญญา",
  "The mock reference lookup compares the return form against the contract with this number.":
    "การค้นหาข้อมูลอ้างอิงจำลองจะเปรียบเทียบแบบฟอร์มคืนสินค้ากับสัญญาที่มีหมายเลขนี้",
  "Sample scenario": "สถานการณ์ตัวอย่าง",
  "Chooses which synthetic fixture the mock services return. No real system is read.":
    "เลือกชุดข้อมูลสังเคราะห์ที่บริการจำลองจะส่งกลับ ไม่มีการอ่านระบบจริง",
  "Running inspection…": "กำลังรันการตรวจสอบ…",
  "Run inspection": "รันการตรวจสอบ",
  "Sending the document to the mock backend and waiting for the result…":
    "กำลังส่งเอกสารไปยังแบ็กเอนด์จำลองและรอผลลัพธ์…",
  "The result is staged for a person to review; nothing is confirmed here.":
    "ผลลัพธ์จะรอให้บุคคลตรวจทาน ระบบจะไม่ยืนยันใด ๆ ที่นี่",
  "The inspection did not run": "การตรวจสอบไม่ได้รัน",
  "Add the invoice document before running the comparison.":
    "เพิ่มเอกสารใบแจ้งหนี้ก่อนรันการเปรียบเทียบ",
  "Add the purchase order document before running the comparison.":
    "เพิ่มเอกสารใบสั่งซื้อก่อนรันการเปรียบเทียบ",
  "Add one PDF or PNG document before running the inspection.":
    "เพิ่มเอกสาร PDF หรือ PNG หนึ่งไฟล์ก่อนรันการตรวจสอบ",
  "Enter the contract number this return form belongs to.":
    "กรอกหมายเลขสัญญาที่แบบฟอร์มคืนสินค้านี้สังกัด",
  "The demo sample image could not be built in this browser. Choose a PDF or PNG file instead.":
    "ไม่สามารถสร้างภาพตัวอย่างจำลองในเบราว์เซอร์นี้ได้ กรุณาเลือกไฟล์ PDF หรือ PNG แทน",
  "The demo PDF set could not be built in this browser. Choose a PDF or PNG file instead.":
    "ไม่สามารถสร้างชุด PDF ตัวอย่างในเบราว์เซอร์นี้ได้ กรุณาเลือกไฟล์ PDF หรือ PNG แทน",
  "This browser or device offers no camera. PNG upload still works without it.":
    "เบราว์เซอร์หรืออุปกรณ์นี้ไม่มีกล้อง การอัปโหลด PNG ยังใช้งานได้โดยไม่ต้องใช้กล้อง",
  "The camera was denied or is unavailable. Choose a PNG file instead; the rest of the form still works.":
    "กล้องถูกปฏิเสธหรือไม่พร้อมใช้งาน กรุณาเลือกไฟล์ PNG แทน ส่วนที่เหลือของแบบฟอร์มยังใช้งานได้",
  "The camera has no picture yet. Wait a moment, then capture again.":
    "กล้องยังไม่มีภาพ กรุณารอสักครู่แล้วถ่ายอีกครั้ง",
  "The camera picture could not be drawn in this browser. Choose a PNG file instead.":
    "ไม่สามารถวาดภาพจากกล้องในเบราว์เซอร์นี้ได้ กรุณาเลือกไฟล์ PNG แทน",
  "The camera picture could not be encoded as PNG. Capture again or choose a file.":
    "ไม่สามารถเข้ารหัสภาพจากกล้องเป็น PNG ได้ กรุณาถ่ายใหม่หรือเลือกไฟล์",
  "The camera picture was not a usable PNG. Capture again or choose a file.":
    "ภาพจากกล้องไม่ใช่ PNG ที่ใช้งานได้ กรุณาถ่ายใหม่หรือเลือกไฟล์",
  "The inspection did not run. Check the mock backend and try again.":
    "การตรวจสอบไม่ได้รัน ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "{name} could not be read. Choose a PDF or PNG document and try again.":
    "ไม่สามารถอ่าน {name} ได้ กรุณาเลือกเอกสาร PDF หรือ PNG แล้วลองอีกครั้ง",
  "Add a PDF or PNG document before running the inspection.":
    "เพิ่มเอกสาร PDF หรือ PNG ก่อนรันการตรวจสอบ",
  "3-doc billing set 1 (clean tax invoice and signed PO)":
    "ชุดวางบิล 3 ฉบับ ชุดที่ 1 (ใบกำกับภาษีสมบูรณ์และ PO ที่ลงนามแล้ว)",
  "3-doc billing set 2 (non-tax invoice, discount lines)":
    "ชุดวางบิล 3 ฉบับ ชุดที่ 2 (ใบแจ้งหนี้ไม่ใช่ใบกำกับภาษี มีรายการส่วนลด)",
  "3-doc billing set 3 (unsigned PO and missing tax header)":
    "ชุดวางบิล 3 ฉบับ ชุดที่ 3 (PO ไม่ได้ลงนามและขาดหัวใบกำกับภาษี)",
  "Matching invoice and purchase order": "ใบแจ้งหนี้และใบสั่งซื้อที่ตรงกัน",
  "Quantity and total mismatch": "จำนวนและยอดรวมไม่ตรงกัน",
  "Ambiguous item rows": "แถวรายการสินค้ากำกวม",
  "Unreadable scan": "สแกนอ่านไม่ได้",
  "Extra item row on the invoice": "มีแถวรายการสินค้าเกินในใบแจ้งหนี้",
  "Duplicate item code": "รหัสสินค้าซ้ำ",
  "Return form matches the contract": "แบบฟอร์มคืนสินค้าตรงกับสัญญา",
  "Returned quantity differs": "จำนวนที่คืนไม่ตรงกัน",
  "Contract number missing on the form": "แบบฟอร์มขาดหมายเลขสัญญา",

  "Inspection review": "ตรวจทานผลการตรวจ",
  "Loading the staged record and its audit trail…": "กำลังโหลดบันทึกที่รอตรวจทานและประวัติการตรวจสอบ…",
  "Reading the review state from the mock backend.": "กำลังอ่านสถานะการตรวจทานจากแบ็กเอนด์จำลอง",
  "The staged record could not be opened.": "ไม่สามารถเปิดบันทึกที่รอตรวจทานได้",
  "Review could not be loaded": "ไม่สามารถโหลดการตรวจทานได้",
  "The mock backend did not answer.": "แบ็กเอนด์จำลองไม่ตอบสนอง",
  "A person decides here. The AI result stays visible, and nothing is confirmed until the profile action is pressed.":
    "บุคคลเป็นผู้ตัดสินใจที่นี่ ผลลัพธ์จาก AI จะยังแสดงอยู่ และจะไม่มีการยืนยันจนกว่าจะกดปุ่มดำเนินการของโปรไฟล์",
  "Profile": "โปรไฟล์",
  "Mode": "โหมด",
  "AI result": "ผลลัพธ์ AI",
  "Processing node": "โหนดประมวลผล",
  "Latency": "เวลาตอบสนอง",
  "Human edits": "การแก้ไขโดยบุคคล",
  "{passing} of {total}": "{passing} จาก {total}",
  "{edited} of {total} fields": "{edited} จาก {total} ฟิลด์",
  "Reviewer": "ผู้ตรวจทาน",
  "Every edit, recheck and confirmation is written to the audit trail with this name.":
    "ทุกการแก้ไข การตรวจใหม่ และการยืนยันจะถูกบันทึกในประวัติการตรวจสอบพร้อมชื่อนี้",
  "Reviewer name": "ชื่อผู้ตรวจทาน",
  "Extracted fields": "ฟิลด์ที่ดึงออกมา",
  "Original AI values stay visible after a human edit. Evidence appears when the mock OCR reported it.":
    "ค่าเดิมจาก AI จะยังแสดงหลังการแก้ไขโดยบุคคล หลักฐานจะปรากฏเมื่อ OCR จำลองรายงานไว้",
  "Field": "ฟิลด์",
  "Original AI value": "ค่าเดิมจาก AI",
  "Current value": "ค่าปัจจุบัน",
  "Edited": "แก้ไขแล้ว",
  "Confidence {percent}%": "ความเชื่อมั่น {percent}%",
  "Confidence not reported": "ไม่ได้รายงานความเชื่อมั่น",
  "Edit one field": "แก้ไขหนึ่งฟิลด์",
  "The API records the original value, the new value, the reviewer and the reason.":
    "API บันทึกค่าเดิม ค่าใหม่ ผู้ตรวจทาน และเหตุผล",
  "New value": "ค่าใหม่",
  "true ({label})": "จริง ({label})",
  "false ({label})": "เท็จ ({label})",
  "Choose true or false. The saved value stays a JSON boolean.":
    "เลือกจริงหรือเท็จ ค่าที่บันทึกจะยังเป็น JSON boolean",
  "Text, a number, true or false, or a JSON list. Empty means the value is missing.":
    "ข้อความ ตัวเลข จริงหรือเท็จ หรือรายการ JSON ค่าว่างหมายถึงไม่มีค่า",
  "Reason for edit": "เหตุผลในการแก้ไข",
  "Read the quantity from page 1": "อ่านจำนวนจากหน้า 1",
  "Save field edit": "บันทึกการแก้ไขฟิลด์",
  "Saving the field edit…": "กำลังบันทึกการแก้ไขฟิลด์…",
  "An edit is saved before the checklist is recalculated.":
    "การแก้ไขจะถูกบันทึกก่อนคำนวณรายการตรวจใหม่",
  "Checklist": "รายการตรวจ",
  "{passing} of {total} checks pass. The table scrolls inside its own frame and keeps its header in view.":
    "ผ่าน {passing} จาก {total} รายการตรวจ ตารางเลื่อนภายในกรอบของตัวเองและคงหัวตารางไว้",
  "{passing} of {total} checks pass. These statuses were not recalculated after the saved edit; run recheck to refresh them.":
    "ผ่าน {passing} จาก {total} รายการตรวจ สถานะเหล่านี้ยังไม่ได้คำนวณใหม่หลังการแก้ไขที่บันทึกไว้ กดตรวจใหม่เพื่อรีเฟรช",
  "Checklist checks": "รายการตรวจ",
  "Rule": "กฎ",
  "Document value": "ค่าจากเอกสาร",
  "Reference value": "ค่าอ้างอิง",
  "Status": "สถานะ",
  "Reason": "เหตุผล",
  "No checklist items were returned for this record.":
    "ไม่มีรายการตรวจถูกส่งกลับสำหรับบันทึกนี้",
  "Decision": "การตัดสินใจ",
  "Recheck recalculates every rule from the current values. Confirmation needs every required value and every check to pass.":
    "การตรวจใหม่จะคำนวณทุกกฎจากค่าปัจจุบัน การยืนยันต้องมีค่าที่จำเป็นครบและผ่านทุกรายการตรวจ",
  "Reason for confirmation": "เหตุผลในการยืนยัน",
  "Checked every value against the document": "ตรวจสอบทุกค่ากับเอกสารแล้ว",
  "Confirmation blocked": "การยืนยันถูกบล็อก",
  "Rechecking…": "กำลังตรวจใหม่…",
  "Recheck checklist": "ตรวจรายการใหม่",
  "Confirming…": "กำลังยืนยัน…",
  "Confirm record": "ยืนยันบันทึก",
  "Sending the explicit confirmation to the backend…":
    "กำลังส่งการยืนยันอย่างชัดเจนไปยังแบ็กเอนด์…",
  "Confirmation is never automatic.": "การยืนยันไม่เคยเกิดขึ้นอัตโนมัติ",
  "Enter the reviewer name before saving an edit, rechecking or confirming.":
    "กรอกชื่อผู้ตรวจทานก่อนบันทึกการแก้ไข ตรวจใหม่ หรือยืนยัน",
  "Enter a reason for this field edit before saving.":
    "กรอกเหตุผลในการแก้ไขฟิลด์นี้ก่อนบันทึก",
  "Enter a reason for confirmation before pressing the action.":
    "กรอกเหตุผลในการยืนยันก่อนกดดำเนินการ",
  "Saved the edit to {field}. Run recheck to recalculate the checklist.":
    "บันทึกการแก้ไข {field} แล้ว กดตรวจใหม่เพื่อคำนวณรายการตรวจอีกครั้ง",
  "Checklist recalculated from the current human values.":
    "คำนวณรายการตรวจใหม่จากค่าที่บุคคลแก้ไขล่าสุดแล้ว",
  "The record is confirmed by a person and is ready for the confirmed-only export.":
    "บันทึกได้รับการยืนยันโดยบุคคลและพร้อมสำหรับการส่งออกเฉพาะรายการที่ยืนยันแล้ว",
  "The review request did not complete. Check the mock backend and try again.":
    "คำขอตรวจทานไม่สำเร็จ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "none": "ไม่มี",
  "Signed": "ลงนามแล้ว",
  "No signature": "ไม่มีการลงนาม",
  "Tax invoice": "ใบกำกับภาษี",
  "Not a tax invoice": "ไม่ใช่ใบกำกับภาษี",

  "Audit trail": "ประวัติการตรวจสอบ",
  "Append-only history": "ประวัติแบบเพิ่มอย่างเดียว",
  "{count} events": "{count} รายการ",
  "{count} event": "{count} รายการ",
  "Field edited": "แก้ไขฟิลด์",
  "Checklist rechecked": "ตรวจรายการใหม่",
  "Decision recorded": "บันทึกการตัดสินใจ",
  "No reason recorded": "ไม่ได้บันทึกเหตุผล",
  "unknown status": "สถานะไม่ทราบ",
  "{field}: {from} to {to}. Reason: {reason}": "{field}: {from} เป็น {to} เหตุผล: {reason}",
  "Status became {status} with {checks} unresolved checks and {fields} unresolved fields.":
    "สถานะเปลี่ยนเป็น {status} โดยมีรายการตรวจที่ยังไม่คลี่คลาย {checks} รายการ และฟิลด์ที่ยังไม่คลี่คลาย {fields} ฟิลด์",
  "Record {decision}. Reason: {reason}": "บันทึก {decision} เหตุผล: {reason}",
  "recorded": "แล้ว",
  "No events yet. Field edits, rechecks and the final decision appear here, newest last.":
    "ยังไม่มีเหตุการณ์ การแก้ไขฟิลด์ การตรวจใหม่ และการตัดสินใจสุดท้ายจะแสดงที่นี่ โดยใหม่สุดอยู่ท้ายสุด",

  "Confirmed-only CSV export": "ส่งออก CSV เฉพาะที่ยืนยันแล้ว",
  "Preview the file the backend serves, then download that same text.":
    "ดูตัวอย่างไฟล์ที่แบ็กเอนด์ให้บริการ แล้วดาวน์โหลดข้อความเดียวกันนั้น",
  "{count} confirmed rows": "{count} แถวที่ยืนยันแล้ว",
  "{count} confirmed row": "{count} แถวที่ยืนยันแล้ว",
  "Export unavailable": "ไม่สามารถส่งออกได้",
  "Waiting for the export": "กำลังรอการส่งออก",
  "Human in the loop": "มีบุคคลอยู่ในขั้นตอน",
  "Only CONFIRMED records appear in this CSV export. A staged record that still needs review is never written into the file: a person must confirm it in the review step on the inspection workspace first.":
    "เฉพาะบันทึกที่ยืนยันแล้วเท่านั้นที่ปรากฏในไฟล์ CSV นี้ บันทึกที่ยังรอตรวจทานจะไม่ถูกเขียนลงไฟล์ บุคคลต้องยืนยันในขั้นตอนตรวจทานบนพื้นที่ตรวจสอบก่อน",
  "Download confirmed.csv": "ดาวน์โหลด confirmed.csv",
  "Download confirmed.json": "ดาวน์โหลด confirmed.json",
  "Refresh export": "รีเฟรชการส่งออก",
  "Reading the confirmed records from the mock backend.":
    "กำลังอ่านบันทึกที่ยืนยันแล้วจากแบ็กเอนด์จำลอง",
  "No download is offered until the export answers again.":
    "จะยังไม่มีการดาวน์โหลดจนกว่าการส่งออกจะตอบกลับอีกครั้ง",
  "Refreshing the confirmed rows from the mock backend.":
    "กำลังรีเฟรชแถวที่ยืนยันแล้วจากแบ็กเอนด์จำลอง",
  "The download unlocks after the first record is confirmed.":
    "การดาวน์โหลดจะเปิดใช้งานหลังยืนยันบันทึกแรก",
  "Downloads the exact data served by the confirmed CSV and JSON endpoints.":
    "ดาวน์โหลดข้อมูลจริงที่ให้บริการโดยปลายทาง CSV และ JSON ที่ยืนยันแล้ว",
  "The confirmed export could not be read": "ไม่สามารถอ่านการส่งออกที่ยืนยันแล้วได้",
  "Retry export": "ลองส่งออกอีกครั้ง",
  "No confirmed records yet": "ยังไม่มีบันทึกที่ยืนยันแล้ว",
  "The file holds only its header row ({columns}). ": "ไฟล์มีเพียงแถวหัวตาราง ({columns}) ",
  "The file holds no rows yet. ": "ไฟล์ยังไม่มีแถวข้อมูล ",
  "Staged inspections stay out of this export until a person confirms one in the review step above.":
    "ผลตรวจที่รอตรวจทานจะไม่ถูกส่งออกจนกว่าบุคคลจะยืนยันในขั้นตอนตรวจทานด้านบน",
  "{rows} {rowLabel} · {cols} columns · the preview scrolls inside its own frame and keeps the header in view.":
    "{rows} {rowLabel} · {cols} คอลัมน์ · ตัวอย่างเลื่อนภายในกรอบของตัวเองและคงหัวตารางไว้",
  "row": "แถว",
  "rows": "แถว",
  "Confirmed CSV preview": "ตัวอย่าง CSV ที่ยืนยันแล้ว",
  "Confirmed records exactly as they appear in confirmed.csv":
    "บันทึกที่ยืนยันแล้วตามที่ปรากฏใน confirmed.csv",
  "Preview confirmed.json API payload": "ดูตัวอย่างข้อมูล API ของ confirmed.json",
  "The confirmed export did not answer. Check the mock backend and try again.":
    "การส่งออกที่ยืนยันแล้วไม่ตอบสนอง ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",

  "Enter a profile name. It is the title a reviewer sees.":
    "กรอกชื่อโปรไฟล์ ซึ่งเป็นชื่อที่ผู้ตรวจทานเห็น",
  "Enter the department this profile serves.": "กรอกแผนกที่โปรไฟล์นี้ให้บริการ",
  "Enter the action label a reviewer clicks, such as Review material request.":
    "กรอกป้ายการดำเนินการที่ผู้ตรวจทานกด เช่น Review material request",
  "Keep at least one input type. The intake page needs to know what a document provides.":
    "ต้องมีประเภทอินพุตอย่างน้อยหนึ่งรายการ หน้าส่งเอกสารต้องรู้ว่าเอกสารให้ข้อมูลอะไร",
  "Every input type needs a name. Type a name or remove the blank row.":
    "ประเภทอินพุตทุกแถวต้องมีชื่อ กรอกชื่อหรือลบแถวว่าง",
  "Duplicate input type: {value}. Each input type is listed once.":
    "ประเภทอินพุตซ้ำ: {value} แต่ละประเภทระบุเพียงครั้งเดียว",
  "Keep at least one field. A profile with no fields cannot inspect a document.":
    "ต้องมีฟิลด์อย่างน้อยหนึ่งรายการ โปรไฟล์ที่ไม่มีฟิลด์ไม่สามารถตรวจเอกสารได้",
  "Every field needs a name. Type a name or remove the blank row.":
    "ฟิลด์ทุกแถวต้องมีชื่อ กรอกชื่อหรือลบแถวว่าง",
  "Duplicate field name: {value}. Each field is checked once, so rename or remove the repeat.":
    "ชื่อฟิลด์ซ้ำ: {value} แต่ละฟิลด์ถูกตรวจครั้งเดียว กรุณาเปลี่ยนชื่อหรือลบรายการซ้ำ",
  "Every warning condition needs a name. Type a name or remove the blank row.":
    "เงื่อนไขคำเตือนทุกแถวต้องมีชื่อ กรอกชื่อหรือลบแถวว่าง",
  "Every lookup endpoint needs a value. Type an endpoint or remove the blank row.":
    "ปลายทางการค้นหาทุกรายการต้องมีค่า กรอกปลายทางหรือลบแถวว่าง",
  "Duplicate lookup endpoint: {value}. Each endpoint is listed once.":
    "ปลายทางการค้นหาซ้ำ: {value} แต่ละปลายทางระบุเพียงครั้งเดียว",
  "Enter a rule name. The checklist uses it as the label.":
    "กรอกชื่อกฎ รายการตรวจจะใช้เป็นป้ายกำกับ",
  "Every required field needs a name. Type a name or remove the blank row.":
    "ฟิลด์ที่จำเป็นทุกแถวต้องมีชื่อ กรอกชื่อหรือลบแถวว่าง",
  "Duplicate required field: {value}. Each field is required once.":
    "ฟิลด์ที่จำเป็นซ้ำ: {value} แต่ละฟิลด์ระบุว่าจำเป็นเพียงครั้งเดียว",
  "Keep at least one rule enabled. The inspection needs an active check to run.":
    "เปิดใช้กฎอย่างน้อยหนึ่งข้อ การตรวจสอบต้องมีรายการตรวจที่ใช้งานอยู่",
  "This profile could not be saved. Check the mock backend and try again.":
    "ไม่สามารถบันทึกโปรไฟล์นี้ได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "This profile could not be loaded. Check the mock backend and retry.":
    "ไม่สามารถโหลดโปรไฟล์นี้ได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",

  "Intake mode": "รูปแบบการรับเอกสาร",
  "Let the AI Agent read unlabelled documents, or choose a profile and fill each slot yourself.":
    "ให้เอเจนต์ AI อ่านเอกสารที่ยังไม่ได้ระบุประเภท หรือเลือกโปรไฟล์และกรอกแต่ละช่องด้วยตนเอง",
  "Smart Agent Dropzone (Auto-detect)": "โซนวางเอกสารเอเจนต์อัจฉริยะ (ตรวจจับอัตโนมัติ)",
  "Manual Profile & Slots": "โปรไฟล์และช่องเอกสารแบบกำหนดเอง",
  "Smart triage": "การคัดแยกอัจฉริยะ",
  "Detected profile: {profile}": "โปรไฟล์ที่ตรวจพบ: {profile}",
  "Missing purchase order fetched from Mock PO ETL":
    "ดึงใบสั่งซื้อที่ขาดหายจาก Mock PO ETL",
  "Billing note": "ใบวางบิล",
  "Invoice": "ใบแจ้งหนี้",
  "Purchase order": "ใบสั่งซื้อ",
  "Equipment return": "การคืนอุปกรณ์",
  "Material request": "ใบขอเบิกวัสดุ",

  "Drop 1 to 5 unlabelled PDF or PNG files. The Agent reads each file, detects its role, chooses the profile, and looks up a missing purchase order automatically.":
    "วางไฟล์ PDF หรือ PNG ที่ยังไม่ได้ระบุประเภท 1 ถึง 5 ไฟล์ เอเจนต์จะอ่านแต่ละไฟล์ ตรวจจับบทบาท เลือกโปรไฟล์ และค้นหาใบสั่งซื้อที่ขาดหายให้อัตโนมัติ",
  "Drop unlabelled documents here": "วางเอกสารที่ยังไม่ได้ระบุประเภทที่นี่",
  "Each file is classified before anything is staged for review.":
    "แต่ละไฟล์จะถูกจำแนกประเภทก่อนจัดเก็บเพื่อรอตรวจทาน",
  "Choose documents": "เลือกเอกสาร",
  "{count} of {total} staged": "จัดเก็บแล้ว {count} จาก {total}",
  "Staged documents": "เอกสารที่จัดเก็บไว้",
  "Document {number} of {total}": "เอกสารที่ {number} จาก {total}",
  "Remove {name}": "ลบ {name}",
  "No documents staged yet.": "ยังไม่มีเอกสารที่จัดเก็บไว้",
  "Sample bundle": "ชุดตัวอย่าง",
  "Choose which unlabelled sample bundle the mock services return. No real system is read.":
    "เลือกชุดตัวอย่างที่ยังไม่ได้ระบุประเภทที่บริการจำลองจะส่งกลับ ระบบจริงจะไม่ถูกอ่าน",
  "Load unlabelled sample bundle": "โหลดชุดตัวอย่างที่ยังไม่ได้ระบุประเภท",
  "Agent instruction / hint": "คำสั่ง / คำใบ้สำหรับเอเจนต์",
  "Optional. Tell the Agent what these documents are, in plain language.":
    "ไม่บังคับ บอกเอเจนต์ว่าเอกสารเหล่านี้คืออะไรด้วยภาษาธรรมดา",
  "Example: a supplier bill and an invoice; the purchase order is missing.":
    "ตัวอย่าง: ใบวางบิลผู้ขายและใบแจ้งหนี้ โดยไม่มีใบสั่งซื้อ",
  "Running AI agent triage…": "กำลังรันการคัดแยกด้วยเอเจนต์ AI…",
  "Run AI Agent Triage": "รันการคัดแยกด้วยเอเจนต์ AI",
  "Detecting document roles, choosing a profile, and staging the inspection…":
    "กำลังตรวจจับบทบาทเอกสาร เลือกโปรไฟล์ และจัดเก็บผลตรวจ…",
  "The Agent stages the inspection for a person to review; nothing is confirmed here.":
    "เอเจนต์จะจัดเก็บผลตรวจให้บุคคลตรวจทาน ระบบจะไม่ยืนยันสิ่งใดที่นี่",
  "The AI agent triage did not run": "การคัดแยกด้วยเอเจนต์ AI ไม่ได้ทำงาน",
  "The AI agent triage did not run. Check the mock backend and try again.":
    "การคัดแยกด้วยเอเจนต์ AI ไม่ได้ทำงาน ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "Only {total} documents can be staged. Remove one before adding another.":
    "จัดเก็บเอกสารได้สูงสุด {total} ไฟล์ ลบหนึ่งไฟล์ก่อนเพิ่มไฟล์ใหม่",
  "{count} files were skipped because only {total} documents can be staged.":
    "ข้ามไป {count} ไฟล์ เนื่องจากจัดเก็บเอกสารได้สูงสุด {total} ไฟล์",
  "The sample bundle could not be built in this browser. Choose PDF or PNG files instead.":
    "ไม่สามารถสร้างชุดตัวอย่างในเบราว์เซอร์นี้ได้ เลือกไฟล์ PDF หรือ PNG แทน",
  "Add 1 to 5 documents before running the AI agent triage.":
    "เพิ่มเอกสาร 1 ถึง 5 ไฟล์ก่อนรันการคัดแยกด้วยเอเจนต์ AI",
  "Only {total} documents can be sent at once. Remove documents until {total} or fewer remain.":
    "ส่งเอกสารได้ครั้งละสูงสุด {total} ไฟล์ ลบเอกสารจนเหลือ {total} ไฟล์หรือน้อยกว่า",
  "2 unlabelled billing files with an automatic PO lookup":
    "ไฟล์วางบิลที่ยังไม่ได้ระบุประเภท 2 ไฟล์ พร้อมค้นหาใบสั่งซื้ออัตโนมัติ",
  "3 unlabelled billing files": "ไฟล์วางบิลที่ยังไม่ได้ระบุประเภท 3 ไฟล์",
  "1 unlabelled equipment return form": "แบบฟอร์มคืนอุปกรณ์ที่ยังไม่ได้ระบุประเภท 1 ไฟล์",
  "1 unlabelled material request form": "แบบฟอร์มขอเบิกวัสดุที่ยังไม่ได้ระบุประเภท 1 ไฟล์",

  "Every AI policy needs a sentence. Write one or remove the blank row.":
    "นโยบาย AI ทุกแถวต้องมีประโยค เขียนประโยคหรือลบแถวว่าง",
  "Duplicate AI policy: {value}. Each policy is listed once.":
    "นโยบาย AI ซ้ำ: {value} แต่ละนโยบายระบุเพียงครั้งเดียว",
  "AI natural-language policies": "นโยบาย AI ภาษาธรรมชาติ",
  "Plain-language instructions the AI evaluates alongside the deterministic rules. Each policy is one sentence, in Thai or English.":
    "คำสั่งภาษาธรรมชาติที่ AI ประเมินร่วมกับกฎที่แน่นอน แต่ละนโยบายเป็นหนึ่งประโยค ภาษาไทยหรืออังกฤษ",
  "{count} AI policies": "นโยบาย AI {count} รายการ",
  "{count} AI policy": "นโยบาย AI {count} รายการ",
  "Add AI policy": "เพิ่มนโยบาย AI",
  "0 or more policies. A blank or repeated policy is stopped before the profile is saved.":
    "ไม่มีหรือมีนโยบายหลายรายการก็ได้ นโยบายว่างหรือซ้ำจะถูกหยุดก่อนบันทึกโปรไฟล์",
  "Quick insert an example policy, then edit it.":
    "แทรกนโยบายตัวอย่างอย่างรวดเร็ว แล้วแก้ไขได้",
  "The purchase order number on the invoice must match the purchase order.":
    "เลขที่ใบสั่งซื้อบนใบแจ้งหนี้ต้องตรงกับใบสั่งซื้อ",
  "Flag the record when the vendor name differs across the bill, invoice, and purchase order.":
    "แจ้งเตือนบันทึกเมื่อชื่อผู้ขายแตกต่างกันระหว่างใบวางบิล ใบแจ้งหนี้ และใบสั่งซื้อ",
  "Mark the record for review when a signature is missing on any document.":
    "ทำเครื่องหมายให้ตรวจทานเมื่อเอกสารใดขาดลายเซ็น",

  "AI Agent insights": "ข้อมูลเชิงลึกจากเอเจนต์ AI",
  "The Agent's summary, reasoning trace, anomalies, vendor memo and grounded answers. Nothing here confirms or exports a record.":
    "สรุปของเอเจนต์ ลำดับการคิด ข้อผิดปกติ ร่างจดหมายถึงผู้ขาย และคำตอบที่อ้างอิงบันทึกนี้ ไม่มีการยืนยันหรือส่งออกบันทึกใดที่นี่",
  "Agent insight views": "มุมมองข้อมูลเชิงลึกของเอเจนต์",
  "Overview & Trace": "ภาพรวมและลำดับการทำงาน",
  "Draft Vendor Memo": "ร่างจดหมายถึงผู้ขาย",
  "Ask Agent Copilot": "ถามเอเจนต์ผู้ช่วย",
  "Executive summary": "บทสรุปผู้บริหาร",
  "No executive summary was recorded for this run.": "ไม่มีบทสรุปผู้บริหารที่บันทึกไว้สำหรับการรันนี้",
  "Recommended action": "การดำเนินการที่แนะนำ",
  "No recommended action was recorded for this run.": "ไม่มีการดำเนินการที่แนะนำที่บันทึกไว้สำหรับการรันนี้",
  "Contextual anomalies": "ข้อผิดปกติตามบริบท",
  "{count} anomaly": "ข้อผิดปกติ {count} รายการ",
  "{count} anomalies": "ข้อผิดปกติ {count} รายการ",
  "INFO": "ข้อมูล",
  "No contextual anomalies detected.": "ไม่พบข้อผิดปกติตามบริบท",
  "Agent reasoning & tool trace": "ลำดับการคิดและการใช้เครื่องมือของเอเจนต์",
  "Agent reasoning and tool trace": "ลำดับการคิดและการใช้เครื่องมือของเอเจนต์",
  "{count} step": "{count} ขั้นตอน",
  "{count} steps": "{count} ขั้นตอน",
  "Step {index}": "ขั้นตอนที่ {index}",
  "Input: {value}": "ข้อมูลเข้า: {value}",
  "Output: {value}": "ผลลัพธ์: {value}",
  "No agent trace was recorded for this older run. Draft Vendor Memo and Ask Agent Copilot still work on demand.":
    "ไม่มีการบันทึกลำดับการทำงานของเอเจนต์สำหรับการรันเก่านี้ ร่างจดหมายถึงผู้ขายและถามเอเจนต์ผู้ช่วยยังใช้งานได้ตามต้องการ",
  "Classify": "จำแนกประเภท",
  "Plan": "วางแผน",
  "Tool call": "เรียกเครื่องมือ",
  "Anomaly scan": "สแกนข้อผิดปกติ",
  "Policy check": "ตรวจตามนโยบาย",
  "Synthesize": "สังเคราะห์",
  "Memo tone": "โทนของจดหมาย",
  "Polite vendor request": "คำขอสุภาพถึงผู้ขาย",
  "Internal escalation": "การยกระดับภายใน",
  "Generate memo with AI": "สร้างจดหมายด้วย AI",
  "Generating the memo…": "กำลังสร้างจดหมาย…",
  "Copy memo": "คัดลอกจดหมาย",
  "Memo copied.": "คัดลอกจดหมายแล้ว",
  "The memo could not be copied. Select the text and copy it.":
    "ไม่สามารถคัดลอกจดหมายได้ เลือกข้อความแล้วคัดลอกด้วยตนเอง",
  "Subject: {value}": "หัวเรื่อง: {value}",
  "Vendor memo draft": "ร่างจดหมายถึงผู้ขาย",
  "Draft a vendor memo to see it here.": "สร้างร่างจดหมายถึงผู้ขายเพื่อแสดงที่นี่",
  "Recommended action: {value}": "การดำเนินการที่แนะนำ: {value}",
  "The vendor memo could not be drafted. Check the mock backend and try again.":
    "ไม่สามารถร่างจดหมายถึงผู้ขายได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "Summarize mismatches and root cause": "สรุปความไม่ตรงกันและสาเหตุราก",
  "Was this invoice submitted before?": "ใบแจ้งหนี้นี้เคยถูกส่งมาก่อนหรือไม่",
  "What must the vendor fix before approval?": "ผู้ขายต้องแก้ไขอะไรก่อนการอนุมัติ",
  "Copilot question history": "ประวัติคำถามถึงผู้ช่วย",
  "Tools used:": "เครื่องมือที่ใช้:",
  "Reading the record…": "กำลังอ่านบันทึก…",
  "No questions yet. Ask the Agent about this record, or start with one of the prompts above.":
    "ยังไม่มีคำถาม ถามเอเจนต์เกี่ยวกับบันทึกนี้ หรือเริ่มจากคำถามแนะนำด้านบน",
  "Question for the Agent": "คำถามถึงเอเจนต์",
  "Ask about this record in plain language.": "ถามเกี่ยวกับบันทึกนี้ด้วยภาษาธรรมดา",
  "Asking the Agent…": "กำลังถามเอเจนต์…",
  "Ask Agent": "ถามเอเจนต์",
  "Answers stay grounded in this record and its audit trail.":
    "คำตอบอ้างอิงจากบันทึกนี้และประวัติการตรวจสอบ",
  "Type a question before asking the Agent.": "พิมพ์คำถามก่อนถามเอเจนต์",
  "The Agent's answer could not be loaded. Check the mock backend and try again.":
    "ไม่สามารถโหลดคำตอบของเอเจนต์ได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "AI Rule Assistant": "ผู้ช่วยกฎ AI",
  "Item aliases": "ชื่อเรียกแทนรายการ",
  "Canonical item names and the other names reviewers use for them. AI suggestions and manual aliases are saved with the profile.":
    "ชื่อรายการมาตรฐานและชื่ออื่นที่ผู้ตรวจใช้เรียก รายการที่ AI แนะนำและที่เพิ่มเองจะถูกบันทึกพร้อมโปรไฟล์",
  "{count} alias row": "{count} แถวชื่อเรียกแทน",
  "{count} alias rows": "{count} แถวชื่อเรียกแทน",
  "No item aliases yet. Add one when reviewers use a different name for an item.":
    "ยังไม่มีชื่อเรียกแทนรายการ เพิ่มเมื่อผู้ตรวจใช้ชื่ออื่นเรียกสินค้า",
  "Canonical item": "รายการมาตรฐาน",
  "Aliases (comma separated)": "ชื่อเรียกแทน (คั่นด้วยจุลภาค)",
  "Remove alias {number}": "ลบชื่อเรียกแทน {number}",
  "Add alias": "เพิ่มชื่อเรียกแทน",
  "Every alias row needs a canonical item name. Type a name or remove the blank row.":
    "ทุกแถวชื่อเรียกแทนต้องมีชื่อรายการมาตรฐาน กรอกชื่อหรือลบแถวว่างออก",
  "Duplicate canonical item: {value}. Each item is listed once.":
    "ชื่อรายการมาตรฐานซ้ำ: {value} แต่ละรายการระบุเพียงครั้งเดียว",
  "Prompt-to-Profile Generator": "ตัวสร้างโปรไฟล์จากคำสั่ง",
  "Describe the rule in plain language. The AI drafts profile policies and warning conditions; you inspect every tab before Save profile is pressed.":
    "อธิบายกฎด้วยภาษาธรรมดา AI จะร่างนโยบายและเงื่อนไขคำเตือนของโปรไฟล์ คุณตรวจทุกแท็บก่อนกดบันทึกโปรไฟล์",
  "Profile instruction": "คำสั่งสำหรับโปรไฟล์",
  "Describe the policy this profile should enforce.": "อธิบายนโยบายที่โปรไฟล์นี้ต้องบังคับใช้",
  "Travel toll and fuel receipts must be rejected when they are dated on a weekend, and no claim may exceed a 2,000 THB cap.":
    "ใบเสร็จทางด่วนและน้ำมันต้องถูกปฏิเสธเมื่อลงวันที่ในวันเสาร์หรืออาทิตย์ และรายการใดต้องไม่เกิน 2,000 บาท",
  "Strict three-document billing: require signed tax invoices and purchase order totals that match the invoice before approval.":
    "การเรียกเก็บแบบสามเอกสารเข้มงวด: ต้องมีใบกำกับภาษีที่ลงนาม และยอดใบสั่งซื้อต้องตรงกับใบแจ้งหนี้ก่อนอนุมัติ",
  "Generate draft with AI": "สร้างร่างด้วย AI",
  "Generating the draft…": "กำลังสร้างร่าง…",
  "Enter a profile instruction before generating a draft.": "กรอกคำสั่งสำหรับโปรไฟล์ก่อนสร้างร่าง",
  "The draft could not be generated. Check the mock backend and try again.":
    "ไม่สามารถสร้างร่างได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "Reading the instruction and drafting the profile…": "กำลังอ่านคำสั่งและร่างโปรไฟล์…",
  "Applied changes": "การเปลี่ยนแปลงที่ใช้แล้ว",
  "Before: {value}": "ก่อน: {value}",
  "After: {value}": "หลัง: {value}",
  "No fields changed for this instruction.": "ไม่มีฟิลด์ใดเปลี่ยนแปลงจากคำสั่งนี้",
  "Learn from Past Corrections": "เรียนรู้จากการแก้ไขที่ผ่านมา",
  "Reads the field edits reviewers already made and suggests profile updates. A suggestion changes the draft only after you apply it.":
    "อ่านการแก้ไขฟิลด์ที่ผู้ตรวจเคยทำ และแนะนำการปรับปรุงโปรไฟล์ ข้อเสนอจะเปลี่ยนร่างเมื่อคุณกดใช้เท่านั้น",
  "Analyze audit corrections": "วิเคราะห์การแก้ไขจากการตรวจสอบ",
  "Analyzing corrections…": "กำลังวิเคราะห์การแก้ไข…",
  "Reading past field edits…": "กำลังอ่านการแก้ไขฟิลด์ที่ผ่านมา…",
  "The corrections could not be analyzed. Check the mock backend and try again.":
    "ไม่สามารถวิเคราะห์การแก้ไขได้ ตรวจสอบแบ็กเอนด์จำลองแล้วลองอีกครั้ง",
  "Field edit patterns": "รูปแบบการแก้ไขฟิลด์",
  "{count} pattern": "{count} รูปแบบ",
  "{count} patterns": "{count} รูปแบบ",
  "No field-edit history yet. Reviewers' future corrections appear here.":
    "ยังไม่มีประวัติการแก้ไขฟิลด์ การแก้ไขของผู้ตรวจในอนาคตจะแสดงที่นี่",
  "{count} edits": "แก้ไข {count} ครั้ง",
  "From {value}": "จาก {value}",
  "To {value}": "เป็น {value}",
  "Suggestions": "ข้อเสนอแนะ",
  "No suggestions yet. More reviewer corrections will produce suggestions.":
    "ยังไม่มีข้อเสนอแนะ เมื่อมีการแก้ไขของผู้ตรวจเพิ่มเติมจะเกิดข้อเสนอแนะ",
  "Run the analysis to see recurring corrections and suggested aliases, policies, or warning conditions.":
    "เรียกวิเคราะห์เพื่อดูการแก้ไขที่เกิดซ้ำและข้อเสนอชื่อเรียกแทน นโยบาย หรือเงื่อนไขคำเตือน",
  "Item alias": "ชื่อเรียกแทนรายการ",
  "AI policy": "นโยบาย AI",
  "Warning condition": "เงื่อนไขคำเตือน",
  "Apply to draft": "ใช้กับร่าง",
  "Applied": "ใช้แล้ว",
  "Risk level": "ระดับความเสี่ยง",
  "3-line executive risk brief": "สรุปความเสี่ยงผู้บริหาร 3 บรรทัด",
  "Remediation: {value}": "แนวทางแก้ไข: {value}",
  "Copy email": "คัดลอกอีเมล",
  "Email copied.": "คัดลอกอีเมลแล้ว",
  "The email could not be copied. Select the subject and body and copy them.":
    "ไม่สามารถคัดลอกอีเมลได้ เลือกหัวเรื่องและเนื้อหาแล้วคัดลอกเอง",
  "3-doc billing: +450 freight charge in note vs PO": "ชุดวางบิล 3 เอกสาร: ค่าขนส่ง +450 ในใบวางบิลแต่ไม่ตรงกับใบสั่งซื้อ",
  "3-doc billing: invoice dated before PO approval": "ชุดวางบิล 3 เอกสาร: ใบแจ้งหนี้ลงวันที่ก่อนอนุมัติใบสั่งซื้อ",
  "Sample Reviewer": "ผู้ตรวจทานตัวอย่าง",
  "not set": "ยังไม่ระบุ",
};

const defaultProfileText: Record<string, string> = {
  "Sample Invoice versus Purchase Order": "ตัวอย่างใบแจ้งหนี้เทียบกับใบสั่งซื้อ",
  "Sample Accounts Payable": "ตัวอย่างบัญชีเจ้าหนี้",
  "Review invoice match": "ตรวจทานการจับคู่ใบแจ้งหนี้",
  "Sample Equipment Return": "ตัวอย่างการคืนอุปกรณ์",
  "Sample Equipment Desk": "ตัวอย่างฝ่ายอุปกรณ์",
  "Review equipment return": "ตรวจทานการคืนอุปกรณ์",
  "Sample Material Request": "ตัวอย่างใบขอเบิกวัสดุ",
  "Sample Materials Desk": "ตัวอย่างฝ่ายวัสดุ",
  "Review material request": "ตรวจทานใบขอเบิกวัสดุ",
};

const modeText: Record<string, string> = {
  IMAGE_VS_IMAGE: "เทียบเอกสารหลายฉบับ",
  IMAGE_VS_API: "เทียบเอกสารกับฐานข้อมูล API",
  IMAGE_TO_RECORD: "แปลงฟอร์มเป็นบันทึกข้อมูล",
};

const riskText: Record<string, string> = {
  HIGH: "ความเสี่ยงสูง",
  MEDIUM: "ความเสี่ยงปานกลาง",
  LOW: "ความเสี่ยงต่ำ",
};

const roleText: Record<string, string> = {
  billing_note: "ใบวางบิล",
  invoice: "ใบแจ้งหนี้",
  purchase_order: "ใบสั่งซื้อ",
  equipment_return: "ใบคืนอุปกรณ์",
  material_request: "ใบขอเบิกวัสดุ",
  return_form: "แบบฟอร์มคืนอุปกรณ์",
};

const documentText: Record<string, string> = {
  billing_note: "ใบวางบิล",
  invoice: "ใบแจ้งหนี้",
  purchase_order: "ใบสั่งซื้อ",
  return_form: "แบบฟอร์มคืนอุปกรณ์",
  material_request: "ใบขอเบิกวัสดุ",
  document: "เอกสาร",
};

const fieldText: Record<string, string> = {
  billing_note_number: "เลขที่ใบวางบิล",
  invoice_number: "เลขที่ใบแจ้งหนี้",
  purchase_order_number: "เลขที่ใบสั่งซื้อ",
  contract_no: "เลขที่สัญญา",
  asset_id: "รหัสทรัพย์สิน",
  returned_quantity: "จำนวนที่คืน",
  items: "รายการสินค้า",
  quantities: "จำนวน",
  quantity: "จำนวน",
  unit: "หน่วย",
  totals: "ยอดรวม",
  total: "ยอดรวม",
  subtotal: "ยอดก่อนภาษี",
  vat: "ภาษีมูลค่าเพิ่ม",
  is_tax_invoice: "เป็นใบกำกับภาษี",
  approver_signed: "ลายเซ็นผู้อนุมัติ",
  billing_note_signed: "ลายเซ็นใบวางบิล",
  invoice_signed: "ลายเซ็นใบแจ้งหนี้",
  signed: "ลายเซ็น",
  signature_present: "มีลายเซ็น",
  date: "วันที่",
  due_date: "วันครบกำหนด",
  requester: "ผู้ขอ",
  vendor_name: "ชื่อผู้ขาย",
  vendor: "ผู้ขาย",
  document_date: "วันที่เอกสาร",
  delivery_date: "วันที่ส่งมอบ",
  po_date: "วันที่ใบสั่งซื้อ",
  billing_date: "วันที่ใบวางบิล",
  invoice_date: "วันที่ใบแจ้งหนี้",
  line_total: "ยอดรวมรายการ",
  unit_price: "ราคาต่อหน่วย",
  freight_charge: "ค่าขนส่ง",
  shipping_charge: "ค่าจัดส่ง",
  remarks: "หมายเหตุ",
  footnote: "เชิงอรรถ",
  tax_id: "เลขประจำตัวผู้เสียภาษี",
  item_code: "รหัสสินค้า",
  name: "ชื่อ",
  price: "ราคา",
  net_unit_price: "ราคาต่อหน่วยสุทธิ",
  amount: "จำนวนเงิน",
  freight: "ค่าขนส่ง",
  discount: "ส่วนลด",
  notes: "หมายเหตุ",
  reason: "เหตุผล",
  status: "สถานะ",
  address: "ที่อยู่",
};

const ruleNameText: Record<string, string> = {
  billing_invoice_number_match: "เลขที่ใบแจ้งหนี้ตรงกับใบวางบิล",
  billing_total_match: "ยอดรวมใบวางบิลตรงกับใบแจ้งหนี้",
  purchase_order_number_match: "เลขที่ใบสั่งซื้อตรงกัน",
  item_and_quantity_match: "รายการและจำนวนตรงกัน",
  item_identity_match: "รายการสินค้าตรงกัน",
  quantity_match: "จำนวนสินค้าตรงกัน",
  total_match: "ยอดรวมตรงกัน",
  tax_invoice_header_check: "ตรวจหัวใบกำกับภาษี",
  po_approver_signature_check: "ตรวจลายเซ็นผู้อนุมัติใบสั่งซื้อ",
  billing_note_signature_check: "ตรวจลายเซ็นใบวางบิล",
  invoice_signature_check: "ตรวจลายเซ็นใบแจ้งหนี้",
  required_fields_present: "มีข้อมูลครบทุกช่องที่จำเป็น",
  signature_review: "ตรวจลายเซ็น",
  asset_id_match: "รหัสทรัพย์สินตรงกัน",
  returned_quantity_match: "จำนวนที่คืนตรงกัน",
  purchase_order_lookup: "ค้นหาใบสั่งซื้ออ้างอิง",
  document_fields: "ฟิลด์เอกสาร",
  required_fields: "ฟิลด์ที่จำเป็น",
  missing_status: "สถานะเมื่อข้อมูลขาด",
  document_field: "ฟิลด์ในเอกสาร",
  reference_field: "ฟิลด์ในข้อมูลอ้างอิง",
  field: "ฟิลด์",
  name_label: "ชื่อที่แสดง",
  department: "หน่วยงาน",
  action_label: "ข้อความปุ่มยืนยัน",
  input_types: "ประเภทไฟล์นำเข้า",
  fields: "ฟิลด์ข้อมูล",
  lookup_api: "ปลายทาง API ค้นหาอ้างอิง",
  export_endpoint: "ปลายทางส่งออกที่ยืนยันแล้ว",
  rules: "กฎการตรวจ",
  warning_conditions: "เงื่อนไขคำเตือน",
  ai_policies: "นโยบาย AI ภาษาธรรมชาติ",
  item_aliases: "ชื่อเรียกแทนรายการ",
  table: "ตาราง",
  operator: "ตัวดำเนินการ",
  compare: "การเปรียบเทียบ",
};

const toolNameText: Record<string, string> = {
  lookup_purchase_order_tool: "ค้นหาใบสั่งซื้ออ้างอิง",
  lookup_contract_tool: "ค้นหาสัญญาอ้างอิง",
  check_duplicate_history_tool: "ตรวจประวัติเลขเอกสารซ้ำ",
  verify_line_math_tool: "ตรวจคำนวณยอดรายบรรทัดและภาษี",
  investigate_root_causes_tool: "วิเคราะห์สาเหตุยอดเงินไม่ตรง",
};

const backendText: Record<string, string> = {
  "mock-ocr+deterministic-checks": "OCR จำลอง + ตรวจตามกฎ",
  "live-ocr+deterministic-checks": "OCR เชื่อมต่อ + ตรวจตามกฎ",
  "live-ocr+live-reasoning": "OCR เชื่อมต่อ + วิเคราะห์ด้วย LLM",
  "stored-result": "ผลลัพธ์ที่บันทึกไว้",
  "Sample Reviewer": "ผู้ตรวจทานตัวอย่าง",
  none: "ไม่มี",
  "not set": "ยังไม่ระบุ",
  "record found": "พบข้อมูล",
  "no ETL record found": "ไม่พบข้อมูล ETL",
  "reference found": "พบข้อมูลอ้างอิง",
  "no reference record found": "ไม่พบข้อมูลอ้างอิง",
  "missing purchase order number": "ไม่พบเลขที่ใบสั่งซื้อ",
  "missing contract number": "ไม่พบเลขที่สัญญา",
  "no document numbers": "ไม่พบเลขที่เอกสาร",
  "memo written": "เขียนหนังสือแล้ว",
  "memo not needed": "ไม่ต้องเขียนหนังสือ",
  "record found.": "พบข้อมูล",
  PASS: "ผ่าน",
  FAIL: "ไม่ผ่าน",
  WARNING: "คำเตือน",
  NEEDS_REVIEW: "ต้องตรวจทาน",
  READY_TO_APPROVE: "พร้อมอนุมัติ",
  CONFIRMED: "ยืนยันแล้ว",
  HIGH: "ความเสี่ยงสูง",
  MEDIUM: "ความเสี่ยงปานกลาง",
  LOW: "ความเสี่ยงต่ำ",
  unreadable_identifier: "อ่านข้อมูลระบุเอกสารไม่ได้",
  ambiguous_item_name: "ชื่อสินค้ากำกวม",
  unclear_amount: "ยอดเงินไม่ชัดเจน",
  uncertain_handwriting: "ลายมืออ่านยาก",
  missing_required_field: "ขาดช่องข้อมูลที่จำเป็น",
  signature_unclear: "ลายเซ็นไม่ชัดเจน",
  policy_limit_exceeded: "ยอดเงินเกินเพดานนโยบาย",
  weekend_date: "เอกสารลงวันที่วันหยุดสุดสัปดาห์",
  missing_attachment: "ขาดเอกสารแนบบังคับ",
  missing_contract_reference: "ไม่พบเลขที่สัญญาอ้างอิง",
  contract_not_found: "ไม่พบสัญญาอ้างอิง",
  reference_service_unavailable: "บริการข้อมูลอ้างอิงไม่พร้อมใช้งาน",
  "Document is not a tax invoice": "เอกสารไม่ใช่ใบกำกับภาษี",
  "Required signature is missing": "ไม่พบลายเซ็นที่จำเป็น",
  "Invoice is dated before its purchase order": "ใบแจ้งหนี้ลงวันที่ก่อนใบสั่งซื้อ",
  "Delivery is dated before its purchase order": "การส่งมอบลงวันที่ก่อนใบสั่งซื้อ",
  "Billing note is dated before its invoice": "ใบวางบิลลงวันที่ก่อนใบแจ้งหนี้",
  "One or more checklist items failed": "มีรายการตรวจที่ไม่ผ่าน",
  "Document total does not match the line arithmetic": "ยอดรวมเอกสารไม่ตรงกับการคำนวณรายการ",
  "Looked up the purchase order in the Mock PO ETL data": "ค้นหาใบสั่งซื้อในข้อมูล Mock PO ETL",
  "Looked up the contract in the mock reference data": "ค้นหาเลขที่สัญญาในข้อมูลอ้างอิงจำลอง",
  "Scanned stored inspections for duplicate document numbers": "ตรวจสอบประวัติการตรวจที่บันทึกไว้เพื่อหาเลขที่เอกสารซ้ำ",
  "Recomputed every priced line and the 7% VAT total": "คำนวณราคาทุกรายการและยอดรวมภาษีมูลค่าเพิ่ม 7% ใหม่",
  "Traced a failing document total to its documented root cause": "สืบหาสาเหตุของยอดรวมเอกสารที่ไม่ผ่านไปยังค่าใช้จ่ายที่ระบุไว้",
  "Scanned for contextual anomalies beyond the fixed checklist": "ตรวจหาความผิดปกติเชิงบริบทนอกเหนือรายการตรวจคงที่",
  "Evaluated the profile's natural-language AI policies": "ตรวจสอบนโยบาย AI ที่เป็นภาษาธรรมชาติของโปรไฟล์",
  "Synthesized the executive summary and vendor memo": "สรุปผู้บริหารและร่างหนังสือถึงผู้ขาย",
  "0 document role(s)": "ไม่มีบทบาทเอกสาร",
};

const backendPatternText: Array<[RegExp, (match: RegExpMatchArray) => string]> = [
  [/^(.+) is missing from one or both documents$/, (match) => `ไม่พบ${match[1]}ในเอกสารอย่างน้อยหนึ่งฉบับ`],
  [/^(.+) matches$/, (match) => `${match[1]}ตรงกัน`],
  [/^(.+) does not match$/, (match) => `${match[1]}ไม่ตรงกัน`],
  [/^All (\d+) item rows match$/, (match) => `รายการสินค้าทั้งหมด ${match[1]} รายการตรงกัน`],
  [/^Quantity does not match for item (.+)$/, (match) => `จำนวนไม่ตรงกันสำหรับรายการ ${match[1]}`],
  [/^Quantity is missing for item (.+); human review is required$/, (match) => `ไม่พบจำนวนสำหรับรายการ ${match[1]} ต้องให้เจ้าหน้าที่ตรวจสอบ`],
  [/^Quantities match for (\d+) matched item rows$/, (match) => `จำนวนตรงกันสำหรับรายการที่จับคู่ได้ ${match[1]} รายการ`],
  [/^(.+) is missing from the document or mock reference$/, (match) => `ไม่พบ${match[1]}ในเอกสารหรือข้อมูลอ้างอิงจำลอง`],
  [/^(.+) matches mock reference data$/, (match) => `${match[1]}ตรงกับข้อมูลอ้างอิงจำลอง`],
  [/^(.+) does not match mock reference data$/, (match) => `${match[1]}ไม่ตรงกับข้อมูลอ้างอิงจำลอง`],
  [/^Classified a (.+) inspection and planned document, history, and arithmetic checks$/, (match) => `จัดประเภทการตรวจแบบ ${match[1]} และวางแผนการตรวจเอกสาร ประวัติการตรวจ และการคำนวณ`],
  [/^(\d+) document role\(s\), (\d+) baseline checks$/, (match) => `เอกสาร ${match[1]} บทบาท และรายการตรวจพื้นฐาน ${match[2]} รายการ`],
  [/^(\d+) duplicate finding\(s\)$/, (match) => `พบเลขที่เอกสารซ้ำ ${match[1]} รายการ`],
  [/^(\d+) arithmetic finding\(s\)$/, (match) => `พบข้อคลาดเคลื่อนทางคณิตศาสตร์ ${match[1]} รายการ`],
  [/^(\d+) root-cause finding\(s\)$/, (match) => `พบสาเหตุที่แท้จริง ${match[1]} รายการ`],
  [/^(\d+) anomaly finding\(s\)(.*)$/, (match) => `พบความผิดปกติ ${match[1]} รายการ${match[2]}`],
  [/^(\d+) policy statement\(s\)$/, (match) => `นโยบาย ${match[1]} ข้อ`],
  [/^(\d+) policy check\(s\)(.*)$/, (match) => `ผลการตรวจตามนโยบาย ${match[1]} รายการ${match[2]}`],
  [/^(\d+) priced line\(s\)$/, (match) => `รายการที่มีราคา ${match[1]} รายการ`],
  [/^(\d+) failing total check\(s\)$/, (match) => `รายการตรวจยอดรวมที่ไม่ผ่าน ${match[1]} รายการ`],
  [/^memo (written|not needed)(.*)$/, (match) => `${match[1] === "written" ? "เขียนหนังสือแล้ว" : "ไม่ต้องเขียนหนังสือ"}${match[2]}`],
];

function hasThaiCharacters(value: string) {
  return /[\u0e00-\u0e7f]/.test(value);
}

function humanizeKey(value: string) {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function replaceEmbeddedTokens(text: string) {
  let output = text;
  output = output.replace(
    /(Freight charge [0-9.,]+\s*THB) included in invoice total, not separated as a PO line/gi,
    "$1 รวมอยู่ในยอดรวมใบแจ้งหนี้ แต่ไม่ได้แยกเป็นรายการในใบสั่งซื้อ",
  );
  for (const [key, label] of Object.entries(modeText)) {
    output = output.replaceAll(key, label);
  }
  output = output.replace(
    /\b(billing_note|invoice|purchase_order|return_form|material_request)\.([a-z0-9_]+)\b/g,
    (match, document: string, field: string) =>
      documentText[document]
        ? `${documentText[document]} · ${fieldText[field] ?? humanizeKey(field)}`
        : match,
  );
  for (const [key, label] of Object.entries(documentText)) {
    output = output.replace(new RegExp(`\\b${key}\\b`, "g"), label);
  }
  output = output.replace(/ความเสี่ยง\s+(HIGH|MEDIUM|LOW)/g, (_match, level: string) => riskText[level]);
  output = output.replace(/\b(HIGH|MEDIUM|LOW)\b/g, (match) => riskText[match]);
  const fieldKeys = Object.keys(fieldText).sort((first, second) => second.length - first.length);
  for (const key of fieldKeys) {
    output = output.replace(new RegExp(`\\b${key}\\b`, "g"), fieldText[key]);
  }
  return output;
}

function interpolate(template: string, vars?: Record<string, string | number>): string {
  if (!vars) {
    return template;
  }
  return template.replace(/\{(\w+)\}/g, (match, key: string) =>
    Object.prototype.hasOwnProperty.call(vars, key) ? String(vars[key]) : match,
  );
}

export function translate(locale: Locale, en: string, vars?: Record<string, string | number>): string {
  if (locale === "th") {
    const message = thaiMessages[en];
    if (message !== undefined) {
      return interpolate(message, vars);
    }
  }
  return interpolate(en, vars);
}

export function localizeDefaultText(value: string, locale: Locale): string {
  if (locale !== "th") {
    return value;
  }
  return defaultProfileText[value] ?? value;
}

export function localizeMode(mode: string, locale: Locale): string {
  if (locale !== "th") {
    return mode;
  }
  return modeText[mode] ?? localizeBackendText(mode, locale);
}

export function localizeRiskLabel(risk: string, locale: Locale): string {
  if (locale !== "th") {
    return risk;
  }
  return riskText[risk.toUpperCase()] ?? localizeBackendText(risk, locale);
}

export function localizeRole(role: string, locale: Locale): string {
  if (locale !== "th") {
    return humanizeKey(role);
  }
  return roleText[role] ?? localizeBackendText(role, locale);
}

export function localizeToolName(tool: string, locale: Locale): string {
  if (locale !== "th") {
    return tool;
  }
  return toolNameText[tool] ?? localizeBackendText(tool, locale);
}

export function localizeFieldPath(path: string, locale: Locale): string {
  if (locale !== "th") {
    return path;
  }
  const segments = path.split(".");
  const [first, ...rest] = segments;
  if (rest.length > 0 && documentText[first]) {
    const inner = rest
      .map((segment) => fieldText[segment] ?? (Number.isNaN(Number(segment)) ? humanizeKey(segment) : segment))
      .join(" · ");
    return `${documentText[first]} · ${inner}`;
  }
  return fieldText[path] ?? humanizeKey(path);
}

export function localizeRuleName(ruleName: string, locale: Locale): string {
  if (locale !== "th") {
    return humanizeKey(ruleName);
  }
  const policy = ruleName.match(/^ai_policy_(\d+)$/);
  if (policy) {
    return `นโยบาย AI ข้อที่ ${policy[1]}`;
  }
  return ruleNameText[ruleName] ?? localizeBackendText(ruleName, locale);
}

export function localizeBackendText(text: string, locale: Locale): string {
  if (locale !== "th" || !text) {
    return text;
  }
  const trimmed = text.trim();
  const exact = backendText[trimmed];
  if (exact !== undefined) {
    return exact;
  }
  if (hasThaiCharacters(text)) {
    return replaceEmbeddedTokens(text);
  }
  if (trimmed.endsWith("+mock-po-etl")) {
    return `${localizeBackendText(trimmed.slice(0, -"+mock-po-etl".length), locale)} + ค้นหา PO จำลอง`;
  }
  for (const [pattern, replace] of backendPatternText) {
    const match = trimmed.match(pattern);
    if (match) {
      return replace(match);
    }
  }
  return replaceEmbeddedTokens(text);
}

type LanguageContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: Translate;
};

const LanguageContext = createContext<LanguageContextValue>({
  locale: "th",
  setLocale: () => undefined,
  t: (en, vars) => interpolate(en, vars),
});

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("th");
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem(storageKey);
    if (stored === "en" || stored === "th") {
      setLocaleState(stored);
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    if (hydrated) {
      window.localStorage.setItem(storageKey, locale);
    }
  }, [locale, hydrated]);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
  }, []);

  const value = useMemo<LanguageContextValue>(
    () => ({
      locale,
      setLocale,
      t: (en, vars) => translate(locale, en, vars),
    }),
    [locale, setLocale],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}
