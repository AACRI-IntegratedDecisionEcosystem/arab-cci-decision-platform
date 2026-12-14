import io
import os
import re
import json
import html
import base64
import hashlib
from pathlib import Path
from datetime import datetime
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import plotly.express as px
import plotly.graph_objects as go

try:
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    HAS_PYTHON_DOCX = True
except ImportError:
    HAS_PYTHON_DOCX = False

# ==============================================================================
# إعدادات صفحة Streamlit وتطبيق الهوية البصرية (RTL + Responsive)
# ==============================================================================
st.set_page_config(
    page_title="منصة منظومة القرار المتكاملة للسياسات الثقافية والإبداعية العربية",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="auto"
)

# حقن خطوط الويب العربية مباشرة داخل <head> الصفحة الأم (استفادة من كود البنوك)
components.html(
    """
    <script>
    (function() {
        var doc = window.parent.document;
        var head = doc.head || doc.getElementsByTagName('head')[0];
        if (!head) return;

        doc.documentElement.setAttribute('dir', 'rtl');
        doc.documentElement.setAttribute('lang', 'ar');

        if (!doc.getElementById('cci-gf-preconnect-1')) {
            var p1 = doc.createElement('link');
            p1.id = 'cci-gf-preconnect-1';
            p1.rel = 'preconnect';
            p1.href = 'https://fonts.googleapis.com';
            head.prepend(p1);
        }

        if (!doc.getElementById('cci-gf-preconnect-2')) {
            var p2 = doc.createElement('link');
            p2.id = 'cci-gf-preconnect-2';
            p2.rel = 'preconnect';
            p2.href = 'https://fonts.gstatic.com';
            p2.crossOrigin = 'anonymous';
            head.prepend(p2);
        }

        if (!doc.getElementById('cci-gf-arabic-fonts')) {
            var link = doc.createElement('link');
            link.id = 'cci-gf-arabic-fonts';
            link.rel = 'stylesheet';
            link.href = 'https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&family=Tajawal:wght@400;500;700;800;900&display=swap';
            head.prepend(link);
        }
    })();
    </script>
    """,
    height=0,
    width=0,
)

# الألوان التراثية الرسمية للمنصة وحالات التفاعل
CCI_ORANGE_DARK = "#78350F"    # برتقالي غامق جداً قاتم
CCI_ORANGE_MID = "#B45309"      # برتقالي غامق تراثي
CCI_ORANGE_LIGHT = "#D97706"    # برتقالي أفتح نسبياً عند التحديد
CCI_NAVY = "#0A192F"           # أزرق ملكي عميق
CCI_NAVY_HOVER = "#162A4A"     # درجة تمرير متناسقة مع الخلفية الأساسية
CCI_GOLD_BRIGHT = "#FBBF24"    # لون ذهبي مشرق في الوضع العادي
CCI_WHITE_ACTIVE = "#FFFFFF"   # لون أبيض واضح عند المرور / الضغط / التحديد
CCI_BG = "#F8FAFC"             # خلفية ناعمة
UI_CSS_VERSION = "cci-tabs-v23"

# ==============================================================================
# ألوان مستويات الجاهزية الثلاثة في شارت التشخيص المنظومي (Gauge - AACRI)
# ==============================================================================
GAUGE_LEVEL_COLORS = {
    "critical": "#8d2f0b",   # نطاق حرج (< 51%): برتقالي غامق
    "moderate": "#d44711",   # نطاق متوسط (51% - 80%): برتقالي فاتح نسبياً
    "high":     "#ec4f13",   # نطاق مرتفع (> 80%): برتقالي فاتح
}
GAUGE_BAR_COLOR = CCI_BG
GAUGE_THRESHOLD_COLOR = CCI_GOLD_BRIGHT

# استخدام خط عربي موحد ومتصل مع بدائل آمنة لمنع تبعثر أو تقطّع الحروف
APP_FONT = "'Bahij TheSansArabic', 'Cairo', 'Tajawal', 'Noto Sans Arabic', Tahoma, 'Segoe UI', Arial, sans-serif"
PLOT_FONT = "Bahij TheSansArabic, Cairo, Tajawal, Noto Sans Arabic, Tahoma, Arial, sans-serif"

FONT_FILES = {
    400: "static/fonts/Bahij_TheSansArabic-Plain.woff2",
    700: "static/fonts/Bahij_TheSansArabic-Bold.woff2",
}
FONT_EMBED = False   # اجعلها True إذا لم تعمل الاستضافة الساكنة (تضمين الخط داخل الصفحة)


@st.cache_resource
def _font_b64(path: str) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode()


def build_font_face_css() -> str:
    css = ""
    for weight, path in FONT_FILES.items():
        if not os.path.exists(path):
            continue
        if FONT_EMBED:
            src = f"url(data:font/woff2;base64,{_font_b64(path)}) format('woff2')"
        else:
            src = f"url('app/{path}') format('woff2')"
        css += (
            f"@font-face {{ font-family: 'Bahij TheSansArabic'; src: {src}; "
            f"font-weight: {weight}; font-style: normal; font-display: swap; }}\n"
        )
    return css


FONT_FACE_CSS = build_font_face_css()


def clean_text(text) -> str:
    if not isinstance(text, str):
        return str(text)
    t = re.sub(r"<[^>]+>", "", text)
    t = html.unescape(t)
    t = t.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", t).strip()


def flat_html(s: str) -> str:
    """يزيل المسافات البادئة والأسطر الفارغة حتى لا يحوّل Markdown الـ HTML إلى كتلة كود."""
    return " ".join(l.strip() for l in s.splitlines() if l.strip())


def bullets_to_html(text: str) -> str:
    items = [re.sub(r"^[-•]\s*", "", l.strip()) for l in text.strip().splitlines() if l.strip()]
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def score_band(score):
    if score >= 80:
        return "مرتفع", "#15803D", "#DCFCE7"
    if score >= 51:
        return "متوسط", "#B45309", "#FEF3C7"
    return "حرج", "#B91C1C", "#FEE2E2"


AXES = [
    ("ti", "البنية التقنية", 0.20, CCI_NAVY),
    ("ed", "الديناميكيات الاقتصادية", 0.15, "#0F766E"),
    ("hc", "رأس المال البشري", 0.30, "#92400E"),
    ("rf", "البيئة التنظيمية والتشريعية", 0.20, "#1E3A8A"),
    ("cd", "المحددات الثقافية والهوياتية", 0.15, CCI_ORANGE_DARK),
]


def axis_counts(dimensions):
    n_dims = len(dimensions)
    n_subs = sum(len(d[2]) for d in dimensions)
    n_vars = sum(len(sd[2]) for d in dimensions for sd in d[2])
    return n_dims, n_subs, n_vars


# ==============================================================================
# المصفوفة الهرمية الكاملة لمؤشر الجاهزية الذكية (AACRI - 5 محاور / 69 متغيراً)
# ==============================================================================
AACRI_HIERARCHY_MATRIX = [
    [
        "ti",
        "1. البنية التقنية والتحول الرقمي الإبداعي (وزن 20%)",
        20.0,
        "المحور الأول | بعدان أساسيان | 4 أبعاد فرعية | 13 متغيراً | وزن المحور: 20%",
        CCI_NAVY,
        "#EFF6FF",
        "#BFDBFE",
        [
            [
                "1.1",
                "جاهزية البنية التحتية السحابية والحاسوبية",
                [
                    [
                        "1.1.1",
                        "سعات وتدفق البيانات الضخمة (Open Big Data) والتخزين",
                        [
                            ["متغير 1.1.1.1: نسبة المؤسسات الثقافية التي تعتمد على الحوسبة السحابية في الإنتاج (% من مسح سنوي).", "%"],
                            ["متغير 1.1.1.2: حجم السعة التخزينية الرقمية المخصصة للمؤسسات الثقافية على السحابة الوطنية (تيرا بايت).", "تيرا بايت"],
                            ["متغير 1.1.1.3: عدد مجموعات البيانات الوطنية المفتوحة القابلة لتدريب النماذج الإبداعية.", "عدد"],
                        ],
                    ],
                    [
                        "1.1.2",
                        "سرعات الإنترنت والاتصال عريض الباند (Broadband) والقدرات الحاسوبية (HPC)",
                        [
                            ["متغير 1.1.2.1: متوسط سرعة الإنترنت النطاق العريض (Mbps) في المراكز الثقافية.", "Mbps"],
                            ["متغير 1.1.2.2: نسبة المؤسسات التي تمتلك إمكانية الوصول لقدرات حاسوبية عالية الأداء (HPC).", "%"],
                            ["متغير 1.1.2.3: نسبة تغطية الألياف الضوئية للمناطق التاريخية والمراكز الحاضنة للإبداع (%).", "%"],
                        ],
                    ],
                ],
            ],
            [
                "1.2",
                "توطين أدوات الذكاء الاصطناعي",
                [
                    [
                        "1.2.1",
                        "توافر منصات محلية مفتوحة المصدر وبرمجيات الدعم",
                        [
                            ["متغير 1.2.1.1: عدد المنصات الرقمية المحلية المفتوحة المصدر لخدمة الفنون والإبداع الرقمي.", "عدد"],
                            ["متغير 1.2.1.2: نسبة الدعم الحكومي الموجه لتطوير برمجيات ومكتبات مفتوحة المصدر (مليون دولار).", "مليون دولار"],
                            ["متغير 1.2.1.3: عدد المطورين المحليين المساهمين في مشاريع الذكاء الاصطناعي الإبداعي المفتوحة.", "عدد"],
                        ],
                    ],
                    [
                        "1.2.2",
                        "دمج النماذج اللغوية الكبيرة (LLMs) وقابلية التشغيل البيني والمعايير الأمنية",
                        [
                            ["متغير 1.2.2.1: عدد النماذج والتطبيقات التوليدية الموطنة محلياً والمدعومة بالبيانات العربية.", "عدد"],
                            ["متغير 1.2.2.2: متوسط درجات اختبارات المعيارية اللغوية والثقافية العربية المطبقة على النماذج الموطنة (مُقاساً عبر مصفوفة تقييم الخبراء أو الاختبارات القياسية NLP Benchmarks) من 100 بند.", "درجة من 100"],
                            ["متغير 1.2.2.3: النسبة المئوية لنجاح تكامل برمجيات الإنتاج الفني مع النماذج الذكية دون أخطاء تقنية (مُقاساً بعدد حالات التكامل الناجحة من إجمالي محاولات الربط).", "%"],
                            ["متغير 1.2.2.4: نسبة المنصات الإبداعية الوطنية الحاصلة على شهادات الأمان السيبراني الدولية (ISO/IEC).", "%"],
                        ],
                    ],
                ],
            ],
        ],
    ],
    [
        "ed",
        "2. الديناميكيات الاقتصادية وسلاسل القيمة الإبداعية (وزن 15%)",
        15.0,
        "المحور الثاني | 3 أبعاد أساسية | 6 أبعاد فرعية | 15 متغيراً | وزن المحور: 15%",
        "#0F766E",
        "#F0FDFA",
        "#99F6E4",
        [
            [
                "2.1",
                "مساهمة الاقتصاد البرتقالي في الناتج المحلي (GDP)",
                [
                    [
                        "2.1.1",
                        "حجم العوائد المالية لقطاع الصناعات الثقافية والإبداعية (CCIs)",
                        [
                            ["متغير 2.1.1.1: النسبة المئوية لمساهمة قطاع (CCIs) في الناتج المحلي الإجمالي (GDP).", "%"],
                            ["متغير 2.1.1.2: إجمالي القيمة المضافة الإجمالية (GVA) للأنشطة الإبداعية (بالعملة المحلية).", "عملة محلية"],
                            ["متغير 2.1.1.3: حجم الاستثمار الحكومي والخاص في البنية التحتية للخوادم ومراكز البيانات الإبداعية (مليون دولار).", "مليون دولار"],
                        ],
                    ],
                    [
                        "2.1.2",
                        "حجم الصادرات الإبداعية وكفاءة سلاسل القيمة",
                        [
                            ["متغير 2.1.2.1: قيمة الصادرات السنوية للسلع والخدمات الإبداعية (قاعدة بيانات UN Comtrade).", "دولار / UN Comtrade"],
                            ["متغير 2.1.2.2: عدد التصاميم الصناعية المودعة محلياً ودولياً في فئات الأزياء، الفنون التطبيقية، والتصميم المعماري سنوياً.", "عدد"],
                            ["متغير 2.1.2.3: معدل النمو السنوي لصادرات الصناعات الإبداعية الثقافية (%).", "%"],
                            ["متغير 2.1.2.4: نسبة التخفيض المئوية في تكاليف الإنتاج والتوزيع الزمنية والمالية للمؤسسات الإبداعية بعد استخدام الذكاء الاصطناعي مقارنة بالعام السابق %.", "%"],
                        ],
                    ],
                ],
            ],
            [
                "2.2",
                "الاستثمار ودعم ريادة الأعمال",
                [
                    [
                        "2.2.1",
                        "حجم تمويل رأس المال المخاطر (VC) للشركات الإبداعية الناشئة",
                        [
                            ["متغير 2.2.1.1: حجم الاستثمار المالي الموجه للمشاريع الناشئة في الاقتصاد البرتقالي (مليون دولار).", "مليون دولار"],
                            ["متغير 2.2.1.2: عدد طلبات تسجيل العلامات التجارية المرتبطة بقطاعات الخدمات الثقافية، الإعلامية، والترفيهية والمستحدثة بالذكاء الاصطناعي سنوياً.", "عدد"],
                            ["متغير 2.2.1.3: عدد صفقات الاستثمار الجريء (Venture Capital) المنعقدة في قطاع التقنيات الإبداعية سنوياً.", "عدد"],
                        ],
                    ],
                    [
                        "2.2.2",
                        "التسهيلات الائتمانية ومؤشر الاحتكار التقني للشركات الكبرى",
                        [
                            ["متغير 2.2.2.1: نسبة القروض المصرفية الميسرة الموجهة للمنشآت الإبداعية الصغيرة والمتوسطة.", "%"],
                            ["متغير 2.2.2.2: عدد الحاضنات ومسرعات الأعمال المتخصصة في دعم الاقتصاد البرتقالي في الدولة.", "عدد"],
                            ["متغير 2.2.2.3: مستوى تركز السوق واعتماد الاقتصاد الإبداعي على منصات Big Tech الأجنبية (مقياس عكسي).", "مقياس عكسي"],
                        ],
                    ],
                ],
            ],
            [
                "2.3",
                "السياحة الثقافية والتكامل الإبداعي",
                [
                    [
                        "2.3.1",
                        "العوائد السياحية المرتبطة بالمنتجات الإبداعية والتراثية",
                        [
                            ["متغير 2.3.1.1: نسبة إنفاق السياح الدوليين والمحليين على اقتناء الفنون والحرف التراثية من إجمالي الإنفاق السياحي.", "%"],
                            ["متغير 2.3.1.2: عدد الفاعليات والمهرجانات الثقافية الكبرى المدرجة في الأجندة السياحية الرسمية.", "عدد"],
                        ],
                    ],
                    [
                        "2.3.2",
                        "اندماج المبدعين المحليين في المنظومة السياحية الكبرى",
                        [
                            ["متغير 2.3.2.1: عدد الشراكات الرسمية بين المنشآت الفندقية/السياحية ومشاغل الحرف والفنانين المحليين.", "عدد"],
                            ["متغير 2.3.2.2: عدد منافذ ومتاجر بيع الفنون والحرف التراثية الرسمية المتاحة فعلياً لكل ألف سائح في المقاصد السياحية الرئيسة.", "منفذ / 1000 سائح"],
                        ],
                    ],
                ],
            ],
        ],
    ],
    [
        "hc",
        "3. رأس المال البشري والمهارات التوليدية (وزن 30%)",
        30.0,
        "المحور الثالث | بعدان أساسيان | 4 أبعاد فرعية | 12 متغيراً | وزن المحور: 30%",
        "#92400E",
        "#FFFBEB",
        "#FDE68A",
        [
            [
                "3.1",
                "جاهزية مهارات القوى العاملة (Upskilling / Reskilling)",
                [
                    [
                        "3.1.1",
                        "التدريب المستمر على الذكاء الاصطناعي وهندسة الأوامر وإدارتها",
                        [
                            ["متغير 3.1.1.1: نسبة العمالة الشابة (15-24 سنة) المشتغلة في المهن الثقافية والإبداعية.", "%"],
                            ["متغير 3.1.1.2: نسبة العاملين الحاصلين على برامج معتمدة في هندسة الأوامر (Prompt Engineering) والتحكم بالمخرجات التوليدية.", "%"],
                            ["متغير 3.1.1.3: نسبة المبدعين المستقلين (Freelancers) المستخدمين للأدوات التوليدية بانتظام في أعمالهم.", "%"],
                        ],
                    ],
                    [
                        "3.1.2",
                        "المرونة المهنية وساعات البرامج التدريبية المتقدمة وإعادة التأهيل",
                        [
                            ["متغير 3.1.2.1: نسبة الكوادر الإبداعية القادرة على اجتياز اختبارات التكيف المهني وبرامج إعادة التأهيل السريع (Reskilling).", "%"],
                            ["متغير 3.1.2.2: عدد الساعات التدريبية المعتمدة المقدمة للمبدعين في التقنيات الرقمية والذكاء الاصطناعي.", "ساعة تدريبية"],
                        ],
                    ],
                ],
            ],
            [
                "3.2",
                "ريادة الأعمال الإبداعية والتعليم البيني",
                [
                    [
                        "3.2.1",
                        "دمج علوم البيانات والفنون والوعي الأخلاقي بالمناهج",
                        [
                            ["متغير 3.2.1.1: عدد الأقسام الجامعية التي تقدم برامج دمج بين التكنولوجيا والفنون.", "عدد"],
                            ["متغير 3.2.1.2: عدد المقررات الدراسية البينية المرتبطة بالاقتصاد الإبداعي في مؤسسات التعليم العالي.", "عدد"],
                            ["متغير 3.2.1.3: متوسط درجات استجابة عينة المبدعين في استبيان قياس الوعي الأخلاقي والمسؤولية تجاه المحتوى المُولَد.", "متوسط درجات"],
                        ],
                    ],
                    [
                        "3.2.2",
                        "شراكات التعاون، الحاضنات، ودعم المبادرات الشبابية والنسائية",
                        [
                            ["متغير 3.2.2.1: عدد اتفاقيات الشراكة الرسمية بين الجامعات ومشاغل الصناعات الثقافية.", "عدد"],
                            ["متغير 3.2.2.2: حجم الإنفاق على المشاريع البحثية المشتركة (R&D) بين التعليم العالي والقطاع الإبداعي.", "قيمة مالية / R&D"],
                            ["متغير 3.2.2.3: نسبة رائدات الأعمال وصانعات المحتوى اللاتي يقدن مشاريع إبداعية ناشئة (%).", "%"],
                            ["متغير 3.2.2.4: عدد الحاضنات الجامعية المخصصة لدعم المشاريع الطلابية الناشئة في مجالات الفنون والتقنية.", "عدد"],
                        ],
                    ],
                ],
            ],
        ],
    ],
    [
        "rf",
        "4. البيئة التنظيمية والتشريعية (الحوكمة الرقمية) (وزن 20%)",
        20.0,
        "المحور الرابع | 3 أبعاد أساسية | 6 أبعاد فرعية | 14 متغيراً | وزن المحور: 20%",
        "#1E3A8A",
        "#EEF2FF",
        "#C7D2FE",
        [
            [
                "4.1",
                "حماية حقوق الملكية الفكرية",
                [
                    [
                        "4.1.1",
                        "فاعلية تشريعات حقوق الطبع والنشر للمحتوى المولد آلياً (GenAI)",
                        [
                            ["متغير 4.1.1.1: تسجيل طلبات البراءات وحقوق الملكية الفكرية السارية.", "عدد / سجل"],
                            ["متغير 4.1.1.2: درجة حماية الملكية الفكرية في تقرير التنافسية العالمية الصادر عن المنتدى الاقتصادي العالمي (WEF).", "درجة / WEF"],
                            ["متغير 4.1.1.3: وجود نصوص تشريعية صريحة للملكية المشتركة بين المبدع البشري وأدوات الذكاء الاصطناعي (0/1).", "مؤشر ثنائي (0/1)"],
                            ["متغير 4.1.1.4: وجود أطر قانونية واضحة تحدد المسؤولية (Liability) عن أضرار المحتوى الخوارزمي.", "إطار قانوني"],
                        ],
                    ],
                    [
                        "4.1.2",
                        "آليات إنفاذ قوانين الملكية والتصدي للقرصنة الرقمية",
                        [
                            ["متغير 4.1.2.1: عدد القضايا والنزاعات المتعلقة بالملكية الفكرية الرقمية التي تم الفصل فيها بنجاح قضائياً.", "عدد"],
                            ["متغير 4.1.2.2: نسبة القضايا والمخالفات الرقمية التي تم تتبعها والبت فيها قانونياً بنجاح من إجمالي البلاغات المسجلة سنوياً.", "%"],
                        ],
                    ],
                ],
            ],
            [
                "4.2",
                "أطر الشفافية والإفصاح",
                [
                    [
                        "4.2.1",
                        "اللوائح التنظيمية للتعامل مع منصات البث والشركات التقنية الكبرى",
                        [
                            ["متغير 4.2.1.1: عدد التشريعات الصادرة لإلزام المنصات بالوسم المائي (Watermarking) للمحتوى الآلي.", "عدد"],
                            ["متغير 4.2.1.2: وجود قوانين منع الممارسات الاحتكارية الرقمية (Digital Antitrust) لحماية صناع المحتوى المحلي.", "إطار تشريعي"],
                        ],
                    ],
                    [
                        "4.2.2",
                        "حوكمة البيانات ومواءمتها مع أهداف التنمية المستدامة (SDGs)",
                        [
                            ["متغير 4.2.2.1: وجود قانون وطني سارٍ لحماية بيانات المستهلكين والمبدعين الرقمية.", "قانون وطني"],
                            ["متغير 4.2.2.2: عدد سياسات الذكاء الاصطناعي الوطنية المنسجمة مع أهداف التنمية المستدامة (SDGs).", "عدد"],
                        ],
                    ],
                ],
            ],
            [
                "4.3",
                "أطر التحفيز الضريبي والمؤسسي",
                [
                    [
                        "4.3.1",
                        "الحوافز والسياسات الضريبية الموجهة للصناعات الثقافية",
                        [
                            ["متغير 4.3.1.1: وجود إعفاءات أو تخفيضات ضريبية للمنشآت والمشاريع الناشئة العاملة في الاقتصاد البرتقالي (0/1).", "مؤشر ثنائي (0/1)"],
                            ["متغير 4.3.1.2: قيمة الحزم التحفيزية المالية الموجهة لدعم الإنتاج الثقافي المحلي (بالمليون دولار).", "مليون دولار"],
                        ],
                    ],
                    [
                        "4.3.2",
                        "التنسيق المؤسسي بين قطاعات الثقافة والتقنية والاقتصاد",
                        [
                            ["متغير 4.3.2.1: وجود لجنة وطنية عليا أو منصة تنسيقية مشتركة بين وزارات الثقافة والاتصالات والاقتصاد (0/1).", "مؤشر ثنائي (0/1)"],
                            ["متغير 4.3.2.2: متوسط تقييم خبراء الإدارة والثقافة لفاعلية اللجان والمنصات التنسيقية المشتركة بين وزارات الثقافة والاتصالات.", "متوسط تقييم"],
                        ],
                    ],
                ],
            ],
        ],
    ],
    [
        "cd",
        "5. المحددات الثقافية والهوياتية والأمن الثقافي (وزن 15%)",
        15.0,
        "المحور الخامس | 3 أبعاد أساسية | 6 أبعاد فرعية | 15 متغيراً | وزن المحور: 15%",
        CCI_ORANGE_DARK,
        "#FFF7ED",
        "#FED7AA",
        [
            [
                "5.1",
                "السيادة السردية وحماية المحتوى",
                [
                    [
                        "5.1.1",
                        "حجم الإنتاج الثقافي الرقمي الموطن باللغة العربية والملامح المحلية",
                        [
                            ["متغير 5.1.1.1: نسبة المحتوى الثقافي الرقمي المتاح باللغة العربية على المنصات الرقمية مقارنة باللغات الأخرى.", "%"],
                            ["متغير 5.1.1.2: معدل خلو المخرجات التوليدية من التحيز الثقافي والنمطية الغربية من إجمالي عينة عشوائية تم توليدها واختبارها محلياً.", "معدل / %"],
                        ],
                    ],
                    [
                        "5.1.2",
                        "الوعي المجتمعي والتقبل النقدي للاستهلاك الثقافي الرقمي",
                        [
                            ["متغير 5.1.2.1: نسبة الإنفاق المحلي للأسرة أو الأفراد على اقتناء المنتجات والمحتوى الإبداعي ذي الهوية الوطنية مقارنة بالاستهلاك الأجنبي من بيانات أجهزة الإحصاء الوطنية).", "%"],
                            ["متغير 5.1.2.2: معدل نمو التفاعل الجماهيري مع المنصات والمنتجات الثقافية الرقمية ذات الهوية المحلية (%).", "%"],
                        ],
                    ],
                ],
            ],
            [
                "5.2",
                "رقمنة التراث اللامادي والمادي",
                [
                    [
                        "5.2.1",
                        "الأرشيف الرقمي وقواعد البيانات الوطنية للأصول التراثية",
                        [
                            ["متغير 5.2.1.1: نسبة المواقع التراثية، المتاحف، والمكتوزات الثقافية التي تمت أرشفتها ووضعت في قواعد بيانات (3D/Digital Archives).", "%"],
                            ["متغير 5.2.1.2: عدد القطع التراثية والمخطوطات والمأثورات الشعبية الموثقة رقمياً ومتاحة للجمهور عبر بوابات مفتوحة.", "عدد"],
                        ],
                    ],
                    [
                        "5.2.2",
                        "توظيف التراث الرقمي واستمرارية النسخ الاحتياطي",
                        [
                            ["متغير 5.2.2.1: عدد المبادرات الوطنية المخصصة لتغذية النماذج اللغوية والبصرية بالبيانات التاريخية والثقافية العربية الموثوقة.", "عدد"],
                            ["متغير 5.2.2.2: وجود مراكز وطنية مؤمنة للنسخ الاحتياطي الآلي للأصول الرقمية الثقافية (0/1).", "مؤشر ثنائي (0/1)"],
                        ],
                    ],
                ],
            ],
            [
                "5.3",
                "الدبلوماسية الثقافية والقوة الناعمة",
                [
                    [
                        "5.3.1",
                        "الترويج الدولي للمنتج الثقافي الإبداعي عبر المنصات الرقمية",
                        [
                            ["متغير 5.3.1.1: عدد المعارض والمهرجانات الثقافية الافتراضية الدولية المنظمة للترويج للهوية الثقافية سنوياً.", "عدد"],
                            ["متغير 5.3.1.2: عدد طلبات الحماية الدولية المودعة من قِبل المبدعين والشركات الوطنية عبر نظام مدريد للعلامات وتصاميم لاهاي.", "عدد"],
                            ["متغير 5.3.1.3: عدد الزيارات/ التفاعلات الدولية (بالمليون) على المنصات الإبداعية الوطنية الرسمية عبر شبكة الإنترنت.", "مليون زيارة/تفاعل"],
                        ],
                    ],
                    [
                        "5.3.2",
                        "الشراكات الثقافية العابرة للحدود وتبادل الخبرات المبتكرة",
                        [
                            ["متغير 5.3.2.1: عدد الاتفاقيات والشراكات الدولية المبرمة بين المؤسسات الثقافية الوطنية والمراكز العالمية للإبداع الرقمي.", "عدد"],
                            ["متغير 5.3.2.2: حجم المشاركات العربية في المؤتمرات والفعاليات الدولية المعنية بمستقبل الفنون والذكاء الاصطناعي.", "حجم المشاركات"],
                        ],
                    ],
                ],
            ],
        ],
    ],
]

# ------------------------------------------------------------------------------
# تنسيق الشريط العلوي (التبويبات): بعرض الشاشة ومتجاوب 100% بين اللابتوب والموبايل
# ------------------------------------------------------------------------------
TABS_RULES = f"""
/* ---- تمدد حاوية التبويبات بعرض الشاشة كاملاً ---- */
div[data-testid="stTabs"],
div.stTabs {{
    width: 100% !important;
    max-width: 100% !important;
    min-width: 100% !important;
    direction: rtl !important;
    border: none !important;
    margin: 0 !important;
    padding: 0 !important;
}}

div[data-testid="stTabs"] > div,
div[data-testid="stTabs"] [data-baseweb="tabs"],
div.stTabs [data-baseweb="tabs"] {{
    width: 100% !important;
    max-width: 100% !important;
}}

/* ---- إخفاء الخط السفلي لـ BaseWeb نهائياً ---- */
div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
div[data-testid="stTabs"] [data-baseweb="tab-border"] {{
    display: none !important;
    visibility: hidden !important;
    height: 0 !important;
    opacity: 0 !important;
    background-color: transparent !important;
}}

/* ---- التنسيق الأساسي لشريط التبويبات المتناسق مع الخلفية ---- */
html body div[data-testid="stTabs"] [data-baseweb="tab-list"],
html body [role="tablist"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: stretch !important;
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    gap: 6px !important;
    padding: 8px !important;
    margin: 0 0 16px 0 !important;
    background: linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%) !important;
    border: 2px solid {CCI_GOLD_BRIGHT} !important;
    border-radius: 12px !important;
    box-shadow: 0 8px 25px rgba(10, 25, 47, 0.22) !important;
    direction: rtl !important;
}}

/* الحاوية الداخلية إن وجدت في بعض إصدارات Streamlit */
div[data-testid="stTabs"] [data-baseweb="tab-list"] > div,
div[data-testid="stTabs"] [data-baseweb="tab-list"] [role="tablist"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 6px !important;
    padding: 0 !important;
    margin: 0 !important;
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    direction: rtl !important;
}}

/* ---- شاشات اللابتوب والكمبيوتر (> 768px): توزيع متساوٍ بعرض الشاشة الكامل ---- */
@media (min-width: 769px) {{
    html body div[data-testid="stTabs"] [data-baseweb="tab-list"],
    html body [role="tablist"] {{
        justify-content: space-between !important;
        overflow: visible !important;
    }}

    div[data-testid="stTabs"] [data-baseweb="tab-list"] > div,
    div[data-testid="stTabs"] [data-baseweb="tab-list"] [role="tablist"] {{
        flex: 1 1 100% !important;
        width: 100% !important;
    }}

    html body div[data-testid="stTabs"] button[role="tab"],
    html body div[data-testid="stTabs"] button[baseweb="tab"],
    html body [role="tablist"] [role="tab"] {{
        flex: 1 1 0% !important;
        min-width: 0 !important;
        width: 100% !important;
        max-width: none !important;
        height: auto !important;
        min-height: 48px !important;
        margin: 0 !important;
        padding: 8px 6px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        border: 1.5px solid rgba(251, 191, 36, 0.45) !important;
        border-radius: 8px !important;
        font-family: {APP_FONT} !important;
        font-weight: 700 !important;
        font-size: 15.5px !important;
        line-height: 1.4 !important;
        letter-spacing: 0 !important;
        word-spacing: normal !important;
        text-align: center !important;
        white-space: normal !important;
        outline: none !important;
        box-shadow: none !important;
        transition: all 0.2s ease !important;
        cursor: pointer !important;
    }}

    html body div[data-testid="stTabs"] button[role="tab"] *,
    html body [role="tablist"] [role="tab"] * {{
        white-space: normal !important;
        letter-spacing: 0 !important;
        word-spacing: normal !important;
    }}
}}

/* ---- شاشات الموبايل والتابلت الصغير (<= 768px): تمرير أفقي واضح بلا تقطيع ---- */
@media (max-width: 768px) {{
    html body div[data-testid="stTabs"] [data-baseweb="tab-list"],
    html body [role="tablist"] {{
        overflow-x: auto !important;
        overflow-y: hidden !important;
        justify-content: flex-start !important;
        padding: 8px !important;
        gap: 8px !important;
        -webkit-overflow-scrolling: touch !important;
        scrollbar-width: thin !important;
        scrollbar-color: {CCI_GOLD_BRIGHT} {CCI_NAVY} !important;
    }}

    html body div[data-testid="stTabs"] [data-baseweb="tab-list"]::-webkit-scrollbar,
    html body [role="tablist"]::-webkit-scrollbar {{
        height: 4px !important;
    }}
    html body div[data-testid="stTabs"] [data-baseweb="tab-list"]::-webkit-scrollbar-track,
    html body [role="tablist"]::-webkit-scrollbar-track {{
        background: rgba(255, 255, 255, 0.1) !important;
        border-radius: 4px !important;
    }}
    html body div[data-testid="stTabs"] [data-baseweb="tab-list"]::-webkit-scrollbar-thumb,
    html body [role="tablist"]::-webkit-scrollbar-thumb {{
        background: {CCI_GOLD_BRIGHT} !important;
        border-radius: 4px !important;
    }}

    div[data-testid="stTabs"] [data-baseweb="tab-list"] > div,
    div[data-testid="stTabs"] [data-baseweb="tab-list"] [role="tablist"] {{
        flex: 0 0 auto !important;
        width: max-content !important;
        gap: 8px !important;
    }}

    html body div[data-testid="stTabs"] button[role="tab"],
    html body div[data-testid="stTabs"] button[baseweb="tab"],
    html body [role="tablist"] [role="tab"] {{
        flex: 0 0 auto !important;
        min-width: max-content !important;
        width: auto !important;
        max-width: none !important;
        height: auto !important;
        min-height: 42px !important;
        margin: 0 !important;
        padding: 8px 14px !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        border: 1.5px solid rgba(251, 191, 36, 0.55) !important;
        border-radius: 8px !important;
        font-family: {APP_FONT} !important;
        font-weight: 700 !important;
        font-size: 13px !important;
        line-height: 1.4 !important;
        letter-spacing: 0 !important;
        word-spacing: normal !important;
        text-align: center !important;
        white-space: nowrap !important;
        outline: none !important;
        box-shadow: none !important;
    }}

    html body div[data-testid="stTabs"] button[role="tab"] *,
    html body [role="tablist"] [role="tab"] * {{
        white-space: nowrap !important;
        display: inline !important;
        letter-spacing: 0 !important;
        word-spacing: normal !important;
    }}

    /* إخفاء زر السهم الجانبي التلقائي لـ BaseWeb الذي يغطي التبويبات في الموبايل */
    div[data-testid="stTabs"] button[aria-label*="scroll"],
    div[data-testid="stTabs"] [data-baseweb="tab-list"] ~ button {{
        display: none !important;
    }}
}}

/* ---- تنسيق النصوص والأيقونات داخل التبويبات ---- */
div[data-testid="stTabs"] button[role="tab"] *,
html body [role="tablist"] [role="tab"] * {{
    font-family: {APP_FONT} !important;
    font-size: inherit !important;
    line-height: inherit !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
    text-align: center !important;
    margin: 0 !important;
}}
"""

TABS_COLOR_RULES = f"""
/* الوضع العادي: خلفية داكنة متسقة مع نص ذهبي مشرق واضح */
html body [data-baseweb="tab-list"] button[role="tab"],
html body [data-baseweb="tab-list"] button[role="tab"] *,
html body [role="tablist"] [role="tab"],
html body [role="tablist"] [role="tab"] * {{
    color: {CCI_GOLD_BRIGHT} !important;
    -webkit-text-fill-color: {CCI_GOLD_BRIGHT} !important;
    opacity: 1 !important;
}}

html body [data-baseweb="tab-list"] button[role="tab"],
html body [role="tablist"] [role="tab"] {{
    background: linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%) !important;
}}

html body [data-baseweb="tab-list"] button[role="tab"] *,
html body [role="tablist"] [role="tab"] * {{
    background: transparent !important;
}}

/* عند المرور أو الضغط أو التركيز أو التحديد: لون أبيض واضح مع خلفية بارزة */
html body [data-baseweb="tab-list"] button[role="tab"]:is(:hover, :active, :focus-visible, [aria-selected="true"]),
html body [data-baseweb="tab-list"] button[role="tab"]:is(:hover, :active, :focus-visible, [aria-selected="true"]) *,
html body [role="tablist"] [role="tab"]:is(:hover, :active, :focus-visible, [aria-selected="true"]),
html body [role="tablist"] [role="tab"]:is(:hover, :active, :focus-visible, [aria-selected="true"]) * {{
    color: {CCI_WHITE_ACTIVE} !important;
    -webkit-text-fill-color: {CCI_WHITE_ACTIVE} !important;
}}

html body [data-baseweb="tab-list"] button[role="tab"]:hover,
html body [role="tablist"] [role="tab"]:hover {{
    background: linear-gradient(135deg, {CCI_NAVY_HOVER} 0%, {CCI_ORANGE_MID} 100%) !important;
    border-color: {CCI_GOLD_BRIGHT} !important;
}}

html body [data-baseweb="tab-list"] button[role="tab"][aria-selected="true"],
html body [role="tablist"] [role="tab"][aria-selected="true"] {{
    background: linear-gradient(135deg, {CCI_ORANGE_MID} 0%, {CCI_ORANGE_LIGHT} 100%) !important;
    font-weight: 800 !important;
    border: 2px solid {CCI_GOLD_BRIGHT} !important;
    box-shadow: 0 4px 15px rgba(180, 83, 9, 0.45) !important;
}}
"""

TABS_RULES = TABS_RULES + TABS_COLOR_RULES
TABS_CSS = f"<style id='cci-tabs-{UI_CSS_VERSION}'>{TABS_RULES}</style>"

TABS_GUARD_JS = """
(function () {
  var W = window;
  var P = window;
  if (W.__cciTabsObserver) { try { W.__cciTabsObserver.disconnect(); } catch (e) {} }
  var BASE_BG = '%BASE_BG%';
  var HOVER_BG = '%HOVER%';
  var ACTIVE_BG = '%ACTIVE_BG%';
  var GOLD = '%GOLD%';
  var WHITE = '%WHITE%';
  var SEL = '[role="tablist"] [role="tab"]';

  function setColor(el, c) {
    el.style.setProperty('color', c, 'important');
    el.style.setProperty('-webkit-text-fill-color', c, 'important');
    el.style.setProperty('letter-spacing', '0', 'important');
    el.style.setProperty('word-spacing', 'normal', 'important');
  }

  function paint(btn, hot) {
    var sel = btn.getAttribute('aria-selected') === 'true';
    var c = (sel || hot) ? WHITE : GOLD;
    setColor(btn, c);
    if (sel) {
      btn.style.setProperty('background', ACTIVE_BG, 'important');
    } else if (hot) {
      btn.style.setProperty('background', HOVER_BG, 'important');
    } else {
      btn.style.setProperty('background', BASE_BG, 'important');
    }
    btn.querySelectorAll('*').forEach(function (n) { setColor(n, c); });
  }

  function saveActiveTabToUrl(idx) {
    try {
      var u = new URL(P.location.href);
      u.searchParams.set('tab', String(idx));
      P.history.replaceState({}, '', u.toString());
    } catch (e) {}
  }

  function triggerNativeTabClick(tabEl) {
    if (!tabEl) return;
    tabEl.focus();
    tabEl.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: P }));
    tabEl.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true, view: P }));
    tabEl.click();
  }

  function goToTab(idx, shouldScroll) {
    var tabs = P.document.querySelectorAll(SEL);
    if (tabs && idx >= 0 && idx < tabs.length && tabs[idx]) {
      triggerNativeTabClick(tabs[idx]);
      saveActiveTabToUrl(idx);
      setTimeout(run, 30);
      setTimeout(run, 120);
      if (P.innerWidth <= 768) {
        try { tabs[idx].scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' }); } catch (e) {}
      }
      if (shouldScroll) {
        var tabList = P.document.querySelector('[role="tablist"]');
        if (tabList) {
          try { tabList.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {}
        }
      }
    }
  }

  function restoreTabFromUrl() {
    if (P.__cciTabRestored) return;
    try {
      var u = new URL(P.location.href);
      var t = u.searchParams.get('tab');
      if (t !== null && t !== '0') {
        var idx = parseInt(t, 10);
        var tabs = P.document.querySelectorAll(SEL);
        if (!isNaN(idx) && tabs && tabs[idx]) {
          P.__cciTabRestored = true;
          triggerNativeTabClick(tabs[idx]);
          setTimeout(run, 40);
        }
      } else {
        P.__cciTabRestored = true;
      }
    } catch (e) {}
  }

  function cardToIndex(card) {
    var idx = parseInt(card.getAttribute('data-cci-tab'), 10);
    if (!isNaN(idx)) return idx;
    var all = Array.prototype.slice.call(P.document.querySelectorAll('.home-section-card'));
    var pos = all.indexOf(card);
    return pos >= 0 ? pos + 1 : -1;
  }
  function findCard(ev) {
    return ev.target && ev.target.closest ? ev.target.closest('.home-section-card') : null;
  }
  if (P.__cciCardClick) P.document.removeEventListener('click', P.__cciCardClick, true);
  if (P.__cciCardKey)   P.document.removeEventListener('keydown', P.__cciCardKey, true);

  P.__cciCardClick = function (ev) {
    var card = findCard(ev);
    if (!card) return;
    ev.preventDefault();
    var idx = cardToIndex(card);
    if (idx >= 0) goToTab(idx, true);
  };
  P.__cciCardKey = function (ev) {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    var card = findCard(ev);
    if (!card) return;
    ev.preventDefault();
    var idx = cardToIndex(card);
    if (idx >= 0) goToTab(idx, true);
  };
  P.document.addEventListener('click', P.__cciCardClick, true);
  P.document.addEventListener('keydown', P.__cciCardKey, true);

  function run() {
    P.document.querySelectorAll('[data-baseweb="tab-highlight"], [data-baseweb="tab-border"]')
      .forEach(function (el) { el.style.setProperty('display', 'none', 'important'); });

    P.document.querySelectorAll(SEL).forEach(function (b, idx) {
      b.setAttribute('data-tab-index', String(idx));
      paint(b, b.matches(':hover'));
      if (!b.__cciBound) {
        b.__cciBound = 1;
        b.addEventListener('pointerenter', function () { paint(b, true); });
        b.addEventListener('pointerleave', function () { paint(b, false); });
        b.addEventListener('pointerdown',  function () { paint(b, true); });
        b.addEventListener('pointerup',    function () { paint(b, false); });
        b.addEventListener('click', function () {
          saveActiveTabToUrl(idx);
          setTimeout(run, 0);
          if (P.innerWidth <= 768) {
            try { b.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' }); } catch (e) {}
          }
        });
      }
    });
  }

  var queued = false;
  function schedule() {
    if (queued) return;
    queued = true;
    P.requestAnimationFrame(function () { queued = false; run(); });
  }

  run();
  setTimeout(function () { restoreTabFromUrl(); run(); }, 120);
  setTimeout(run, 400);
  setTimeout(run, 900);

  W.__cciTabsObserver = new MutationObserver(schedule);
  W.__cciTabsObserver.observe(P.document.body, {
    childList: true, subtree: true,
    attributes: true, attributeFilter: ['aria-selected']
  });
})();
"""

SOUND_JS = r"""
(function () {
  var W = window, D = document;
  if (W.__cciSound && W.__cciSound.dispose) { try { W.__cciSound.dispose(); } catch (e) {} }

  var VOLUME = 0.6;
  var MAP = { tab: 'tin', card: 'whoosh', summary: 'pop', download: 'pop', button: 'tick', control: 'tick' };
  var STORE_KEY = 'cci_sound_enabled';
  var MIN_GAP_MS = 45;

  var ctx = null, master = null, noiseBuf = null, lastAt = 0, unlocked = false;

  function enabled() { try { return W.localStorage.getItem(STORE_KEY) !== '0'; } catch (e) { return true; } }
  function setEnabled(v) { try { W.localStorage.setItem(STORE_KEY, v ? '1' : '0'); } catch (e) {} }

  function getCtx() {
    if (!ctx) {
      var AC = W.AudioContext || W.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = VOLUME;
      master.connect(ctx.destination);
    }
    if (ctx.state === 'suspended') {
      var p = ctx.resume();
      if (p && p.catch) p.catch(function () {});
    }
    return ctx;
  }

  function unlock() {
    if (unlocked) return;
    var c = getCtx();
    if (!c) return;
    try {
      var b = c.createBuffer(1, 1, 22050), s = c.createBufferSource();
      s.buffer = b; s.connect(master); s.start(0);
      unlocked = true;
    } catch (e) {}
  }

  function env(g, t, peak, dur) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t + 0.004);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  }

  function tone(type, f0, f1, t, dur, peak, lp) {
    var o = ctx.createOscillator(), g = ctx.createGain(), f = ctx.createBiquadFilter();
    o.type = type;
    o.frequency.setValueAtTime(f0, t);
    if (f1 && f1 !== f0) o.frequency.exponentialRampToValueAtTime(f1, t + dur * 0.8);
    f.type = 'lowpass'; f.frequency.value = lp || 4000;
    env(g, t, peak, dur);
    o.connect(f); f.connect(g); g.connect(master);
    o.start(t); o.stop(t + dur + 0.02);
  }

  var SOUNDS = {
    tick: function (t) { tone('sine', 1900, 750, t, 0.05, 0.16, 3500); },
    pop:  function (t) { tone('sine', 560, 240, t, 0.09, 0.20, 2500); },
    tin:  function (t) { tone('sine', 1320, 1320, t, 0.22, 0.10, 5000); tone('sine', 1980, 1980, t, 0.16, 0.05, 6000); },
    whoosh: function (t) {
      if (!noiseBuf) {
        var n = Math.floor(ctx.sampleRate * 0.3);
        noiseBuf = ctx.createBuffer(1, n, ctx.sampleRate);
        var d = noiseBuf.getChannelData(0);
        for (var i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
      }
      var s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      s.buffer = noiseBuf;
      f.type = 'bandpass'; f.Q.value = 1.1;
      f.frequency.setValueAtTime(350, t);
      f.frequency.exponentialRampToValueAtTime(2600, t + 0.2);
      env(g, t, 0.14, 0.24);
      s.connect(f); f.connect(g); g.connect(master);
      s.start(t); s.stop(t + 0.28);
    }
  };

  function play(name) {
    if (!enabled()) return;
    var now = Date.now();
    if (now - lastAt < MIN_GAP_MS) return;
    lastAt = now;
    var c = getCtx();
    if (!c || !SOUNDS[name]) return;
    try { SOUNDS[name](c.currentTime + 0.001); } catch (e) {}
  }

  var SEL = 'button, [role="tab"], [role="button"], [role="option"], .home-section-card, summary, ' +
            '[data-baseweb="select"], label[data-baseweb="radio"], label[data-baseweb="checkbox"]';

  function classify(el) {
    if (el.closest('#cci-sound-toggle')) return null;
    if (el.closest('[role="tab"]')) return MAP.tab;
    if (el.closest('.home-section-card')) return MAP.card;
    if (el.closest('summary')) return MAP.summary;
    if (el.closest('.stDownloadButton, [data-testid="stDownloadButton"]')) return MAP.download;
    if (el.closest('button, [role="button"]')) return MAP.button;
    return MAP.control;
  }

  function handle(target) {
    if (!target || !target.closest) return;
    var el = target.closest(SEL);
    if (!el || el.disabled || el.getAttribute('aria-disabled') === 'true') return;
    var name = classify(el);
    if (name) play(name);
  }

  function onDown(ev) { unlock(); handle(ev.target); }
  function onKey(ev) {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    handle(D.activeElement);
  }

  function buildToggle() {
    var old = D.getElementById('cci-sound-toggle');
    if (old) old.remove();
    var b = D.createElement('button');
    b.id = 'cci-sound-toggle';
    b.type = 'button';
    b.setAttribute('aria-label', 'تشغيل أو كتم أصوات المنصة');
    b.style.cssText = 'position:fixed;bottom:14px;left:14px;z-index:99999;width:38px;height:38px;' +
      'border-radius:50%;border:1.5px solid #FBBF24;background:#0A192F;color:#FBBF24;font-size:17px;' +
      'line-height:1;cursor:pointer;box-shadow:0 4px 12px rgba(0,0,0,.25);padding:0;' +
      'display:flex;align-items:center;justify-content:center;';
    function paint() {
      b.textContent = enabled() ? '🔊' : '🔇';
      b.title = enabled() ? 'كتم الأصوات' : 'تشغيل الأصوات';
    }
    paint();
    b.addEventListener('click', function () {
      var on = !enabled();
      setEnabled(on);
      paint();
      if (on) { unlock(); play('pop'); }
    });
    D.body.appendChild(b);
  }

  D.addEventListener('pointerdown', onDown, true);
  D.addEventListener('keydown', onKey, true);
  D.addEventListener('touchend', unlock, true);
  buildToggle();

  W.__cciSound = {
    play: play,
    dispose: function () {
      D.removeEventListener('pointerdown', onDown, true);
      D.removeEventListener('keydown', onKey, true);
      D.removeEventListener('touchend', unlock, true);
      var old = D.getElementById('cci-sound-toggle');
      if (old) old.remove();
    }
  };
})();
"""


def inject_tabs_css():
    """يحقن CSS والسكربت في الصفحة الأم ليبقيا فعّالين بعد كل إعادة تشغيل."""
    st.markdown(TABS_CSS, unsafe_allow_html=True)

    guard_js = (
        TABS_GUARD_JS
        .replace("%BASE_BG%", f"linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%)")
        .replace("%HOVER%", f"linear-gradient(135deg, {CCI_NAVY_HOVER} 0%, {CCI_ORANGE_MID} 100%)")
        .replace("%ACTIVE_BG%", f"linear-gradient(135deg, {CCI_ORANGE_MID} 0%, {CCI_ORANGE_LIGHT} 100%)")
        .replace("%GOLD%", CCI_GOLD_BRIGHT)
        .replace("%WHITE%", CCI_WHITE_ACTIVE)
    )

    components.html(
        f"""
        <script>
        (function() {{
            var doc = window.parent.document;

            doc.querySelectorAll('style[id^="cci-tabs-css-"], script[id^="cci-tabs-guard-"], script[id^="cci-sound-"], style[id^="cci-tabs-"]')
               .forEach(function (n) {{ n.remove(); }});

            var st = doc.createElement('style');
            st.id = 'cci-tabs-css-{UI_CSS_VERSION}';
            st.textContent = {json.dumps(TABS_RULES)};
            doc.head.appendChild(st);

            var sc = doc.createElement('script');
            sc.id = 'cci-tabs-guard-{UI_CSS_VERSION}';
            sc.textContent = {json.dumps(guard_js)};
            doc.head.appendChild(sc);

            var ss = doc.createElement('script');
            ss.id = 'cci-sound-{UI_CSS_VERSION}';
            ss.textContent = {json.dumps(SOUND_JS)};
            doc.head.appendChild(ss);
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


def sync_session_browser_backup():
    """حفظ نسخة احتياطية من حالة الجلسة في localStorage بالمتصفح لدعم الثبات عند التحديث."""
    backup_payload = json.dumps({
        "history_state": st.session_state.get("history_state", []),
        "simulated_results": {
            k: {
                "country": v.get("country"),
                "simulated_val": v.get("simulated_val"),
                "delta": v.get("delta"),
                "scenario": v.get("scenario"),
                "analysis_text": v.get("analysis_text"),
                "action_plan": v.get("action_plan"),
            }
            for k, v in st.session_state.get("simulated_results_dict", {}).items()
        },
        "decision_results": st.session_state.get("decision_results_dict", {}),
    }, ensure_ascii=False)

    components.html(
        f"""
        <script>
        (function() {{
            try {{
                var data = {backup_payload};
                window.parent.localStorage.setItem('cci_platform_state_v1', JSON.stringify(data));
            }} catch (e) {{}}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


CUSTOM_CSS = f"""
<style>
{FONT_FACE_CSS}

/* إخفاء شريط أدوات Streamlit العلوي وأي هامش علوي زائد */
header,
.stAppToolbar,
div[data-testid="stHeader"],
div[data-testid="stDecoration"] {{
    visibility: hidden !important;
    display: none !important;
    height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
}}

/* إخفاء إطارات السكربت المخفية دون إيقاف تنفيذ JavaScript */
iframe[height="0"] {{
    position: absolute !important;
    width: 0 !important;
    height: 0 !important;
    border: 0 !important;
    opacity: 0 !important;
    pointer-events: none !important;
    margin: 0 !important;
    padding: 0 !important;
}}

/* قواعد أساسية لمنع تبعثر أو تقطّع الحروف العربية وتفعيل وصل الحروف */
html, body, [class*="css"] {{
    font-family: {APP_FONT} !important;
    direction: rtl !important;
    text-align: right !important;
    unicode-bidi: isolate !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
    font-variant-ligatures: normal !important;
    font-feature-settings: "liga" 1, "calt" 1, "kern" 1 !important;
    background-color: {CCI_BG} !important;
    margin-top: 0 !important;
    padding-top: 0 !important;
    text-rendering: optimizeLegibility !important;
    -webkit-font-smoothing: antialiased !important;
}}

.stApp p, .stApp label, .stApp li, .stApp td, .stApp th, .stApp h1, .stApp h2, .stApp h3,
.stApp h4, .stApp h5, .stApp h6, .stApp input, .stApp textarea, .stApp select,
.stApp button, .stApp a, .stApp div[data-baseweb] {{
    font-family: {APP_FONT} !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
    font-variant-ligatures: normal !important;
    font-feature-settings: "liga" 1, "calt" 1, "kern" 1 !important;
}}

/* حماية مفاتيح وأيقونات Streamlit (مثل expander و Material Icons) من تسرب أسماء الأيقونات أو تراكبها */
[data-testid="stExpander"] summary {{
    direction: rtl !important;
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    gap: 8px !important;
}}
[data-testid="stExpander"] summary svg,
[data-testid="stExpander"] summary [data-testid="stIconMaterial"],
[data-testid="stExpander"] summary span:has(svg) {{
    flex-shrink: 0 !important;
    font-family: 'Material Symbols Rounded', 'Material Icons', sans-serif !important;
}}
[data-testid="stExpander"] summary span[data-testid="stIconMaterial"] {{
    font-size: 0 !important;
    width: 1.25rem !important;
    overflow: hidden !important;
}}
[data-testid="stExpander"] summary span[data-testid="stIconMaterial"]::before {{
    content: "▾";
    font-size: 16px !important;
    font-family: {APP_FONT} !important;
    line-height: 1 !important;
}}
.google-material-icons,
[data-testid="stIconMaterial"] {{
    font-family: 'Material Symbols Rounded', 'Material Icons' !important;
}}

/* معالجة اتجاه وحواف حقول الإدخال وكلمات المرور ومنع تسرب أو تقطّع الحروف/الرموز */
div[data-testid="stTextInput"],
div[data-testid="stTextInput"] > div,
div[data-testid="stTextInput"] div[data-baseweb="input"],
div[data-testid="stTextInput"] div[data-baseweb="base-input"] {{
    direction: rtl !important;
    border-radius: 10px !important;
}}

div[data-testid="stTextInput"] input {{
    direction: rtl !important;
    unicode-bidi: plaintext !important;
    text-align: right !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
    font-family: {APP_FONT} !important;
    overflow: hidden !important;
}}

div[data-testid="stTextInput"] input::placeholder {{
    direction: rtl !important;
    text-align: right !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
    font-family: {APP_FONT} !important;
}}

div[data-testid="stTextInput"] button,
div[data-testid="stTextInput"] button *,
[data-testid="InputInstructions"] {{
    font-family: 'Material Symbols Rounded', 'Material Icons', sans-serif !important;
    overflow: visible !important;
}}

.stApp {{
    background-color: {CCI_BG} !important;
    direction: rtl !important;
    text-align: right !important;
    overflow-x: hidden !important;
}}

[data-testid="stAppViewContainer"],
section[data-testid="stMain"],
.main {{
    padding-top: 0 !important;
    margin-top: 0 !important;
}}

.block-container,
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"] {{
    width: 100% !important;
    max-width: 100% !important;
    padding-top: 0.45rem !important;
    padding-bottom: 1.5rem !important;
    padding-left: 1.25rem !important;
    padding-right: 1.25rem !important;
    margin-top: 0 !important;
}}

div.stMarkdown, div.stText, div.stSelectbox, div.stSlider, div.stDataFrame, div.stTable {{
    direction: rtl !important;
    text-align: right !important;
}}

/* فرض محاذاة اليمين على كافة عناصر القوائم المنسدلة والقوائم المنبثقة */
div[data-baseweb="select"] *,
div[data-baseweb="popover"] *,
ul[data-baseweb="menu"] *,
div[role="listbox"] *,
div[role="option"] {{
    direction: rtl !important;
    text-align: right !important;
    letter-spacing: 0 !important;
    word-spacing: normal !important;
}}

/* بطاقات التبويب الرئيسي */
.home-hero-card {{
    background: linear-gradient(135deg, #FFFFFF 0%, #FFFBEB 100%) !important;
    padding: clamp(20px, 3.5vw, 30px) !important;
    border-radius: 14px !important;
    border: 1.5px solid #E2E8F0 !important;
    border-right: 6px solid {CCI_ORANGE_MID} !important;
    box-shadow: 0 6px 20px rgba(10, 25, 47, 0.06) !important;
    margin-bottom: 22px !important;
}}

.home-section-card {{
    background: #FFFFFF !important;
    padding: 20px !important;
    border-radius: 12px !important;
    border: 1.5px solid #E2E8F0 !important;
    border-top: 4px solid {CCI_NAVY} !important;
    border-right: 4px solid {CCI_ORANGE_MID} !important;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04) !important;
    height: 100% !important;
    margin-bottom: 16px !important;
    cursor: pointer !important;
    user-select: none !important;
    transition: all 0.22s ease !important;
}}

.home-section-card:hover {{
    background: linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%) !important;
    border-color: {CCI_GOLD_BRIGHT} !important;
    transform: translateY(-3px) !important;
    box-shadow: 0 10px 24px rgba(10, 25, 47, 0.22) !important;
}}

.home-section-card:active {{
    transform: scale(0.985) !important;
}}

.home-section-card h4 {{
    color: {CCI_NAVY} !important;
    font-weight: 800 !important;
    margin-top: 0 !important;
    margin-bottom: 10px !important;
    transition: color 0.2s ease !important;
}}

.home-section-card p {{
    color: #334155 !important;
    font-size: 13.8px !important;
    line-height: 1.75 !important;
    margin: 0 0 12px 0 !important;
    transition: color 0.2s ease !important;
}}

.home-section-cta {{
    display: inline-block !important;
    background: #FEF3C7 !important;
    color: {CCI_NAVY} !important;
    border: 1px solid {CCI_ORANGE_MID} !important;
    border-radius: 50px !important;
    padding: 4px 12px !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    transition: all 0.2s ease !important;
}}

.home-section-card:hover h4 {{
    color: {CCI_GOLD_BRIGHT} !important;
}}

.home-section-card:hover p {{
    color: #F8FAFC !important;
}}

.home-section-card:hover .home-section-cta {{
    background: {CCI_GOLD_BRIGHT} !important;
    color: {CCI_NAVY} !important;
    border-color: #FFFFFF !important;
}}

.home-kpi-box {{
    background: linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%) !important;
    color: #FFFFFF !important;
    padding: 16px 18px !important;
    border-radius: 12px !important;
    border: 1.5px solid {CCI_GOLD_BRIGHT} !important;
    text-align: center !important;
    box-shadow: 0 4px 14px rgba(10, 25, 47, 0.14) !important;
}}

.home-kpi-val {{
    font-size: 24px !important;
    font-weight: 800 !important;
    color: {CCI_GOLD_BRIGHT} !important;
    line-height: 1.3 !important;
}}

.home-kpi-lbl {{
    font-size: 13px !important;
    color: #F8FAFC !important;
    margin-top: 4px !important;
}}

/* تنسيق القوائم المنسدلة الهرمية للمحاور والأبعاد الأساسية والفرعية والمتغيرات */
.aacri-axis-block {{
    background: #FFFFFF;
    border: 1.5px solid #E2E8F0;
    border-radius: 14px;
    padding: 16px 18px;
    margin: 12px 0 18px 0;
    box-shadow: 0 3px 12px rgba(10, 25, 47, 0.04);
    direction: rtl;
    text-align: right;
}}
.aacri-axis-header {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding-bottom: 10px;
    margin-bottom: 12px;
    border-bottom: 2px solid {CCI_GOLD_BRIGHT};
}}
.aacri-axis-title {{
    font-size: 16.5px;
    font-weight: 800;
    color: {CCI_NAVY};
}}
.aacri-axis-pill {{
    font-size: 12.5px;
    font-weight: 700;
    padding: 4px 12px;
    border-radius: 20px;
}}
details.aacri-dim-dropdown {{
    border: 1.5px solid #E2E8F0;
    border-radius: 10px;
    margin-bottom: 10px;
    background: #FFFFFF;
    overflow: hidden;
    transition: all 0.2s ease;
}}
details.aacri-dim-dropdown[open] {{
    border-color: {CCI_ORANGE_MID};
    box-shadow: 0 4px 14px rgba(10, 25, 47, 0.08);
}}
details.aacri-dim-dropdown > summary {{
    list-style: none;
    cursor: pointer;
    padding: 11px 15px;
    background: #F8FAFC;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    font-weight: 800;
    font-size: 14.5px;
    color: {CCI_NAVY};
    user-select: none;
    transition: background 0.2s ease, color 0.2s ease;
}}
details.aacri-dim-dropdown > summary::-webkit-details-marker {{
    display: none;
}}
details.aacri-dim-dropdown > summary:hover {{
    background: {CCI_NAVY};
    color: #FFFFFF;
}}
details.aacri-dim-dropdown[open] > summary {{
    background: linear-gradient(135deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%);
    color: {CCI_GOLD_BRIGHT};
    border-bottom: 2px solid {CCI_GOLD_BRIGHT};
}}
.aacri-dim-summary-right {{
    display: flex;
    align-items: center;
    gap: 9px;
}}
.aacri-dim-num {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 34px;
    height: 26px;
    border-radius: 14px;
    background: {CCI_GOLD_BRIGHT};
    color: {CCI_NAVY};
    font-size: 13px;
    font-weight: 900;
    padding: 0 8px;
}}
.aacri-dim-meta {{
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
    font-weight: 700;
    opacity: 0.95;
}}
.aacri-dim-weight-badge {{
    background: rgba(251, 191, 36, 0.22);
    border: 1px solid {CCI_GOLD_BRIGHT};
    border-radius: 14px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: 800;
}}
.aacri-dim-chevron {{
    display: inline-block;
    transition: transform 0.2s ease;
    font-size: 12px;
}}
details.aacri-dim-dropdown[open] .aacri-dim-chevron {{
    transform: rotate(180deg);
}}
.aacri-dim-body {{
    padding: 14px 16px;
    background: #FFFFFF;
    display: flex;
    flex-direction: column;
    gap: 12px;
}}
.aacri-sub-card {{
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-right: 4px solid {CCI_ORANGE_MID};
    border-radius: 9px;
    padding: 11px 14px;
}}
.aacri-sub-title-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
    padding-bottom: 6px;
    border-bottom: 1px dashed #CBD5E1;
}}
.aacri-sub-title-left {{
    display: flex;
    align-items: center;
    gap: 8px;
}}
.aacri-sub-code-badge {{
    background: {CCI_NAVY};
    color: {CCI_GOLD_BRIGHT};
    font-size: 12px;
    font-weight: 800;
    padding: 2px 9px;
    border-radius: 16px;
    direction: ltr;
}}
.aacri-sub-name {{
    font-size: 14px;
    font-weight: 800;
    color: {CCI_NAVY};
}}
.aacri-sub-weight-pill {{
    background: #FFFFFF;
    color: #475569;
    border: 1px solid #CBD5E1;
    border-radius: 14px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: 700;
}}
.aacri-var-item {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 7px;
    padding: 7px 11px;
    margin-top: 6px;
    font-size: 13.5px;
}}
.aacri-var-label {{
    color: #1E293B;
    font-weight: 600;
    flex: 1 1 320px;
}}
.aacri-var-badges {{
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
}}
.aacri-unit-tag {{
    background: #EFF6FF;
    color: {CCI_NAVY};
    border: 1px solid #BFDBFE;
    border-radius: 16px;
    padding: 2px 10px;
    font-size: 11.5px;
    font-weight: 700;
    white-space: nowrap;
}}
.aacri-weight-tag {{
    background: #FFFBEB;
    color: #92400E;
    border: 1px solid #FDE68A;
    border-radius: 16px;
    padding: 2px 10px;
    font-size: 11.5px;
    font-weight: 700;
    white-space: nowrap;
}}

/* تصميم جدول RTL مخصص ومصغر ومريح بصرياً */
.custom-rtl-table {{
    width: 100% !important;
    border-collapse: collapse !important;
    direction: rtl !important;
    text-align: right !important;
    margin-top: 8px !important;
    margin-bottom: 12px !important;
    font-family: {APP_FONT} !important;
    background-color: #FFFFFF !important;
    border-radius: 6px !important;
    overflow: hidden !important;
    box-shadow: 0 2px 8px rgba(0,0,0,0.04) !important;
    border: 1px solid #CBD5E1 !important;
}}

.custom-rtl-table th {{
    background: linear-gradient(135deg, #334155 100%, #1E293B 100%) !important;
    color: #F8FAFC !important;
    padding: 8px 6px !important;
    font-weight: 700 !important;
    border: 1px solid #475569 !important;
    text-align: right !important;
    font-size: 12px !important;
    white-space: nowrap !important;
}}

.custom-rtl-table td {{
    padding: 6px 6px !important;
    border: 1px solid #E2E8F0 !important;
    color: #1E293B !important;
    font-size: 11.5px !important;
    text-align: right !important;
    line-height: 1.3 !important;
}}

.custom-rtl-table tr:nth-child(even) {{
    background-color: #F8FAFC !important;
}}

.custom-rtl-table tr:hover {{
    background-color: #FEF3C7 !important;
}}

.stButton > button,
.stDownloadButton > button {{
    width: 100% !important;
    border-radius: 50px !important;
    font-family: {APP_FONT} !important;
    font-weight: 700 !important;
}}

.header-center {{
    text-align: center !important;
    background: linear-gradient(135deg, rgba(10, 25, 47, 0.95) 0%, rgba(120, 53, 15, 0.90) 100%),
                url('https://images.unsplash.com/photo-1461360370896-922624d12aa1?q=80&w=1600&auto=format&fit=crop') !important;
    background-size: cover !important;
    background-position: center !important;
    color: #FFFFFF !important;
    padding: clamp(20px, 3.5vw, 34px) clamp(12px, 3vw, 20px) !important;
    border-radius: 16px !important;
    border-bottom: 5px solid {CCI_ORANGE_MID} !important;
    box-shadow: 0 12px 35px rgba(0,0,0,0.35) !important;
    margin-bottom: 16px !important;
    direction: rtl !important;
}}

.header-center h1 {{
    color: #FBBF24 !important;
    font-size: clamp(19px, 4.5vw, 26px) !important;
    font-weight: 800 !important;
    margin-bottom: 10px !important;
    line-height: 1.45 !important;
    text-shadow: 0 2px 6px rgba(0,0,0,0.7) !important;
}}

.header-center h3 {{
    color: #F1F5F9 !important;
    font-size: clamp(13px, 3.2vw, 15px) !important;
    font-weight: 500 !important;
    line-height: 1.6 !important;
    margin-bottom: 0px !important;
}}

.ticker-wrap {{
    width: 100%;
    background: linear-gradient(90deg, {CCI_NAVY} 0%, {CCI_ORANGE_DARK} 100%);
    border-top: 2px solid {CCI_ORANGE_MID};
    border-bottom: 2px solid {CCI_ORANGE_MID};
    overflow: hidden;
    white-space: nowrap;
    box-shadow: 0 4px 10px rgba(0,0,0,0.2);
    margin-bottom: 18px;
    border-radius: 8px;
    direction: ltr !important;
}}

.ticker {{
    display: inline-block;
    padding-right: 100%;
    animation: marquee-infinite 55s linear infinite;
}}

.ticker-item {{
    display: inline-block;
    padding: 8px 30px;
    font-size: 14.5px;
    font-weight: bold;
    color: #FFFFFF !important;
    direction: rtl !important;
}}

@keyframes marquee-infinite {{
    0% {{ transform: translate(-100%, 0); }}
    100% {{ transform: translate(100%, 0); }}
}}

.footer-copyright {{
    text-align: center;
    color: #64748B;
    font-size: 13px;
    margin-top: 40px;
    border-top: 1px solid #E2E8F0;
    padding-top: 15px;
    font-weight: bold;
    direction: rtl !important;
}}

{TABS_RULES}

@media (max-width: 768px) {{
    .block-container,
    [data-testid="stMainBlockContainer"],
    [data-testid="stAppViewBlockContainer"] {{
        padding-top: 0.4rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
    }}

    .stButton > button,
    .stDownloadButton > button {{
        min-height: 44px !important;
        font-size: 13.5px !important;
        white-space: normal !important;
        line-height: 1.4 !important;
    }}

    input, textarea, select {{
        font-size: 16px !important;
    }}

    [data-testid="stDataFrame"], .js-plotly-plot {{
        max-width: 100% !important;
        overflow-x: auto !important;
        -webkit-overflow-scrolling: touch !important;
    }}

    .custom-rtl-table {{
        min-width: 560px !important;
    }}

    .ticker-item {{
        font-size: 12.5px !important;
        padding: 6px 18px !important;
    }}
}}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

EXTRA_CSS = f"""
<style>
.element-container:has(> iframe[height="0"]),
div[data-testid="stElementContainer"]:has(> iframe[height="0"]) {{
    position: absolute !important; width: 0 !important; height: 0 !important;
    margin: 0 !important; overflow: hidden !important;
}}

.score-chip {{
    display: inline-block; padding: 2px 11px; border-radius: 14px;
    font-weight: 800; font-size: 12.5px; white-space: nowrap;
}}
.score-chip.big {{ font-size: 14px; padding: 5px 16px; }}

.aacri-result-head {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 10px; padding-bottom: 10px; margin-bottom: 6px; border-bottom: 2px solid {CCI_GOLD_BRIGHT};
}}
.aacri-result-kicker {{ font-size: 12.5px; color: #64748B; font-weight: 700; }}
.aacri-result-country {{ font-size: 21px; font-weight: 800; color: {CCI_NAVY}; }}

.aacri-bar-row {{ margin: 9px 0; direction: rtl; }}
.aacri-bar-head {{
    display: flex; justify-content: space-between; gap: 8px;
    font-size: 13px; font-weight: 700; color: #1E293B; margin-bottom: 4px;
}}
.aacri-bar-track {{ height: 10px; background: #E2E8F0; border-radius: 8px; overflow: hidden; }}
.aacri-bar-fill {{ height: 100%; border-radius: 8px; }}

.aacri-diag-box {{
    background: {CCI_BG}; border-right: 5px solid {CCI_ORANGE_MID};
    border-radius: 8px; padding: 14px 16px; margin-top: 10px;
    font-size: 14.2px; line-height: 1.85; color: #1E293B; direction: rtl;
}}

.aacri-kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 10px; margin: 6px 0 14px 0; direction: rtl;
}}
.aacri-kpi {{ border-radius: 10px; padding: 12px 14px; border: 1px solid #E2E8F0; text-align: right; }}
.aacri-kpi-w {{ font-size: 22px; font-weight: 900; line-height: 1.2; }}
.aacri-kpi-t {{ font-size: 13px; font-weight: 800; color: {CCI_NAVY}; margin: 3px 0; }}
.aacri-kpi-m {{ font-size: 12px; color: #475569; font-weight: 600; }}
</style>
"""
st.markdown(EXTRA_CSS, unsafe_allow_html=True)

# ==============================================================================
# دوال مساعدة لتوليد ملفات Word (.docx) الأصلية بدون أي تحذيرات
# ==============================================================================
def _clean_word_text(text) -> str:
    return clean_text(text)


def _set_rtl_paragraph(p):
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pPr = p._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    pPr.append(bidi)


def build_word_document(title: str, subtitle: str, html_body: str) -> tuple[bytes, str, str]:
    """توليد ملف .docx أصلي متوافق مع Microsoft Word وLibreOffice مع ترويسة وتذييل واتجاه RTL."""
    if HAS_PYTHON_DOCX:
        doc = Document()
        section = doc.sections[0]

        header = section.header
        hp = header.paragraphs[0]
        hp.text = "منصة منظومة القرار المتكاملة للسياسات الثقافية والإبداعية العربية"
        _set_rtl_paragraph(hp)
        if hp.runs:
            hp.runs[0].font.size = Pt(9)
            hp.runs[0].font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        footer = section.footer
        fp = footer.paragraphs[0]
        fp.text = f"جميع الحقوق محفوظة للدراسة البحثية © 2026 | تاريخ التوليد: {datetime.now().strftime('%Y-%m-%d')}"
        _set_rtl_paragraph(fp)
        if fp.runs:
            fp.runs[0].font.size = Pt(9)
            fp.runs[0].font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        h_main = doc.add_heading(_clean_word_text(title), level=0)
        h_main.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if h_main.runs:
            h_main.runs[0].font.color.rgb = RGBColor(0x0A, 0x19, 0x2F)

        if subtitle:
            p_sub = doc.add_paragraph(_clean_word_text(subtitle))
            p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if p_sub.runs:
                p_sub.runs[0].font.size = Pt(11)
                p_sub.runs[0].font.color.rgb = RGBColor(0xB4, 0x53, 0x09)

        normalized = re.sub(r"<(br|hr)\s*/?>", "\n", html_body, flags=re.IGNORECASE)
        normalized = re.sub(r"</(p|div|h[1-6]|li|tr)>", "\n", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"<li[^>]*>", "• ", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"<h[1-4][^>]*>", "### ", normalized, flags=re.IGNORECASE)

        for raw_line in normalized.splitlines():
            line = _clean_word_text(raw_line)
            if not line:
                continue
            if line.startswith("### "):
                sec_title = line[4:].strip()
                if sec_title:
                    hd = doc.add_heading(sec_title, level=2)
                    _set_rtl_paragraph(hd)
                    if hd.runs:
                        hd.runs[0].font.color.rgb = RGBColor(0x0A, 0x19, 0x2F)
            elif line.startswith("• "):
                p = doc.add_paragraph(line[2:].strip(), style="List Bullet")
                _set_rtl_paragraph(p)
            else:
                p = doc.add_paragraph(line)
                _set_rtl_paragraph(p)

        buf = io.BytesIO()
        doc.save(buf)
        return (
            buf.getvalue(),
            ".docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    fallback_html = f"""
    <html dir="rtl">
    <head><meta charset="utf-8"><title>{title}</title></head>
    <body style="font-family: {APP_FONT}; text-align: right; direction: rtl; line-height: 1.8;">
        <h1 style="color: #0A192F; text-align: center;">{title}</h1>
        <p style="text-align: center; color: #B45309;">{subtitle}</p>
        <hr>
        {html_body}
    </body>
    </html>
    """
    return fallback_html.encode("utf-8-sig"), ".doc", "application/msword"


# ==============================================================================
# دالة استخراج عنوان الـ IP الحقيقي للزائر بدقة
# ==============================================================================
def get_visitor_ip():
    try:
        ctx = st.runtime.scriptrunner.get_script_run_ctx()
        if ctx and hasattr(ctx, "session_id"):
            from streamlit.web.server.websocket_headers import _get_websocket_headers
            headers = _get_websocket_headers()
            if headers:
                ip = headers.get("X-Forwarded-For") or headers.get("X-Real-Ip") or headers.get("Remote-Addr")
                if ip:
                    return ip.split(",")[0].strip()
    except Exception:
        pass
    return "127.0.0.1 (محلي / Local)"

# ==============================================================================
# دوال إدارة وحفظ سجلات الزوار بشكل دائم في ملف خارجي (visitors_log.csv)
# ==============================================================================
LOG_FILE_PATH = "visitors_log.csv"

def init_visitor_log_file():
    if not os.path.exists(LOG_FILE_PATH):
        try:
            df_init = pd.DataFrame(columns=["عنوان IP", "اسم المستخدم", "الدور", "وقت الدخول"])
            df_init.to_csv(LOG_FILE_PATH, index=False, encoding='utf-8-sig')
        except Exception:
            pass

init_visitor_log_file()

def load_visitors_log_from_file():
    if os.path.exists(LOG_FILE_PATH):
        try:
            df = pd.read_csv(LOG_FILE_PATH, encoding='utf-8-sig')
            return df.to_dict(orient="records")
        except Exception:
            return []
    return []

def append_visitor_to_file(visitor_entry):
    existing_logs = load_visitors_log_from_file()
    exists = any(
        item.get("عنوان IP") == visitor_entry.get("عنوان IP") and
        item.get("اسم المستخدم") == visitor_entry.get("اسم المستخدم")
        for item in existing_logs
    )
    if not exists:
        existing_logs.append(visitor_entry)
        df_out = pd.DataFrame(existing_logs)
        df_out.to_csv(LOG_FILE_PATH, index=False, encoding='utf-8-sig')

# ==============================================================================
# إدارة جلسة الدخول المستمرة (الصمود أمام Refresh / F5) ودعم user بأي حالة أحرف
# ==============================================================================
ADMIN_USER = "admin"
ADMIN_PASS = "2621326_a"
USER_PASS = "123"

ADMIN_AUTH_TOKEN = hashlib.sha256(f"cci_admin_{ADMIN_USER}_{ADMIN_PASS}".encode()).hexdigest()[:24]
USER_AUTH_TOKEN = hashlib.sha256(f"cci_user_role_{USER_PASS}".encode()).hexdigest()[:24]

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "current_user" not in st.session_state:
    st.session_state.current_user = ""

if not st.session_state.authenticated:
    url_auth = str(st.query_params.get("auth", "")).strip()
    if url_auth == ADMIN_AUTH_TOKEN:
        st.session_state.authenticated = True
        st.session_state.current_user = "admin"
    elif url_auth == USER_AUTH_TOKEN:
        st.session_state.authenticated = True
        st.session_state.current_user = "user"

if not st.session_state.authenticated:
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("<br>", unsafe_allow_html=True)
        login_container = st.container()
        with login_container:
            st.markdown(f"""
            <div style="background: #FFFFFF; padding: clamp(18px, 4vw, 30px); border-radius: 16px; border: 2px solid {CCI_ORANGE_MID}; box-shadow: 0 10px 30px rgba(0,0,0,0.1); text-align: right; direction: rtl; letter-spacing: 0; word-spacing: normal;" dir="rtl">
                <h2 style="color: {CCI_NAVY}; text-align: center; font-weight: 800; margin-bottom: 10px; letter-spacing: 0; word-spacing: normal;">🏛️ منصة منظومة القرار المتكاملة</h2>
                <p style="color: #475569; text-align: center; font-size: 14px; line-height: 1.7; margin-bottom: 25px; letter-spacing: 0; word-spacing: normal;">
                    نموذج تشغيلي ذكي لدعم سياسات الصناعات الثقافية والإبداعية العربية في عصر الذكاء الاصطناعي بمنظور التفكير المنظومي. يرجى تسجيل الدخول للمتابعة.
                </p>
            </div>
            """, unsafe_allow_html=True)

            username = st.text_input("اسم المستخدم (Username)", placeholder="أدخل اسم المستخدم...")
            password = st.text_input("كلمة المرور (Password)", type="password", placeholder="أدخل كلمة المرور...")

            if st.button("🔐 تسجيل الدخول للمنصة", use_container_width=True):
                visitor_ip_addr = get_visitor_ip()
                current_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                norm_user = str(username).strip().lower()
                clean_pass = str(password).strip()

                if norm_user == ADMIN_USER and clean_pass == ADMIN_PASS:
                    st.session_state.authenticated = True
                    st.session_state.current_user = "admin"
                    st.query_params["auth"] = ADMIN_AUTH_TOKEN

                    new_record = {
                        "عنوان IP": visitor_ip_addr,
                        "اسم المستخدم": "admin",
                        "الدور": "مشرف (Admin)",
                        "وقت الدخول": current_time_str
                    }
                    append_visitor_to_file(new_record)
                    st.rerun()

                elif norm_user == "user" and clean_pass == USER_PASS:
                    st.session_state.authenticated = True
                    st.session_state.current_user = "user"
                    st.query_params["auth"] = USER_AUTH_TOKEN

                    new_record = {
                        "عنوان IP": visitor_ip_addr,
                        "اسم المستخدم": str(username).strip() or "user",
                        "الدور": "مستخدم عادي (User)",
                        "وقت الدخول": current_time_str
                    }
                    append_visitor_to_file(new_record)
                    st.rerun()
                else:
                    st.error("⚠️ اسم المستخدم أو كلمة المرور غير صحيحة.")
    st.stop()

# ==============================================================================
# شريط تسجيل الخروج
# ==============================================================================
logout_col1, logout_col2 = st.columns([6, 1])
with logout_col2:
    if st.button("🚪 تسجيل الخروج", use_container_width=True, type="secondary"):
        st.session_state.authenticated = False
        st.session_state.current_user = ""
        st.query_params.clear()
        st.rerun()

# ==============================================================================
# القائمة الرسمية الكاملة للدول العربية
# ==============================================================================
ARAB_COUNTRIES = [
    "الدولة", "جمهورية مصر العربية", "دولة قطر", "المملكة العربية السعودية",
    "دولة الإمارات العربية المتحدة", "المملكة الأردنية الهاشمية",
    "المملكة المغربية", "الجمهورية التونسية", "الجمهورية الجزائرية الديمقراطية الشعبية",
    "سلطنة عمان", "مملكة البحرين", "دولة الكويت", "جمهورية العراق",
    "الجمهورية اللبنانية", "الجمهورية العربية السورية", "الجمهورية اليمنية",
    "جمهورية السودان", "ليبيا", "الجمهورية الإسلامية الموريتانية",
    "جمهورية جيبوتي", "جمهورية الصومال الفيدرالية", "اتحاد جزر القمر", "دولة فلسطين"
]

def get_colored_score_html(score):
    if score >= 80:
        return f"{score}% (أداء مرتفع 🟢)"
    elif score >= 51:
        return f"{score}% (أداء متوسط 🟡)"
    else:
        return f"{score}% (فجوة هيكلية حرجة 🔴)"

def describe_ti(val):
    if val >= 80:
        return f"البنية التقنية المتقدمة للغاية ({val}%) تتيح بيئة عريضة النطاق لتوطين وتشغيل النماذج التوليدية الضخمة."
    elif val >= 50:
        return f"البنية التقنية متوسطة الكفاءة ({val}%) وتتطلب ترقية سعات تدفق البيانات ودعم الباند عريض النطاق."
    else:
        return f"البنية التقنية تعاني من فجوة هيكلية حرجة ({val}%) تعيق استيعاب البنى التحتية الذكية."

def describe_ed(val):
    if val >= 80:
        return f"الديناميكيات الاقتصادية قوية وواعدة ({val}%) مع مساهمة عالية للاقتصاد البرتقالي وصادرات إبداعية مزدهرة."
    elif val >= 50:
        return f"الديناميكيات الاقتصادية في نطاق متوازن ({val}%) تستوجب تحفيز تدفقات رأس المال المخاطر للقطاع الإبداعي."
    else:
        return f"قصور حاد في الديناميكيات الاقتصادية ({val}%) وضعف في عوائد الصناعات الإبداعية يستوجب حزم طوارئ."

def describe_hc(val):
    if val >= 80:
        return f"رأس مال بشري مؤهل وعالي الجاهزية ({val}%) في مهارات هندسة الأوامر والتعامل مع تقنيات 'المبدع المعزز'."
    elif val >= 50:
        return f"رأس المال البشري بحاجة لبرامج إعادة تأهيل متوسطة المدى (Upskilling) في ظل تقييم بلغ ({val}%)."
    else:
        return f"فجوة حرجة في رأس المال البشري الماهر ({val}%) تهدد باستبعاد الكوادر الوطنية من سوق العمل الرقمي."

def describe_rf(val):
    if val >= 80:
        return f"بيئة تنظيمية وتشريعية رصينة ومتقدمة ({val}%) تكفل حماية الملكية الفكرية المشتركة ومعايير الوسم المائي."
    elif val >= 50:
        return f"البيئة التشريعية متوسطة الفاعلية ({val}%) وتحتاج لتحديث قوانين المسؤولية القانونية وحماية المصنفات."
    else:
        return f"ضعف هيكلي في المنظومة التشريعية والبيئة التنظيمية ({val}%) يعرض الحقوق الإبداعية للقرصنة."

def describe_cd(val):
    if val >= 80:
        return f"محددات ثقافية وهوياتية راسخة ({val}%) توفر حصانة رقمية عالية ومحتوى عربياً غنياً بالأرشفة الثلاثية."
    elif val >= 50:
        return f"محددات ثقافية متوازنة ({val}%) تتطلب تعزيز المحتوى الرقمي الثقافي والتراثي المتاح بالعربية."
    else:
        return f"هشاشة واضحة في المحددات الثقافية الهوياتية ({val}%) تستوجب تفعيل دروع الأمن الثقافي الرقمي."

def get_region_and_features(country_name):
    gulf_countries = ["دولة قطر", "المملكة العربية السعودية", "دولة الإمارات العربية المتحدة", "سلطنة عمان", "مملكة البحرين", "دولة الكويت"]
    nile_valley = ["جمهورية مصر العربية", "جمهورية السودان"]
    north_africa = ["المملكة المغربية", "الجمهورية التونسية", "الجمهورية الجزائرية الديمقراطية الشعبية", "ليبيا", "الجمهورية الإسلامية الموريتانية"]
    levant = ["المملكة الأردنية الهاشمية", "الجمهورية اللبنانية", "الجمهورية العربية السورية", "دولة فلسطين"]

    if country_name in gulf_countries:
        return f"تنتمي {country_name} إلى إقليم الخليج العربي (شبه الجزيرة العربية)، وهي منطقة تتميز بكتلة مالية استثمارية واعدة، وسرعات بنية تحتية رقمية فائقة، وتركيز استراتيجي عالٍ على التحول الذكي وقيادة الابتكار التقني."
    elif country_name in nile_valley:
        return f"تتمركز {country_name} في إقليم وادي النيل، متسلحة بعمق تاريخي الحضاري فريد، وثقل ديموغرافي بشري كبير، ورأس مال أكاديمي وثقافي عريق يمثل مرتكزاً أساسياً للإنتاج الإبداعي."
    elif country_name in north_africa:
        return f"تتوزع {country_name} في نطاق إقليم شمال إفريقيا، متخِذةً من التنوع الثقافي واللغوي المتوسطي والأفريقي جسوراً حية للتواصل الإبداعي وعقد الشراكات العابرة للحدود."
    elif country_name in levant:
        return f"ترتبط {country_name} بإقليم بلاد الشام التاريخي، متميزة بتراث إبداعي فكري غني، وشبكات مجتمعية نشطة، وكفاءات بشرية عالية التأهل في مختلف حقول المعرفة والفنون."
    else:
        return f"تندرج {country_name} ضمن نطاق العالم العربي الموسع، محتضنةً خصائص جيوستراتيجية وتاريخية فريدة داعمة للتكامل الإقليمي وتجسير مسارات التنمية المستدامة."

if "history_state" not in st.session_state:
    st.session_state.history_state = []
if "simulated_results_dict" not in st.session_state:
    st.session_state.simulated_results_dict = {}
if "decision_results_dict" not in st.session_state:
    st.session_state.decision_results_dict = {}

# ==============================================================================
# الترويسة والشريط الإخباري
# ==============================================================================
st.markdown(f"""
<div class="header-center">
<h1>نموذج مقترح لتطوير منصة منظومة القرار المتكاملة للسياسات الثقافية والإبداعية العربية</h1>
<h1>منصة مشكاة</h1>
<h2>ضمن مخرجات دراسة بحثية مقاربة منهجية لتطوير مهن الصناعات الثقافية والإبداعية العربية في عصر الذكاء الاصطناعي بمنظور التفكير المنظومي</h2>
</div>
""", unsafe_allow_html=True)

st.markdown("""
<div class="ticker-wrap">
  <div class="ticker">
    <span class="ticker-item">🏛️ ضمن مخرجات دراسة بحثية مقاربة منهجية لتطوير مهن الصناعات الثقافية والإبداعية العربية في عصر الذكاء الاصطناعي بمنظور التفكير المنظومي</span>
    <span class="ticker-item">| 📊 مؤشر الجاهزية الذكية المركب (AACRI): الهيكل الهرمي الخماسي والمتغيرات الـ 69</span>
    <span class="ticker-item">| 📈 محاكي السياسات الاستشرافي العميق لاختبار السيناريوهات الاستراتيجية (Multiple Regression)</span>
    <span class="ticker-item">| 🛡️ لوحة دعم اتخاذ القرار ولوحة التطعيم الثقافي (Cultural Grafting Canvas)</span>
    <span class="ticker-item">| 📑 التقرير التنفيذي الموحد للقيادات العليا وإطار دونيلا ميدوز لنقاط الرفع | جميع الحقوق محفوظة للدراسة البحثية © 2026</span>
  </div>
</div>
""", unsafe_allow_html=True)

# ==============================================================================
# التقسيم الرئيسي إلى التبويبات
# ==============================================================================
if st.session_state.current_user == "admin":
    tab_home, tab1, tab2, tab3, tab4, tab5, tab6, tab_admin = st.tabs([
        "🏠 الرئيسة",
        "📊  مؤشر الجاهزية (AACRI)",
        "📈 محاكي السياسات ",
        "🛡️ لوحة دعم اتخاذ القرار",
        "📑 التقرير التنفيذي الموحد",
        "📚 ملاحق المشروع والوثائق ",
        "📖 دليل المستخدم الرسمي",
        "🔒 سجل الزوار والأفراد (Admin)"
    ])
else:
    tab_home, tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "🏠 الرئيسة",
        "📊  مؤشر الجاهزية (AACRI)",
        "📈 محاكي السياسات ",
        "🛡️ لوحة دعم اتخاذ القرار",
        "📑 التقرير التنفيذي الموحد",
        "📚 ملاحق المشروع والوثائق ",
        "📖 دليل المستخدم الرسمي"
    ])
    tab_admin = None

inject_tabs_css()
