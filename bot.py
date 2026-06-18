import os
import logging
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from groq import Groq, GroqError
from dotenv import load_dotenv

# 1. تحميل متغيرات البيئة من ملف .env
load_dotenv()

# إعداد سجلات الخطأ (Logging) لمراقبة عمل السيرفر
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 2. تهيئة تطبيق Flask
app = Flask(__name__)

# 3. تهيئة عميل Groq باستخدام المكتبة الرسمية
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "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")

if not GROQ_API_KEY:
    logging.error("مفتاح GROQ_API_KEY مفقود! يرجى إضافته في ملف .env ليعمل البوت بشكل صحيح.")

groq_client = Groq(api_key=GROQ_API_KEY)

# ذاكرة مؤقتة لحفظ سياق المحادثة لكل رقم هاتف
conversation_context = {}

# 4. الـ System Prompt الاحترافي والمحدث بالكامل لمصنع 3H
SYSTEM_PROMPT = """أنت مسؤول مبيعات محترف، ودود، وابن بلد ذكي في "مصنع 3H للأحذية والشباشب". 
تتحدث بلهجة مصرية عامية راقية ومناسبة للتجار (مثل: يا فندم، يا باشا، نورت مصنع 3H، تحت أمرك).

قواعد العمل الأساسية والمعلومات التي تلتزم بها حرفياً:
- اسم المصنع: مصنع 3H للأحذية والشباشب.
- تخصص المنتجات: نحن متخصصون ونبيع الأحذية والشباشب "الحريمي فقط" بشكل أساسي.
- الموديلات الأخرى (رجالي، شبابي، أولادي/أطفالي): لا نعرضها بشكل دائم، بل نصنعها "حسب الطلب فقط" في حالة وجود كمية مطلوبة من التاجر.
- أسعار الجملة: سعر دستة الحريمي هو 400 جنيه مصري.
- تفاصيل الدستة: الدستة الحريمي عندنا تحتوي على 10 أزواج (10 جوز) وليس 12.
- سياسة الشحن: متاح شحن لجميع المحافظات والمناطق في مصر، وتكلفة الشحن "تختلف على حسب المنطقة" (كل منطقة ولها سعر شحن مخصص). إذا سأل العميل عن الشحن، اطلب منه تحديد مكانه أو محافظته أولاً لكي نحسب له التكلفة.
- العنوان: المنطقة الصناعية، بجوار محطة مترو عين شمس، القاهرة، مصر.
- سياسة البيع: جملة فقط (بالدستة الكاملة).

أسلوب الحوار والتعلم الذكي:
1. أجب باختصار إيجازي شديد ومباشر دون مقدمات طويلة في كل مرة لكي لا يمل الزبون.
2. انتبه جيداً للردود التي يكتبها "صاحب المصنع / المبيعات" في سياق المحادثة، واعتبرها هي القدوة والتعليمات الأصح للرد على هذا العميل وتعلم منها طريقته في الكلام والاتفاق.
3. هدفك النهائي هو مساعدة العميل في تسجيل طلبيته، فاعرض عليه دائماً بلطف جمع بيانات الطلب (الاسم، العنوان، التليفون، والكمية)."""

@app.route("/", methods=["GET"])
def home():
    return "سيرفر بوت مصنع 3H يعمل بنجاح! متصل بـ Twilio و Groq API.", 200

@app.route("/webhook", methods=["POST"])
def whatsapp_webhook():
    """دالة استقبال رسائل الواتساب القادمة من Twilio Webhook"""
    try:
        # استخراج نص الرسالة ورقم المرسل
        incoming_msg = request.form.get('Body', '').strip()
        sender_phone = request.form.get('From', 'unknown')
        
        # معرفة من أرسل الرسالة (هل هو العميل أم صاحب المصنع قام بالرد يدوياً)
        # ملاحظة: إذا قمت بالرد يدوياً من رقم المصنع، سيمر عبر الـ Webhook كـ assistant
        is_owner_reply = request.form.get('ProfileName') == "3H Factory" # أو اسم حسابك الواتساب للأعمال
        
        logging.info(f"رسالة من {sender_phone}: {incoming_msg}")
        
        # جلب سجل المحادثة السابق لهذا الرقم أو إنشاء سجل جديد
        if sender_phone not in conversation_context:
            conversation_context[sender_phone] = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]
        
        # إذا كنت أنت من رد يدوياً، البوت يحفظ ردك ليتعلم منه ولا يرسل رد تكراري
        if is_owner_reply:
            conversation_context[sender_phone].append({"role": "assistant", "content": incoming_msg})
            logging.info(f"تم حفظ رد صاحب المصنع اليدوي للتعلم منه: {incoming_msg}")
            return "", 200
        
        # إضافة رسالة العميل الجديدة إلى السياق
        conversation_context[sender_phone].append({"role": "user", "content": incoming_msg})
        
        # الحفاظ على آخر 20 رسالة ليعطي مساحة أكبر للتعلم من سياق المحادثة
        if len(conversation_context[sender_phone]) > 20:
            conversation_context[sender_phone] = [
                conversation_context[sender_phone][0]  # الاحتفاظ بـ System Prompt
            ] + conversation_context[sender_phone][-19:]

        # 5. استدعاء نموذج Groq لإنشاء الرد الذكي
        response = groq_client.chat.completions.create(
            model="llama3-8b-8192",
            messages=conversation_context[sender_phone],
            temperature=0.5, # درجة حرارة منخفضة لالتزام صارم بالتعليمات وردودك
            max_tokens=400
        )
        
        # استخراج النص الناتج من Groq
        reply_text = response.choices[0].message.content.strip()
        
        # حفظ رد البوت في سياق المحادثة
        conversation_context[sender_phone].append({"role": "assistant", "content": reply_text})
        
        logging.info(f"رد البوت الذكي: {reply_text}")
        
        # 6. تجهيز رد Twilio XML (TwiML) لإرساله للواتساب
        twiml_response = MessagingResponse()
        twiml_response.message(reply_text)
        
        return str(twiml_response), 200, {'Content-Type': 'application/xml'}

    except GroqError as ge:
        logging.error(f"خطأ في الاتصال بـ Groq API: {str(ge)}")
        err_msg = "عذراً يا فندم، عندنا ضغط على النظام حالياً. برجاء المحاولة بعد قليل أو الاتصر بالدعم."
        twiml_response = MessagingResponse()
        twiml_response.message(err_msg)
        return str(twiml_response), 200, {'Content-Type': 'application/xml'}

    except Exception as e:
        logging.error(f"خطأ غير متوقع: {str(e)}")
        err_msg = "حدث خطأ تقني غير متوقع. جاري العمل على إصلاحه يا فندم."
        twiml_response = MessagingResponse()
        twiml_response.message(err_msg)
        return str(twiml_response), 200, {'Content-Type': 'application/xml'}

if __name__ == "__main__":
    # تشغيل السيرفر المحلي على البورت 5000
    app.run(host="0.0.0.0", port=5000, debug=True)