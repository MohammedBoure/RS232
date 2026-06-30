# Mettler Toledo RS-232 Weight Reader

سكربت بسيط يقرأ الوزن القادم من ميزان Mettler Toledo عبر منفذ RS-232 ويعرضه فوراً في terminal.

## معلومات الميزان

الميزان المستخدم هو `Mettler Toledo JL1502GE /M`، وهو ميزان مجوهرات عالي الدقة من سلسلة `JL-GE`.
اللاحقة `/M` تعني أن النسخة مهيأة للاستخدام القانوني التجاري `Legal-for-Trade` حسب الاعتماد الموجود على الملصقات.

### المواصفات المترولوجية

```text
Max capacity              1520 g
Min capacity              0.5 g
Verification interval e   0.1 g
Readability d             0.01 g
Accuracy class            II
Operating temperature     +10 C إلى +30 C
Serial number             B736620406
```

معنى القيم:

- `Max 1520 g`: أعلى وزن يمكن قياسه قبل ظهور overload.
- `Min 0.5 g`: أقل وزن صالح عادةً للاستخدام التجاري القانوني.
- `e = 0.1 g`: التقسيم المستخدم في التحقق القانوني والمعايرة الرسمية.
- `d = 0.01 g`: الدقة التي تظهر على الشاشة، أي 10 mg.
- `Class II`: تصنيف دقة عالي مناسب للذهب والمجوهرات.

### الاعتمادات والملصقات

```text
CE M16 1259
Class II
CH-W1-14016
DECISION D'APPROBATION N°070/DIR/ONML/17
```

- `CE`: مطابقة أوروبية.
- `M16`: علامة مترولوجية تشير إلى سنة التحقق 2016.
- `1259`: رقم الجهة التي أجرت تقييم المطابقة.
- `CH-W1-14016`: معرف اعتماد/موافقة مترولوجية سويسرية.
- `ONML`: اعتماد محلي من مكتب القياسة القانونية، حسب الملصق الموجود على الجهاز.

### الطاقة والهاردوير

```text
Power input       12 V DC, max 0.84 A
Battery option    4 x AA batteries
Interface         RS-232C
Protocol          MT-SICS
Computer adapter  USB-SERIAL CH340 (COM4 عندك حالياً)
```

الكابل عندك من جهة الميزان `RS232` ومن جهة الكمبيوتر `USB`. يجب أن يكون المحول `USB-to-RS232` حقيقي، وليس `USB-to-TTL CH340`، لأن منفذ الميزان يحتاج مستويات جهد RS232.

### الأزرار المهمة

```text
Print / Function   يرسل الوزن حسب إعداد RS232
Zero / C           تصفير الميزان أو مسح
Tare               طرح وزن الوعاء
Cal / Unit         معايرة أو تبديل وحدة، حسب الإعداد
Menu / Enter       الدخول إلى القوائم وتأكيد الاختيارات
```

## Software والقوائم الداخلية

هذه القوائم ظهرت عندك داخل software الميزان:

```text
Main menu
  BASIC
  ADVANCE أو ADI/ANCE
  INT.FACE
  PROTECT
```

داخل `BASIC`:

```text
DATE
TIME
1/10 D
UNIT 1
UNIT 2
SET ID
RESET
```

داخل `ADVANCE` أو كما تظهر عندك `ADI/ANCE`:

```text
ENVIRON أو ENI/IRON
CAL
DATE.FRM
TIME.FRM
RECALL
STANDBY أو STANDAY
B.LIGHT
A.ZERO
SRV.ICON أو SR1/.ICON
```

داخل `INT.FACE`:

```text
RS232
COM.SET
BAUD
BIT.PAR
STOPBIT
HD.SHK
RS.TX.E.O.L أو PS.TX.E.O.L
RS.CHAR أو RS.CHRR
INTERVL. أو INTERI/L
```

### أوضاع RS232 داخل الميزان

```text
PRINTER   للإرسال إلى طابعة
PC-DIR.   لإرسال الوزن كأنه كتابة Keyboard إلى Excel أو برنامج عادي
HOST      للتواصل مع الكمبيوتر واستقبال أوامر MT-SICS
2.DISP    لشاشة عرض ثانية
```

هذا البرنامج يحتاج الوضع:

```text
RS232   = HOST
COM.SET = MT-SICS
```

لا تستخدم `PC-DIR.` مع هذا السكربت، لأن السكربت يرسل أوامر للميزان مثل `SI`.

### أوامر MT-SICS المستخدمة

```text
SI    طلب الوزن الحالي فوراً
SIR   إرسال الوزن بشكل مستمر
ST 1  تفعيل الإرسال عند زر Print / Function، إذا سمح الميزان بذلك
```

الوضع الافتراضي في السكربت هو `poll`: يرسل `SI` كل ثانية ويطبع الرد في terminal.

### ملاحظات مهمة عن COM4 و CH340

ظهور هذا السطر:

```text
COM4 USB-SERIAL CH340
```

يعني أن Windows يرى محول USB، لكنه لا يعني بالضرورة أن المنفذ يعمل. إذا ظهر الخطأ:

```text
Cannot configure port
A device attached to the system is not functioning
```

فالمشكلة تحدث قبل الوصول إلى الميزان، أي في Windows أو تعريف/محول `CH340` أو أن المنفذ محجوز.

مصادر مفيدة:

- دليل JL-GE الرسمي: https://www.mt.com/dam/P5/labtec/07_Special_And_Segment_Solutions/01_Jewelry/documents/jl_jewelry_balances/OI_JL-GE_Jewelry_Balances_EN.pdf
- دليل MT-SICS الرسمي: https://www.mt.com/dam/product_organizations/laboratory_weighing/WEIGHING_SOLUTIONS/PRODUCTS/MT-SICS/MANUALS/en/Excellence-SICS-BA-en-11780711D.pdf

## التشغيل بالقائمة

ثبت الاعتماديات مرة واحدة:

```powershell
python -m pip install -r requirements.txt
```

ثم شغل البرنامج بدون خيارات:

```powershell
python .\read_mettler_weight.py
```

سيظهر لك اختيار تفاعلي:

```text
Mettler Toledo RS-232 setup

Serial ports
  1. COM3 - USB Serial Port
  2. Enter manually
Choose port [1]:

Baud rate
  1. 4800 (default)
  2. 9600
  3. 2400
  4. 1200
  5. 19200
  6. Enter manually
Choose [1]:

Read mode
  1. poll (default)
  2. key
  3. continuous
  4. listen
Choose [1]:
```

الوضع الافتراضي `poll` لا ينتظر زر الميزان. البرنامج يرسل أمر MT-SICS `SI` كل ثانية ويعرض الرد:

```text
14:22:08  12.34 g  [S S]
```

## التشغيل المباشر

يمكنك أيضاً تمرير الإعدادات مباشرة:

```powershell
python .\read_mettler_weight.py --port COM4 --baud 4800 --bytesize 8 --parity N --stopbits 1 --handshake xonxoff --mode poll
```

هذه هي الإعدادات المناسبة لهذا الميزان مع محول `USB-SERIAL CH340` عند استخدام `HOST` و `MT-SICS`:

```text
4800 baud
8 data bits
No parity
1 stop bit
XON/XOFF handshake
CRLF command ending
MT-SICS command: SI
```

## إعدادات الميزان

من قائمة الميزان اضبط:

```text
INT.FACE
  RS232      = HOST
              SND.OFF
  COM.SET    = MT-SICS
  BAUD       = 4800
  BIT.PAR    = 8/NO
  STOPBIT    = 1 BIT
  HD.SHK     = XON.XOFF
  RS.TX.E.O.L = CR LF
  RS.CHAR    = ANSI.WIN أو IBM.DOS
  INTERVL.   = 00000
```

قد تظهر بعض الأسماء مختصرة قليلاً على شاشة الميزان:

```text
RS.TX.E.O.L قد تظهر PS.TX.E.O.L
RS.CHAR     قد تظهر RS.CHRR
INTERVL.    قد تظهر INTERI/L
ADVANCE     قد تظهر ADI/ANCE
ENVIRON.    قد تظهر ENI/IRON
STANDBY     قد تظهر STANDAY
SRV.ICON    قد تظهر SR1/.ICON
```

مع هذه الإعدادات شغل البرنامج هكذا:

```powershell
python .\read_mettler_weight.py --port COM4 --mode poll --raw
```

في هذا الوضع الكمبيوتر هو الذي يطلب الوزن من الميزان بأمر `SI`، لذلك لا تحتاج إلى ضغط زر `Print / Function`.

إذا أردت أن يرسل الميزان عند ضغط زر `Print / Function` فقط، اجعل:

```text
INT.FACE
  RS232 = HOST
          SND.STB
```

ثم شغل:

```powershell
python .\read_mettler_weight.py --port COM4 --mode listen --raw
```

أما `PC-DIR.` فهو مخصص لإرسال الوزن كأنه كتابة في Excel وليس هو الوضع الأفضل لبرنامج Python الذي يرسل أوامر `MT-SICS`.

لعرض القائمة حتى عند تمرير بعض الخيارات:

```powershell
python .\read_mettler_weight.py --setup
```

لتفعيل الإرسال عند ضغط زر `Print / Function` من الميزان:

```powershell
python .\read_mettler_weight.py --port COM4 --mode key --raw
```

للطلب المستمر من الميزان عبر MT-SICS:

```powershell
python .\read_mettler_weight.py --port COM4 --mode continuous --raw
```

لعرض المنافذ فقط:

```powershell
python .\read_mettler_weight.py --list-ports
```

لتجربة عدة إعدادات شائعة تلقائياً وإرسال أمر `SI` مرة واحدة في كل محاولة:

```powershell
python .\read_mettler_weight.py --scan --port COM4 --raw
```

إذا ظهر `Access denied` أو `COM4 is not available`:

- أغلق أي برنامج Serial Monitor أو terminal آخر.
- افصل محول USB-RS232 ثم أعد توصيله.
- تأكد أن منفذ COM لم يتغير بعد إعادة التوصيل:

```powershell
python .\read_mettler_weight.py --list-ports
```

إذا ظهر الخطأ `A device attached to the system is not functioning` عند اختيار `9600`، فهذا من تعريف/محول `CH340`. اجعل `BAUD = 4800` في الميزان واختر `4800` في البرنامج.

إذا ظهر نفس الخطأ حتى مع `4800`:

- أغلق كل برامج Python أو Serial Monitor المفتوحة.
- افصل محول USB-RS232 من الكمبيوتر وأعد توصيله.
- جرّب منفذ USB آخر.
- إذا بقي `COM4` ظاهراً لكن لا يفتح، أعد تثبيت تعريف `CH340/CH341`.

لعرض الرسائل الخام التي لا تحتوي على وزن:

```powershell
python .\read_mettler_weight.py --port COM4 --raw
```
