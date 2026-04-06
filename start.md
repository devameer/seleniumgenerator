# Selenium WebDriver Interaction Recorder - دليل التشغيل

## المتطلبات

- Python 3.8+
- متصفح Chrome (أو Firefox / Edge)
- WebDriver المناسب للمتصفح

## التثبيت

### 1. تثبيت المكتبات

```bash
pip install -r requirements.txt
```

### 2. تثبيت WebDriver

**Chrome (ChromeDriver):**

- Selenium 4.6+ يُحمّل ChromeDriver تلقائيًا عبر `selenium-manager`
- أو حمّله يدويًا من: https://googlechromelabs.github.io/chrome-for-testing/
- ضعه في PATH أو بجانب ملف السكربت

**Firefox (GeckoDriver):**

- حمّل من: https://github.com/mozilla/geckodriver/releases

**Edge (EdgeDriver):**

- حمّل من: https://developer.microsoft.com/en-us/microsoft-edge/tools/webdriver/

## التشغيل

```bash
python seleniumgenerator.py
```

## طريقة الاستخدام

1. **Launch Browser** - افتح المتصفح
2. أدخل الـ URL في حقل العنوان واضغط **Navigate**
3. اضغط **Start Recording** لبدء التسجيل
4. تفاعل مع الصفحة (نقر، كتابة، تمرير، سحب وإفلات...)
5. شاهد الأحداث المُسجّلة في القائمة اليسرى والكود المُولّد على اليمين
6. اضغط **Stop Recording** عند الانتهاء
7. اضغط **Save Code** لحفظ السكربت كملف `.py`

## الأحداث المدعومة

| الحدث | الوصف |
|-------|-------|
| Click | نقرات على الأزرار والروابط وعناصر checkbox/radio |
| Double Click | نقر مزدوج |
| Right Click | نقر يمين (context menu) |
| Text Input | كتابة نص في حقول الإدخال |
| Special Keys | مفاتيح خاصة (Enter, Tab, Escape, الأسهم, Ctrl+...) |
| Scroll | تمرير الصفحة |
| Select | اختيار من القوائم المنسدلة |
| Drag & Drop | سحب وإفلات |
| Form Submit | إرسال النماذج |
| iframe | التفاعل داخل iframes (يُكتشف تلقائيًا) |
| Navigation | التنقل بين الصفحات |

## حل المشاكل

**المتصفح لا يفتح:**
- تأكد من تثبيت المتصفح نفسه على جهازك
- تأكد من توافق إصدار WebDriver مع إصدار المتصفح
- جرّب تحديث selenium: `pip install --upgrade selenium`

**لا تُسجّل الأحداث:**
- تأكد من الضغط على **Start Recording** أولًا
- بعض المواقع تمنع حقن JavaScript - جرّب موقعًا آخر

**خطأ في الـ imports:**
- شغّل: `pip install -r requirements.txt`
