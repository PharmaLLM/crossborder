import os
import sys
import json
import uuid
import hmac
import time
import struct
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from loguru import logger

os.environ.setdefault("DB_PATH", os.path.join(os.path.dirname(__file__), "data", "crossagent.db"))
os.environ.setdefault("VEC_DB_PATH", os.path.join(os.path.dirname(__file__), "data", "crossagent_vec.db"))

from models.database import DatabaseManager, VectorStore, database, vector_store
from utils.embedding import get_embeddings, get_embeddings_batch, get_embedding_dim

_EMBEDDING_AVAILABLE = True
try:
    import torch
except ImportError:
    _EMBEDDING_AVAILABLE = False
    print("⚠️  torch not available, using random vectors for embeddings")


def _safe_get_embeddings_batch(texts):
    if _EMBEDDING_AVAILABLE:
        try:
            return get_embeddings_batch(texts)
        except Exception:
            pass
    import random
    random.seed(42)
    dim = get_embedding_dim()
    return [[random.gauss(0, 0.1) for _ in range(dim)] for _ in texts]

random.seed(42)

NOW = time.time()
NOW_DT = datetime.now(timezone.utc)
NOW_ISO = NOW_DT.isoformat()

PRODUCTS = [
    ("prod_a1b2c3", "Wireless Bluetooth Earbuds Pro", "amazon", 29.99, 8.50, "Electronics", 4.5, 1280, "up", 0.717),
    ("prod_d4e5f6", "Portable Phone Charger 10000mAh", "amazon", 19.99, 5.20, "Electronics", 4.3, 856, "stable", 0.740),
    ("prod_g7h8i9", "LED Ring Light 12 inch", "shopee", 15.99, 4.30, "Photography", 4.6, 2100, "up", 0.731),
    ("prod_j1k2l3", "Stainless Steel Water Bottle 750ml", "amazon", 12.99, 3.80, "Kitchen", 4.7, 3200, "up", 0.707),
    ("prod_m4n5o6", "Yoga Mat Non-Slip Premium", "shopee", 24.99, 6.50, "Sports", 4.4, 980, "stable", 0.740),
    ("prod_p7q8r9", "Bluetooth Speaker Waterproof IPX7", "amazon", 35.99, 9.80, "Electronics", 4.2, 720, "down", 0.728),
    ("prod_s1t2u3", "Phone Stand Adjustable Aluminum", "lazada", 8.99, 2.10, "Accessories", 4.8, 4500, "up", 0.767),
    ("prod_v4w5x6", "Desk Organizer Set Bamboo", "amazon", 16.99, 4.50, "Office", 4.1, 560, "stable", 0.735),
    ("prod_y7z8a1", "Hair Dryer Professional 1800W", "lazada", 45.99, 12.30, "Beauty", 4.3, 1100, "up", 0.732),
    ("prod_b2c3d4", "Running Shoes Lightweight Mesh", "shopee", 39.99, 11.20, "Fashion", 4.0, 430, "down", 0.720),
    ("prod_e5f6g7", "Smart Watch Fitness Tracker", "tiktok", 49.99, 15.00, "Electronics", 4.6, 2800, "up", 0.700),
    ("prod_h8i9j1", "Portable Blender USB Rechargeable", "tiktok", 22.99, 6.80, "Kitchen", 4.4, 1650, "up", 0.704),
    ("prod_k2l3m4", "Wireless Mouse Ergonomic Silent", "amazon", 14.99, 3.90, "Electronics", 4.5, 1900, "stable", 0.740),
    ("prod_n5o6p7", "Makeup Brush Set 12-Piece", "shopee", 18.99, 5.10, "Beauty", 4.7, 3100, "up", 0.731),
    ("prod_q8r9s1", "Laptop Stand Foldable Aluminum", "lazada", 27.99, 7.60, "Office", 4.3, 870, "stable", 0.729),
    ("prod_t2u3v4", "USB-C Hub 7-in-1", "amazon", 24.99, 6.20, "Electronics", 4.4, 920, "up", 0.752),
    ("prod_w5x6y7", "Mechanical Keyboard RGB", "amazon", 59.99, 18.50, "Electronics", 4.6, 1400, "up", 0.692),
    ("prod_z8a1b2", "Webcam 1080p Auto Focus", "amazon", 34.99, 9.10, "Electronics", 4.3, 680, "stable", 0.740),
    ("prod_c3d4e5", "Aroma Diffuser 300ml", "shopee", 19.99, 5.40, "Home", 4.5, 2200, "up", 0.730),
    ("prod_f6g7h8", "Vacuum Sealer Machine", "amazon", 42.99, 13.80, "Home", 4.1, 340, "stable", 0.679),
    ("prod_i9j1k2", "LED Strip Lights 10m", "lazada", 13.99, 3.20, "Home", 4.4, 1800, "up", 0.771),
    ("prod_l3m4n5", "Crossbody Bag Waterproof", "shopee", 28.99, 8.40, "Fashion", 4.2, 560, "up", 0.710),
    ("prod_o6p7q8", "Sunglasses Polarized UV400", "tiktok", 16.99, 4.20, "Fashion", 4.5, 2400, "up", 0.753),
    ("prod_r9s1t2", "Compression Socks 3-Pack", "amazon", 14.99, 3.60, "Fashion", 4.3, 780, "stable", 0.760),
    ("prod_u3v4w5", "Resistance Bands Set", "shopee", 17.99, 4.80, "Sports", 4.6, 1900, "up", 0.733),
    ("prod_x6y7z8", "Jump Rope Digital Counter", "tiktok", 12.99, 3.40, "Sports", 4.4, 1100, "up", 0.738),
    ("prod_a9b1c2", "Vitamin C Serum", "shopee", 21.99, 5.80, "Beauty", 4.8, 3500, "up", 0.736),
    ("prod_d3e4f5", "Electric Toothbrush Sonic", "lazada", 32.99, 10.50, "Beauty", 4.5, 920, "stable", 0.682),
    ("prod_g6h7i8", "Automatic Pet Feeder", "amazon", 38.99, 12.60, "Pet", 4.3, 640, "up", 0.677),
    ("prod_j9k1l2", "Dog Chew Toys Pack", "shopee", 11.99, 3.00, "Pet", 4.4, 1300, "up", 0.750),
]

NAMES_EN = [
    "John Smith", "Emma Wilson", "Michael Brown", "Sarah Johnson",
    "David Lee", "Lisa Chen", "James Taylor", "Maria Garcia",
    "Robert Wang", "Jennifer Kim", "William Zhang", "Amanda Liu",
    "Thomas Anderson", "Sophie Martin", "Daniel White",
]
NAMES_ZH = ["张三", "李四", "王五", "赵六", "陈七", "刘八", "周九", "吴十"]
NAMES_ES = ["Carlos Rodriguez", "Ana Martinez", "Luis Hernandez", "Isabella Lopez"]

COMMENTS_EN_POS = [
    "Love this product! Exactly what I was looking for.",
    "The quality is amazing, highly recommend!",
    "Fast shipping, product arrived in perfect condition.",
    "Great value for money, will buy again.",
    "Been using this for 2 weeks now, works perfectly.",
    "This is my third purchase from this store, always satisfied.",
    "Excellent customer service, they resolved my issue quickly.",
    "Just received my order, very happy with the purchase!",
    "Super impressed with the build quality for this price.",
    "Works exactly as described, no complaints at all.",
    "The earbuds pair instantly with my iPhone, sound quality is incredible.",
    "This water bottle keeps my water cold for 12 hours straight!",
    "The yoga mat has amazing grip, no slipping even during hot yoga.",
    "Battery life on this speaker is unreal, lasted a whole camping trip.",
    "The ring light makes my Zoom calls look so professional.",
    "This phone stand is rock solid, holds my iPad without wobbling.",
    "The mechanical keyboard feels premium, satisfying clicky switches.",
    "My dog loves the chew toys, they've lasted over a month already.",
    "The aroma diffuser fills my whole living room, very relaxing.",
    "The resistance bands are super durable, great for home workouts.",
    "Vitamin C serum absorbed quickly, my skin looks brighter after one week.",
    "The USB-C hub works flawlessly with my MacBook Pro, all ports functional.",
    "The crossbody bag is perfect for travel, fits everything I need.",
    "These compression socks helped my legs feel great after a 12-hour shift.",
    "The jump rope counter is accurate and the rope length is adjustable.",
    "The electric toothbrush leaves my teeth feeling dentist-clean every time.",
    "The sunglasses are lightweight and the polarization is top-notch.",
    "The LED strip lights transformed my room, the app control is smooth.",
    "The automatic pet feeder is a lifesaver, feeds my cat on schedule.",
    "The vacuum sealer works great for meal prep, seals tightly every time.",
]
COMMENTS_EN_NEU = [
    "When will this be back in stock?",
    "Does this work with iPhone 15?",
    "How long does the warranty last?",
    "Is there a discount for bulk orders?",
    "Where can I find the user manual?",
    "Can I get this in other colors?",
    "What's the return policy for this item?",
    "Is this compatible with Android devices?",
    "Does the pet feeder work with wet food?",
    "Is the keyboard hot-swappable?",
    "How many decibels is the diffuser when running?",
    "Can I connect the hub to a monitor at 4K 60Hz?",
    "Does the toothbrush come with extra brush heads?",
    "Is the bag big enough for a 14-inch laptop?",
    "What material are the resistance bands made of?",
]
COMMENTS_EN_NEG = [
    "The description says it includes batteries but mine didn't come with any.",
    "The size chart is inaccurate, ordered XL but fits like M.",
    "Product looks different from the photos.",
    "Stopped working after just one week of use.",
    "The packaging was damaged and the product was scratched.",
    "Very disappointed with the quality, not worth the price.",
    "The Bluetooth keeps disconnecting after 30 minutes.",
    "Size runs small - I'm usually M but L was tight.",
    "Battery life is only 3 hours not the advertised 8.",
    "The zipper on the bag broke on the second day.",
    "The diffuser leaked water all over my nightstand.",
    "The webcam autofocus is terrible, constantly blurry.",
    "The pet feeder jammed twice this week, unreliable.",
    "The vacuum sealer overheated and stopped working mid-use.",
    "The LED strip adhesive doesn't stick, keeps falling off.",
    "The keyboard RGB lighting flickers randomly.",
    "The serum caused a mild rash on my sensitive skin.",
    "The hub gets extremely hot after 30 minutes of use.",
    "The jump rope counter stopped working after a week.",
    "The toothbrush is way too loud, wakes up my partner.",
]
COMMENTS_ZH_POS = [
    "这个产品太棒了，完全符合我的期望！",
    "质量非常好，强烈推荐给大家！",
    "发货很快，包装完好无损。",
    "性价比超高，下次还会来买。",
    "用了两周了，一切正常。",
    "物流超快，两天就到了",
    "性价比很高，推荐购买",
    "耳机音质超好，降噪效果明显",
    "保温杯真的能保温12小时，早上倒的热水晚上还烫嘴",
    "瑜伽垫防滑效果一流，流汗也不滑",
    "机械键盘手感太好了，打字很舒服",
    "香薰机静音效果很好，晚上开着睡觉很舒服",
    "维生素精华液吸收很快，皮肤变亮了",
    "自动喂食器太方便了，出差再也不用担心猫饿着",
    "阻力带质量很好，拉伸回弹力强",
]
COMMENTS_ZH_NEU = [
    "请问什么时候会有货？",
    "这个支持iPhone 15吗？",
    "保修期是多久？",
    "批量购买有优惠吗？",
    "键盘可以换轴吗？",
    "喂食器可以放湿粮吗？",
    "这个有其他颜色吗？",
    "精华液敏感肌可以用吗？",
    "集线器支持4K 60Hz吗？",
    "电动牙刷噪音大吗？",
]
COMMENTS_ZH_NEG = [
    "描述说包含电池，但是我的没有。",
    "尺码表不太准，买了XL穿起来像M。",
    "产品跟图片不一样，很失望。",
    "和图片色差很大",
    "用了一周就坏了",
    "蓝牙总是断连，用了半小时就自动断开",
    "电池续航只有3小时，根本不是宣传的8小时",
    "香薰机漏水，弄湿了整个床头柜",
    "拉链第二天就坏了，质量太差",
    "摄像头对焦很差，一直模糊",
    "喂食器卡粮了两次，不靠谱",
    "键盘灯光会随机闪烁，很烦",
]
COMMENTS_ES_POS = [
    "¡Excelente producto! Muy satisfecho con la compra.",
    "La calidad es increíble, muy recomendable.",
    "Envío rápido, el producto llegó en perfectas condiciones.",
    "Los auriculares se conectan al instante, el sonido es increíble.",
    "La botella mantiene el agua fría por 12 horas, ¡increíble!",
    "La esterilla de yoga tiene un agarre perfecto.",
    "El teclado mecánico se siente premium, muy cómodo para escribir.",
    "El difusor de aromas es muy relajante, funciona silenciosamente.",
    "El sérum de vitamina C dejó mi piel más brillante en una semana.",
    "El alimentador automático es un salvavidas para mis mascotas.",
]
COMMENTS_ES_NEU = [
    "¿Cuándo estará disponible de nuevo?",
    "¿Está disponible en otros colores?",
    "¿Es compatible con iPhone 15?",
    "¿Cuánto dura la garantía?",
    "¿El alimentador funciona con comida húmeda?",
    "¿El teclado permite cambiar los switches?",
]
COMMENTS_ES_NEG = [
    "El producto no coincide con las fotos, muy decepcionado.",
    "El Bluetooth se desconecta después de 30 minutos.",
    "La talla es más pequeña de lo esperado, pedí L pero parece M.",
    "La batería solo dura 3 horas, no las 8 que prometen.",
    "El difusor goteó agua por toda la mesita de noche.",
    "La cremallera se rompió al segundo día de uso.",
]

NAMES_TH = ["Somchai Wong", "Niran Patel", "Ploy Srisai", "Kanya Thong", "Arthit Kiat"]
NAMES_VI = ["Nguyen Van Minh", "Tran Thi Lan", "Le Hoang", "Pham Duc Anh", "Vo Thi Mai"]

COMMENTS_TH_POS = [
    "สินค้าดีมากครับ ใช้งานสะดวก คุ้มค่ากับราคา",
    "จัดส่งเร็วมาก ได้รับภายใน 2 วัน บรรจุภัณฑ์สมบูรณ์",
    "หูฟังเสียงดีมาก ต่อบลูทูธได้ทันที แนะนำเลยครับ",
    "ขวดน้ำอุ่นความร้อนได้นาน 12 ชั่วโมง ประทับใจมาก",
    "แผ่นโยคะไม่ลื่น เหนียวดี ใช้สบายมากค่ะ",
]
COMMENTS_TH_NEU = [
    "สอบถามว่าสินค้านี้มีสีอื่นไหมคะ",
    "รับประกันกี่ปีครับ",
    "ใช้กับ iPhone 15 ได้ไหมคะ",
]
COMMENTS_TH_NEG = [
    "สินค้าไม่ตรงกับรูป ผิดหวังมากค่ะ",
    "แบตเตอรี่ใช้ได้แค่ 3 ชั่วโมง ไม่ตรงตามที่โฆษณา",
]

COMMENTS_VI_POS = [
    "Sản phẩm rất tốt, đáng đồng tiền bát gạo. Sẽ mua lại!",
    "Giao hàng nhanh, đóng gói cẩn thận. Rất hài lòng!",
    "Tai nghe kết nối Bluetooth ngay lập tức, âm thanh tuyệt vời.",
    "Bình giữ nhiệt 12 tiếng vẫn còn nóng, rất ấn tượng.",
    "Thảm yoga chống trượt tốt, tập luyện rất thoải mái.",
]
COMMENTS_VI_NEU = [
    "Cho hỏi sản phẩm có màu khác không ạ?",
    "Bảo hành bao lâu vậy shop?",
    "Có tương thích với iPhone 15 không?",
]
COMMENTS_VI_NEG = [
    "Sản phẩm không giống hình, rất thất vọng.",
    "Pin chỉ dùng được 3 tiếng chứ không phải 8 tiếng như quảng cáo.",
]

PLATFORMS = ["amazon", "shopee", "tiktok", "lazada"]
SENTIMENTS = ["positive", "neutral", "negative"]
SENTIMENT_WEIGHTS = [0.50, 0.30, 0.20]

AD_CAMPAIGNS = [
    ("camp_elec_summer", "Summer Sale - Electronics", "amazon", 500.00, "2026-05-01", "2026-06-30", "active"),
    ("camp_fashion_new", "New Arrivals - Fashion", "shopee", 300.00, "2026-05-03", "2026-06-15", "active"),
    ("camp_beauty_brand", "Brand Awareness - Beauty", "tiktok", 200.00, "2026-04-28", "2026-05-31", "active"),
    ("camp_home_clear", "Clearance - Home Goods", "amazon", 150.00, "2026-04-20", "2026-05-20", "paused"),
    ("camp_tech_launch", "Product Launch - Tech", "amazon", 800.00, "2026-05-05", "2026-07-05", "active"),
    ("camp_tiktok_viral", "Viral Products - TikTok", "tiktok", 350.00, "2026-05-10", "2026-06-10", "active"),
    ("camp_shopee_flash", "Flash Sale - Shopee", "shopee", 250.00, "2026-04-15", "2026-04-30", "completed"),
    ("camp_lazada_mega", "Mega Sale - Lazada", "lazada", 400.00, "2026-05-12", "2026-06-12", "active"),
    ("camp_prime_elec", "Prime Day Prep - Electronics", "amazon", 750.00, "2026-06-15", "2026-07-15", "pending"),
    ("camp_back_school", "Back to School - Supplies", "amazon", 280.00, "2026-07-01", "2026-08-31", "pending"),
    ("camp_1111_mega", "11.11 Mega Sale", "shopee", 600.00, "2026-10-20", "2026-11-12", "pending"),
    ("camp_holiday_gift", "Holiday Gift Guide", "amazon", 900.00, "2026-11-15", "2026-12-31", "pending"),
    ("camp_ny_clear", "New Year Clearance", "lazada", 350.00, "2025-12-26", "2026-01-15", "completed"),
    ("camp_spring_home", "Spring Refresh - Home", "shopee", 220.00, "2026-03-01", "2026-04-30", "completed"),
]

WAREHOUSES = ["Shenzhen Main", "Guangzhou Hub", "Overseas LA"]
INVENTORY_DATA = [
    ("prod_a1b2c3", "Wireless Bluetooth Earbuds Pro", 150, 30, "Shenzhen Main"),
    ("prod_d4e5f6", "Portable Phone Charger 10000mAh", 45, 50, "Shenzhen Main"),
    ("prod_g7h8i9", "LED Ring Light 12 inch", 200, 40, "Guangzhou Hub"),
    ("prod_j1k2l3", "Stainless Steel Water Bottle 750ml", 8, 25, "Shenzhen Main"),
    ("prod_m4n5o6", "Yoga Mat Non-Slip Premium", 0, 20, "Guangzhou Hub"),
    ("prod_p7q8r9", "Bluetooth Speaker Waterproof IPX7", 75, 15, "Shenzhen Main"),
    ("prod_s1t2u3", "Phone Stand Adjustable Aluminum", 300, 50, "Overseas LA"),
    ("prod_v4w5x6", "Desk Organizer Set Bamboo", 12, 20, "Shenzhen Main"),
    ("prod_y7z8a1", "Hair Dryer Professional 1800W", 60, 10, "Guangzhou Hub"),
    ("prod_b2c3d4", "Running Shoes Lightweight Mesh", 25, 30, "Shenzhen Main"),
    ("prod_e5f6g7", "Smart Watch Fitness Tracker", 180, 40, "Overseas LA"),
    ("prod_h8i9j1", "Portable Blender USB Rechargeable", 5, 30, "Guangzhou Hub"),
    ("prod_k2l3m4", "Wireless Mouse Ergonomic Silent", 95, 25, "Shenzhen Main"),
    ("prod_n5o6p7", "Makeup Brush Set 12-Piece", 3, 15, "Guangzhou Hub"),
    ("prod_q8r9s1", "Laptop Stand Foldable Aluminum", 110, 30, "Overseas LA"),
    ("prod_t2u3v4", "USB-C Hub 7-in-1", 85, 20, "Shenzhen Main"),
    ("prod_w5x6y7", "Mechanical Keyboard RGB", 40, 25, "Shenzhen Main"),
    ("prod_z8a1b2", "Webcam 1080p Auto Focus", 0, 15, "Guangzhou Hub"),
    ("prod_c3d4e5", "Aroma Diffuser 300ml", 220, 30, "Guangzhou Hub"),
    ("prod_f6g7h8", "Vacuum Sealer Machine", 18, 20, "Shenzhen Main"),
    ("prod_i9j1k2", "LED Strip Lights 10m", 160, 40, "Guangzhou Hub"),
    ("prod_l3m4n5", "Crossbody Bag Waterproof", 65, 15, "Shenzhen Main"),
    ("prod_o6p7q8", "Sunglasses Polarized UV400", 280, 30, "Overseas LA"),
    ("prod_r9s1t2", "Compression Socks 3-Pack", 10, 25, "Shenzhen Main"),
    ("prod_u3v4w5", "Resistance Bands Set", 130, 20, "Guangzhou Hub"),
    ("prod_x6y7z8", "Jump Rope Digital Counter", 90, 15, "Shenzhen Main"),
    ("prod_a9b1c2", "Vitamin C Serum", 4, 20, "Guangzhou Hub"),
    ("prod_d3e4f5", "Electric Toothbrush Sonic", 55, 10, "Shenzhen Main"),
    ("prod_g6h7i8", "Automatic Pet Feeder", 35, 15, "Shenzhen Main"),
    ("prod_j9k1l2", "Dog Chew Toys Pack", 0, 20, "Guangzhou Hub"),
]

SUPPLIERS = [
    ("sup_tech01", "TechSupply Co.", "Zhang Wei", "zhang.wei@techsupply.cn", 4.5, 7),
    ("sup_home02", "HomeGoods Ltd.", "Li Ming", "liming@homegoods.cn", 4.2, 10),
    ("sup_sport03", "SportEquip Inc.", "Wang Jun", "wangjun@sportequip.cn", 4.0, 14),
    ("sup_beauty04", "BeautySource Global", "Chen Yu", "chenyu@beautysource.com", 4.7, 5),
    ("sup_office05", "OfficeMax Supply", "Liu Fang", "liufang@officemax.cn", 3.8, 12),
    ("sup_pet06", "PetCare Wholesale", "Huang Lei", "huanglei@petcarewholesale.cn", 4.3, 8),
    ("sup_fashion07", "FashionLink VN", "Tran Minh", "tranminh@fashionlink.vn", 4.1, 11),
    ("sup_home08", "HomeDecor Saigon", "Nguyen Bao", "nguyenbao@homedecorsaigon.vn", 3.9, 13),
]

PURCHASE_ORDERS = [
    ("po_20260501", "prod_d4e5f6", "Portable Phone Charger", 100, "TechSupply Co.", 4.80, "approved"),
    ("po_20260502", "prod_j1k2l3", "Stainless Steel Water Bottle", 200, "HomeGoods Ltd.", 3.20, "shipped"),
    ("po_20260503", "prod_m4n5o6", "Yoga Mat Non-Slip", 150, "SportEquip Inc.", 5.50, "pending"),
    ("po_20260504", "prod_v4w5x6", "Desk Organizer Set", 50, "OfficeMax Supply", 3.80, "received"),
    ("po_20260505", "prod_b2c3d4", "Running Shoes", 80, "SportEquip Inc.", 9.50, "pending"),
    ("po_20260506", "prod_g6h7i8", "Automatic Pet Feeder", 60, "PetCare Wholesale", 10.20, "approved"),
    ("po_20260507", "prod_l3m4n5", "Crossbody Bag Waterproof", 120, "FashionLink VN", 6.80, "shipped"),
    ("po_20260508", "prod_c3d4e5", "Aroma Diffuser 300ml", 200, "HomeDecor Saigon", 4.20, "received"),
    ("po_20260509", "prod_a9b1c2", "Vitamin C Serum", 150, "BeautySource Global", 4.50, "pending"),
    ("po_20260510", "prod_w5x6y7", "Mechanical Keyboard RGB", 50, "TechSupply Co.", 15.00, "approved"),
]

KNOWLEDGE_DOCS = [
    ("Return & Refund Policy", "We accept returns within 30 days of delivery. Items must be unused and in original packaging. Refunds are processed within 5-7 business days after we receive the returned item. Shipping costs for returns are covered by the buyer unless the item is defective. For cross-border orders, return shipping may take 10-15 business days. Please contact our support team before initiating a return to receive a Return Merchandise Authorization (RMA) number. Items returned without an RMA number may experience processing delays. Refunds will be issued to the original payment method. For items received as gifts, store credit will be issued instead.", "return", ["return", "refund", "policy"]),
    ("Shipping Policy & Delivery Times", "We offer free shipping on orders over $50. Standard shipping takes 5-10 business days for domestic orders and 10-25 business days for international orders. Express shipping (2-5 days) is available for an additional fee of $9.99. We ship to most countries worldwide including the US, UK, EU, Southeast Asia, and Australia. Orders are typically processed within 1-2 business days. During peak seasons (Black Friday, Christmas, Chinese New Year), processing may take up to 3-5 business days. Tracking information will be sent to your email once the order has been shipped.", "shipping", ["shipping", "delivery", "free shipping"]),
    ("Product Warranty Information", "All products come with a 1-year manufacturer warranty covering defects in materials and workmanship. Warranty does not cover damage from misuse, accidents, normal wear and tear, or unauthorized modifications. For warranty claims, please provide your order number and photos of the defect. We will arrange a replacement or repair at no additional cost. Extended warranty options are available for purchase at checkout for select electronics products. The extended warranty covers up to 3 years from the date of purchase.", "warranty", ["warranty", "guarantee", "defect"]),
    ("Order Tracking Guide", "You can track your order using the tracking number sent to your email after shipment. Orders are typically processed within 1-2 business days. If you don't receive a tracking number within 3 days, please contact our support team. For Amazon orders, tracking is available through your Amazon account. For Shopee and Lazada orders, use the in-app tracking feature. TikTok Shop orders can be tracked through the TikTok app or our website. If your tracking shows no updates for more than 7 days, please reach out to us for assistance.", "order", ["tracking", "order status", "shipment"]),
    ("Cross-Border Compliance Guide", "When selling internationally, ensure your products comply with local regulations. For the US market, products must meet FDA, FCC, and CPSC requirements where applicable. For the EU, CE marking is required for most product categories. Southeast Asian markets have varying requirements: Singapore requires SAFETY Mark for electronics, Thailand has TIS certification, and Indonesia requires SNI certification. Always verify import duties and taxes for each destination country. Under-declaring values is prohibited and may result in shipment seizure.", "compliance", ["compliance", "regulations", "certification"]),
    ("Payment Methods & Currency", "We accept major credit cards (Visa, Mastercard, American Express), PayPal, and local payment methods. For Southeast Asian customers, we support GrabPay, GCash, and OVO. Currency conversion is handled automatically at checkout using real-time exchange rates. Prices displayed may vary slightly from the final charge due to currency fluctuation. We do not charge additional foreign transaction fees. For bulk orders exceeding $500, wire transfer is available with a 2% discount.", "payment", ["payment", "currency", "credit card"]),
    ("Product Care Instructions", "Electronics: Keep away from water unless rated waterproof. Clean with a soft dry cloth. Do not expose to extreme temperatures. Store in a cool, dry place when not in use. Kitchen Items: Hand wash recommended for stainless steel products. Do not use abrasive cleaners. Bamboo products should be oiled monthly with food-grade mineral oil. Beauty Products: Store in a cool, dry place away from direct sunlight. Check expiration dates before use. Discontinue use if irritation occurs. Sports Equipment: Clean after each use. Store in a ventilated area. Replace worn-out items to prevent injury.", "care", ["care", "maintenance", "instructions"]),
    ("Size Guide & Measurements", "Our size guide follows international standards. For clothing, measure your chest, waist, and hips and compare with our size chart. Asian sizes typically run 1-2 sizes smaller than US/EU sizes. For shoes, measure your foot length in centimeters and refer to the size conversion chart. If you're between sizes, we recommend sizing up for a more comfortable fit. For rings, measure the circumference of your finger and use our ring size chart. Product-specific size guides are available on each product page.", "sizing", ["size", "measurement", "fit"]),
    ("Account & Security", "Protect your account by using a strong, unique password. Enable two-factor authentication (2FA) for added security. Never share your login credentials with anyone. Our support team will never ask for your password. If you suspect unauthorized access, change your password immediately and contact support. Review your order history regularly for any unfamiliar transactions. For business accounts, assign appropriate roles to team members and review access permissions quarterly.", "security", ["account", "security", "password"]),
    ("Promotional Terms & Conditions", "Promotional discounts cannot be combined unless explicitly stated. Coupon codes are valid for the specified period only and cannot be extended. Flash sale prices are available while supplies last. Free shipping thresholds apply to the subtotal after discounts. Loyalty points can be redeemed for discounts on future purchases at a rate of 100 points = $1. Points expire 12 months after they are earned. Referral bonuses are credited after the referred customer completes their first purchase.", "promo", ["promotion", "discount", "coupon"]),
    ("Seller Performance Standards", "Maintain a minimum 95% order fulfillment rate. Respond to customer inquiries within 24 hours. Keep product listings accurate and up-to-date. Ship orders within the stated handling time. Maintain a defect rate below 1%. Seller ratings below 4.0 may result in reduced visibility. Platform-specific requirements: Amazon requires less than 2% late shipment rate, Shopee requires 98% chat response rate, TikTok Shop requires same-day shipping for orders placed before 2 PM.", "seller", ["seller", "performance", "standards"]),
    ("Intellectual Property Policy", "All product listings must not infringe on third-party intellectual property rights. This includes trademarks, copyrights, patents, and design rights. If you receive a valid IP complaint, the listing will be removed and your account may be penalized. Counterfeit products are strictly prohibited and will result in immediate account suspension. If you believe your IP rights have been violated, submit a complaint through our IP protection portal with supporting documentation.", "ip", ["intellectual property", "trademark", "copyright"]),
    ("Tax & Duty Information", "Import duties and taxes vary by country and product category. For orders under the de minimis threshold, no duties apply: US ($800), UK (£135), EU (€150), Australia (AUD $1000). For orders above these thresholds, the buyer is responsible for applicable duties and taxes. Some platforms collect taxes at checkout (VAT for EU/UK). GST applies for Singapore (8%), Australia (10%), and New Zealand (15%). Keep records of all transactions for tax reporting purposes.", "tax", ["tax", "duty", "import"]),
    ("Platform Integration Setup", "To connect your seller accounts, navigate to Settings > Platform Connections. For Amazon, you'll need your Seller ID, MWS Auth Token, and Marketplace ID. For Shopee, use the Shopee Open Platform API key. For TikTok Shop, authorize through the TikTok Seller Center. For Lazada, generate an API key from the Lazada Seller Center. Each platform connection is validated before activation. You can connect multiple accounts per platform. Data sync runs every 15 minutes for active connections.", "integration", ["platform", "integration", "setup"]),
    ("Customer Service Best Practices", "Always greet customers politely and use their name when available. Acknowledge their concern before offering a solution. For complaints, follow the LAST method: Listen, Apologize, Solve, Thank. Escalate to a supervisor if the customer requests it or if the issue involves refunds over $100. Multi-language support is available for English, Chinese, and Spanish. Response time targets: chat within 2 minutes, email within 4 hours, social media within 1 hour. Document all interactions in the CRM system.", "service", ["customer service", "support", "best practices"]),
    ("Inventory Management Tips", "Set reorder points based on average daily sales multiplied by lead time plus safety stock. For example, if you sell 10 units/day with a 7-day lead time and want 3 days safety stock, reorder point = 10 × (7+3) = 100 units. Use ABC analysis to prioritize inventory: A items (top 20% by revenue) need tight control, B items moderate control, C items minimal control. Conduct physical inventory counts quarterly. Track inventory turnover ratio - aim for 6-12 turns per year for healthy stock management.", "inventory", ["inventory", "reorder", "stock"]),
    ("Seasonal Sales Planning", "Plan inventory 60-90 days ahead of peak seasons. Major sales events: Amazon Prime Day (July), Black Friday/Cyber Monday (November), Chinese New Year (January/February), 11.11 Sale (November), Mid-Year Sale (June). Increase ad budgets by 30-50% during peak periods. Prepare holiday-themed content and promotions 2-4 weeks in advance. Stock up on bestsellers and bundle complementary products. Review last year's performance data to forecast demand accurately.", "seasonal", ["seasonal", "planning", "sales events"]),
    ("Data Privacy & GDPR", "We are committed to protecting customer data in compliance with GDPR, CCPA, and other applicable privacy laws. Customer data is stored securely with encryption at rest and in transit. We do not sell personal data to third parties. Customers have the right to access, correct, and delete their data. Data retention periods: order data (7 years for tax compliance), marketing data (until consent withdrawal), support tickets (3 years). Conduct annual privacy impact assessments for new features.", "privacy", ["privacy", "GDPR", "data protection"]),
    ("Product Listing Optimization", "Use high-quality images (minimum 1000x1000px, white background for Amazon). Write clear, keyword-rich titles following the format: Brand + Model + Key Feature + Size/Color. Include 5 bullet points highlighting key features and benefits. Product descriptions should be 200-500 words with natural keyword placement. A+ Content is available for brand-registered Amazon sellers. Use backend keywords for additional search terms (max 250 bytes). Monitor search ranking and adjust listings monthly.", "listing", ["listing", "optimization", "SEO"]),
    ("Dispute Resolution Process", "For order disputes, first attempt resolution with the buyer within 48 hours. If unresolved, the platform mediation team will review the case. Required evidence: order details, shipping confirmation, delivery proof, and communication history. Dispute outcomes: full refund, partial refund, or denial. Appeal window is 7 days after the decision. For chargebacks, respond within the deadline with compelling evidence. Maintain a dispute rate below 2% to avoid account penalties. Document all dispute interactions for future reference.", "dispute", ["dispute", "resolution", "chargeback"]),
    ("Amazon FBA Fee Structure", "Amazon FBA fees include fulfillment fees (pick, pack, ship) based on item size and weight: Small standard ($2.50-$3.22), Large standard ($3.40-$5.42), Oversize ($8.65-$137.32). Monthly inventory storage fees: $0.87/cubic foot (Jan-Sep), $2.40/cubic foot (Oct-Dec). Long-term storage fees apply after 365 days ($6.90/cubic foot or $0.15/unit, whichever is greater). Referral fees range from 8-15% depending on category. Closing fee of $1.80 for media items. FBA prep service fees: $0.65-$2.20 per unit. Removal order fees: $0.50-$0.60 per unit. Returns processing fees apply for customer-returned items in certain categories.", "fba", ["Amazon FBA", "fees", "fulfillment", "storage"]),
    ("Shopee Seller Center Guide", "Shopee Seller Center is your main dashboard for managing products, orders, and promotions. To list products: go to My Products > Add New Product, fill in category, attributes, and upload up to 9 images. Order management: process orders within 2 days to maintain your shop rating. Use Shopee's integrated logistics (SPX Express) for domestic shipping. For cross-border, use Shopee International Platform (SIP). Marketing tools: flash sales, vouchers, bundle deals, and Shopee Ads (cost-per-click). Commission rates: 2-4% for standard categories, 5% for digital products. Seller ratings: maintain 4.5+ to qualify for Preferred Seller status. Chat response rate must be above 75%.", "shopee", ["Shopee", "seller center", "listing", "SIP"]),
    ("TikTok Shop Commission Rates", "TikTok Shop commission structure: Standard commission is 5% for most categories during the first 90 days (new seller incentive). After 90 days, rates vary by category: Electronics 5%, Fashion & Accessories 6%, Beauty & Personal Care 5%, Home & Garden 4.5%, Food & Beverage 3%. Creator affiliate commission: 10-30% set by the seller. TikTok takes a separate platform fee of 1.8% per transaction. Payment cycle: funds are released 7 days after order delivery. Minimum withdrawal amount is $10. Refund processing takes 5-10 business days. Shipping is handled through TikTok's logistics partners. Seller performance requirements: order cancellation rate below 2.5%, late dispatch rate below 4%, 24-hour response rate above 70%.", "tiktok", ["TikTok Shop", "commission", "affiliate", "creator"]),
    ("Product Photography Tips", "High-quality product photos increase conversion rates by up to 40%. Equipment needed: DSLR or smartphone with good camera, white backdrop (sweep paper), two softbox lights at 45-degree angles, tripod for consistency. Amazon requires: minimum 1000x1000px (1600x1600px for zoom), pure white background (RGB 255,255,255), product filling 85% of frame. Shopee/Lazada: minimum 500x500px, lifestyle images recommended. TikTok: vertical 9:16 ratio, action shots perform best. Photo editing: use Lightroom or Snapseed for color correction, remove background with remove.bg, maintain consistent lighting across all product images. A+ Content images should tell a story. 360-degree photos increase engagement by 27%. Video content: 15-30 second product demos perform best on TikTok Shop.", "photography", ["product photos", "images", "listing photos", "photography"]),
    ("Customer Retention Strategies", "Customer retention is 5-7x cheaper than acquisition. Key strategies: 1) Loyalty programs - offer points for purchases (100 points = $1 value), 2) Post-purchase follow-up emails within 48 hours with care instructions, 3) Exclusive discounts for repeat customers (10-15% off), 4) Subscription models for consumable products (Vitamin C Serum, Pet Food), 5) Personalized recommendations based on purchase history, 6) Win-back campaigns for customers inactive 60+ days with 20% discount, 7) Referral programs ($10 credit for both referrer and referee), 8) VIP tiers: Bronze (0-5 orders), Silver (6-15), Gold (16+). Email marketing: segment by purchase frequency, category preference, and average order value. Target metrics: 40% open rate, 5% click rate, 2% conversion rate for retention emails.", "retention", ["retention", "loyalty", "repeat customers", "win-back"]),
]

ATTRIBUTION_CHANNELS = ["ad_click", "comment_view", "content_view", "search", "direct"]
ATTRIBUTION_MODELS = [
    "first_touch", "last_touch", "linear", "time_decay",
    "position_based", "shapley", "markov_chain",
]

CONTENT_TOPICS = [
    ("Summer Fashion Trends 2026", "tiktok", "high", "in_progress"),
    ("Best Kitchen Gadgets Review", "youtube", "medium", "pending"),
    ("Tech Accessories Under $20", "tiktok", "high", "pending"),
    ("Skincare Routine for Summer", "instagram", "medium", "pending"),
    ("Home Office Setup Ideas", "youtube", "low", "completed"),
    ("Pet Care Must-Haves", "tiktok", "high", "pending"),
    ("Outdoor Camping Gear Guide", "youtube", "medium", "in_progress"),
    ("Budget Travel Packing Tips", "tiktok", "high", "pending"),
]

CONTENT_SCRIPTS = [
    (1, "5 Summer Outfits Under $50", "Hey everyone! Today I'm sharing 5 amazing summer outfits that are stylish and budget-friendly. First up...", "tiktok", "video", "published"),
    (1, "Trending Accessories Haul", "Check out these must-have summer accessories that are going viral on social media right now...", "tiktok", "video", "draft"),
    (3, "Top 3 Kitchen Gadgets You Need", "These 3 kitchen gadgets will change your life and save you hours of prep time every week...", "youtube", "video", "review"),
    (4, "Morning Skincare Routine", "My 5-step morning skincare routine for glowing, healthy skin all summer long. Step one...", "instagram", "image", "published"),
    (5, "5 Things Every Pet Owner Needs", "These pet products made my life so much easier as a first-time dog owner. Number one...", "tiktok", "video", "draft"),
    (6, "Budget Travel Packing Guide", "Everything you need to pack for a 2-week trip in just a carry-on bag. Let me show you...", "youtube", "video", "review"),
]

CALENDAR_EVENTS = [
    (1, "tiktok", (NOW_DT + timedelta(days=1, hours=10)).isoformat(), "scheduled"),
    (2, "tiktok", (NOW_DT + timedelta(days=2, hours=14)).isoformat(), "scheduled"),
    (3, "youtube", (NOW_DT - timedelta(days=2, hours=9)).isoformat(), "published"),
    (4, "instagram", (NOW_DT - timedelta(days=1, hours=8)).isoformat(), "published"),
    (5, "tiktok", (NOW_DT + timedelta(days=3, hours=12)).isoformat(), "scheduled"),
    (6, "youtube", (NOW_DT + timedelta(days=4, hours=15)).isoformat(), "scheduled"),
]

AUDIT_SECRET = "crossborder_audit_2026"


def _ts(days_ago=0, hours_ago=0):
    return NOW - days_ago * 86400 - hours_ago * 3600


def _dt(days_ago=0, hours_ago=0):
    return NOW_DT - timedelta(days=days_ago, hours=hours_ago)


def _uid():
    return uuid.uuid4().hex[:8]


def _generate_signature(action, resource_type, resource_id, timestamp):
    message = f"{action}{resource_type}{resource_id or ''}{timestamp}"
    return hmac.new(AUDIT_SECRET.encode(), message.encode(), "sha256").hexdigest()


def clear_all_tables():
    print("🧹 Clearing all tables...")
    conn = database._get_conn()
    vec_conn = vector_store._get_conn()

    main_tables = [
        "attribution_results", "conversion_events", "touchpoints",
        "approval_requests", "event_history", "workflow_executions",
        "content_calendar", "content_materials", "content_scripts", "content_topics",
        "profit_calculations", "trend_data", "competitor_analysis",
        "sales_forecast", "orders", "purchase_orders", "suppliers",
        "inventory", "ad_metrics", "ad_groups", "ad_campaigns",
        "negative_keywords", "optimization_logs",
        "customer_tickets", "customer_messages", "customer_sessions",
        "products", "platforms", "agents", "trigger_history",
        "ab_events", "ab_variants", "ab_experiments",
        "quality_evaluations",
        "audit_logs",
        "social_accounts", "published_content",
        "tenants", "tenant_members",
        "pipeline_logs", "pipeline_jobs", "data_quality_rules", "data_lineage",
        "hook_variants",
        "dashboard_layouts",
        "batch_operations",
        "episodic_memory", "episodic_memory_vec",
        "user_profiles", "entity_memory", "procedural_memory", "session_handoff",
        "notify_channels", "notify_log",
        "price_monitor",
    ]
    for t in main_tables:
        try:
            conn.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    conn.commit()

    vec_tables = ["vec_comments", "embeddings", "comments", "agent_logs", "chat_memory"]
    for t in vec_tables:
        try:
            vec_conn.execute(f"DELETE FROM {t}")
        except Exception:
            pass
    vec_conn.commit()

    kb_path = os.environ.get("VEC_DB_PATH", "./data/crossagent_vec.db")
    try:
        kb_conn = sqlite3.connect(kb_path)
        for t in ["knowledge_chunks_fts", "knowledge_chunks", "knowledge_embeddings", "knowledge_docs"]:
            try:
                kb_conn.execute(f"DELETE FROM {t}")
            except Exception:
                pass
        kb_conn.commit()
        kb_conn.close()
    except Exception:
        pass

    ingest_db_path = os.environ.get("DB_PATH", "./data/crossagent.db")
    try:
        ingest_conn = sqlite3.connect(ingest_db_path)
        for t in ["ingest_log", "knowledge_sources"]:
            try:
                ingest_conn.execute(f"DELETE FROM {t}")
            except Exception:
                pass
        ingest_conn.commit()
        ingest_conn.close()
    except Exception:
        pass

    print("  ✅ All tables cleared")


def seed_platforms():
    print("📡 Seeding platforms (4)...")
    conn = database._get_conn()
    platforms = [
        ("plat_amazon", "Amazon", "ak_demo_amazon_001", "sk_demo_amazon_001", True, json.dumps({"marketplace": "US", "seller_id": "A1B2C3D4"})),
        ("plat_shopee", "Shopee", "ak_demo_shopee_002", "sk_demo_shopee_002", True, json.dumps({"region": "SEA", "shop_id": "12345"})),
        ("plat_tiktok", "TikTok Shop", "ak_demo_tiktok_003", "sk_demo_tiktok_003", True, json.dumps({"region": "US", "shop_id": "67890"})),
        ("plat_lazada", "Lazada", "ak_demo_lazada_004", "sk_demo_lazada_004", False, json.dumps({"region": "SEA", "shop_id": "11111"})),
    ]
    for p in platforms:
        conn.execute(
            "INSERT OR REPLACE INTO platforms (id, name, api_key, api_secret, connected, config, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (p[0], p[1], p[2], p[3], p[4], p[5], NOW_ISO),
        )
    conn.commit()
    return 4


def seed_products():
    print("📦 Seeding products (30)...")
    conn = database._get_conn()
    for p in PRODUCTS:
        pid, name, platform, price, cost, category, rating, reviews, trend, margin = p
        conn.execute(
            "INSERT OR REPLACE INTO products (product_id, name, platform, price, cost, category, rating, reviews_count, sales_trend, profit_margin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (pid, name, platform, price, cost, category, rating, reviews, trend, margin, NOW_ISO),
        )
    conn.commit()
    return len(PRODUCTS)


def seed_comments():
    print("💬 Seeding comments (200) with embeddings...")
    comments = []
    for i in range(200):
        platform = random.choice(PLATFORMS)
        sentiment = random.choices(SENTIMENTS, weights=SENTIMENT_WEIGHTS, k=1)[0]
        product = random.choice(PRODUCTS)
        product_name = product[1]

        if platform == "tiktok":
            lang = random.choice(["en", "zh", "es"])
        elif platform == "shopee":
            lang = random.choice(["en", "zh", "th", "vi"])
        elif platform == "lazada":
            lang = random.choice(["en", "th", "vi"])
        else:
            lang = random.choice(["en", "es"])

        if lang == "zh":
            author = random.choice(NAMES_ZH)
            if sentiment == "positive":
                content = random.choice(COMMENTS_ZH_POS)
            elif sentiment == "neutral":
                content = random.choice(COMMENTS_ZH_NEU)
            else:
                content = random.choice(COMMENTS_ZH_NEG)
        elif lang == "es":
            author = random.choice(NAMES_ES)
            if sentiment == "positive":
                content = random.choice(COMMENTS_ES_POS)
            elif sentiment == "neutral":
                content = random.choice(COMMENTS_ES_NEU)
            else:
                content = random.choice(COMMENTS_ES_NEG)
        elif lang == "th":
            author = random.choice(NAMES_TH)
            if sentiment == "positive":
                content = random.choice(COMMENTS_TH_POS)
            elif sentiment == "neutral":
                content = random.choice(COMMENTS_TH_NEU)
            else:
                content = random.choice(COMMENTS_TH_NEG)
        elif lang == "vi":
            author = random.choice(NAMES_VI)
            if sentiment == "positive":
                content = random.choice(COMMENTS_VI_POS)
            elif sentiment == "neutral":
                content = random.choice(COMMENTS_VI_NEU)
            else:
                content = random.choice(COMMENTS_VI_NEG)
        else:
            author = random.choice(NAMES_EN)
            if sentiment == "positive":
                content = random.choice(COMMENTS_EN_POS)
            elif sentiment == "neutral":
                content = random.choice(COMMENTS_EN_NEU)
            else:
                content = random.choice(COMMENTS_EN_NEG)

        days_ago = random.randint(0, 30)
        ts = _dt(days_ago, random.randint(0, 23)).isoformat()
        replied = random.random() > 0.4
        reply_draft = None
        if replied:
            if sentiment == "positive":
                reply_draft = f"Thank you so much for your positive feedback on {product_name}! We're thrilled you love it."
            elif sentiment == "negative":
                reply_draft = f"We're sorry to hear about your experience with {product_name}. Please contact our support team so we can resolve this issue."
            else:
                reply_draft = f"Thank you for your inquiry about {product_name}! We'd be happy to help. Please check our product page for more details."

        comments.append({
            "id": f"cmt_{i + 1:04d}",
            "platform": platform,
            "author": author,
            "content": content,
            "language": lang,
            "sentiment": sentiment,
            "timestamp": ts,
            "replied": replied,
            "reply_draft": reply_draft,
        })

    for c in comments:
        vector_store.insert_comment(c)

    print("  🧮 Generating embeddings for comments...")
    texts = [c["content"] for c in comments]
    try:
        embeddings = _safe_get_embeddings_batch(texts)
        for c, emb in zip(comments, embeddings):
            vector_store.store_embedding(c["id"], emb)
        print(f"  ✅ Generated {len(embeddings)} comment embeddings")
    except Exception as e:
        print(f"  ⚠️ Embedding generation failed: {e}")

    return len(comments)


def seed_ad_campaigns():
    print("📊 Seeding ad campaigns (14) + ad groups + metrics...")
    conn = database._get_conn()
    campaign_ids = []
    for c in AD_CAMPAIGNS:
        cid, name, platform, budget, start, end, status = c
        conn.execute(
            "INSERT OR REPLACE INTO ad_campaigns (campaign_id, name, platform, budget, status, start_date, end_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (cid, name, platform, budget, status, start, end, NOW_ISO),
        )
        campaign_ids.append(cid)
    conn.commit()

    ad_group_names = {
        "Electronics": ["Earbuds - Exact Match", "Electronics - Broad Match", "Tech Accessories - Phrase"],
        "Fashion": ["Fashion - Broad Match", "Apparel - Exact Match"],
        "Beauty": ["Beauty - Broad Match", "Skincare - Exact Match", "Beauty Tools - Phrase"],
        "Home": ["Home Goods - Broad Match", "Kitchen - Exact Match"],
        "Sports": ["Fitness - Broad Match", "Sports Gear - Exact Match"],
        "Pet": ["Pet Supplies - Broad Match", "Pet Care - Exact Match"],
    }
    group_count = 0
    for idx, camp in enumerate(AD_CAMPAIGNS):
        cid = campaign_ids[idx]
        camp_name = camp[1]
        matched_categories = []
        for cat_key, groups in ad_group_names.items():
            if cat_key.lower() in camp_name.lower():
                matched_categories = groups
                break
        if not matched_categories:
            matched_categories = ["General - Broad Match", "General - Exact Match"]
        n_groups = random.randint(2, 3)
        selected_groups = matched_categories[:n_groups]
        for g_idx, g_name in enumerate(selected_groups):
            gid = f"grp_{cid}_{g_idx + 1}"
            g_status = "active" if camp[6] == "active" else ("paused" if camp[6] == "paused" else "completed")
            conn.execute(
                "INSERT OR REPLACE INTO ad_groups (group_id, campaign_id, name, status, created_at) VALUES (?, ?, ?, ?, ?)",
                (gid, cid, g_name, g_status, NOW_ISO),
            )
            group_count += 1
    conn.commit()

    metrics_count = 0
    # 保证前 4 个 active 活动在近期产生低 ROAS 指标，触发前端动作卡片 / 预警
    low_roas_campaigns = {campaign_ids[i] for i in range(min(4, len(campaign_ids)))
                          if AD_CAMPAIGNS[i][6] == "active"}
    for idx, camp in enumerate(AD_CAMPAIGNS):
        cid = campaign_ids[idx]
        status = camp[6]
        if status == "completed":
            days_range = 16
        else:
            days_range = 14

        for d in range(days_range):
            date = (NOW_DT - timedelta(days=d)).strftime("%Y-%m-%d")
            base_impressions = random.randint(2000, 15000)
            trend_factor = 1.0 + (days_range - d) * 0.02
            impressions = int(base_impressions * trend_factor)
            clicks = int(impressions * random.uniform(0.015, 0.055))
            spend = round(random.uniform(8, 65), 2)
            # 近期低 ROAS 样本：前 4 个 active 活动最近 5 天强制 ROAS<2.0
            if cid in low_roas_campaigns and d < 5:
                revenue = round(random.uniform(spend * 0.6, spend * 1.5), 2)
            elif status == "active":
                revenue = round(random.uniform(spend * 1.8, spend * 5.5), 2)
            elif status == "paused":
                revenue = round(random.uniform(spend * 0.8, spend * 2.0), 2)
            else:
                revenue = round(random.uniform(spend * 2.0, spend * 6.0), 2)
            conversions = max(1, int(revenue / random.uniform(15, 45)))
            acos = round(spend / revenue * 100, 1) if revenue > 0 else 0
            roas = round(revenue / spend, 2) if spend > 0 else 0
            ctr = round(clicks / impressions * 100, 2) if impressions > 0 else 0

            conn.execute(
                "INSERT INTO ad_metrics (campaign_id, date, impressions, clicks, spend, conversions, revenue, acos, roas, ctr, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (cid, date, impressions, clicks, spend, conversions, revenue, acos, roas, ctr, NOW_ISO),
            )
            metrics_count += 1

    conn.commit()
    return len(AD_CAMPAIGNS), metrics_count, group_count


def seed_inventory():
    print("🏪 Seeding inventory (30)...")
    conn = database._get_conn()
    for item in INVENTORY_DATA:
        pid, name, qty, reorder, warehouse = item
        status = "ok"
        if qty == 0:
            status = "out_of_stock"
        elif qty < reorder:
            status = "low_stock"
        restocked = _dt(random.randint(0, 14)).isoformat()
        conn.execute(
            "INSERT INTO inventory (product_id, product_name, quantity, reorder_point, warehouse, last_restocked, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (pid, name, qty, reorder, warehouse, restocked, status, NOW_ISO),
        )
    conn.commit()
    return len(INVENTORY_DATA)


def seed_customer_service():
    print("🎧 Seeding customer service: 25 sessions + ~125 messages + 15 tickets...")
    conn = database._get_conn()

    sessions = []
    for i in range(25):
        sid = f"cs_{random.randint(1000, 9999)}"
        name = random.choice(NAMES_EN + NAMES_ZH + NAMES_TH + NAMES_VI)
        platform = random.choice(PLATFORMS + ["website"])
        status = random.choices(["active", "pending", "closed"], weights=[0.4, 0.2, 0.4], k=1)[0]
        email = f"{name.lower().replace(' ', '.')}@email.com"
        conn.execute(
            "INSERT OR REPLACE INTO customer_sessions (session_id, customer_name, customer_email, platform, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sid, name, email, platform, status, _dt(random.randint(0, 20)).isoformat(), NOW_ISO),
        )
        sessions.append({"session_id": sid, "status": status})

    user_msgs = [
        "Hi, I have a question about my order",
        "When will my package arrive?",
        "I need to return this item",
        "Is this product still available?",
        "Can you help me track my order?",
        "The product I received is damaged",
        "How do I use this product?",
        "I haven't received my refund yet",
        "Do you ship to my country?",
        "What's the warranty policy?",
        "The Bluetooth earbuds keep disconnecting, can I get a replacement?",
        "I ordered the wrong size for the running shoes, how do I exchange?",
        "My automatic pet feeder stopped working after 2 weeks",
        "The Vitamin C Serum bottle leaked during shipping",
        "Can I get a discount on the Mechanical Keyboard if I buy 3?",
        "The LED strip lights remote doesn't work",
        "I want to cancel my order before it ships",
        "The USB-C Hub doesn't work with my monitor",
        "Is the Crossbody Bag really waterproof? I got my stuff wet",
        "The Aroma Diffuser makes a weird noise, is that normal?",
        "How long does the Electric Toothbrush battery last on a full charge?",
        "My Webcam video is grainy even at 1080p",
        "The Resistance Bands snapped after one week",
        "I received the wrong color Sunglasses",
        "Can I use the Vacuum Sealer for sous vide cooking?",
    ]
    asst_msgs = [
        "Hello! I'd be happy to help you with that. Could you please provide your order number?",
        "Thank you for reaching out. Let me check the status of your order right away.",
        "I understand your concern. Our team is working on resolving this issue.",
        "Great question! Let me provide you with the details you need.",
        "I apologize for the inconvenience. Let me help you resolve this issue.",
        "I've looked into this and can confirm your order is on the way. Tracking shows it's at the local distribution center.",
        "I'm sorry to hear about the defect. I've initiated a replacement order for you at no additional cost.",
        "For returns, please package the item in its original box and use the prepaid label I've sent to your email.",
        "Yes, we do ship internationally! Shipping times vary by region: 10-15 business days for Southeast Asia, 15-25 for Europe.",
        "The warranty covers manufacturing defects for 12 months. I can help you file a claim right now.",
        "I've escalated this to our product team. We'll send you a replacement unit within 3 business days.",
        "For size exchanges, please use our easy exchange portal. I've sent the link to your email.",
        "Let me check the troubleshooting guide for the pet feeder. Have you tried cleaning the food dispenser?",
        "I'm sorry about the leakage. We'll send a replacement and a 15% discount code for the inconvenience.",
        "For bulk orders of 3+, we offer a 10% discount. Let me create a custom order link for you.",
        "The remote issue might be due to battery. Let me send you a replacement remote at no charge.",
        "I've submitted the cancellation request. If it hasn't shipped yet, you'll receive a full refund within 48 hours.",
        "The USB-C Hub supports up to 4K 60Hz. Could you tell me which monitor model you're using so I can check compatibility?",
        "The Crossbody Bag is water-resistant, not fully waterproof. For heavy rain, we recommend our waterproof liner accessory.",
        "A slight humming is normal for ultrasonic diffusers. If it's louder than a whisper, it may be defective - I'll arrange a replacement.",
        "The Electric Toothbrush lasts approximately 2 weeks on a full charge with twice-daily use.",
        "For webcam graininess, try adjusting the exposure in your video app settings. If the issue persists, we'll replace it.",
        "I'm sorry the bands snapped. Our resistance bands have a 6-month warranty - I'll send a replacement set immediately.",
        "I apologize for the color mix-up. We'll send the correct pair right away and you can keep the wrong one.",
        "Yes, the Vacuum Sealer works great for sous vide! Just ensure the bags are rated for the cooking temperature.",
    ]

    msg_count = 0
    for session in sessions:
        n_msgs = random.randint(4, 8)
        for j in range(n_msgs):
            role = "user" if j % 2 == 0 else "assistant"
            content = random.choice(user_msgs if role == "user" else asst_msgs)
            ai_suggested = random.choice(asst_msgs) if role == "user" else ""
            conn.execute(
                "INSERT INTO customer_messages (session_id, role, content, language, ai_suggested_reply, sent, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session["session_id"], role, content, "en", ai_suggested, 1 if role == "assistant" else 0, _dt(random.randint(0, 15), random.randint(0, 12)).isoformat()),
            )
            msg_count += 1
    conn.commit()

    subjects = [
        "Product quality issue", "Shipping delay complaint", "Refund request",
        "Wrong item received", "Missing items in order", "Product not as described",
        "Defective Bluetooth earbuds", "Size exchange - Running Shoes",
        "Pet feeder malfunction", "Leaked Vitamin C Serum",
        "LED strip remote not working", "USB-C Hub compatibility issue",
        "Resistance Bands snapped", "Wrong color Sunglasses",
        "Aroma Diffuser noise complaint",
    ]
    priorities = ["low", "normal", "high", "urgent"]
    ticket_count = 0
    for i in range(15):
        session = random.choice(sessions)
        tid = f"TKT-{random.randint(100000, 999999):06d}"
        priority = random.choices(priorities, weights=[0.1, 0.4, 0.35, 0.15], k=1)[0]
        t_status = random.choices(["open", "in_progress", "resolved"], weights=[0.3, 0.3, 0.4], k=1)[0]
        resolved_at = _dt(random.randint(0, 10)).isoformat() if t_status == "resolved" else None
        conn.execute(
            "INSERT INTO customer_tickets (ticket_id, session_id, subject, priority, status, assigned_to, created_at, resolved_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, session["session_id"], subjects[i], priority, t_status, "ai", _dt(random.randint(0, 20)).isoformat(), resolved_at),
        )
        ticket_count += 1
    conn.commit()

    return 25, msg_count, ticket_count


def seed_content_factory():
    print("🎬 Seeding content factory: 8 topics + 6 scripts + 6 calendar events...")
    conn = database._get_conn()

    topic_ids = []
    for t in CONTENT_TOPICS:
        topic, platform, priority, status = t
        cursor = conn.execute(
            "INSERT INTO content_topics (topic, platform, status, priority, created_at) VALUES (?, ?, ?, ?, ?)",
            (topic, platform, "pending", priority, NOW_ISO),
        )
        tid = cursor.lastrowid
        if status != "pending":
            conn.execute("UPDATE content_topics SET status = ? WHERE id = ?", (status, tid))
        topic_ids.append(tid)
    conn.commit()

    script_ids = []
    for s in CONTENT_SCRIPTS:
        topic_idx, title, content, platform, fmt, status = s
        cursor = conn.execute(
            "INSERT INTO content_scripts (topic_id, title, content, platform, format, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (topic_ids[topic_idx - 1] if topic_idx - 1 < len(topic_ids) else 1, title, content, platform, fmt, "draft", NOW_ISO),
        )
        sid = cursor.lastrowid
        if status != "draft":
            conn.execute("UPDATE content_scripts SET status = ? WHERE id = ?", (status, sid))
        script_ids.append(sid)
    conn.commit()

    for c in CALENDAR_EVENTS:
        script_idx, platform, scheduled, status = c
        conn.execute(
            "INSERT INTO content_calendar (script_id, platform, scheduled_at, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (script_ids[script_idx - 1] if script_idx - 1 < len(script_ids) else 1, platform, scheduled, "scheduled", NOW_ISO),
        )
        if status != "scheduled":
            conn.execute(
                "UPDATE content_calendar SET status = ?, published_at = ? WHERE script_id = ? AND platform = ?",
                (status, scheduled, script_ids[script_idx - 1] if script_idx - 1 < len(script_ids) else 1, platform),
            )
    conn.commit()

    return len(CONTENT_TOPICS), len(CONTENT_SCRIPTS), len(CALENDAR_EVENTS)


def seed_knowledge_base():
    print("📚 Seeding knowledge base (25 docs) with chunks + FTS5 + embeddings...")
    kb_path = os.environ.get("VEC_DB_PATH", "./data/crossagent_vec.db")
    kb_conn = sqlite3.connect(kb_path)
    try:
        import sqlite_vec
        kb_conn.enable_load_extension(True)
        sqlite_vec.load(kb_conn)
        kb_conn.enable_load_extension(False)
    except ImportError:
        pass

    kb_conn.executescript("""
        CREATE TABLE IF NOT EXISTS knowledge_docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT,
            tags TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS knowledge_embeddings (
            id INTEGER PRIMARY KEY,
            doc_id INTEGER,
            embedding BLOB,
            FOREIGN KEY (doc_id) REFERENCES knowledge_docs(id)
        );
        CREATE TABLE IF NOT EXISTS knowledge_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            chunk_text TEXT NOT NULL,
            embedding BLOB,
            token_count INTEGER,
            FOREIGN KEY (doc_id) REFERENCES knowledge_docs(id)
        );
    """)
    try:
        kb_conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(chunk_text)")
    except Exception:
        pass
    kb_conn.commit()

    SEPARATORS = ["\n\n", "\n", "。", ".", "！", "!", "？", "?", "；", ";", " ", ""]
    CHUNK_SIZE = 800

    def split_text(text):
        if len(text) <= CHUNK_SIZE:
            return [text]
        chunks = []
        current = ""
        for sep in SEPARATORS:
            parts = text.split(sep)
            parts = [p for p in parts if p.strip()]
            if not parts:
                continue
            for part in parts:
                candidate = current + sep + part if current else part
                if len(candidate) <= CHUNK_SIZE:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    if len(part) > CHUNK_SIZE:
                        for i in range(0, len(part), CHUNK_SIZE):
                            chunks.append(part[i:i + CHUNK_SIZE])
                        current = ""
                    else:
                        current = part
            if current:
                chunks.append(current)
                current = ""
            if chunks:
                break
        if current:
            chunks.append(current)
        return chunks if chunks else [text]

    all_chunks_text = []
    doc_chunk_map = []

    for doc in KNOWLEDGE_DOCS:
        title, content, category, tags = doc
        cur = kb_conn.cursor()
        cur.execute(
            "INSERT INTO knowledge_docs (title, content, category, tags) VALUES (?, ?, ?, ?)",
            (title, content, category, json.dumps(tags)),
        )
        doc_id = cur.lastrowid

        chunks = split_text(content)
        for idx, chunk_text in enumerate(chunks):
            all_chunks_text.append(chunk_text)
            doc_chunk_map.append((doc_id, idx, chunk_text))

    print(f"  🧮 Generating embeddings for {len(all_chunks_text)} chunks...")
    try:
        chunk_embeddings = _safe_get_embeddings_batch(all_chunks_text)
    except Exception as e:
        print(f"  ⚠️ Embedding generation failed: {e}, using zero vectors")
        dim = get_embedding_dim()
        chunk_embeddings = [[0.0] * dim for _ in all_chunks_text]

    doc_embeddings = {}
    for (doc_id, chunk_idx, chunk_text), chunk_emb in zip(doc_chunk_map, chunk_embeddings):
        chunk_emb_bytes = struct.pack(f"{len(chunk_emb)}f", *chunk_emb)
        token_count = max(1, len(chunk_text) // 2)
        cur = kb_conn.cursor()
        cur.execute(
            "INSERT INTO knowledge_chunks (doc_id, chunk_index, chunk_text, embedding, token_count) VALUES (?, ?, ?, ?, ?)",
            (doc_id, chunk_idx, chunk_text, chunk_emb_bytes, token_count),
        )
        chunk_id = cur.lastrowid
        try:
            kb_conn.execute(
                "INSERT INTO knowledge_chunks_fts (rowid, chunk_text) VALUES (?, ?)",
                (chunk_id, chunk_text),
            )
        except Exception:
            pass

        if doc_id not in doc_embeddings:
            doc_embeddings[doc_id] = chunk_emb

    for doc_id, emb in doc_embeddings.items():
        emb_bytes = struct.pack(f"{len(emb)}f", *emb)
        kb_conn.execute(
            "INSERT INTO knowledge_embeddings (id, doc_id, embedding) VALUES (?, ?, ?)",
            (doc_id, doc_id, emb_bytes),
        )

    kb_conn.commit()
    kb_conn.close()
    return len(KNOWLEDGE_DOCS), len(all_chunks_text)


def seed_attribution():
    print("📈 Seeding attribution: 200 touchpoints + 50 conversions + 7 model results...")
    conn = database._get_conn()

    user_ids = [f"u_{_uid()}" for _ in range(50)]
    product_ids = [p[0] for p in PRODUCTS]

    touchpoints = []
    for i in range(200):
        uid = random.choice(user_ids)
        channel = random.choice(ATTRIBUTION_CHANNELS)
        camp_id = random.choice([c[0] for c in AD_CAMPAIGNS]) if channel == "ad_click" else None
        tp_type = channel
        ts = _dt(random.randint(0, 29), random.randint(0, 23)).isoformat()
        cost = round(random.uniform(0.5, 15.0), 2) if channel in ("ad_click", "content_view") else 0
        metadata = json.dumps({"source": random.choice(PLATFORMS), "product_id": random.choice(product_ids)})
        tp_id = f"tp_{_uid()}"
        conn.execute(
            "INSERT OR REPLACE INTO touchpoints (id, user_id, touchpoint_type, channel, campaign_id, timestamp, cost, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tp_id, uid, tp_type, channel, camp_id, ts, cost, metadata),
        )
        touchpoints.append({"user_id": uid, "channel": channel, "cost": cost})
    conn.commit()

    conversions = []
    for i in range(50):
        uid = random.choice(user_ids)
        conv_type = random.choice(["purchase", "signup", "add_to_cart"])
        value = round(random.uniform(10, 200), 2)
        ts = _dt(random.randint(0, 29), random.randint(0, 23)).isoformat()
        pid = random.choice(product_ids)
        metadata = json.dumps({"source": random.choice(PLATFORMS)})
        conv_id = f"conv_{_uid()}"
        conn.execute(
            "INSERT OR REPLACE INTO conversion_events (id, user_id, conversion_type, value, timestamp, product_id, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (conv_id, uid, conv_type, value, ts, pid, metadata),
        )
        conversions.append({"user_id": uid, "value": value})
    conn.commit()

    channel_stats = {}
    for ch in ATTRIBUTION_CHANNELS:
        ch_touches = [t for t in touchpoints if t["channel"] == ch]
        ch_cost = sum(t["cost"] for t in ch_touches)
        channel_stats[ch] = {"touches": len(ch_touches), "cost": ch_cost}

    total_convs = len(conversions)
    total_revenue = sum(c["value"] for c in conversions)

    model_weights = {
        "first_touch": {"ad_click": 0.35, "comment_view": 0.10, "content_view": 0.20, "search": 0.25, "direct": 0.10},
        "last_touch": {"ad_click": 0.25, "comment_view": 0.15, "content_view": 0.15, "search": 0.20, "direct": 0.25},
        "linear": {"ad_click": 0.20, "comment_view": 0.20, "content_view": 0.20, "search": 0.20, "direct": 0.20},
        "time_decay": {"ad_click": 0.28, "comment_view": 0.12, "content_view": 0.22, "search": 0.25, "direct": 0.13},
        "position_based": {"ad_click": 0.30, "comment_view": 0.10, "content_view": 0.15, "search": 0.30, "direct": 0.15},
        "shapley": {"ad_click": 0.22, "comment_view": 0.18, "content_view": 0.20, "search": 0.22, "direct": 0.18},
        "markov_chain": {"ad_click": 0.26, "comment_view": 0.14, "content_view": 0.21, "search": 0.24, "direct": 0.15},
    }

    for model_type, weights in model_weights.items():
        for channel, weight in weights.items():
            attr_convs = int(total_convs * weight)
            attr_revenue = round(total_revenue * weight, 2)
            res_id = f"attr_{_uid()}"
            conn.execute(
                "INSERT OR REPLACE INTO attribution_results (id, model_type, channel, attributed_conversions, attributed_revenue, attribution_weight, calculated_at, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (res_id, model_type, channel, attr_convs, attr_revenue, weight, NOW_ISO, json.dumps({"model": model_type})),
            )
    conn.commit()

    return 200, 50, len(model_weights) * len(ATTRIBUTION_CHANNELS)


def seed_orders():
    print("🛒 Seeding orders (100)...")
    conn = database._get_conn()
    statuses = ["pending", "processing", "shipped", "delivered", "cancelled"]
    status_weights = [0.10, 0.15, 0.25, 0.40, 0.10]
    addresses_us = [
        lambda: f"{random.randint(100, 9999)} {random.choice(['Main', 'Oak', 'Elm', 'Pine', 'Maple', 'Cedar'])} St, {random.choice(['New York, NY', 'Los Angeles, CA', 'Chicago, IL', 'Houston, TX', 'Seattle, WA', 'Miami, FL'])}",
    ]
    addresses_intl = [
        lambda: f"{random.randint(1, 999)} {random.choice(['Sukhumvit', 'Silom', 'Rama', 'Ploenchit'])} Rd, Bangkok, Thailand",
        lambda: f"{random.randint(1, 999)} {random.choice(['Nguyen Hue', 'Le Loi', 'Dong Khoi', 'Hai Ba Trung'])} St, {random.choice(['Ho Chi Minh City', 'Hanoi'])}, Vietnam",
        lambda: f"{random.randint(1, 999)} {random.choice(['Orchard', 'Tampines', 'Jurong', 'Bukit'])} {random.choice(['Road', 'Avenue', 'Street'])}, Singapore",
        lambda: f"Room {random.randint(100, 9999)}, {random.choice(['Futian', 'Nanshan', 'Luohu', 'Baoan'])} District, Shenzhen, China",
        lambda: f"{random.randint(1, 99)} {random.choice(['Baker', 'Oxford', 'Regent', 'Kings'])} {random.choice(['Street', 'Road', 'Lane'])}, London, UK",
    ]
    carriers = [
        lambda: f"1Z{random.randint(100000000, 999999999)}",
        lambda: f"DHL{random.randint(1000000000, 9999999999)}",
        lambda: f"FX{random.randint(100000000, 999999999)}",
        lambda: f"SF{random.randint(1000000000, 9999999999)}",
        lambda: f"NV{random.randint(100000000, 999999999)}",
    ]
    count = 0
    for i in range(100):
        oid = f"ORD-{random.randint(100000, 999999)}"
        cid = f"cust_{_uid()}"
        product = random.choice(PRODUCTS)
        platform = random.choice(PLATFORMS)
        qty = random.randint(1, 5)
        total = round(product[3] * qty * random.uniform(0.9, 1.1), 2)
        status = random.choices(statuses, weights=status_weights, k=1)[0]
        if platform == "amazon":
            currency = "USD"
        elif platform == "shopee":
            currency = random.choice(["USD", "SGD", "THB", "VND"])
        elif platform == "lazada":
            currency = random.choice(["USD", "THB", "VND", "MYR"])
        else:
            currency = random.choice(["USD", "SGD"])
        if status in ("shipped", "delivered"):
            tracking = random.choice(carriers)()
        else:
            tracking = None
        if platform == "amazon":
            addr = addresses_us[0]()
        elif random.random() < 0.6:
            addr = addresses_us[0]()
        else:
            addr = random.choice(addresses_intl)()
        days_ago = random.choices(range(31), weights=[max(1, 31 - d) for d in range(31)], k=1)[0]
        order_date = _dt(days_ago).strftime("%Y-%m-%d")
        conn.execute(
            "INSERT OR REPLACE INTO orders (order_id, customer_id, product_id, product_name, platform, quantity, total_amount, currency, status, shipping_address, tracking_number, order_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (oid, cid, product[0], product[1], platform, qty, total, currency, status, addr, tracking, order_date, NOW_ISO),
        )
        count += 1
    conn.commit()
    return count


def seed_suppliers():
    print("🏭 Seeding suppliers (8)...")
    conn = database._get_conn()
    for s in SUPPLIERS:
        sid, name, contact, email, rating, lead = s
        conn.execute(
            "INSERT OR REPLACE INTO suppliers (supplier_id, name, contact, email, rating, lead_time_days, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sid, name, contact, email, rating, lead, NOW_ISO),
        )
    conn.commit()
    return len(SUPPLIERS)


def seed_purchase_orders():
    print("📋 Seeding purchase orders (10)...")
    conn = database._get_conn()
    for po in PURCHASE_ORDERS:
        oid, pid, name, qty, supplier, unit_cost, status = po
        total_cost = round(qty * unit_cost, 2)
        expected = (NOW_DT + timedelta(days=random.randint(5, 21))).strftime("%Y-%m-%d")
        conn.execute(
            "INSERT OR REPLACE INTO purchase_orders (order_id, product_id, product_name, quantity, supplier, unit_cost, total_cost, status, expected_delivery, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (oid, pid, name, qty, supplier, unit_cost, total_cost, status, expected, NOW_ISO),
        )
    conn.commit()
    return len(PURCHASE_ORDERS)


def seed_sales_forecasts():
    print("🔮 Seeding sales forecasts (30)...")
    conn = database._get_conn()
    for p in PRODUCTS:
        for offset_day in range(1):
            fdate = (NOW_DT + timedelta(days=7 + offset_day * 7)).strftime("%Y-%m-%d")
            predicted = random.randint(20, 300)
            confidence = round(random.uniform(0.6, 0.95), 2)
            conn.execute(
                "INSERT INTO sales_forecast (product_id, forecast_date, predicted_sales, confidence, created_at) VALUES (?, ?, ?, ?, ?)",
                (p[0], fdate, predicted, confidence, NOW_ISO),
            )
    conn.commit()
    return len(PRODUCTS)


def seed_competitor_analysis():
    print("🔍 Seeding competitor analysis (10)...")
    conn = database._get_conn()
    competitors = ["CompetitorA", "CompetitorB", "CompetitorC", "GlobalBrand", "ValueShop"]
    count = 0
    for p in random.sample(PRODUCTS, 10):
        comp = random.choice(competitors)
        comp_price = round(p[3] * random.uniform(0.7, 1.3), 2)
        comp_rating = round(random.uniform(3.0, 5.0), 1)
        comp_reviews = random.randint(50, 5000)
        conn.execute(
            "INSERT INTO competitor_analysis (product_id, competitor_name, competitor_price, competitor_rating, competitor_reviews, analysis_date) VALUES (?, ?, ?, ?, ?, ?)",
            (p[0], comp, comp_price, comp_rating, comp_reviews, NOW_ISO),
        )
        count += 1
    conn.commit()
    return count


def seed_trend_data():
    print("📉 Seeding trend data (30)...")
    conn = database._get_conn()
    keywords = [
        ("wireless earbuds", "amazon"), ("portable charger", "amazon"),
        ("ring light", "shopee"), ("water bottle", "amazon"),
        ("yoga mat", "shopee"), ("bluetooth speaker", "amazon"),
        ("phone stand", "lazada"), ("desk organizer", "amazon"),
        ("hair dryer", "lazada"), ("running shoes", "shopee"),
        ("smart watch", "tiktok"), ("portable blender", "tiktok"),
        ("wireless mouse", "amazon"), ("makeup brush", "shopee"),
        ("laptop stand", "lazada"),
        ("usb-c hub", "amazon"), ("mechanical keyboard", "amazon"),
        ("webcam 1080p", "amazon"), ("aroma diffuser", "shopee"),
        ("vacuum sealer", "amazon"), ("led strip lights", "lazada"),
        ("crossbody bag", "shopee"), ("sunglasses polarized", "tiktok"),
        ("compression socks", "amazon"), ("resistance bands", "shopee"),
        ("jump rope digital", "tiktok"), ("vitamin c serum", "shopee"),
        ("electric toothbrush", "lazada"), ("automatic pet feeder", "amazon"),
        ("dog chew toys", "shopee"),
    ]
    for kw, platform in keywords:
        volume = random.randint(1000, 50000)
        direction = random.choice(["up", "down", "stable"])
        conn.execute(
            "INSERT INTO trend_data (keyword, platform, search_volume, trend_direction, recorded_at) VALUES (?, ?, ?, ?, ?)",
            (kw, platform, volume, direction, NOW_ISO),
        )
    conn.commit()
    return len(keywords)


def seed_profit_calculations():
    print("💰 Seeding profit calculations (10)...")
    conn = database._get_conn()
    count = 0
    for p in random.sample(PRODUCTS, 10):
        revenue = round(p[3] * random.randint(50, 500), 2)
        cost = round(p[4] * random.randint(50, 500), 2)
        platform_fee = round(revenue * random.uniform(0.08, 0.15), 2)
        shipping = round(random.uniform(50, 500), 2)
        net = round(revenue - cost - platform_fee - shipping, 2)
        margin = round(net / revenue * 100, 2) if revenue > 0 else 0
        conn.execute(
            "INSERT INTO profit_calculations (product_id, revenue, cost, platform_fee, shipping_cost, net_profit, profit_margin, calculated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (p[0], revenue, cost, platform_fee, shipping, net, margin, NOW_ISO),
        )
        count += 1
    conn.commit()
    return count


def seed_agent_logs():
    print("🤖 Seeding agent logs (20)...")
    agent_ids = ["cs", "content", "selection", "ads", "inventory", "attribution"]
    actions = ["analyze_comment", "generate_reply", "send_reply", "update_sentiment", "classify_intent", "optimize_bid", "check_stock"]
    statuses = ["success", "failed", "pending"]
    count = 0
    for i in range(20):
        agent = random.choice(agent_ids)
        action = random.choice(actions)
        status = random.choices(statuses, weights=[0.80, 0.12, 0.08], k=1)[0]
        detail = f"Processed by {agent} agent at {_dt(random.randint(0, 14)).isoformat()}"
        vector_store.log_agent_action(agent, action, status, detail)
        count += 1
    return count


def seed_chat_memory():
    print("💭 Seeding chat memory (40)...")
    sessions = [f"chat_{_uid()}" for _ in range(8)]
    roles = ["user", "assistant"]
    user_msgs = [
        "What's the best selling product this month?",
        "Show me the ad performance for last week",
        "How's our inventory looking?",
        "Generate a content plan for next week",
        "What are the trending keywords on Shopee?",
        "Analyze our competitor pricing",
        "What's our profit margin on electronics?",
        "Any negative reviews I should handle?",
        "How is the Vitamin C Serum performing on Shopee?",
        "What's the ROAS on the TikTok Viral campaign?",
        "Which products need restocking urgently?",
        "Compare our Aroma Diffuser pricing with competitors",
        "What's the conversion rate for the Mechanical Keyboard?",
        "Show me the top 5 products by revenue this quarter",
        "How many orders came from Lazada this week?",
        "What's the average order value across platforms?",
        "Which ad campaign has the best ACOS?",
        "Are there any trending products we should add to our catalog?",
        "What's the return rate for the Bluetooth Earbuds Pro?",
        "How does our Pet Feeder listing compare to the top seller?",
    ]
    asst_msgs = [
        "Based on the data, the Smart Watch Fitness Tracker is our top seller this month with 2,800 units sold.",
        "Last week's ad performance: Total spend $1,245, Revenue $4,890, ROAS 3.92x, ACOS 25.5%.",
        "Inventory status: 3 items are below reorder point - Water Bottle, Portable Blender, and Makeup Brush Set.",
        "I've prepared a content plan with 5 topics for next week, focusing on summer trends and product launches.",
        "Top trending keywords on Shopee: 'portable blender' (+45%), 'yoga mat' (+22%), 'ring light' (+18%).",
        "Competitor pricing analysis shows our prices are 5-15% below market average for electronics.",
        "Average profit margin on electronics: 72.8%. Best margin: Phone Stand at 76.7%.",
        "There are 8 negative reviews pending response. Top issues: sizing problems and shipping delays.",
        "Vitamin C Serum is performing well on Shopee with 3,500 reviews and a 4.8 rating. Sales trend is up 22% this month.",
        "The TikTok Viral campaign ROAS is 4.2x with $350 spend generating $1,470 in revenue. Top performing product: Sunglasses Polarized UV400.",
        "Urgent restock needed: Vitamin C Serum (4 units left, reorder point 20), Dog Chew Toys Pack (0 units, out of stock), Webcam 1080p (0 units, out of stock).",
        "Aroma Diffuser 300ml: Our price $19.99 vs competitor avg $22.50. We're 11% below market. Rating: 4.5 vs market avg 4.2.",
        "Mechanical Keyboard RGB conversion rate: 3.8% (industry avg 2.5%). 1,400 reviews, 4.6 rating. Strong performer.",
        "Top 5 by revenue this quarter: 1) Smart Watch Fitness Tracker ($139,972), 2) Mechanical Keyboard RGB ($83,986), 3) Hair Dryer Professional ($50,589), 4) Automatic Pet Feeder ($24,934), 5) Bluetooth Speaker Waterproof ($25,913).",
        "Lazada orders this week: 47 orders, up 12% from last week. Top product: LED Strip Lights 10m.",
        "Average order value: Amazon $42.30, Shopee $21.50, TikTok Shop $35.80, Lazada $28.90. Overall AOV: $32.13.",
        "Best ACOS campaign: Summer Sale - Electronics at 18.2%. Worst: Clearance - Home Goods at 42.5% (currently paused).",
        "Trending products to consider: Portable Neck Fan (search volume +180%), Smart Water Bottle (+95%), Pet Water Fountain (+120%).",
        "Bluetooth Earbuds Pro return rate: 3.2% (below 5% threshold). Main return reason: fit issues (45%), connectivity (30%).",
        "Pet Feeder listing vs top seller: Our price $38.99 vs $34.99 (competitor). Our rating 4.3 vs 4.6. We have 640 reviews vs 8,200. Opportunity: improve listing photos and add video.",
    ]
    count = 0
    for i in range(40):
        session = random.choice(sessions)
        role = roles[i % 2]
        content = random.choice(user_msgs if role == "user" else asst_msgs)
        vector_store.save_chat_message(session, role, content)
        count += 1
    return count


def seed_approval_requests():
    print("✅ Seeding approval requests (5)...")
    conn = database._get_conn()
    requests = [
        ("ads", "budget_increase", "Increase ad budget for Summer Sale campaign by $200", "medium", "pending"),
        ("inventory", "reorder", "Auto-reorder 200 units of Water Bottle from HomeGoods Ltd.", "low", "approved"),
        ("cs", "refund_approve", "Approve refund of $45.99 for damaged Hair Dryer", "high", "approved"),
        ("content", "publish", "Publish TikTok video '5 Summer Outfits Under $50'", "low", "pending"),
        ("ads", "pause_campaign", "Pause 'Clearance - Home Goods' campaign due to low ROAS", "medium", "rejected"),
    ]
    for r in requests:
        agent, action_type, desc, risk, status = r
        rid = f"apr_{_uid()}"
        created = _ts(random.randint(0, 10))
        resolved = created + random.randint(3600, 86400) if status != "pending" else 0
        resolved_by = "admin" if status != "pending" else None
        note = f"{'Auto-approved' if status == 'approved' else 'Rejected due to policy' if status == 'rejected' else ''}" if status != "pending" else None
        conn.execute(
            "INSERT OR REPLACE INTO approval_requests (id, agent, action_type, description, params_json, risk_level, status, created_at, resolved_at, resolved_by, resolution_note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, agent, action_type, desc, "{}", risk, status, created, resolved, resolved_by, note),
        )
    conn.commit()
    return len(requests)


def seed_workflow_executions():
    print("⚙️ Seeding workflow executions (5)...")
    conn = database._get_conn()
    workflows = [
        ("Daily Report Generation", "Generate daily sales and performance report", "schedule", "completed",
         [{"name": "collect_data", "status": "completed"}, {"name": "analyze", "status": "completed"}, {"name": "generate_report", "status": "completed"}],
         {"report_type": "daily"}),
        ("Inventory Reorder Check", "Check inventory levels and create reorder requests", "schedule", "completed",
         [{"name": "check_levels", "status": "completed"}, {"name": "create_orders", "status": "completed"}],
         {"threshold": "reorder_point"}),
        ("Comment Sentiment Analysis", "Analyze new comments for sentiment and generate replies", "webhook", "running",
         [{"name": "fetch_comments", "status": "completed"}, {"name": "analyze_sentiment", "status": "running"}, {"name": "generate_replies", "status": "pending"}],
         {"platform": "all"}),
        ("Ad Optimization Cycle", "Optimize ad bids and budgets based on performance", "schedule", "failed",
         [{"name": "fetch_metrics", "status": "completed"}, {"name": "optimize", "status": "failed"}],
         {"optimization_type": "roas"}),
        ("Competitor Price Monitor", "Monitor competitor pricing and alert on changes", "schedule", "pending",
         [{"name": "fetch_prices", "status": "pending"}, {"name": "compare", "status": "pending"}, {"name": "alert", "status": "pending"}],
         {"threshold_pct": 10}),
    ]
    for w in workflows:
        name, desc, trigger, status, steps, ctx = w
        wid = f"wf_{_uid()}"
        created = _ts(random.randint(0, 7))
        started = created + 60 if status != "pending" else 0
        completed = started + random.randint(300, 3600) if status in ("completed", "failed") else 0
        error = "Optimization algorithm failed: insufficient data points" if status == "failed" else ""
        conn.execute(
            "INSERT OR REPLACE INTO workflow_executions (id, name, description, trigger, status, steps_json, context_json, error, created_at, started_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (wid, name, desc, trigger, status, json.dumps(steps), json.dumps(ctx), error, created, started, completed),
        )
    conn.commit()
    return len(workflows)


def seed_event_history():
    print("📜 Seeding event history (10)...")
    conn = database._get_conn()
    events = [
        ("low_stock_alert", "inventory", {"product_id": "prod_j1k2l3", "quantity": 8, "reorder_point": 25}),
        ("negative_review", "comments", {"comment_id": "cmt_0005", "sentiment": "negative", "platform": "amazon"}),
        ("ad_performance_alert", "ads", {"campaign_id": "camp_home_clear", "roas": 1.2, "threshold": 2.0}),
        ("order_shipped", "orders", {"order_id": "ORD-123456", "tracking": "1Z987654321"}),
        ("price_change", "competitor", {"competitor": "CompetitorA", "product": "earbuds", "old_price": 32.99, "new_price": 27.99}),
        ("daily_report_ready", "system", {"report_date": "2026-05-16", "total_revenue": 12580.50}),
        ("knowledge_base_updated", "knowledge", {"docs_added": 3, "category": "shipping"}),
        ("campaign_completed", "ads", {"campaign_id": "camp_shopee_flash", "final_roas": 4.2}),
        ("refund_processed", "orders", {"order_id": "ORD-789012", "amount": 45.99, "reason": "defective"}),
        ("new_trend_detected", "trends", {"keyword": "portable blender", "volume_change": "+45%"}),
    ]
    for e in events:
        event_type, source, data = e
        event_id = f"evt_{_uid()}"
        conn.execute(
            "INSERT INTO event_history (event_type, source, data_json, event_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (event_type, source, json.dumps(data), event_id, _ts(random.randint(0, 20))),
        )
    conn.commit()
    return len(events)


def seed_ab_testing():
    print("🧪 Seeding A/B testing: 3 experiments + variants + events...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS ab_experiments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, description TEXT DEFAULT '',
            test_type TEXT NOT NULL, status TEXT DEFAULT 'draft',
            traffic_split TEXT DEFAULT '{"control": 50, "treatment": 50}',
            start_at REAL, end_at REAL, winning_variant TEXT,
            confidence REAL DEFAULT 0, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ab_variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            experiment_id INTEGER NOT NULL, variant_name TEXT NOT NULL,
            variant_type TEXT DEFAULT 'control', content TEXT NOT NULL,
            metadata TEXT DEFAULT '{}', impressions INTEGER DEFAULT 0,
            clicks INTEGER DEFAULT 0, conversions INTEGER DEFAULT 0,
            revenue REAL DEFAULT 0, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ab_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            experiment_id INTEGER NOT NULL, variant_id INTEGER NOT NULL,
            event_type TEXT NOT NULL, event_data TEXT DEFAULT '{}',
            created_at REAL NOT NULL
        );
    """)
    conn.commit()

    experiments = [
        ("Earbuds Listing Title Test", "listing_title", "Test different title formats for Bluetooth Earbuds", "running",
         {"control": 50, "treatment": 50}),
        ("Ad Copy Summer Sale", "ad_copy", "Compare emotional vs. factual ad copy for summer sale", "completed",
         {"control": 50, "treatment": 50}),
        ("Hook Style Test", "hook", "Test question vs. statement hooks for TikTok", "paused",
         {"control": 50, "treatment": 50}),
    ]

    variant_data = [
        [("Control: Wireless Bluetooth Earbuds Pro", "control", 1200, 85, 32, 958.40),
         ("Treatment: Pro Earbuds - Crystal Clear Sound | 40h Battery", "treatment", 1180, 102, 41, 1229.59)],
        [("Control: Summer Sale - Up to 50% Off Electronics", "control", 5000, 320, 85, 2545.00),
         ("Treatment: Don't Miss Out! Summer Electronics Deals Ending Soon", "treatment", 4950, 380, 102, 3058.50)],
        [("Control: Looking for the perfect earbuds?", "control", 800, 48, 12, 359.88),
         ("Treatment: These earbuds changed my morning routine", "treatment", 790, 55, 15, 449.85)],
    ]

    total_exps = 0
    total_vars = 0
    total_events = 0

    for idx, (name, test_type, desc, status, split) in enumerate(experiments):
        now_t = _ts(random.randint(5, 15))
        start_at = now_t
        end_at = now_t + 86400 * 14 if status in ("completed", "paused") else None
        winning = "treatment" if status == "completed" else None
        confidence = 0.96 if status == "completed" else 0

        cursor = conn.execute(
            "INSERT INTO ab_experiments (name, description, test_type, status, traffic_split, start_at, end_at, winning_variant, confidence, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, desc, test_type, status, json.dumps(split), start_at, end_at, winning, confidence, now_t),
        )
        exp_id = cursor.lastrowid
        total_exps += 1

        for v_content, v_type, impressions, clicks, conversions, revenue in variant_data[idx]:
            cursor = conn.execute(
                "INSERT INTO ab_variants (experiment_id, variant_name, variant_type, content, metadata, impressions, clicks, conversions, revenue, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (exp_id, v_type, v_type, v_content, "{}", impressions, clicks, conversions, revenue, now_t),
            )
            var_id = cursor.lastrowid
            total_vars += 1

            for _ in range(random.randint(5, 15)):
                event_type = random.choice(["impression", "click", "conversion", "revenue"])
                event_data = json.dumps({"source": random.choice(PLATFORMS)})
                conn.execute(
                    "INSERT INTO ab_events (experiment_id, variant_id, event_type, event_data, created_at) VALUES (?, ?, ?, ?, ?)",
                    (exp_id, var_id, event_type, event_data, _ts(random.randint(0, 10), random.randint(0, 23))),
                )
                total_events += 1

    conn.commit()
    return total_exps, total_vars, total_events


def seed_quality_evaluations():
    print("⭐ Seeding quality evaluations (10) + feedback (5)...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS quality_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL, user_id TEXT,
            intent TEXT, agent_name TEXT,
            query TEXT, response TEXT,
            auto_score REAL, auto_score_dimensions TEXT DEFAULT '{}',
            user_rating INTEGER, user_feedback TEXT,
            hallucination_flags TEXT DEFAULT '[]',
            response_time_ms INTEGER, token_count INTEGER,
            model_name TEXT, created_at REAL NOT NULL
        );
    """)
    conn.commit()

    agents = ["cs", "content", "ads", "inventory", "selection"]
    intents = ["product_query", "order_status", "refund_request", "ad_optimization", "inventory_check"]
    queries = [
        "What's the return policy for electronics?",
        "When will my order ORD-123456 arrive?",
        "I want a refund for my damaged product",
        "How can I improve my ad ROAS?",
        "Do we need to reorder the Water Bottle?",
        "What are the trending products on Shopee?",
        "Can you generate a reply for this negative review?",
        "What's the profit margin on the Smart Watch?",
        "Help me create a content calendar for next week",
        "Analyze competitor pricing for earbuds",
    ]
    responses = [
        "Our return policy for electronics allows returns within 30 days of delivery. Items must be in original packaging.",
        "Your order ORD-123456 was shipped on May 14 and is currently in transit. Expected delivery: May 19-21.",
        "I've initiated the refund process for your damaged product. You'll receive the refund within 5-7 business days.",
        "To improve ROAS, consider: 1) Refine keyword targeting, 2) Pause underperforming ad groups, 3) Increase bids on high-converting keywords.",
        "Yes, the Water Bottle inventory is at 8 units, below the reorder point of 25. I recommend ordering 200 units from HomeGoods Ltd.",
        "Top trending products on Shopee this week: Portable Blender (+45%), Yoga Mat (+22%), Ring Light (+18%).",
        "I've drafted a professional reply addressing the customer's concern about sizing. The reply includes an offer for free exchange.",
        "The Smart Watch has a profit margin of 70.0%, with revenue of $49.99 and cost of $15.00 per unit.",
        "I've created a content calendar with 5 topics for next week, including 2 TikTok videos and 3 Instagram posts.",
        "Competitor pricing analysis: CompetitorA sells similar earbuds at $27.99 (7% below our price), CompetitorB at $34.99 (17% above).",
    ]

    eval_ids = []
    count = 0
    for i in range(10):
        sid = f"eval_session_{_uid()}"
        uid = f"u_{_uid()}"
        intent = intents[i % len(intents)]
        agent = agents[i % len(agents)]
        dims = {
            "relevance": random.randint(3, 5),
            "completeness": random.randint(3, 5),
            "accuracy": random.randint(3, 5),
            "clarity": random.randint(3, 5),
        }
        auto_score = round(sum(dims.values()) / len(dims), 2)
        resp_time = random.randint(200, 3000)
        tokens = random.randint(50, 500)
        model = "text2vec-base-chinese"

        cursor = conn.execute(
            "INSERT INTO quality_evaluations (session_id, user_id, intent, agent_name, query, response, auto_score, auto_score_dimensions, hallucination_flags, response_time_ms, token_count, model_name, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, uid, intent, agent, queries[i], responses[i], auto_score, json.dumps(dims), "[]", resp_time, tokens, model, _ts(random.randint(0, 14))),
        )
        eval_ids.append(cursor.lastrowid)
        count += 1
    conn.commit()

    feedback_count = 0
    for eid in eval_ids[:5]:
        rating = random.randint(3, 5)
        feedback = random.choice([
            "Very helpful response, covered all my questions.",
            "Good answer but could be more specific about pricing.",
            "Quick and accurate, exactly what I needed.",
            "The response was clear but missing some details about shipping.",
            "Excellent analysis, saved me a lot of time.",
        ])
        conn.execute(
            "UPDATE quality_evaluations SET user_rating = ?, user_feedback = ? WHERE id = ?",
            (rating, feedback, eid),
        )
        feedback_count += 1
    conn.commit()

    return count, feedback_count


def seed_audit_logs():
    print("🔐 Seeding audit logs (20) with HMAC signatures...")
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT DEFAULT 'default',
            user_id TEXT, action TEXT NOT NULL,
            resource_type TEXT NOT NULL, resource_id TEXT,
            old_value TEXT, new_value TEXT,
            metadata TEXT DEFAULT '{}', ip_address TEXT,
            user_agent TEXT, severity TEXT DEFAULT 'info',
            category TEXT DEFAULT 'general',
            timestamp REAL NOT NULL, signature TEXT
        )
    """)
    conn.commit()

    actions_resources = [
        ("update", "product", "prod_a1b2c3", "financial", "info"),
        ("approve", "order", "ORD-123456", "financial", "info"),
        ("config_change", "platform", "plat_amazon", "config", "warning"),
        ("delete", "product", "prod_old01", "data", "critical"),
        ("export", "orders", None, "data", "info"),
        ("login", "user", "admin_001", "access", "info"),
        ("refund_approve", "order", "ORD-789012", "financial", "warning"),
        ("price_change", "product", "prod_e5f6g7", "financial", "info"),
        ("ad_budget_change", "campaign", "camp_elec_summer", "config", "info"),
        ("knowledge_update", "knowledge_doc", "doc_15", "data", "info"),
        ("create", "product", "prod_new01", "data", "info"),
        ("listing_update", "product", "prod_g7h8i9", "config", "info"),
        ("order_status_change", "order", "ORD-456789", "financial", "info"),
        ("update", "campaign", "camp_tiktok_viral", "config", "warning"),
        ("reject", "approval", "apr_abc123", "compliance", "info"),
        ("export", "inventory", None, "data", "info"),
        ("login", "user", "viewer_002", "access", "info"),
        ("config_change", "notification", "channel_email", "config", "info"),
        ("delete", "knowledge_doc", "doc_old01", "data", "warning"),
        ("refund_approve", "order", "ORD-111222", "financial", "critical"),
    ]

    users = ["admin_001", "manager_002", "operator_003", "viewer_002"]
    count = 0
    for action, res_type, res_id, category, severity in actions_resources:
        uid = random.choice(users)
        ts = _ts(random.randint(0, 20), random.randint(0, 23))
        sig = _generate_signature(action, res_type, res_id, ts)
        old_val = json.dumps({"status": "pending"}) if action in ("update", "order_status_change") else None
        new_val = json.dumps({"status": "approved"}) if action in ("update", "order_status_change") else None
        meta = json.dumps({"ip": f"192.168.1.{random.randint(1, 254)}", "browser": "Chrome/120"})
        ip_addr = f"10.0.{random.randint(1, 5)}.{random.randint(1, 254)}"
        ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"

        conn.execute(
            "INSERT INTO audit_logs (tenant_id, user_id, action, resource_type, resource_id, old_value, new_value, metadata, ip_address, user_agent, severity, category, timestamp, signature) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("default", uid, action, res_type, res_id, old_val, new_val, meta, ip_addr, ua, severity, category, ts, sig),
        )
        count += 1
    conn.commit()
    return count


def seed_social_media():
    print("📱 Seeding social media: 4 accounts + 8 posts + metrics...")
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS social_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL, account_name TEXT NOT NULL,
            account_id TEXT, access_token TEXT,
            refresh_token TEXT, token_expires_at REAL DEFAULT 0,
            config TEXT DEFAULT '{}', enabled INTEGER DEFAULT 1,
            last_published_at REAL DEFAULT 0, created_at REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS published_content (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL, content_type TEXT NOT NULL,
            title TEXT, body TEXT, media_urls TEXT DEFAULT '[]',
            hashtags TEXT DEFAULT '[]', platform_post_id TEXT,
            platform_url TEXT, status TEXT DEFAULT 'draft',
            scheduled_at REAL, published_at REAL,
            metrics TEXT DEFAULT '{}', created_at REAL NOT NULL
        )
    """)
    conn.commit()

    accounts = [
        ("tiktok", "CrossBorder Official", "cb_tiktok_01"),
        ("instagram", "CrossBorder Shop", "cb_insta_01"),
        ("youtube", "CrossBorder Reviews", "cb_ytube_01"),
        ("twitter", "CrossBorder Deals", "cb_twit_01"),
    ]
    account_ids = []
    for platform, name, acc_id in accounts:
        cursor = conn.execute(
            "INSERT INTO social_accounts (platform, account_name, account_id, access_token, config, enabled, last_published_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (platform, name, acc_id, f"token_{_uid()}", "{}", 1, _ts(1), _ts(5)),
        )
        account_ids.append(cursor.lastrowid)
    conn.commit()

    posts = [
        (account_ids[0], "video", "5 Summer Outfits Under $50", "Check out these amazing summer outfits!", ["#summer", "#fashion", "#budget"], "published"),
        (account_ids[0], "video", "Unboxing: Smart Watch Fitness Tracker", "Let's unbox this amazing smart watch!", ["#unboxing", "#smartwatch", "#tech"], "published"),
        (account_ids[1], "image", "Skincare Routine for Glowing Skin", "My 5-step morning routine for summer", ["#skincare", "#beauty", "#summer"], "published"),
        (account_ids[1], "image", "Kitchen Gadgets You Need", "These 3 gadgets changed my cooking game", ["#kitchen", "#gadgets", "#cooking"], "scheduled"),
        (account_ids[2], "video", "Best Budget Earbuds 2026", "Full review of the Wireless Bluetooth Earbuds Pro", ["#review", "#earbuds", "#budget"], "published"),
        (account_ids[2], "video", "Home Office Setup Tour", "My productivity-boosting desk setup", ["#homeoffice", "#productivity", "#desksetup"], "draft"),
        (account_ids[3], "image", "Flash Sale Alert! 🔥", "Up to 50% off on electronics this weekend!", ["#sale", "#deals", "#electronics"], "published"),
        (account_ids[3], "image", "New Arrival: Portable Blender", "Blend anywhere with this USB rechargeable blender", ["#blender", "#portable", "#new"], "scheduled"),
    ]

    post_count = 0
    for acc_id, ctype, title, body, hashtags, status in posts:
        published_at = _ts(random.randint(0, 10)) if status == "published" else None
        scheduled_at = _ts(-random.randint(1, 5)) if status == "scheduled" else None
        metrics = json.dumps({
            "likes": random.randint(50, 5000),
            "comments": random.randint(5, 500),
            "shares": random.randint(2, 300),
            "views": random.randint(500, 100000),
            "click_through_rate": round(random.uniform(0.5, 15.0), 2),
        }) if status == "published" else "{}"
        platform_url = f"https://stub.example.com/post_{_uid()}" if status == "published" else None

        conn.execute(
            "INSERT INTO published_content (account_id, content_type, title, body, hashtags, status, scheduled_at, published_at, metrics, platform_url, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (acc_id, ctype, title, body, json.dumps(hashtags), status, scheduled_at, published_at, metrics, platform_url, _ts(random.randint(0, 12))),
        )
        post_count += 1
    conn.commit()

    return len(accounts), post_count


def seed_tenants():
    print("🏢 Seeding tenants (2) + members (4)...")
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tenants (
            id TEXT PRIMARY KEY, name TEXT NOT NULL,
            plan TEXT DEFAULT 'free', config TEXT DEFAULT '{}',
            quotas TEXT DEFAULT '{}', usage TEXT DEFAULT '{}',
            status TEXT DEFAULT 'active', created_at REAL NOT NULL,
            expires_at REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tenant_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL, user_id TEXT NOT NULL,
            role TEXT DEFAULT 'member', joined_at REAL NOT NULL,
            UNIQUE(tenant_id, user_id)
        )
    """)
    conn.commit()

    tenants_data = [
        ("tenant_demo_pro", "Demo Company Pro", "pro", {"max_users": 10, "max_products": 1000, "max_kb_docs": 500, "max_api_calls_day": 10000},
         {"users": 3, "products": 15, "kb_docs": 20, "api_calls": 4250}),
        ("tenant_demo_free", "Demo Startup Free", "free", {"max_users": 3, "max_products": 100, "max_kb_docs": 50, "max_api_calls_day": 1000},
         {"users": 2, "products": 8, "kb_docs": 5, "api_calls": 680}),
    ]
    for tid, name, plan, quotas, usage in tenants_data:
        conn.execute(
            "INSERT OR REPLACE INTO tenants (id, name, plan, config, quotas, usage, status, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tid, name, plan, "{}", json.dumps(quotas), json.dumps(usage), "active", _ts(30), _ts(-365 + 30)),
        )
    conn.commit()

    members = [
        ("tenant_demo_pro", "admin_001", "owner"),
        ("tenant_demo_pro", "manager_002", "admin"),
        ("tenant_demo_pro", "operator_003", "member"),
        ("tenant_demo_free", "founder_001", "owner"),
    ]
    for tid, uid, role in members:
        conn.execute(
            "INSERT OR REPLACE INTO tenant_members (tenant_id, user_id, role, joined_at) VALUES (?, ?, ?, ?)",
            (tid, uid, role, _ts(25)),
        )
    conn.commit()

    return len(tenants_data), len(members)


def seed_data_pipeline():
    print("🔧 Seeding data pipeline: 3 jobs + quality rules + lineage...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS pipeline_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_name TEXT NOT NULL, job_type TEXT NOT NULL,
            source TEXT NOT NULL, config TEXT DEFAULT '{}',
            schedule TEXT DEFAULT '', status TEXT DEFAULT 'idle',
            last_run_at REAL DEFAULT 0, last_run_status TEXT DEFAULT '',
            last_run_items INTEGER DEFAULT 0, run_count INTEGER DEFAULT 0,
            enabled INTEGER DEFAULT 1, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pipeline_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER, step TEXT NOT NULL,
            status TEXT NOT NULL, items_processed INTEGER DEFAULT 0,
            items_failed INTEGER DEFAULT 0, error_message TEXT,
            duration_ms INTEGER DEFAULT 0, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS data_quality_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_name TEXT NOT NULL, rule_type TEXT NOT NULL,
            field_path TEXT NOT NULL, condition TEXT DEFAULT '',
            severity TEXT DEFAULT 'warning', enabled INTEGER DEFAULT 1,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS data_lineage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL, record_id TEXT NOT NULL,
            source_type TEXT NOT NULL, source_id TEXT,
            transform_applied TEXT DEFAULT '',
            created_at REAL NOT NULL
        );
    """)
    conn.commit()

    jobs = [
        ("Amazon Order Sync", "sync_orders", "platform_api", {"platform": "amazon", "limit": 50}, "3600", "idle", _ts(1), "success", 45, 12),
        ("Shopee Product Sync", "sync_products", "platform_api", {"platform": "shopee", "limit": 100}, "7200", "idle", _ts(3), "success", 98, 8),
        ("Inventory Level Check", "sync_inventory", "manual", {"check_all": True}, "", "idle", _ts(5), "partial", 15, 3),
    ]
    job_ids = []
    for j in jobs:
        name, jtype, source, config, schedule, status, last_run, last_status, last_items, run_count = j
        cursor = conn.execute(
            "INSERT INTO pipeline_jobs (job_name, job_type, source, config, schedule, status, last_run_at, last_run_status, last_run_items, run_count, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (name, jtype, source, json.dumps(config), schedule, status, last_run, last_status, last_items, run_count, _ts(10)),
        )
        job_ids.append(cursor.lastrowid)
    conn.commit()

    rules = [
        ("orders.order_id not null", "not_null", "orders.order_id", "", "error"),
        ("orders.total_amount > 0", "range", "orders.total_amount", "0,", "error"),
        ("products.name not null", "not_null", "products.name", "", "error"),
        ("products.price >= 0", "range", "products.price", "0,", "error"),
        ("inventory.quantity >= 0", "range", "inventory.quantity", "0,", "error"),
    ]
    for r in rules:
        conn.execute(
            "INSERT INTO data_quality_rules (rule_name, rule_type, field_path, condition, severity, enabled, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (*r, NOW),
        )
    conn.commit()

    lineages = [
        ("products", "prod_a1b2c3", "platform_api", "shopee", "currency,date_iso"),
        ("products", "prod_g7h8i9", "platform_api", "shopee", "currency,date_iso"),
        ("orders", "ORD-123456", "platform_api", "amazon", "date_iso"),
        ("inventory", "prod_a1b2c3", "manual", "", ""),
        ("inventory", "prod_j1k2l3", "manual", "", ""),
    ]
    for l in lineages:
        conn.execute(
            "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (*l, NOW),
        )
    conn.commit()

    return len(jobs), len(rules), len(lineages)


def seed_hooks():
    print("🪝 Seeding hooks (6) + trend keywords (5)...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS hook_variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL, hook_text TEXT NOT NULL,
            platform TEXT, tone TEXT DEFAULT 'professional',
            variant_index INTEGER DEFAULT 0,
            script_starter TEXT, status TEXT DEFAULT 'draft',
            trend_context TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()

    hooks = [
        ("Summer Fashion", "Looking for the perfect summer outfit that won't break the bank?", "tiktok", "casual", 0, "Today I'm going to show you 5 amazing looks...", "selected"),
        ("Summer Fashion", "Stop scrolling if you love fashion deals! 🛍️", "tiktok", "energetic", 1, "These 5 outfits are going to blow your mind...", "draft"),
        ("Tech Accessories", "You won't believe what these $20 accessories can do!", "tiktok", "excited", 0, "Let me show you my top picks for tech accessories...", "selected"),
        ("Tech Accessories", "The best tech accessories you didn't know you needed", "youtube", "professional", 1, "In today's video, we're reviewing the top 3...", "draft"),
        ("Skincare Routine", "Get glowing skin in 5 minutes a day ✨", "instagram", "friendly", 0, "Here's my simple morning routine for radiant skin...", "draft"),
        ("Budget Travel", "How I packed for 2 weeks in just a carry-on ✈️", "tiktok", "casual", 0, "Packing light is an art, and today I'll teach you...", "selected"),
    ]
    for h in hooks:
        topic, hook_text, platform, tone, idx, starter, status = h
        conn.execute(
            "INSERT INTO hook_variants (topic, hook_text, platform, tone, variant_index, script_starter, status, trend_context, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (topic, hook_text, platform, tone, idx, starter, status, json.dumps({"trending": True}), NOW_ISO),
        )
    conn.commit()

    trend_kw_count = 0
    for kw, platform in [("portable blender", "tiktok"), ("summer outfit", "tiktok"), ("smart watch review", "youtube"), ("skincare routine", "instagram"), ("budget travel", "tiktok")]:
        volume = random.randint(5000, 80000)
        direction = random.choice(["up", "stable", "up"])
        conn.execute(
            "INSERT INTO trend_data (keyword, platform, search_volume, trend_direction, recorded_at) VALUES (?, ?, ?, ?, ?)",
            (kw, platform, volume, direction, NOW_ISO),
        )
        trend_kw_count += 1
    conn.commit()

    return len(hooks), trend_kw_count


def seed_dashboard_widgets():
    print("📊 Seeding dashboard widgets (4) + layout (1)...")
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_layouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL, layout_name TEXT DEFAULT 'default',
            widgets TEXT NOT NULL, time_range TEXT DEFAULT '7d',
            is_default INTEGER DEFAULT 0,
            created_at REAL NOT NULL, updated_at REAL NOT NULL
        )
    """)
    conn.commit()

    widgets = [
        {"id": "widget_revenue", "type": "kpi_card", "title": "Total Revenue", "config": {"metric": "revenue"}, "position": {"x": 0, "y": 0, "w": 3, "h": 2}},
        {"id": "widget_ad_spend", "type": "chart", "title": "Ad Spend Trend", "config": {"chart_type": "ad_spend"}, "position": {"x": 3, "y": 0, "w": 4, "h": 2}},
        {"id": "widget_top_products", "type": "table", "title": "Top Products", "config": {"table_type": "top_products", "limit": 5}, "position": {"x": 0, "y": 2, "w": 5, "h": 3}},
        {"id": "widget_inventory", "type": "list", "title": "Low Stock Alert", "config": {"list_type": "low_stock", "limit": 5}, "position": {"x": 5, "y": 2, "w": 3, "h": 3}},
    ]

    conn.execute(
        "INSERT INTO dashboard_layouts (user_id, layout_name, widgets, time_range, is_default, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("admin_001", "default", json.dumps(widgets), "7d", 1, NOW, NOW),
    )
    conn.commit()

    return len(widgets), 1


def seed_batch_operations():
    print("📦 Seeding batch operations (3)...")
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS batch_operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL, operation_type TEXT NOT NULL,
            target_type TEXT NOT NULL, target_ids TEXT NOT NULL,
            params TEXT DEFAULT '{}', status TEXT DEFAULT 'pending',
            total_items INTEGER DEFAULT 0, processed_items INTEGER DEFAULT 0,
            failed_items INTEGER DEFAULT 0, results TEXT DEFAULT '[]',
            created_at REAL NOT NULL, completed_at REAL
        )
    """)
    conn.commit()

    batches = [
        ("admin_001", "reply", "comments", ["cmt_0003", "cmt_0007", "cmt_0012"], {"reply_text": "Thank you for your feedback! We appreciate your support."}, "completed", 3, 3, 0),
        ("manager_002", "pause", "ads", ["camp_home_clear"], {"reason": "Low ROAS"}, "completed", 1, 1, 0),
        ("operator_003", "update", "products", ["prod_a1b2c3", "prod_d4e5f6"], {"price": 24.99}, "pending", 2, 0, 0),
    ]
    count = 0
    for b in batches:
        uid, op_type, target_type, target_ids, params, status, total, processed, failed = b
        completed_at = _ts(random.randint(0, 5)) if status == "completed" else None
        results = json.dumps([{"target_id": tid, "success": True, "error": None} for tid in target_ids]) if status == "completed" else "[]"
        conn.execute(
            "INSERT INTO batch_operations (user_id, operation_type, target_type, target_ids, params, status, total_items, processed_items, failed_items, results, created_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, op_type, target_type, json.dumps(target_ids), json.dumps(params), status, total, processed, failed, results, _ts(random.randint(1, 10)), completed_at),
        )
        count += 1
    conn.commit()
    return count


def seed_ingest_sources():
    print("📥 Seeding ingest sources (3) + history (5)...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS knowledge_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_type TEXT NOT NULL, name TEXT NOT NULL,
            config TEXT DEFAULT '{}', last_ingested_at REAL DEFAULT 0,
            ingest_count INTEGER DEFAULT 0, enabled INTEGER DEFAULT 1,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ingest_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER, source_type TEXT,
            status TEXT DEFAULT 'pending',
            items_processed INTEGER DEFAULT 0,
            items_failed INTEGER DEFAULT 0,
            error_message TEXT, started_at REAL,
            completed_at REAL, created_at REAL NOT NULL
        );
    """)
    conn.commit()

    sources = [
        ("url", "Return Policy Page", {"url": "https://example.com/returns", "selector": ""}),
        ("review_extract", "Amazon Reviews", {"platform": "amazon", "min_rating": None}),
        ("file_upload", "Product Specs Q2", {"file_path": "/data/specs_q2.csv"}),
    ]
    source_ids = []
    for s in sources:
        stype, name, config = s
        cursor = conn.execute(
            "INSERT INTO knowledge_sources (source_type, name, config, last_ingested_at, ingest_count, enabled, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (stype, name, json.dumps(config), _ts(random.randint(0, 5)), random.randint(1, 5), NOW),
        )
        source_ids.append(cursor.lastrowid)
    conn.commit()

    log_entries = [
        (source_ids[0], "url", "success", 3, 0, None),
        (source_ids[0], "url", "success", 2, 1, None),
        (source_ids[1], "review_extract", "success", 5, 0, None),
        (source_ids[1], "review_extract", "failed", 0, 0, "API rate limit exceeded"),
        (source_ids[2], "file_upload", "success", 8, 0, None),
    ]
    for log in log_entries:
        sid, stype, status, processed, failed, error = log
        started = _ts(random.randint(1, 10))
        completed = started + random.randint(100, 5000) if status != "failed" else None
        conn.execute(
            "INSERT INTO ingest_log (source_id, source_type, status, items_processed, items_failed, error_message, started_at, completed_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, stype, status, processed, failed, error, started, completed, started),
        )
    conn.commit()

    return len(sources), len(log_entries)


def seed_price_monitor():
    print("💲 Seeding price monitor (20 records)...")
    conn = database._get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS price_monitor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT NOT NULL,
            product_name TEXT NOT NULL,
            competitor_name TEXT NOT NULL,
            old_price REAL NOT NULL,
            new_price REAL NOT NULL,
            change_percent REAL NOT NULL,
            direction TEXT NOT NULL,
            detected_at REAL NOT NULL,
            created_at REAL NOT NULL
        );
    """)
    conn.commit()

    competitors = ["CompetitorA", "CompetitorB", "CompetitorC", "GlobalBrand", "ValueShop", "MegaDeal"]
    count = 0
    for product in random.sample(PRODUCTS, min(20, len(PRODUCTS))):
        pid, name, platform, price, cost, category, rating, reviews, trend, margin = product
        competitor = random.choice(competitors)
        old_price = round(price * random.uniform(0.7, 1.3), 2)
        change = random.uniform(-0.20, 0.15)
        new_price = round(old_price * (1 + change), 2)
        change_pct = round(change * 100, 2)
        direction = "down" if change < 0 else "up"
        days_ago = random.randint(0, 30)
        detected_at = _ts(days_ago, random.randint(0, 23))
        conn.execute(
            "INSERT INTO price_monitor (product_id, product_name, competitor_name, old_price, new_price, change_percent, direction, detected_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (pid, name, competitor, old_price, new_price, change_pct, direction, detected_at, NOW),
        )
        count += 1
    conn.commit()
    return count


def print_summary():
    print("\n" + "=" * 70)
    print("📋 DEMO DATA SEEDING SUMMARY")
    print("=" * 70)

    conn = database._get_conn()
    vec_conn = vector_store._get_conn()

    tables_to_check = {
        "Main DB": {
            "products": "products",
            "orders": "orders",
            "inventory": "inventory",
            "ad_campaigns": "ad_campaigns",
            "ad_metrics": "ad_metrics",
            "suppliers": "suppliers",
            "purchase_orders": "purchase_orders",
            "sales_forecast": "sales_forecast",
            "competitor_analysis": "competitor_analysis",
            "trend_data": "trend_data",
            "profit_calculations": "profit_calculations",
            "customer_sessions": "customer_sessions",
            "customer_messages": "customer_messages",
            "customer_tickets": "customer_tickets",
            "content_topics": "content_topics",
            "content_scripts": "content_scripts",
            "content_calendar": "content_calendar",
            "platforms": "platforms",
            "touchpoints": "touchpoints",
            "conversion_events": "conversion_events",
            "attribution_results": "attribution_results",
            "approval_requests": "approval_requests",
            "workflow_executions": "workflow_executions",
            "event_history": "event_history",
            "ab_experiments": "ab_experiments",
            "ab_variants": "ab_variants",
            "ab_events": "ab_events",
            "quality_evaluations": "quality_evaluations",
            "audit_logs": "audit_logs",
            "social_accounts": "social_accounts",
            "published_content": "published_content",
            "tenants": "tenants",
            "tenant_members": "tenant_members",
            "pipeline_jobs": "pipeline_jobs",
            "data_quality_rules": "data_quality_rules",
            "data_lineage": "data_lineage",
            "hook_variants": "hook_variants",
            "dashboard_layouts": "dashboard_layouts",
            "batch_operations": "batch_operations",
            "knowledge_sources": "knowledge_sources",
            "ingest_log": "ingest_log",
            "price_monitor": "price_monitor",
        },
        "Vector DB": {
            "comments": "comments",
            "embeddings": "embeddings",
            "agent_logs": "agent_logs",
            "chat_memory": "chat_memory",
        },
    }

    for db_name, tables in tables_to_check.items():
        print(f"\n  {db_name}:")
        db_conn = conn if db_name == "Main DB" else vec_conn
        for label, table in tables.items():
            try:
                cursor = db_conn.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"    {label:<25} {count:>6} rows")
            except Exception:
                print(f"    {label:<25}      - (table not found)")

    kb_path = os.environ.get("VEC_DB_PATH", "./data/crossagent_vec.db")
    try:
        kb_conn = sqlite3.connect(kb_path)
        print(f"\n  Knowledge Base DB:")
        for label, table in [("knowledge_docs", "knowledge_docs"), ("knowledge_chunks", "knowledge_chunks")]:
            try:
                cursor = kb_conn.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"    {label:<25} {count:>6} rows")
            except Exception:
                print(f"    {label:<25}      - (table not found)")
        kb_conn.close()
    except Exception:
        pass

    print("\n" + "=" * 70)
    print("✅ Demo data seeding complete!")
    print("=" * 70)


def main(keep: bool = False):
    print("=" * 70)
    print("🚀 CrossBorder AI Agent - Demo Data Seeding Script")
    print("=" * 70)
    print()

    if keep:
        print("🔁 --keep 模式：在现有数据基础上增量补充（不清空）")
    else:
        clear_all_tables()

    results = {}
    results["platforms"] = seed_platforms()
    results["products"] = seed_products()
    results["comments"] = seed_comments()
    camp, metrics, groups = seed_ad_campaigns()
    results["ad_campaigns"] = camp
    results["ad_metrics"] = metrics
    results["ad_groups"] = groups
    results["inventory"] = seed_inventory()
    sessions, msgs, tickets = seed_customer_service()
    results["customer_sessions"] = sessions
    results["customer_messages"] = msgs
    results["customer_tickets"] = tickets
    topics, scripts, events = seed_content_factory()
    results["content_topics"] = topics
    results["content_scripts"] = scripts
    results["content_calendar"] = events
    docs, chunks = seed_knowledge_base()
    results["knowledge_docs"] = docs
    results["knowledge_chunks"] = chunks
    tp, conv, attr = seed_attribution()
    results["touchpoints"] = tp
    results["conversions"] = conv
    results["attribution_results"] = attr
    results["orders"] = seed_orders()
    results["suppliers"] = seed_suppliers()
    results["purchase_orders"] = seed_purchase_orders()
    results["sales_forecasts"] = seed_sales_forecasts()
    results["competitor_analysis"] = seed_competitor_analysis()
    results["trend_data"] = seed_trend_data()
    results["profit_calculations"] = seed_profit_calculations()
    results["agent_logs"] = seed_agent_logs()
    results["chat_memory"] = seed_chat_memory()
    results["approval_requests"] = seed_approval_requests()
    results["workflow_executions"] = seed_workflow_executions()
    results["event_history"] = seed_event_history()
    exps, vars_, evts = seed_ab_testing()
    results["ab_experiments"] = exps
    results["ab_variants"] = vars_
    results["ab_events"] = evts
    evals, feedback = seed_quality_evaluations()
    results["quality_evaluations"] = evals
    results["quality_feedback"] = feedback
    results["audit_logs"] = seed_audit_logs()
    accs, posts = seed_social_media()
    results["social_accounts"] = accs
    results["social_posts"] = posts
    t_count, m_count = seed_tenants()
    results["tenants"] = t_count
    results["tenant_members"] = m_count
    j_count, r_count, l_count = seed_data_pipeline()
    results["pipeline_jobs"] = j_count
    results["quality_rules"] = r_count
    results["lineage_records"] = l_count
    h_count, tk_count = seed_hooks()
    results["hooks"] = h_count
    results["trend_keywords"] = tk_count
    w_count, layout_count = seed_dashboard_widgets()
    results["dashboard_widgets"] = w_count
    results["dashboard_layouts"] = layout_count
    results["batch_operations"] = seed_batch_operations()
    src_count, log_count = seed_ingest_sources()
    results["ingest_sources"] = src_count
    results["ingest_history"] = log_count
    results["price_monitor"] = seed_price_monitor()

    print_summary()

    # 验证可触发前端动作/预警的样本命中数
    try:
        conn = database._get_conn()
        low_roas = conn.execute(
            "SELECT COUNT(DISTINCT campaign_id) FROM ad_metrics WHERE roas < 2.0"
        ).fetchone()[0]
        low_stock = conn.execute(
            "SELECT COUNT(*) FROM inventory WHERE quantity < reorder_point"
        ).fetchone()[0]
        total_campaigns = conn.execute("SELECT COUNT(*) FROM ad_campaigns").fetchone()[0]
        total_inventory = conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
        print()
        print("✅ 触发验证（前端动作卡片 / 主动预警样本）:")
        print(f"   低 ROAS 广告活动数: {low_roas} / {total_campaigns}")
        print(f"   低库存 SKU 数:       {low_stock} / {total_inventory}")
        if low_roas == 0 or low_stock == 0:
            print("   ⚠️  未命中阈值样本，前端动作卡片/预警可能不出现，请检查生成逻辑。")
        else:
            print("   🎉 已具备可验证的演示样本，重启后端并打开前端即可看到效果。")
    except Exception as e:
        print(f"   ⚠️  命中数校验跳过: {e}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="CrossBorder 演示数据种子脚本")
    parser.add_argument("--keep", action="store_true",
                        help="在现有数据基础上增量补充，不清空已有表")
    args = parser.parse_args()
    main(keep=args.keep)
