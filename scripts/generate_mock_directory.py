#!/usr/bin/env python3
"""Generate presentation mock tenant data for the Mukujo kiosk demo."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mock_catalog import (  # noqa: E402
    CATEGORY_FALLBACK_PRODUCTS,
    NO_PRODUCT_SUBCATEGORIES,
    PRODUCT_CATALOG,
    SUBCATEGORY_PROMOTIONS,
)

ROOT = Path(__file__).resolve().parents[1]
UNITS_PATH = ROOT / "data_processed" / "units.geojson"
NODES_PATH = ROOT / "data_routing" / "routing_nodes.geojson"
OUTPUT_PATH = ROOT / "data_processed" / "mock_venue_directory.json"


CATEGORY_INFO = {
    "restaurant": {
        "hours": "10:00-22:00",
        "services": ["dine_in", "takeaway", "queue_assistance", "allergen_info"],
        "tags": ["food", "dining", "family_friendly"],
        "keywords_th": ["ร้านอาหาร", "อาหาร", "กินข้าว", "มื้อกลางวัน", "มื้อเย็น"],
        "keywords_en": ["restaurant", "food", "dining", "lunch", "dinner"],
        "desc_th": "ร้านอาหารสำหรับทานในห้าง มีเมนูแนะนำและบริการสั่งกลับบ้าน",
        "desc_en": "A mall dining venue with recommended dishes and takeaway service.",
        "promo_th": "โปรโมชั่นเดโม: เมนูแนะนำประจำวันสำหรับสมาชิก Mukujo",
        "promo_en": "Demo promotion: daily recommended menu for Mukujo members.",
    },
    "fast_food": {
        "hours": "10:00-22:00",
        "services": ["quick_order", "takeaway", "combo_set"],
        "tags": ["food", "quick_bite", "takeaway"],
        "keywords_th": ["อาหารจานด่วน", "ของกินเร็ว", "ซื้อกลับบ้าน", "ขนม"],
        "keywords_en": ["fast food", "quick bite", "takeaway", "snack"],
        "desc_th": "ร้านอาหารและของว่างแบบรวดเร็ว เหมาะสำหรับแวะซื้อระหว่างเดินห้าง",
        "desc_en": "A quick-service food stop for snacks and easy takeaway.",
        "promo_th": "โปรโมชั่นเดโม: ชุดคอมโบราคาพิเศษช่วงบ่าย",
        "promo_en": "Demo promotion: afternoon combo set special.",
    },
    "cafe": {
        "hours": "09:00-22:00",
        "services": ["coffee", "bakery", "takeaway", "mobile_payment"],
        "tags": ["coffee", "dessert", "meeting_spot"],
        "keywords_th": ["คาเฟ่", "กาแฟ", "ชา", "ขนม", "นั่งพัก"],
        "keywords_en": ["cafe", "coffee", "tea", "dessert", "break"],
        "desc_th": "คาเฟ่สำหรับกาแฟ ชา ขนม และจุดนั่งพักระหว่างช้อปปิ้ง",
        "desc_en": "A cafe for coffee, tea, desserts, and a short shopping break.",
        "promo_th": "โปรโมชั่นเดโม: เครื่องดื่มแก้วที่สองลด 20%",
        "promo_en": "Demo promotion: 20% off the second drink.",
    },
    "beauty": {
        "hours": "10:00-22:00",
        "services": ["product_consultation", "gift_wrapping", "skin_advice"],
        "tags": ["cosmetics", "skincare", "perfume"],
        "keywords_th": ["เครื่องสำอาง", "สกินแคร์", "น้ำหอม", "ความงาม", "แต่งหน้า"],
        "keywords_en": ["beauty", "cosmetics", "skincare", "perfume", "makeup"],
        "desc_th": "ร้านความงามที่มีเครื่องสำอาง สกินแคร์ น้ำหอม และบริการให้คำแนะนำ",
        "desc_en": "A beauty store with cosmetics, skincare, perfume, and product advice.",
        "promo_th": "โปรโมชั่นเดโม: ทดลองสินค้าใหม่และรับห่อของขวัญฟรี",
        "promo_en": "Demo promotion: try new arrivals and get free gift wrapping.",
    },
    "fashion": {
        "hours": "10:00-22:00",
        "services": ["size_check", "fitting_room", "gift_receipt"],
        "tags": ["apparel", "style", "shopping"],
        "keywords_th": ["แฟชั่น", "เสื้อผ้า", "รองเท้า", "กระเป๋า", "เครื่องแต่งกาย"],
        "keywords_en": ["fashion", "clothes", "apparel", "shoes", "bags"],
        "desc_th": "ร้านแฟชั่นสำหรับเสื้อผ้า เครื่องแต่งกาย และไอเทมประจำฤดูกาล",
        "desc_en": "A fashion store for apparel, accessories, and seasonal items.",
        "promo_th": "โปรโมชั่นเดโม: สินค้าชิ้นที่สองลดพิเศษ",
        "promo_en": "Demo promotion: special discount on the second item.",
    },
    "jewelry": {
        "hours": "10:00-21:30",
        "services": ["jewelry_cleaning", "gift_wrapping", "warranty_advice"],
        "tags": ["jewelry", "watch", "gift"],
        "keywords_th": ["เครื่องประดับ", "ทอง", "แหวน", "นาฬิกา", "ของขวัญ"],
        "keywords_en": ["jewelry", "gold", "ring", "watch", "gift"],
        "desc_th": "ร้านเครื่องประดับและของขวัญ พร้อมบริการดูแลหลังการขาย",
        "desc_en": "A jewelry and gift store with after-sales support.",
        "promo_th": "โปรโมชั่นเดโม: บริการทำความสะอาดเครื่องประดับฟรี",
        "promo_en": "Demo promotion: complimentary jewelry cleaning service.",
    },
    "optical": {
        "hours": "10:00-21:30",
        "services": ["eye_check", "lens_advice", "frame_adjustment"],
        "tags": ["glasses", "eyewear", "health"],
        "keywords_th": ["แว่น", "แว่นตา", "เลนส์", "สายตา", "ตรวจสายตา"],
        "keywords_en": ["optical", "glasses", "eyewear", "lens", "eye check"],
        "desc_th": "ร้านแว่นตาและเลนส์ พร้อมบริการให้คำแนะนำเรื่องกรอบและสายตา",
        "desc_en": "An optical shop for frames, lenses, and eyewear advice.",
        "promo_th": "โปรโมชั่นเดโม: ปรับแว่นฟรีสำหรับลูกค้าในห้าง",
        "promo_en": "Demo promotion: free frame adjustment for mall visitors.",
    },
    "telecom": {
        "hours": "10:00-21:00",
        "services": ["sim_registration", "device_advice", "bill_payment"],
        "tags": ["mobile", "phone", "internet"],
        "keywords_th": ["มือถือ", "โทรศัพท์", "ซิม", "อินเทอร์เน็ต", "จ่ายบิล"],
        "keywords_en": ["mobile", "phone", "sim", "internet", "bill payment"],
        "desc_th": "ศูนย์บริการมือถือ ซิม อินเทอร์เน็ต และคำแนะนำอุปกรณ์",
        "desc_en": "A telecom service counter for mobile, SIM, internet, and device advice.",
        "promo_th": "โปรโมชั่นเดโม: แพ็กเกจเสริมสำหรับนักท่องเที่ยว",
        "promo_en": "Demo promotion: visitor-friendly add-on packages.",
    },
    "banking": {
        "hours": "10:00-20:00",
        "services": ["atm", "account_service", "payment_support", "queue_assistance"],
        "tags": ["bank", "finance", "atm"],
        "keywords_th": ["ธนาคาร", "การเงิน", "ตู้เอทีเอ็ม", "จ่ายบิล", "ฝากเงิน"],
        "keywords_en": ["bank", "banking", "finance", "atm", "payment"],
        "desc_th": "จุดบริการด้านการเงิน ตู้เอทีเอ็ม และการชำระเงินเบื้องต้น",
        "desc_en": "A banking and finance service point for ATM, payments, and account help.",
        "promo_th": "บริการเดโม: แนะนำจุดเอทีเอ็มและบริการจ่ายบิล",
        "promo_en": "Demo service: ATM guidance and bill payment support.",
    },
    "service": {
        "hours": "10:00-21:00",
        "services": ["customer_support", "repair", "pickup_dropoff"],
        "tags": ["service", "repair", "support"],
        "keywords_th": ["บริการ", "ซ่อม", "รับฝาก", "ช่วยเหลือ", "ติดต่อพนักงาน"],
        "keywords_en": ["service", "repair", "support", "help", "customer care"],
        "desc_th": "จุดบริการและงานซ่อมเล็ก ๆ สำหรับลูกค้าในศูนย์การค้า",
        "desc_en": "A service point for support, small repairs, and customer assistance.",
        "promo_th": "โปรโมชั่นเดโม: ตรวจเช็กเบื้องต้นฟรี",
        "promo_en": "Demo promotion: free basic check-up.",
    },
    "information": {
        "hours": "10:00-22:00",
        "services": ["directory_help", "route_assistance", "lost_and_found", "tourist_info"],
        "tags": ["concierge", "information", "help"],
        "keywords_th": ["ประชาสัมพันธ์", "บริการลูกค้า", "คอนเซียร์จ", "สอบถาม", "ของหาย"],
        "keywords_en": ["concierge", "information", "help desk", "lost and found", "reception"],
        "desc_th": "จุดประชาสัมพันธ์สำหรับสอบถามข้อมูลห้าง เส้นทาง และบริการลูกค้า",
        "desc_en": "A concierge point for mall information, routing help, and customer service.",
        "promo_th": "บริการเดโม: ช่วยค้นหาร้านและแนะนำเส้นทางในห้าง",
        "promo_en": "Demo service: store lookup and indoor route assistance.",
    },
    "electronics": {
        "hours": "10:00-22:00",
        "services": ["product_demo", "accessory_advice", "warranty_advice"],
        "tags": ["gadget", "device", "technology"],
        "keywords_th": ["แก็ดเจ็ต", "อุปกรณ์", "เกม", "ชาร์จ", "เทคโนโลยี"],
        "keywords_en": ["gadget", "device", "game", "charger", "technology"],
        "desc_th": "ร้านอุปกรณ์เทคโนโลยี แก็ดเจ็ต และอุปกรณ์เสริมสำหรับชีวิตประจำวัน",
        "desc_en": "A technology and gadget store for devices and everyday accessories.",
        "promo_th": "โปรโมชั่นเดโม: อุปกรณ์เสริมลดพิเศษเมื่อซื้อคู่กัน",
        "promo_en": "Demo promotion: accessory bundle discount.",
    },
    "health": {
        "hours": "10:00-22:00",
        "services": ["pharmacist_advice", "health_products", "first_aid"],
        "tags": ["pharmacy", "health", "wellness"],
        "keywords_th": ["ร้านยา", "ยา", "สุขภาพ", "เวชภัณฑ์", "ปฐมพยาบาล"],
        "keywords_en": ["pharmacy", "medicine", "health", "wellness", "first aid"],
        "desc_th": "ร้านยาและสินค้าเพื่อสุขภาพ พร้อมคำแนะนำจากเภสัชกร",
        "desc_en": "A pharmacy and wellness store with pharmacist advice.",
        "promo_th": "โปรโมชั่นเดโม: ชุดดูแลสุขภาพสำหรับนักเดินทาง",
        "promo_en": "Demo promotion: travel wellness kit.",
    },
    "supermarket": {
        "hours": "09:00-22:00",
        "services": ["grocery", "ready_meal", "delivery_counter"],
        "tags": ["grocery", "daily_needs", "family"],
        "keywords_th": ["ซูเปอร์", "ซูเปอร์มาร์เก็ต", "ของใช้", "ของกิน", "ของสด"],
        "keywords_en": ["supermarket", "grocery", "daily needs", "fresh food"],
        "desc_th": "ซูเปอร์มาร์เก็ตสำหรับของใช้ประจำวัน ของสด และอาหารพร้อมทาน",
        "desc_en": "A supermarket for groceries, daily needs, fresh food, and ready meals.",
        "promo_th": "โปรโมชั่นเดโม: ของใช้จำเป็นราคาพิเศษทุกสัปดาห์",
        "promo_en": "Demo promotion: weekly daily-essentials deals.",
    },
    "home": {
        "hours": "10:00-22:00",
        "services": ["home_advice", "delivery_booking", "gift_wrapping"],
        "tags": ["home", "decor", "living"],
        "keywords_th": ["ของแต่งบ้าน", "บ้าน", "เฟอร์นิเจอร์", "ครัว", "ไลฟ์สไตล์"],
        "keywords_en": ["home", "decor", "furniture", "kitchen", "living"],
        "desc_th": "ร้านของแต่งบ้าน เฟอร์นิเจอร์ และของใช้ไลฟ์สไตล์",
        "desc_en": "A home and lifestyle store for decor, furniture, and living essentials.",
        "promo_th": "โปรโมชั่นเดโม: บริการจองส่งสินค้าชิ้นใหญ่",
        "promo_en": "Demo promotion: large-item delivery booking support.",
    },
    "kids": {
        "hours": "10:00-21:30",
        "services": ["size_check", "family_advice", "gift_wrapping"],
        "tags": ["kids", "baby", "family"],
        "keywords_th": ["เด็ก", "ครอบครัว", "ของเล่น", "เสื้อผ้าเด็ก", "เด็กเล็ก"],
        "keywords_en": ["kids", "baby", "children", "family", "toys"],
        "desc_th": "ร้านสินค้าเด็ก เสื้อผ้าเด็ก และของใช้สำหรับครอบครัว",
        "desc_en": "A kids and family store for children apparel and essentials.",
        "promo_th": "โปรโมชั่นเดโม: แพ็กของขวัญสำหรับเด็กฟรี",
        "promo_en": "Demo promotion: free kids gift packing.",
    },
    "sports": {
        "hours": "10:00-22:00",
        "services": ["shoe_size_check", "gear_advice", "product_demo"],
        "tags": ["sport", "outdoor", "sneakers"],
        "keywords_th": ["กีฬา", "รองเท้ากีฬา", "ฟิตเนส", "เอาท์ดอร์", "สนีกเกอร์"],
        "keywords_en": ["sport", "sports", "outdoor", "fitness", "sneakers"],
        "desc_th": "ร้านกีฬา สนีกเกอร์ และอุปกรณ์เอาท์ดอร์สำหรับชีวิตแอคทีฟ",
        "desc_en": "A sports and outdoor store for sneakers, gear, and active lifestyles.",
        "promo_th": "โปรโมชั่นเดโม: วัดไซซ์รองเท้าฟรีก่อนซื้อ",
        "promo_en": "Demo promotion: free shoe size check before purchase.",
    },
    "books": {
        "hours": "10:00-22:00",
        "services": ["book_recommendation", "stationery", "gift_wrapping"],
        "tags": ["books", "stationery", "learning"],
        "keywords_th": ["หนังสือ", "เครื่องเขียน", "การเรียนรู้", "ของขวัญ", "อ่านหนังสือ"],
        "keywords_en": ["book", "books", "stationery", "learning", "gift"],
        "desc_th": "ร้านหนังสือ เครื่องเขียน และของขวัญสำหรับคนรักการเรียนรู้",
        "desc_en": "A bookstore and stationery shop for readers, learners, and gifts.",
        "promo_th": "โปรโมชั่นเดโม: หนังสือแนะนำประจำเดือน",
        "promo_en": "Demo promotion: monthly recommended reads.",
    },
}


TENANT_SPECS = [
    ("ฝันหวานโดนัท", "Dreamy Donuts", "fast_food", "โดนัทและขนม", "Donuts and snacks", ["โดนัท", "ขนมหวาน"], ["donut", "sweet"]),
    ("เอเมอรัลด์ เกต", "Emerald Gate", "service", "จุดนัดพบ", "Meeting point", ["ประตูเอเมอรัลด์", "จุดนัดพบ"], ["gate", "meeting point"]),
    ("โทริซูชิ", "Tori Sushi", "restaurant", "อาหารญี่ปุ่น", "Japanese restaurant", ["ซูชิ", "อาหารญี่ปุ่น"], ["sushi", "japanese food"]),
    ("สีสัน แฟชั่น", "Color Street", "fashion", "แฟชั่นผู้หญิง", "Women's fashion", ["เสื้อผ้าผู้หญิง"], ["women fashion"]),
    ("โมบาย พลัส", "Mobile Plus", "telecom", "มือถือและซิม", "Mobile and SIM", ["ซิม", "มือถือ"], ["sim", "mobile"]),
    ("สุภาพบุรุษคลับ", "Gentlemen Club", "fashion", "แฟชั่นผู้ชาย", "Men's fashion", ["สูท", "เสื้อเชิ้ต"], ["men fashion", "suit"]),
    ("โกโก้ เฮาส์", "Cocoa House", "fast_food", "ช็อกโกแลตและของฝาก", "Chocolate and gifts", ["ช็อกโกแลต", "ของฝาก"], ["chocolate", "gift"]),
    ("เบรล่า บูทีค", "Brella Boutique", "fashion", "แฟชั่นลำลอง", "Casual fashion", ["ชุดลำลอง"], ["casual fashion"]),
    ("จอร์จ จิวเวลรี่", "Georges Jewelry", "jewelry", "เครื่องประดับ", "Jewelry", ["แหวน", "สร้อย"], ["ring", "necklace"]),
    ("แครอลล์ สตูดิโอ", "Carol Studio", "fashion", "แฟชั่นทำงาน", "Workwear fashion", ["ชุดทำงาน"], ["workwear"]),
    ("รันเวย์ สนีกเกอร์", "Runway Sneakers", "sports", "รองเท้าและสนีกเกอร์", "Sneakers and shoes", ["รองเท้า", "สนีกเกอร์"], ["sneakers", "shoes"]),
    ("โคโคพิน่า", "Coco Pina", "fashion", "แฟชั่นรีสอร์ต", "Resort fashion", ["ชุดเที่ยว", "แฟชั่นสีสด"], ["resort fashion"]),
    ("ธนาคารสุขใจ", "Sukjai Bank", "banking", "ธนาคารและการเงิน", "Banking", ["ธนาคาร", "ฝากเงิน", "กดเงิน"], ["bank", "finance", "atm"]),
    ("ดาร์จีลิง ลินเจอรี", "Darjeeling Intimates", "fashion", "ชุดชั้นใน", "Intimates", ["ชุดชั้นใน"], ["intimates"]),
    ("เวลาแอนด์วอทช์", "Time & Watch", "jewelry", "นาฬิกา", "Watches", ["นาฬิกา"], ["watch"]),
    ("เฟรชคัท ซาลอน", "Fresh Cut Salon", "beauty", "ทำผมและซาลอน", "Hair salon", ["ตัดผม", "ทำผม"], ["haircut", "salon"]),
    ("โกลด์ แกลเลอรี", "Gold Gallery", "jewelry", "ทองและเครื่องประดับ", "Gold and jewelry", ["ทอง", "เครื่องประดับ"], ["gold", "jewelry"]),
    ("แว่นใส", "Optic Clear", "optical", "แว่นตาและเลนส์", "Glasses and lenses", ["แว่น", "ตรวจสายตา"], ["glasses", "eye check"]),
    ("ตลาดขนม", "Petit Snack Market", "fast_food", "ขนมและของฝาก", "Snacks and gifts", ["ขนม", "ของฝาก"], ["snack", "souvenir"]),
    ("ไอดิลล์ สกินแคร์", "Idylle Skincare", "beauty", "สกินแคร์", "Skincare", ["ครีม", "สกินแคร์"], ["skincare", "cream"]),
    ("อิมพัลส์ สปอร์ต", "Impulse Sport", "sports", "อุปกรณ์กีฬา", "Sports gear", ["กีฬา", "ฟิตเนส"], ["sports gear", "fitness"]),
    ("แฟรี่ เดรส", "Fairy Dress", "fashion", "เดรสและชุดออกงาน", "Dresses", ["เดรส", "ชุดออกงาน"], ["dress"]),
    ("เกมเมอร์ โซน", "Gamer Zone", "electronics", "เกมและอุปกรณ์", "Games and devices", ["เกม", "จอยเกม"], ["game", "controller"]),
    ("นูบี บิวตี้", "Nubi Beauty", "beauty", "น้ำหอมและบิวตี้", "Perfume and beauty", ["น้ำหอม", "เครื่องสำอาง"], ["perfume", "cosmetics"]),
    ("ศูนย์ความปลอดภัย", "Safety Desk", "service", "ความปลอดภัย", "Security service", ["รปภ", "ความปลอดภัย"], ["security", "safety"]),
    ("พาสชั่น ลินเจอรี", "Passion Intimates", "fashion", "ชุดชั้นใน", "Intimates", ["ชุดชั้นใน", "ชุดนอน"], ["intimates", "sleepwear"]),
    ("พิซซ่าใต้", "Pizza Tai", "restaurant", "พิซซ่าและพาสต้า", "Pizza and pasta", ["พิซซ่า", "พาสต้า"], ["pizza", "pasta"]),
    ("ร้านซ่อมผ้า", "Stitch Point", "service", "ตัดเย็บและซ่อมผ้า", "Tailor and alteration", ["ซ่อมผ้า", "ตัดขา"], ["tailor", "alteration"]),
    ("พริกไทยไทย", "Thai Pepper", "restaurant", "อาหารไทย", "Thai restaurant", ["อาหารไทย", "แกง", "ข้าว"], ["thai food", "rice"]),
    ("พร้อมดี แฟชั่น", "Promdee Fashion", "fashion", "แฟชั่นผู้หญิง", "Women's fashion", ["เสื้อผ้า", "แฟชั่น"], ["fashion", "apparel"]),
    ("อะดอปต์ อโรม่า", "Adopt Aroma", "beauty", "น้ำหอม", "Fragrance", ["น้ำหอม", "กลิ่นหอม"], ["fragrance", "perfume"]),
    ("ซิมเซ็นเตอร์", "Sim Center", "telecom", "ซิมและแพ็กเกจมือถือ", "SIM and mobile plans", ["ซิม", "อินเทอร์เน็ต"], ["sim", "internet"]),
    ("ซาวิเนล แว่น", "Savinel Optical", "optical", "แว่นตา", "Eyewear", ["แว่น", "เลนส์"], ["glasses", "lens"]),
    ("มิเนลลี ชูส์", "Minelli Shoes", "fashion", "รองเท้าแฟชั่น", "Fashion shoes", ["รองเท้า", "รองเท้าผู้หญิง"], ["shoes", "heels"]),
    ("แพนดอร่า ชาร์ม", "Pandora Charm", "jewelry", "ชาร์มและเครื่องประดับ", "Charms and jewelry", ["ชาร์ม", "กำไล"], ["charm", "bracelet"]),
    ("โซนอาหารอร่อย", "Gourmet Court", "restaurant", "ศูนย์อาหาร", "Food court", ["ศูนย์อาหาร", "อาหารหลายร้าน"], ["food court"]),
    ("ถักทอไหม", "Thai Knit Studio", "fashion", "งานถักและงานฝีมือ", "Knits and crafts", ["งานถัก", "ไหมพรม"], ["knit", "craft"]),
    ("วันสวย บูทีค", "One Fine Day Boutique", "fashion", "แฟชั่นสุภาพ", "Elegant fashion", ["ชุดสุภาพ", "เดรส"], ["elegant fashion"]),
    ("กรีนบิวตี้", "Green Beauty", "beauty", "บิวตี้ธรรมชาติ", "Natural beauty", ["สกินแคร์ธรรมชาติ"], ["natural skincare"]),
    ("คิดส์ซ่า", "Kidsza", "kids", "เสื้อผ้าเด็ก", "Kids apparel", ["เสื้อผ้าเด็ก", "ของเด็ก"], ["kids clothes"]),
    ("อีแตม เอเวอรีเดย์", "Etam Everyday", "fashion", "แฟชั่นประจำวัน", "Everyday fashion", ["ชุดใส่สบาย"], ["everyday fashion"]),
    ("โปรช็อปเปอร์", "Pro Shopper", "service", "บริการช้อปปิ้ง", "Shopping service", ["ช่วยช้อป", "ข้อมูลร้าน"], ["shopping help"]),
    ("ท็อป เซอร์วิส", "Top Service", "service", "บริการซ่อมด่วน", "Quick repair service", ["ซ่อมด่วน", "กุญแจ"], ["quick repair"]),
    ("บิวตี้ ฮอลล์", "Beauty Hall", "beauty", "เครื่องสำอางรวมแบรนด์", "Multi-brand beauty", ["เครื่องสำอาง", "เมคอัพ"], ["makeup", "cosmetics"]),
    ("โคลัมบัส คาเฟ่", "Columbus Cafe", "cafe", "กาแฟและเบเกอรี่", "Coffee and bakery", ["กาแฟ", "เบเกอรี่"], ["coffee", "bakery"]),
    ("เซลิโอ แมน", "Celio Men", "fashion", "แฟชั่นผู้ชาย", "Men's fashion", ["เสื้อผู้ชาย", "กางเกง"], ["men fashion"]),
    ("ศูนย์บริการลูกค้า", "Customer Care Center", "information", "บริการลูกค้า", "Customer care", ["บริการลูกค้า", "สอบถาม"], ["customer care", "help desk"]),
    ("คราฟต์ แอนด์ ฮอบบี้", "Craft & Hobby", "books", "งานอดิเรกและเครื่องเขียน", "Hobby and stationery", ["เครื่องเขียน", "งานฝีมือ"], ["stationery", "hobby"]),
    ("จอร์จ เทรนด์", "Georges Trend", "fashion", "แฟชั่นร่วมสมัย", "Contemporary fashion", ["แฟชั่น", "เสื้อผ้า"], ["trend fashion"]),
    ("เป๋าป้า", "Bags & More", "fashion", "กระเป๋า", "Bags", ["กระเป๋า", "เป้"], ["bag", "backpack"]),
    ("พิงค์กี้ แฟชั่น", "Pinky Fashion", "fashion", "แฟชั่นวัยรุ่น", "Young fashion", ["แฟชั่นวัยรุ่น"], ["young fashion"]),
    ("เทอร์รา แมน", "Terra Men", "fashion", "แฟชั่นผู้ชาย", "Men's fashion", ["เสื้อผู้ชาย"], ["men clothes"]),
    ("บริออช เบเกอรี่", "Brioche Bakery", "cafe", "เบเกอรี่", "Bakery", ["ขนมปัง", "เบเกอรี่"], ["bread", "bakery"]),
    ("โอบีบี้ เบบี้", "Obaibi Baby", "kids", "สินค้าเด็กเล็ก", "Baby products", ["เด็กเล็ก", "เสื้อผ้าเด็ก"], ["baby", "kids"]),
    ("ครัวคุณนพ", "Khun Nop Kitchen", "restaurant", "อาหารไทยจานเดียว", "Thai casual dining", ["อาหารไทย", "ข้าว"], ["thai food"]),
    ("ดีเอ็กซ์เอ็ม แก็ดเจ็ต", "DXM Gadget", "electronics", "แก็ดเจ็ต", "Gadgets", ["แก็ดเจ็ต", "สายชาร์จ"], ["gadget", "charger"]),
    ("อีแรม ชูส์", "Eram Shoes", "fashion", "รองเท้า", "Shoes", ["รองเท้า", "รองเท้าหนัง"], ["shoes"]),
    ("โพเอ็ม คาเฟ่", "Poem Cafe", "cafe", "คาเฟ่และของหวาน", "Cafe and desserts", ["กาแฟ", "ของหวาน"], ["coffee", "dessert"]),
    ("อิกส์ คิดส์", "IKKS Kids", "kids", "แฟชั่นเด็ก", "Kids fashion", ["เสื้อผ้าเด็ก"], ["kids fashion"]),
    ("สก็อตเทจ เอาท์ดอร์", "Cottage Outdoor", "sports", "เอาท์ดอร์", "Outdoor gear", ["เอาท์ดอร์", "เดินทาง"], ["outdoor", "travel"]),
    ("คริส แว่น", "Krys Optical", "optical", "แว่นและเลนส์", "Glasses and lenses", ["แว่น", "เลนส์"], ["glasses", "lens"]),
    ("เกรน แฟชั่น", "Grain Fashion", "fashion", "แฟชั่นลำลอง", "Casual fashion", ["เสื้อผ้าลำลอง"], ["casual clothes"]),
    ("บ้าน 123", "Home 123", "home", "ของแต่งบ้าน", "Home decor", ["ของแต่งบ้าน", "ครัว"], ["home decor"]),
    ("อิกส์ สตรีท", "IKKS Street", "fashion", "สตรีทแฟชั่น", "Street fashion", ["สตรีทแฟชั่น"], ["street fashion"]),
    ("แนฟแนฟ แฟชั่น", "Nafnaf Fashion", "fashion", "แฟชั่นผู้หญิง", "Women's fashion", ["เสื้อผ้าผู้หญิง"], ["women fashion"]),
    ("คาเดรีย เฟรม", "Cadrea Frames", "home", "กรอบรูปและของแต่งบ้าน", "Frames and decor", ["กรอบรูป", "ของแต่งบ้าน"], ["frames", "decor"]),
    ("มุกุโจ ฟาร์มาซี", "Mukujo Pharmacy", "health", "ร้านยาและสุขภาพ", "Pharmacy and wellness", ["ร้านยา", "ยา", "เภสัช"], ["pharmacy", "medicine"]),
    ("ซีเรียส จิวเวล", "Syrius Jewelry", "jewelry", "เครื่องประดับแฟชั่น", "Fashion jewelry", ["เครื่องประดับ"], ["jewelry"]),
    ("ซักด่วน 5Asec", "Quick Clean 5Asec", "service", "ซักแห้งและทำความสะอาด", "Dry cleaning", ["ซักแห้ง", "ทำความสะอาด"], ["dry clean", "laundry"]),
    ("มุกุโจ คอนเซียร์จ", "Mukujo Concierge", "information", "ประชาสัมพันธ์", "Concierge", ["ประชาสัมพันธ์", "คอนเซียร์จ", "ของหาย", "accueil", "entrance"], ["concierge", "information", "lost and found", "accueil", "entrance"]),
    ("มาร์เก็ตยู", "Market U", "supermarket", "ซูเปอร์มาร์เก็ต", "Supermarket", ["ซูเปอร์", "ของใช้", "ของสด"], ["supermarket", "grocery"]),
    ("เคียบบี้ แฟมิลี่", "Kiabi Family", "fashion", "แฟชั่นครอบครัว", "Family fashion", ["เสื้อผ้าครอบครัว"], ["family fashion"]),
    ("โฮมดีโป", "Home Depot", "home", "อุปกรณ์บ้าน", "Home improvement", ["อุปกรณ์บ้าน", "ซ่อมบ้าน"], ["home improvement"]),
    ("ลินซ์ แว่น", "Lynx Optical", "optical", "แว่นตา", "Eyewear", ["แว่น", "ตรวจสายตา"], ["glasses", "eye check"]),
    ("เล็บสวย", "Nail Studio", "beauty", "ทำเล็บ", "Nail salon", ["ทำเล็บ", "เล็บเจล"], ["nail", "manicure"]),
    ("ออเรนจ์ โมบาย", "Orange Mobile", "telecom", "มือถือและอินเทอร์เน็ต", "Mobile and internet", ["มือถือ", "อินเทอร์เน็ต"], ["mobile", "internet"]),
    ("มิโลเม่ โฮม", "Milome Home", "home", "เฟอร์นิเจอร์", "Furniture", ["เฟอร์นิเจอร์", "โซฟา"], ["furniture", "sofa"]),
    ("โกลด์ เซอร์วิส", "Gold Service", "service", "ซ่อมเครื่องประดับ", "Jewelry service", ["ซ่อมทอง", "ซ่อมเครื่องประดับ"], ["jewelry repair"]),
    ("แจ็คแอนด์โจนส์", "Jack & Jones", "fashion", "แฟชั่นผู้ชาย", "Men's fashion", ["ยีนส์", "เสื้อผู้ชาย"], ["jeans", "men fashion"]),
    ("ฟุตล็อกเกอร์", "Foot Locker", "sports", "รองเท้ากีฬา", "Sports shoes", ["รองเท้ากีฬา", "สนีกเกอร์"], ["sports shoes", "sneakers"]),
    ("ลองแชร์ ลิฟวิ่ง", "Long Chair Living", "home", "ของใช้ไลฟ์สไตล์", "Lifestyle homeware", ["เก้าอี้", "ของใช้บ้าน", "ของขวัญ"], ["chair", "homeware", "gift"]),
    ("เครซี่ คิดส์", "Crazy Kids", "kids", "ของเล่นและพื้นที่เด็ก", "Toys and kids", ["ของเล่น", "เด็ก"], ["toys", "kids"]),
    ("พาวเวอร์ พลัส", "Power Plus", "electronics", "อุปกรณ์ชาร์จ", "Charging accessories", ["สายชาร์จ", "แบตสำรอง"], ["charger", "power bank"]),
    ("เดฟเรด แมน", "Devred Men", "fashion", "แฟชั่นผู้ชาย", "Men's fashion", ["สูท", "เสื้อเชิ้ต"], ["suit", "men fashion"]),
    ("จูน สโตร์", "June Store", "fashion", "ไลฟ์สไตล์แฟชั่น", "Lifestyle fashion", ["แฟชั่น", "ของขวัญ"], ["fashion", "gift"]),
    ("มาทิลด์ ขนมหวาน", "Mathilde Sweets", "fast_food", "ขนมหวานและของฝาก", "Sweets and gifts", ["ขนมหวาน", "ของฝาก"], ["sweets", "gift"]),
    ("โอไกดิ เด็ก", "Okaidi Kids", "kids", "เสื้อผ้าเด็ก", "Kids apparel", ["เสื้อผ้าเด็ก"], ["kids clothes"]),
    ("มะม่วงแฟชั่น", "Mango Fashion", "fashion", "แฟชั่นผู้หญิง", "Women's fashion", ["เสื้อผ้าผู้หญิง", "เดรส"], ["women fashion", "dress"]),
    ("บีแซดบี สตรีท", "BZB Street", "fashion", "แฟชั่นวัยรุ่น", "Young street fashion", ["แฟชั่นวัยรุ่น"], ["young fashion"]),
    ("โบโนโบ ยีนส์", "Bonobo Jeans", "fashion", "ยีนส์", "Jeans", ["กางเกงยีนส์", "ยีนส์"], ["jeans", "denim"]),
    ("สปอร์ตแลนด์", "Sportland", "sports", "กีฬาและฟิตเนส", "Sports and fitness", ["กีฬา", "ฟิตเนส"], ["sports", "fitness"]),
    ("พ่อและลูกสูท", "Father & Sons", "fashion", "สูทและแฟชั่นผู้ชาย", "Suits and men's fashion", ["สูท", "แฟชั่นผู้ชาย"], ["suit", "men fashion"]),
    ("อ็อกซ์โบว์ เซิร์ฟ", "Oxbow Surf", "sports", "เซิร์ฟและเอาท์ดอร์", "Surf and outdoor", ["เซิร์ฟ", "เอาท์ดอร์"], ["surf", "outdoor"]),
    ("ทิมเบอร์แลนด์ เอาท์ดอร์", "Timberland Outdoor", "sports", "รองเท้าและเอาท์ดอร์", "Outdoor footwear", ["รองเท้าเดินทาง", "เอาท์ดอร์"], ["outdoor shoes"]),
    ("อีเดน พาร์ค", "Eden Park", "fashion", "แฟชั่นพรีเมียม", "Premium fashion", ["เสื้อโปโล", "พรีเมียม"], ["premium fashion", "polo"]),
    ("วาฟเฟิล สเตชั่น", "Waffle Station", "fast_food", "วาฟเฟิลและของหวาน", "Waffles and desserts", ["วาฟเฟิล", "ของหวาน"], ["waffle", "dessert"]),
    ("ครัวทราน", "Tran Thai-Viet", "restaurant", "อาหารเวียดนามและไทย", "Thai-Vietnamese restaurant", ["เวียดนาม", "เฝอ"], ["vietnamese food", "pho"]),
    ("วีอาร์ ซีเล็ค", "We Are Select", "fashion", "มัลติแบรนด์แฟชั่น", "Multi-brand fashion", ["มัลติแบรนด์", "เสื้อผ้า"], ["multi-brand fashion"]),
    ("โปเก โบวล์", "Poke Bowl", "fast_food", "โบวล์สุขภาพ", "Healthy bowls", ["โปเก", "อาหารสุขภาพ"], ["poke", "healthy bowl"]),
    ("คัลเจอร์รา บุ๊คส์", "Cultura Books", "books", "หนังสือและเครื่องเขียน", "Books and stationery", ["หนังสือ", "เครื่องเขียน"], ["books", "stationery"]),
]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def get_routable_units() -> list[dict]:
    units = load_json(UNITS_PATH)["features"]
    nodes = load_json(NODES_PATH)["features"]
    node_ids = {node["properties"]["id"] for node in nodes}
    routable = []
    for feature in units:
        props = feature["properties"]
        node_id = props.get("inside_node_id") or props.get("nearest_route_node_id")
        if props.get("routing_excluded") or node_id not in node_ids:
            continue
        routable.append(props)
    return routable


def display_floor(level: str) -> str:
    return "G" if str(level) == "0" else str(level)


MOCK_UNIT_ASSET_ROOT = ROOT / "webapp" / "assets" / "mock_units"


def storefront_image_paths(unit_id: str) -> list[str]:
    storefront_path = MOCK_UNIT_ASSET_ROOT / unit_id / "storefront.png"
    if storefront_path.exists():
        return [f"/webapp/assets/mock_units/{unit_id}/storefront.png"]
    return []


def products_for(category: str, subcategory_en: str, unit_id: str) -> list[dict]:
    """This shop's catalogue, matched on subcategory first so the goods fit the shop.

    Falls back to the broad category only when a subcategory has no list of its own, and
    returns [] for the shops that genuinely sell nothing (a meeting point, a security desk).
    """
    if subcategory_en in NO_PRODUCT_SUBCATEGORIES:
        return []
    entries = PRODUCT_CATALOG.get(subcategory_en) or CATEGORY_FALLBACK_PRODUCTS.get(category) or []
    products = []
    for position, (p_name_th, p_name_en, price, extra) in enumerate(entries, start=1):
        products.append(
            {
                "product_id": f"{unit_id}_p{position:02d}",
                "name_th": p_name_th,
                "name_en": p_name_en,
                # 0 marks a service quoted on request (an eye test, a gold valuation) rather
                # than a free item — the API renders those as "sobtham" instead of "0 baht".
                "price_thb": price,
                "currency": "THB",
                "search_terms": list(extra),
                # The first entry is the shop's headline item, used in its promotion line.
                "featured": position == 1,
            }
        )
    return products


def product_search_terms(products: list[dict]) -> list[str]:
    """Every word a visitor might use for these products, for the tenant's search index."""
    terms: list[str] = []
    for product in products:
        terms.append(product["name_th"])
        terms.append(product["name_en"])
        terms.extend(product["search_terms"])
    return list(dict.fromkeys(term for term in terms if term))


# Shops taking part in ไทยช่วยไทย ("Thai helping Thai"), the co-payment scheme in the style of
# คนละครึ่ง: the visitor pays a reduced share and the rest is subsidised. Three Thai-cuisine
# restaurants, because the scheme exists to send trade to Thai-owned local businesses — putting
# it on an imported luxury brand would misrepresent what the programme is for.
THAI_CHUAY_THAI_UNITS = {
    "unit_044",  # Thai Pepper — Thai restaurant
    "unit_080",  # Khun Nop Kitchen — Thai casual dining
    "unit_138",  # Tran Thai-Viet — Thai-Vietnamese restaurant
}

# What share of the listed price the visitor actually pays at a participating shop.
THAI_CHUAY_THAI_VISITOR_SHARE = 0.40


def build_tenant(index: int, unit: dict, spec: tuple) -> dict:
    name_th, name_en, category, sub_th, sub_en, aliases_th, aliases_en = spec
    info = CATEGORY_INFO[category]
    floor = display_floor(unit.get("level") or "0")
    images = storefront_image_paths(unit["id"])
    products = products_for(category, sub_en, unit["id"])
    all_aliases_th = list(dict.fromkeys([name_th, sub_th, *aliases_th, *info["keywords_th"]]))
    all_aliases_en = list(dict.fromkeys([name_en, sub_en, *aliases_en, *info["keywords_en"]]))
    # Products join search_keywords, not aliases: an alias is a name for the shop itself,
    # and treating "running shoes" as one would let a product name win an exact-name match
    # against a shop actually called that. As keywords they still make the shop findable by
    # what it sells, at the weaker score that deserves.
    search_keywords = list(dict.fromkeys([*all_aliases_th, *all_aliases_en, *product_search_terms(products)]))
    promo_th, promo_en = SUBCATEGORY_PROMOTIONS.get(sub_en, (info["promo_th"], info["promo_en"]))
    return {
        "unit_id": unit["id"],
        "source_unit_name": unit.get("name"),
        "display_name": name_en,
        "name_th": name_th,
        "name_en": name_en,
        "pronunciation_th": name_th,
        "category": category,
        "subcategory_th": sub_th,
        "subcategory_en": sub_en,
        "floor": floor,
        "opening_hours": info["hours"],
        "description_th": f"{name_th} เป็น{info['desc_th']} หมวด {sub_th}",
        "description_en": f"{name_en} is {info['desc_en']} Category: {sub_en}.",
        "services": info["services"],
        "tags": list(dict.fromkeys([*info["tags"], category, sub_en.lower().replace(" ", "_")])),
        "aliases_th": all_aliases_th,
        "aliases_en": all_aliases_en,
        "search_keywords": search_keywords,
        "products": products,
        "promotion_th": promo_th,
        "promotion_en": promo_en,
        "images": images,
        "image_note": "AI-generated presentation mock image; not a real store photo." if images else "",
        "route_enabled": True,
        "thai_chuay_thai": unit["id"] in THAI_CHUAY_THAI_UNITS,
        "mock_status": "presentation_mock",
    }


def main() -> None:
    routable_units = get_routable_units()
    if len(routable_units) != len(TENANT_SPECS):
        raise SystemExit(
            f"Routable unit count ({len(routable_units)}) does not match tenant specs ({len(TENANT_SPECS)})."
        )

    tenants = [
        build_tenant(index, unit, spec)
        for index, (unit, spec) in enumerate(zip(routable_units, TENANT_SPECS))
    ]
    directory = {
        "schema_version": "mukujo-mock-directory-v0.1",
        "generated_for": "Mukujo Grand Quartier kiosk presentation demo",
        "source_map": "Grand Quartier geometry and route graph",
        "important_note": "Mock tenant data for presentation only. Geometry and route graph remain from the local Grand Quartier prototype.",
        "venue": {
            "name": "Mukujo Demo Mall",
            "display_name_th": "มุกุโจ เดโมมอลล์",
            "primary_language": "th",
            "supported_languages": ["th", "en"],
        },
        "counts": {
            "tenants": len(tenants),
            "routable_units": len(routable_units),
        },
        "tenants": tenants,
    }
    OUTPUT_PATH.write_text(json.dumps(directory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(tenants)} mock tenants to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
