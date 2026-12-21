import io
import os
import re
import sqlite3
from datetime import datetime
from html import escape

import streamlit as st

# Optional dependencies used for reports/export
try:
    import pandas as pd
except ImportError:
    pd = None

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


# =========================================================
# CONFIGURACIÓN
# =========================================================

st.set_page_config(
    page_title="Optimización PBM HCU / SECTOR III",
    page_icon="🩸",
    layout="centered",
)

DB_PATH = os.environ.get("PBM_DB_PATH", "pbm_database.sqlite3")
ADMIN_PASSWORD = st.secrets.get(
    "PBM_ADMIN_PASSWORD", os.environ.get("PBM_ADMIN_PASSWORD", "")
)


# =========================================================
# CIRUGÍAS CANDIDATAS
# =========================================================

SURGERIES = {
    "Cirugía General": [
        "Neoplasias digestivas",
        "Obesidad mórbida",
        "Hemorroides",
        "Eventraciones gigantes",
        "Sarcomas",
        "Colectomías por enfermedad inflamatoria",
    ],
    "Cirugía ORL": [
        "Faringectomía y Laringectomía +/- Vaciamiento Cervical",
    ],
    "Cirugía Urológica": [
        "Cistectomía radical",
        "Prostatectomía",
        "RTUs",
    ],
    "Cirugía Ginecológica": [
        "Histerectomía",
        "Vulvectomía",
        "Miomectomía",
        "Cirugía oncológica mayor",
    ],
    "Unidad de Mama": [
        "Mastectomía",
    ],
    "Cirugía Vascular": [
        "Amputaciones mayores",
        "Desarticulaciones",
        "Cirugía abierta de aorta abdominal o del sector iliofemoral",
        "Procedimientos endovasculares por disección/aneurismas aórticos: EVAR, TEVAR, FEVAR, BEVAR",
        "Revascularización de miembros inferiores o superiores (bypass)",
    ],
    "Cardiología": [
        "Implante de TAVI",
    ],
}

SPECIALTIES = list(SURGERIES.keys())


# =========================================================
# BASE DE DATOS
# =========================================================


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pbm_patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT,
            history_number TEXT,
            age INTEGER,
            sex TEXT,
            specialty TEXT,
            procedure TEXT,
            hb REAL,
            ferritin REAL,
            tsat REAL,
            b12 REAL,
            folate REAL,
            gfr REAL,
            chemotherapy INTEGER,
            malabsorption INTEGER,
            hematological_condition INTEGER,
            infection INTEGER,
            iron_hypersensitivity INTEGER,
            cirrhosis INTEGER,
            transaminases_above_3x INTEGER,
            iron_treatment TEXT,
            b12_treatment TEXT,
            folate_treatment TEXT,
            follow_up TEXT,
            follow_up_reasons TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_patient(patient, result):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT INTO pbm_patients (
            created_at, history_number, age, sex, specialty, procedure,
            hb, ferritin, tsat, b12, folate, gfr,
            chemotherapy, malabsorption, hematological_condition,
            infection, iron_hypersensitivity, cirrhosis,
            transaminases_above_3x, iron_treatment, b12_treatment,
            folate_treatment, follow_up, follow_up_reasons
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.now().isoformat(timespec="seconds"),
            patient["history_number"],
            patient["age"],
            patient["sex"],
            patient["specialty"],
            patient["procedure"],
            patient["hb"] or None,
            patient["ferritin"] or None,
            patient["tsat"] or None,
            patient["b12"] or None,
            patient["folate"] or None,
            patient["gfr"] or None,
            int(patient["chemotherapy"]),
            int(patient["malabsorption"]),
            int(patient["hematological_condition"]),
            int(patient["infection"]),
            int(patient["iron_hypersensitivity"]),
            int(patient["cirrhosis"]),
            int(patient["transaminases_above_3x"]),
            result.get("iron_treatment") or "",
            result.get("b12_treatment") or "",
            result.get("folate_treatment") or "",
            result.get("follow_up") or "",
            " ".join(result.get("follow_up_reasons", [])),
        ),
    )
    conn.commit()
    conn.close()


def export_database():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM pbm_patients ORDER BY id DESC", conn)
    conn.close()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="PBM")
    output.seek(0)
    return output.getvalue()


# =========================================================
# UTILIDADES
# =========================================================


def fmt(value, decimals=1):
    if value is None or value == "":
        return "—"
    return f"{float(value):.{decimals}f}"


def _ferinject_text(dose_mg, blood_bank_10_15_days=False, single_dose_no_followup=False):
    msg = f"<b>Administrar Ferinject {dose_mg} mg IV por el Banco de Sangre.</b>"
    if blood_bank_10_15_days:
        msg += " <b>Citar en Banco de Sangre a los 10–15 días.</b>"
    if single_dose_no_followup:
        msg += " Dosis única - no precisa seguimiento."
    return msg


def strip_bold_tags(text):
    return re.sub(r"</?b>", "", text)


def bold_text_to_safe_html(text):
    escaped = escape(text)
    escaped = escaped.replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>")
    return escaped.replace("\n", "<br/>")


# =========================================================
# ALGORITMO CLÍNICO
# =========================================================


def calculate_pbm(p):
    r = {
        "iron_treatment": None,
        "b12_treatment": None,
        "folate_treatment": None,
        "follow_up": None,
        "follow_up_reasons": [],
        "hematology_direct": False,
        "iron_contraindicated": False,
        "episode_required": False,
        "excluded_iron": False,
        "discordant_iron": False,
        "error": None,
    }

    if not p["specialty"]:
        r["error"] = "Seleccionar la especialidad quirúrgica."
        return r

    if not p["procedure"]:
        r["error"] = "Seleccionar el procedimiento quirúrgico."
        return r

    if p["hb"] in ("", None):
        r["error"] = "Introducir la Hb."
        return r

    hb = float(p["hb"])

    # Valoración de Vitamina B12
    if p["b12"] not in ("", None):
        b12 = float(p["b12"])

        if b12 < 100:
            r["b12_treatment"] = (
                "<b>Vitamina B12 1 mg vía oral/24 h durante 7 días</b>, posteriormente "
                "1 mg vía oral/48 h durante 4 semanas y 1 mg vía oral 1 vez al mes. "
                "Se le ha pautado en la receta electrónica y debe continuar el "
                "tratamiento hasta un nuevo control analítico por su médico de "
                "Atención Primaria."
            )

        elif 100 <= b12 <= 180:
            r["b12_treatment"] = (
                "<b>Vitamina B12 1 mg vía oral/24 h durante 3 días</b>, posteriormente "
                "1 mg vía oral/48 h durante 4 semanas y 1 mg vía oral 1 vez al mes. "
                "Se le ha pautado en la receta electrónica y debe continuar el "
                "tratamiento hasta un nuevo control analítico por su médico de "
                "Atención Primaria."
            )

    # Valoración de Ácido fólico
    if p["folate"] not in ("", None):
        folate = float(p["folate"])

        if folate < 2:
            r["folate_treatment"] = (
                "<b>Ácido fólico 15 mg vía oral/24 h durante 3 días</b>, "
                "posteriormente 5 mg vía oral/24 h. Se le ha pautado en la receta "
                "electrónica y debe continuar el tratamiento hasta un nuevo control "
                "analítico por su médico de Atención Primaria."
            )

        elif 2 <= folate <= 3:
            r["folate_treatment"] = (
                "<b>Ácido fólico 5 mg vía oral/24 h.</b> Se le ha pautado en la receta "
                "electrónica y debe continuar el tratamiento hasta un nuevo control "
                "analítico por su médico de Atención Primaria."
            )

    # Enfermedad hematológica conocida o sospecha
    if p["hematological_condition"]:
        r["hematology_direct"] = True
        r["follow_up"] = "Hematología"
        r["iron_treatment"] = "<b>Derivar directamente a Hematología para valoración.</b>"
        return r

    r["iron_contraindicated"] = any(
        [
            p["infection"],
            p["iron_hypersensitivity"],
            p["cirrhosis"],
            p["transaminases_above_3x"],
        ]
    )

    # Hb > 13 g/dL
    if hb > 13:
        r["excluded_iron"] = True
        r["iron_treatment"] = (
            "Paciente con Hb >13 g/dL, no candidato a optimización "
            "con hierro según protocolo."
        )
        return r

    if p["ferritin"] in ("", None) or p["tsat"] in ("", None):
        r["error"] = (
            "Para evaluar la optimización con hierro es necesario introducir "
            "ferritina y TSAT."
        )
        return r

    ferritin = float(p["ferritin"])
    tsat = float(p["tsat"])

    # Rama Hb 11 - 13 g/dL
    if 11 <= hb <= 13:
        if not (tsat < 30 or ferritin < 100):
            r["excluded_iron"] = True
            r["iron_treatment"] = "No candidato a optimización con hierro."
            return r

        if r["iron_contraindicated"]:
            r["iron_treatment"] = (
                "<b>Paciente con contraindicación para el tratamiento con hierro.</b>"
            )
            return r

        # Subrama Hb 11 - 12,5 g/dL
        if hb <= 12.5:
            if tsat < 20:
                if ferritin < 200:
                    r["iron_treatment"] = _ferinject_text(
                        1000, blood_bank_10_15_days=True
                    )
                    r["episode_required"] = True
                    r["follow_up"] = "Banco de Sangre (10–15 días) / Hematología"
                elif ferritin > 200:
                    r["iron_treatment"] = _ferinject_text(
                        500, blood_bank_10_15_days=True
                    )
                    r["episode_required"] = True
                    r["follow_up"] = "Banco de Sangre (10–15 días) / Hematología"
                else:
                    r["iron_treatment"] = (
                        "Ferritina exactamente 200 ng/mL (fuera de los umbrales "
                        "<200 / >200 del esquema). Valorar con Hematología."
                    )
                    r["follow_up"] = "Hematología"
            elif 20 <= tsat <= 30:
                r["iron_treatment"] = _ferinject_text(
                    500, single_dose_no_followup=True
                )
                r["episode_required"] = True
                r["follow_up"] = "Dosis única IV (sin seguimiento)"
            else:
                r["iron_treatment"] = (
                    "Valorar con Hematología según perfil férrico y situación clínica."
                )
                r["follow_up"] = "Hematología"

        # Subrama Hb 12,6 - 13 g/dL
        else:
            if ferritin < 500:
                if p["malabsorption"]:
                    r["iron_treatment"] = _ferinject_text(
                        500, single_dose_no_followup=True
                    )
                    r["episode_required"] = True
                    r["follow_up"] = "Dosis única IV (sin seguimiento)"
                else:
                    r["iron_treatment"] = (
                        "Fe oral hasta IQ: <b>Ferbisol 1 comp al día en desayuno "
                        "con zumo de naranja sin lácteos.</b> Se le ha pautado en la "
                        "receta electrónica y debe continuar el tratamiento hasta "
                        "un nuevo control analítico por su médico de Atención "
                        "Primaria. Si no lo tolera: Fisiogen Ferro Forte "
                        "(no financiado)."
                    )
                    r["follow_up"] = "Hierro oral hasta IQ"
            else:
                if tsat < 20:
                    r["iron_treatment"] = (
                        "<b>Fe oral hasta IQ.</b> Se le ha pautado en la receta "
                        "electrónica y debe continuar el tratamiento hasta un "
                        "nuevo control analítico por su médico de Atención "
                        "Primaria."
                    )
                    r["follow_up"] = "Hierro oral hasta IQ"
                else:
                    r["excluded_iron"] = True
                    r["iron_treatment"] = "No candidato a optimización con hierro."

    # Rama Hb < 11 g/dL
    else:
        if tsat >= 30 and ferritin < 100:
            r["discordant_iron"] = True
            r["iron_treatment"] = (
                "<b>Situación analítica discordante: TSAT >=30 % con "
                "ferritina <100 ng/mL.</b> Reevaluar la analítica y el "
                "caso clínico. En caso de duda, derivar a Hematología."
            )
            r["follow_up"] = "Hematología"
        elif r["iron_contraindicated"]:
            r["iron_treatment"] = (
                "<b>Paciente con contraindicación para el tratamiento con hierro.</b>"
            )
            r["follow_up"] = "Hematología"
        elif tsat < 20:
            if ferritin < 200:
                r["iron_treatment"] = _ferinject_text(
                    1000, blood_bank_10_15_days=True
                )
                r["episode_required"] = True
                r["follow_up"] = "Banco de Sangre (10–15 días) / Hematología"
            elif ferritin > 200:
                r["iron_treatment"] = _ferinject_text(
                    500, blood_bank_10_15_days=True
                )
                r["episode_required"] = True
                r["follow_up"] = "Banco de Sangre (10–15 días) / Hematología"
            else:
                r["iron_treatment"] = (
                    "Ferritina exactamente 200 ng/mL (fuera de los umbrales "
                    "<200 / >200 del esquema). Valorar con Hematología."
                )
                r["follow_up"] = "Hematología"
        elif 20 <= tsat <= 30:
            r["iron_treatment"] = _ferinject_text(500, blood_bank_10_15_days=True)
            r["episode_required"] = True
            r["follow_up"] = "Banco de Sangre (10–15 días) / Hematología"
        else:
            r["iron_treatment"] = (
                "Valorar con Hematología antes de iniciar tratamiento con hierro."
            )
            r["follow_up"] = "Hematología"

        r["follow_up_reasons"].append(
            "Si hay hematólogo disponible, consultar con Hematólogo "
            "antes de administrar el hierro pautado. Si no hay "
            "hematólogo disponible, administrar el hierro pautado y "
            "<b>citar en Banco de Sangre a los 10–15 días.</b>"
        )

    if p["chemotherapy"]:
        r["follow_up_reasons"].append("Paciente en tratamiento con quimioterapia.")

    if p["gfr"] not in ("", None) and float(p["gfr"]) < 60:
        r["follow_up_reasons"].append(
            f"Paciente con enfermedad renal crónica. FG: {fmt(p['gfr'], 0)} ml/min."
        )

    return r


# =========================================================
# TEXTO CLÍNICO (EPISODIO)
# =========================================================


def build_copy_text(patient, result):
    lines = [
        "<b>OPTIMIZACIÓN PBM HCU/SECTOR III.</b>",
        "",
        f"Paciente de {patient['age']} años que va a ser intervenido/a "
        f"de <b>{patient['procedure']}</b> ({patient['specialty']}).",
        "",
        "<b>Analítica:</b>",
        f"Hb: <b>{fmt(patient['hb'])} g/dL.</b>",
    ]

    if (
        patient["hematological_condition"]
        or result["episode_required"]
        or result["iron_contraindicated"]
        or result["discordant_iron"]
    ):
        if patient["ferritin"] not in ("", None):
            lines.append(f"Ferritina: {fmt(patient['ferritin'], 0)} ng/mL.")
        if patient["tsat"] not in ("", None):
            lines.append(f"TSAT: {fmt(patient['tsat'], 0)} %.")

    if result["b12_treatment"]:
        lines.extend(
            [
                "",
                "<b>Vitamina B12:</b>",
                f"Valor de B12: {fmt(patient['b12'], 0)}.",
                result["b12_treatment"],
            ]
        )

    if result["folate_treatment"]:
        lines.extend(
            [
                "",
                "<b>Ácido fólico:</b>",
                f"Valor de ácido fólico: {fmt(patient['folate'], 1)}.",
                result["folate_treatment"],
            ]
        )

    if patient["hematological_condition"]:
        lines.extend(
            [
                "",
                "<b>Situación clínica relevante:</b>",
                "Paciente con enfermedad hematológica conocida o sospecha "
                "de enfermedad hematológica.",
            ]
        )

    if patient["chemotherapy"]:
        lines.extend(
            [
                "",
                "<b>Paciente en tratamiento con quimioterapia.</b>",
            ]
        )

    if result["iron_contraindicated"]:
        lines.extend(
            [
                "",
                "<b>Paciente con contraindicación para el tratamiento con hierro.</b>",
            ]
        )

    if result["discordant_iron"]:
        lines.extend(
            [
                "",
                "<b>Situación analítica discordante:</b>",
                "TSAT >=30 % con ferritina <100 ng/mL. "
                "Reevaluar la analítica y el caso clínico. "
                "En caso de duda, derivar a Hematología.",
            ]
        )

    if result["iron_treatment"]:
        lines.extend(
            [
                "",
                "<b>Tratamiento con hierro:</b>",
                result["iron_treatment"],
            ]
        )

    if result["follow_up"]:
        lines.extend(
            [
                "",
                "<b>Seguimiento:</b>",
                f"<b>{result['follow_up']}</b>",
            ]
        )

        for reason in result["follow_up_reasons"]:
            lines.append(reason)

    return "\n".join(lines)


# =========================================================
# GENERADOR PDF
# =========================================================


def make_pdf(title, paragraphs, patient=None):
    if not REPORTLAB_AVAILABLE:
        return None

    try:
        buffer = io.BytesIO()

        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=1.7 * cm,
            leftMargin=1.7 * cm,
            topMargin=1.6 * cm,
            bottomMargin=1.6 * cm,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "PBMTitle",
            parent=styles["Title"],
            fontSize=16,
            leading=20,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#17365D"),
            spaceAfter=4,
        )
        heading_style = ParagraphStyle(
            "PBMHeading",
            parent=styles["Heading2"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#17365D"),
            spaceBefore=8,
            spaceAfter=4,
        )
        body_style = ParagraphStyle(
            "PBMBody",
            parent=styles["BodyText"],
            fontSize=9.5,
            leading=13.5,
            textColor=colors.HexColor("#222222"),
            spaceAfter=4,
        )

        story = [
            Paragraph(escape(title), title_style),
            Paragraph(
                "Optimización PBM · Hospital Clínico Universitario Lozano Blesa",
                ParagraphStyle(
                    "Sub",
                    parent=body_style,
                    alignment=TA_CENTER,
                    textColor=colors.HexColor("#555555"),
                    fontSize=9,
                ),
            ),
            Spacer(1, 6),
            HRFlowable(
                width="100%",
                thickness=1.5,
                color=colors.HexColor("#17365D"),
                spaceAfter=10,
            ),
        ]

        for item in paragraphs:
            kind = item[0]
            content = item[1]

            if kind == "heading":
                story.append(Paragraph(escape(content), heading_style))
            elif kind == "body":
                story.append(Paragraph(bold_text_to_safe_html(content), body_style))
            elif kind == "card":
                # Cuadro destacado para instrucciones de medicamentos sin usar caracteres raros
                p = Paragraph(bold_text_to_safe_html(content), body_style)
                tbl = Table([[p]], colWidths=[16.0 * cm])
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F0F4F8")),
                            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#17365D")),
                            ("TOPPADDING", (0, 0), (-1, -1), 8),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                            ("LEFTPADDING", (0, 0), (-1, -1), 10),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                        ]
                    )
                )
                story.extend([Spacer(1, 2), tbl, Spacer(1, 6)])
            elif kind == "table":
                data = [
                    [Paragraph(escape(str(x)), body_style) for x in row]
                    for row in content
                ]
                table = Table(data, colWidths=[6.0 * cm, 10.0 * cm])
                table.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0F6")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17365D")),
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFC9D4")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                            ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ]
                    )
                )
                story.extend([table, Spacer(1, 8)])

        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    except Exception:
        return None


def clinical_pdf(patient, result):
    paragraphs = [
        ("heading", "Datos del paciente"),
        (
            "table",
            [
                ["Edad", f"{patient['age']} años"],
                ["Sexo", patient["sex"]],
                ["Cirugía", f"{patient['specialty']} — {patient['procedure']}"],
                ["Historia clínica", patient["history_number"] or "—"],
            ],
        ),
        ("heading", "Analítica"),
        (
            "table",
            [
                ["Hemoglobina", f"{fmt(patient['hb'])} g/dL"],
                ["Ferritina", f"{fmt(patient['ferritin'], 0)} ng/mL"],
                ["TSAT", f"{fmt(patient['tsat'], 0)} %"],
                ["Vitamina B12", fmt(patient["b12"], 0)],
                ["Ácido fólico", fmt(patient["folate"], 1)],
                ["FG", f"{fmt(patient['gfr'], 0)} ml/min"],
            ],
        ),
        ("heading", "Conducta"),
        ("body", build_copy_text(patient, result)),
    ]
    return make_pdf("Informe de Optimización PBM", paragraphs, patient)


# =========================================================
# INFORMACIÓN AL PACIENTE
# =========================================================


def patient_information_pdf(patient, result):
    paragraphs = []

    # 1. Introducción PBM (Texto estándar para todos los pacientes)
    paragraphs.append(("heading", "Optimización y Cuidado de la Sangre (Programa PBM)"))
    paragraphs.append(
        (
            "body",
            "Para garantizar la máxima seguridad y favorecer una recuperación más rápida y cómoda tras la cirugía, "
            "en este hospital aplicamos de forma habitual el programa de Optimización Preoperatoria de la Sangre del Paciente "
            "(conocido por sus siglas en inglés como PBM, Patient Blood Management). Estas medidas forman parte de la práctica "
            "médica habitual y de los protocolos de calidad del hospital para garantizar una atención óptima, más segura y personalizada.",
        )
    )

    paragraphs.append(("heading", "¿En qué consiste?"))
    paragraphs.append(
        (
            "body",
            "• Optimización preoperatoria: Significa preparar y poner a punto su organismo antes de la intervención. "
            "Durante la consulta previa, evaluamos sus niveles de hierro y hemoglobina (glóbulos rojos) para detectar si padece anemia. "
            "Si es necesario, se le administrará un tratamiento para corregir y subir sus niveles antes de la operación.\n\n"
            "• Estrategia PBM (Cuidado de la sangre): Es un conjunto de medidas preventivas que aplicamos antes, durante y después "
            "de la cirugía para cuidar de su propia sangre, minimizar la pérdida sanguínea y reducir la necesidad de transfusiones.",
        )
    )

    # 2. Plan Personalizado
    paragraphs.append(("heading", "Su plan personalizado"))
    paragraphs.append(("body", f"Cirugía prevista: {patient['procedure']}"))

    iron_tx = result.get("iron_treatment") or ""

    # Ferinject / Venofer
    if "Ferinject" in iron_tx or "Venofer" in iron_tx:
        nombre_tx = "Ferinject" if "Ferinject" in iron_tx else "Venofer"
        paragraphs.append(("heading", f"Hierro intravenoso ({nombre_tx})"))
        paragraphs.append(
            (
                "card",
                "El hierro es necesario para fabricar hemoglobina y glóbulos rojos.\n"
                "En su caso se ha indicado hierro intravenoso para aportar hierro al organismo y ayudar a mejorar sus niveles antes de la cirugía.\n\n"
                "¿Dónde se administrará?\n"
                "• Lugar: Banco de Sangre – Servicio de Hematología-Transfusiones\n"
                "• Ubicación: 3.ª planta, Edificio de Consultas Externas\n"
                "• Centro: Hospital Clínico Universitario Lozano Blesa\n"
                "• Teléfono de contacto: 976 765 700\n\n"
                "Deberá acudir en la fecha y hora que le indique el equipo médico.",
            )
        )

    # Fe oral (Ferbisol / Fisiogen Ferro Forte / Tardyferon)
    elif (
        "Ferbisol" in iron_tx
        or "Fisiogen Ferro Forte" in iron_tx
        or "Tardyferon" in iron_tx
        or "Fe oral" in iron_tx
    ):
        paragraphs.append(("heading", "Hierro por vía oral"))
        paragraphs.append(
            (
                "card",
                "El hierro es necesario para fabricar hemoglobina y glóbulos rojos.\n"
                "En su caso se ha indicado tratamiento con hierro por vía oral:\n"
                "• Pauta habitual: Ferbisol 1 comprimido al día en el desayuno con zumo de naranja, sin lácteos.\n"
                "• Si no lo tolera: Fisiogen Ferro Forte (no financiado).\n\n"
                "Se le ha pautado en la receta electrónica y debe continuar el tratamiento hasta un nuevo control analítico por su médico de Atención Primaria.",
            )
        )

    # Vitamina B12
    if result.get("b12_treatment"):
        paragraphs.append(("heading", "Vitamina B12"))
        paragraphs.append(
            (
                "card",
                "La vitamina B12 es fundamental para la correcta formación de los glóbulos rojos y para el funcionamiento normal del organismo.\n"
                "En sus análisis se han detectado niveles bajos de vitamina B12, por lo que se le ha indicado tratamiento.\n\n"
                f"Pauta prescrita:\n{strip_bold_tags(result['b12_treatment'])}",
            )
        )

    # Ácido Fólico
    if result.get("folate_treatment"):
        paragraphs.append(("heading", "Ácido fólico"))
        paragraphs.append(
            (
                "card",
                "El ácido fólico es fundamental para la correcta formación de los glóbulos rojos.\n"
                "En sus análisis se han detectado niveles bajos de ácido fólico, por lo que se le ha indicado tratamiento.\n\n"
                f"Pauta prescrita:\n{strip_bold_tags(result['folate_treatment'])}",
            )
        )

    # 3. Qué ocurre después
    paragraphs.append(("heading", "¿Qué ocurre después?"))
    paragraphs.append(
        (
            "body",
            "El objetivo es que su organismo tenga tiempo para aprovechar el tratamiento antes de la intervención. "
            "El equipo médico realizará el seguimiento necesario y le indicará cuándo debe realizarse el siguiente control analítico.\n\n"
            "Si la cirugía se realiza antes del siguiente control, siga las indicaciones de su equipo médico y continúe el tratamiento que se le haya indicado.",
        )
    )

    # 4. Cierre
    paragraphs.append(("heading", "Estamos preparando su cirugía con usted"))
    paragraphs.append(
        (
            "body",
            "El objetivo de este tratamiento es ayudarle a llegar a la intervención en las mejores condiciones posibles y favorecer una buena recuperación.\n\n"
            "Si tiene alguna duda sobre el tratamiento indicado, consulte con su equipo médico.",
        )
    )

    return make_pdf("PREPARACIÓN ANTES DE SU CIRUGÍA", paragraphs, patient)


# =========================================================
# INTERFAZ
# =========================================================

st.markdown(
    """
    <style>
    .main-title {
        background:#17365d;
        color:white;
        padding:24px;
        border-radius:12px;
        text-align:center;
        margin-bottom:24px;
    }
    .main-title h1 { margin:0; font-size:30px; }
    .main-title p { margin:6px 0 0; font-size:15px; }
    .section-title {
        color:#17365d;
        font-size:21px;
        font-weight:700;
        margin-top:12px;
        margin-bottom:14px;
    }
    .result-box {
        background:#f8fafc;
        border:1px solid #dbe3ea;
        border-radius:10px;
        padding:18px;
        line-height:1.6;
        white-space:pre-wrap;
        margin-bottom: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="main-title">
        <h1>Optimización PBM</h1>
        <p>Hospital Clínico Universitario Lozano Blesa / SECTOR III</p>
    </div>
    """,
    unsafe_allow_html=True,
)

init_db()

if "result" not in st.session_state:
    st.session_state.result = None
if "patient" not in st.session_state:
    st.session_state.patient = None


# =========================================================
# 1. DATOS DEL PACIENTE
# =========================================================

st.markdown('<div class="section-title">1. Datos del paciente</div>', unsafe_allow_html=True)

c1, c2, c3 = st.columns(3)

with c1:
    age = st.number_input("Edad", min_value=0, max_value=120, step=1, value=0)

with c2:
    sex = st.selectbox("Sexo", ["", "Mujer", "Hombre"])

with c3:
    history_number = st.text_input("N.º de historia clínica")

st.divider()


# =========================================================
# 2. CIRUGÍA
# =========================================================

st.markdown(
    '<div class="section-title">2. Cirugía candidata a optimización</div>',
    unsafe_allow_html=True,
)

specialty = st.selectbox(
    "Especialidad quirúrgica",
    [""] + SPECIALTIES,
)

if specialty:
    procedure = st.selectbox(
        "Procedimiento",
        [""] + SURGERIES[specialty],
    )
else:
    procedure = ""

st.divider()


# =========================================================
# 3. ANALÍTICA
# =========================================================

st.markdown('<div class="section-title">3. Analítica</div>', unsafe_allow_html=True)

c1, c2 = st.columns(2)

with c1:
    hb = st.number_input("Hemoglobina (Hb) g/dL", min_value=0.0, step=0.1, format="%.1f")
    ferritin = st.number_input("Ferritina ng/mL", min_value=0.0, step=1.0)
    tsat = st.number_input("TSAT %", min_value=0.0, step=1.0)

with c2:
    b12 = st.number_input("Vitamina B12", min_value=0.0, step=1.0)
    folate = st.number_input("Ácido fólico", min_value=0.0, step=0.1)
    gfr = st.number_input("FG ml/min", min_value=0.0, step=1.0)

st.divider()


# =========================================================
# 4. SITUACIONES CLÍNICAS
# =========================================================

st.markdown('<div class="section-title">4. Situaciones clínicas</div>', unsafe_allow_html=True)

chemotherapy = st.checkbox("Paciente en tratamiento con quimioterapia (QT)")
malabsorption = st.checkbox("Mala absorción digestiva")
hematological_condition = st.checkbox(
    "Enfermedad hematológica conocida o sospecha"
)

st.markdown("**Contraindicaciones del hierro**")

infection = st.checkbox("Infección aguda o crónica")
iron_hypersensitivity = st.checkbox("Hipersensibilidad al hierro")
cirrhosis = st.checkbox("Cirrosis")
transaminases_above_3x = st.checkbox("Transaminasas >3×")

st.divider()


# =========================================================
# 5. BOTONES
# =========================================================

b1, b2 = st.columns([2, 1])

with b1:
    calculate = st.button(
        "CALCULAR CONDUCTA",
        type="primary",
        use_container_width=True,
    )

with b2:
    new_patient = st.button(
        "NUEVO PACIENTE",
        use_container_width=True,
    )

if new_patient:
    st.session_state.clear()
    st.rerun()


# =========================================================
# CÁLCULO
# =========================================================

if calculate:
    if age <= 0:
        st.error("Introducir la edad del paciente.")
        st.stop()

    if not sex:
        st.error("Seleccionar el sexo del paciente.")
        st.stop()

    patient = {
        "age": age,
        "sex": sex,
        "history_number": history_number.strip(),
        "specialty": specialty,
        "procedure": procedure,
        "hb": hb if hb > 0 else "",
        "ferritin": ferritin if ferritin > 0 else "",
        "tsat": tsat if tsat > 0 else "",
        "b12": b12 if b12 > 0 else "",
        "folate": folate if folate > 0 else "",
        "gfr": gfr if gfr > 0 else "",
        "chemotherapy": chemotherapy,
        "malabsorption": malabsorption,
        "hematological_condition": hematological_condition,
        "infection": infection,
        "iron_hypersensitivity": iron_hypersensitivity,
        "cirrhosis": cirrhosis,
        "transaminases_above_3x": transaminases_above_3x,
    }

    result = calculate_pbm(patient)

    st.session_state.patient = patient
    st.session_state.result = result


# =========================================================
# RESULTADO
# =========================================================

if st.session_state.result:
    result = st.session_state.result
    patient = st.session_state.patient

    st.divider()
    st.markdown(
        '<div class="section-title">CONDUCTA — COPIAR EN EPISODIO</div>',
        unsafe_allow_html=True,
    )

    if result["error"]:
        st.error(result["error"])
    else:
        if result["excluded_iron"]:
            st.warning(
                "Paciente con Hb >13 g/dL, no candidato a optimización "
                "con hierro según protocolo."
            )

        if result["discordant_iron"]:
            st.warning(
                "Situación analítica discordante: TSAT >=30 % + ferritina "
                "<100 ng/mL. Reevaluar la analítica y el caso clínico. "
                "En caso de duda, derivar a Hematología."
            )

        copy_text_html = build_copy_text(patient, result)
        copy_text_plain = strip_bold_tags(copy_text_html)
        copy_html_payload = copy_text_html.replace("\n", "<br>")

        st.markdown(
            '<div class="result-box">' + copy_html_payload + "</div>",
            unsafe_allow_html=True,
        )

        import streamlit.components.v1 as components

        components.html(
            f"""
            <button onclick="copyPBM()" style="
                background:#17365d;
                color:white;
                border:none;
                padding:12px 18px;
                border-radius:8px;
                cursor:pointer;
                font-weight:700;
                font-size:15px;
                width: 100%;">
                📋 COPIAR TEXTO AL EPISODIO
            </button>
            <div id="status" style="margin-top:6px; text-align:center; color:#17365d; font-weight:bold;"></div>

            <script>
            const plainText = {copy_text_plain!r};
            const htmlText = {copy_html_payload!r};

            function copyPBM() {{
                if (navigator.clipboard && window.ClipboardItem) {{
                    const htmlBlob = new Blob([htmlText], {{ type: "text/html" }});
                    const textBlob = new Blob([plainText], {{ type: "text/plain" }});
                    navigator.clipboard.write([
                        new ClipboardItem({{
                            "text/html": htmlBlob,
                            "text/plain": textBlob
                        }})
                    ]).then(function() {{
                        document.getElementById("status").innerText = "✓ Copiado al portapapeles";
                    }}).catch(function() {{
                        fallbackCopy();
                    }});
                }} else {{
                    fallbackCopy();
                }}
            }}

            function fallbackCopy() {{
                navigator.clipboard.writeText(plainText).then(function() {{
                    document.getElementById("status").innerText = "✓ Copiado al portapapeles";
                }}).catch(function() {{
                    document.getElementById("status").innerText =
                        "Error al copiar. Selecciona el texto manualmente.";
                }});
            }}
            </script>
            """,
            height=70,
        )

        st.divider()

        # -------------------------------------------------
        # REGISTRO
        # -------------------------------------------------

        st.markdown(
            '<div class="section-title">Registro</div>',
            unsafe_allow_html=True,
        )

        st.info(
            "El registro guarda los datos introducidos y la conducta "
            "obtenida para permitir la evaluación del circuito PBM."
        )

        if st.button(
            "💾 REGISTRAR PACIENTE EN LA BASE DE DATOS",
            use_container_width=True,
        ):
            if not patient["history_number"]:
                st.error("Introducir el número de historia clínica antes de registrar.")
            else:
                save_patient(patient, result)
                st.success("Paciente registrado correctamente.")

        # -------------------------------------------------
        # INFORMES
        # -------------------------------------------------

        st.divider()
        st.markdown(
            '<div class="section-title">Informes</div>',
            unsafe_allow_html=True,
        )

        if not REPORTLAB_AVAILABLE:
            st.warning("Para generar PDF es necesario instalar reportlab.")
        else:
            pdf1 = clinical_pdf(patient, result)
            pdf2 = patient_information_pdf(patient, result)

            if pdf1 is None or pdf2 is None:
                st.error(
                    "No se han podido generar los PDF. Comprueba que reportlab esté instalado correctamente."
                )
            else:
                c1, c2 = st.columns(2)

                with c1:
                    st.download_button(
                        "📄 INFORME CLÍNICO",
                        data=pdf1,
                        file_name="Informe_Optimizacion_PBM.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )

                with c2:
                    st.download_button(
                        "🧑‍⚕️ INFORMACIÓN PARA EL PACIENTE",
                        data=pdf2,
                        file_name="Informacion_Paciente_PBM.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )


# =========================================================
# ÁREA ADMINISTRATIVA
# =========================================================

st.divider()
st.markdown(
    '<div class="section-title">Área administrativa</div>',
    unsafe_allow_html=True,
)

with st.expander("🔐 Acceso administrador"):
    admin_password = st.text_input(
        "Contraseña de administrador",
        type="password",
    )

    if ADMIN_PASSWORD and admin_password == ADMIN_PASSWORD:
        st.success("Acceso autorizado.")

        if st.button(
            "📊 EXPORTAR BASE DE DATOS A EXCEL",
            use_container_width=True,
        ):
            if pd is None:
                st.error("No está instalada la librería pandas.")
            else:
                excel_data = export_database()

                st.download_button(
                    "⬇️ DESCARGAR EXCEL",
                    data=excel_data,
                    file_name=f"PBM_HCU_SECTOR_III_{datetime.now():%Y%m%d_%H%M}.xlsx",
                    mime=(
                        "application/vnd.openxmlformats-officedocument."
                        "spreadsheetml.sheet"
                    ),
                    use_container_width=True,
                )

    elif admin_password:
        st.error("Contraseña incorrecta.")


# =========================================================
# PIE
# =========================================================

st.caption(
    "Herramienta de apoyo a la decisión clínica. "
    "La conducta debe ser revisada por el profesional responsable."
)

