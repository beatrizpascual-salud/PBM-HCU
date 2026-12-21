import hashlib
import io
import json
import os
import re
import sqlite3
from datetime import datetime
from html import escape

import streamlit as st
import streamlit.components.v1 as components

# Dependencias opcionales para informes y exportación
try:
    import pandas as pd
except ImportError:
    pd = None

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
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
    menu_items={
        "Get help": None,
        "Report a bug": None,
        "About": "Herramienta de apoyo a la decisión clínica para la optimización PBM.",
    },
)

DB_PATH = os.environ.get("PBM_DB_PATH", "pbm_database.sqlite3")
try:
    ADMIN_PASSWORD = st.secrets.get(
        "PBM_ADMIN_PASSWORD", os.environ.get("PBM_ADMIN_PASSWORD", "")
    )
except Exception:
    # Sin secrets.toml (p. ej. en local): la exportación queda deshabilitada
    ADMIN_PASSWORD = os.environ.get("PBM_ADMIN_PASSWORD", "")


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
    with sqlite3.connect(DB_PATH) as conn:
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


def save_patient(patient, result):
    with sqlite3.connect(DB_PATH) as conn:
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
                patient["hb"] if patient["hb"] not in ("", None) else None,
                patient["ferritin"] if patient["ferritin"] not in ("", None) else None,
                patient["tsat"] if patient["tsat"] not in ("", None) else None,
                patient["b12"] if patient["b12"] not in ("", None) else None,
                patient["folate"] if patient["folate"] not in ("", None) else None,
                patient["gfr"] if patient["gfr"] not in ("", None) else None,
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


def export_database():
    if pd is None:
        return None
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query("SELECT * FROM pbm_patients ORDER BY id DESC", conn)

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
    return f"{float(value):.{decimals}f}".replace(".", ",")

def _num(patient, key):
    value = patient.get(key)
    if value in ("", None):
        return None
    return float(value)


def patient_conditioners(patient):
    """Condicionantes clínicos que deben constar en el texto del episodio."""
    items = []
    if patient.get("chemotherapy"):
        items.append("Paciente en tratamiento con quimioterapia (QT).")
    if patient.get("malabsorption"):
        items.append("Mala absorción digestiva.")
    if patient.get("hematological_condition"):
        items.append(
            "Enfermedad hematológica conocida o sospecha de enfermedad hematológica."
        )
    gfr = _num(patient, "gfr")
    if gfr is not None and gfr < 60:
        if gfr < 15:
            stage = "G5"
        elif gfr < 30:
            stage = "G4"
        elif gfr < 45:
            stage = "G3b"
        else:
            stage = "G3a"
        items.append(
            "Función renal reducida compatible con enfermedad renal crónica "
            f"{stage} (FG {fmt(gfr, 0)} ml/min/1,73 m²)."
        )
    contraindications = []
    if patient.get("infection"):
        contraindications.append("infección aguda o crónica")
    if patient.get("iron_hypersensitivity"):
        contraindications.append("hipersensibilidad al hierro")
    if patient.get("cirrhosis"):
        contraindications.append("cirrosis")
    if patient.get("transaminases_above_3x"):
        contraindications.append("transaminasas >3×")
    if contraindications:
        items.append(
            "Contraindicación para el tratamiento con hierro: "
            + ", ".join(contraindications)
            + "."
        )
    return items


def validate_patient(patient):
    """Validación de plausibilidad y alertas clínicas.

    Devuelve un diccionario con:
    - errors: impiden calcular (valores imposibles o probablemente en otra unidad).
    - confirmations: valores posibles pero extremos; exigen confirmación expresa.
    - alerts: gravedad/discordancias; se muestran y, si episode=True, constan
      en el texto para la historia. No cambian la pauta del algoritmo.
    """
    errors = []
    confirmations = []
    alerts = []

    def alert(level, text, episode=True):
        alerts.append({"level": level, "text": text, "episode": episode})

    # Edad y sexo son opcionales: solo sirven para redactar el texto.
    age = _num(patient, "age")
    if age is not None and (age <= 0 or age > 120):
        errors.append("La edad introducida no es plausible: debe estar entre 1 y 120 años.")
    elif age is not None:
        if age < 18:
            alert(
                "warning",
                "Paciente menor de 18 años: comprobar que el programa de "
                "optimización y las dosis son aplicables.",
            )
        if age > 100:
            confirmations.append(f"Edad de {fmt(age, 0)} años: comprobar que es correcta.")

    if not patient.get("specialty"):
        errors.append("Seleccionar la especialidad quirúrgica.")
    if not patient.get("procedure"):
        errors.append("Seleccionar el procedimiento quirúrgico.")

    hb = _num(patient, "hb")
    if hb is None:
        errors.append("Introducir la hemoglobina (Hb) en g/dL.")
    elif hb <= 0:
        errors.append("La Hb debe ser mayor que 0 g/dL.")
    elif hb > 25:
        if 30 <= hb <= 250:
            errors.append(
                f"Hb de {fmt(hb, 0)}: parece introducida en g/L. "
                f"Si el valor es {fmt(hb, 0)} g/L, introduce {fmt(hb / 10)} g/dL."
            )
        else:
            errors.append(f"Hb de {fmt(hb)} g/dL no plausible: revisar el valor y las unidades.")
    else:
        if hb < 7:
            alert(
                "error",
                f"ALERTA DE GRAVEDAD: Hb {fmt(hb)} g/dL. Valorar de forma "
                "inmediata síntomas, sangrado, comorbilidad y plazo quirúrgico; "
                "la optimización programada puede no ser suficiente.",
            )
        elif hb < 8:
            alert(
                "warning",
                f"Anemia grave (Hb {fmt(hb)} g/dL): valorar síntomas, "
                "comorbilidad y plazo hasta la cirugía.",
            )
        elif hb < 10:
            alert(
                "warning",
                f"Anemia importante (Hb {fmt(hb)} g/dL): valorar síntomas, "
                "comorbilidad y plazo hasta la cirugía.",
            )
        if hb > 17:
            alert(
                "warning",
                f"Hb elevada ({fmt(hb)} g/dL): comprobar el valor y valorar "
                "causas de poliglobulia/hemoconcentración.",
            )
        if hb > 20:
            confirmations.append(f"Hb de {fmt(hb)} g/dL: valor extremo, comprobar unidades y analítica.")

    ferritin = _num(patient, "ferritin")
    if ferritin is not None:
        if ferritin < 0:
            errors.append("La ferritina no puede ser negativa.")
        elif ferritin > 20000:
            errors.append(f"Ferritina de {fmt(ferritin, 0)} ng/mL no plausible: revisar valor y unidades.")
        else:
            if ferritin == 0:
                confirmations.append("Ferritina 0 ng/mL: comprobar que no es un campo sin rellenar.")
            if ferritin > 5000:
                confirmations.append(f"Ferritina de {fmt(ferritin, 0)} ng/mL: valor extremo, comprobarlo.")
            elif ferritin > 1000:
                alert(
                    "warning",
                    f"Ferritina muy elevada ({fmt(ferritin, 0)} ng/mL): valorar "
                    "inflamación, hepatopatía o sobrecarga férrica antes de dar hierro.",
                )

    tsat = _num(patient, "tsat")
    if tsat is not None:
        if tsat < 0 or tsat > 100:
            errors.append(f"TSAT de {fmt(tsat, 0)} % imposible: debe estar entre 0 y 100 %.")
        else:
            if tsat == 0:
                confirmations.append("TSAT 0 %: comprobar que no es un campo sin rellenar.")
            if tsat > 80:
                confirmations.append(f"TSAT de {fmt(tsat, 0)} %: valor extremo, comprobarlo.")
            elif tsat > 50:
                alert(
                    "warning",
                    f"TSAT elevado ({fmt(tsat, 0)} %): valorar sobrecarga férrica "
                    "o error analítico antes de dar hierro.",
                )

    b12 = _num(patient, "b12")
    if b12 is not None:
        if b12 < 0:
            errors.append("La vitamina B12 no puede ser negativa.")
        elif b12 > 20000:
            errors.append(f"Vitamina B12 de {fmt(b12, 0)} pg/mL no plausible: revisar valor y unidades.")
        else:
            if b12 == 0:
                confirmations.append("Vitamina B12 0 pg/mL: comprobar que no es un campo sin rellenar.")
            if b12 > 2000:
                confirmations.append(
                    f"Vitamina B12 de {fmt(b12, 0)} pg/mL: comprobar unidades (pg/mL) y suplementos."
                )

    folate = _num(patient, "folate")
    if folate is not None:
        if folate < 0:
            errors.append("El ácido fólico no puede ser negativo.")
        elif folate > 200:
            errors.append(f"Ácido fólico de {fmt(folate)} ng/mL no plausible: revisar valor y unidades.")
        else:
            if folate == 0:
                confirmations.append("Ácido fólico 0 ng/mL: comprobar que no es un campo sin rellenar.")
            if folate > 20:
                confirmations.append(
                    f"Ácido fólico de {fmt(folate)} ng/mL: comprobar unidades (ng/mL) y suplementos."
                )

    gfr = _num(patient, "gfr")
    if gfr is not None:
        if gfr < 0:
            errors.append("El FG no puede ser negativo.")
        elif gfr > 250:
            errors.append(f"FG de {fmt(gfr, 0)} ml/min/1,73 m² no plausible: revisar el valor.")
        else:
            if gfr > 150:
                confirmations.append(f"FG de {fmt(gfr, 0)} ml/min/1,73 m²: comprobar que es correcto.")
            if gfr < 15:
                alert(
                    "error",
                    f"ALERTA RENAL: FG {fmt(gfr, 0)} ml/min/1,73 m² (G5). "
                    "Valorar enfermedad renal avanzada/diálisis y coordinación con Nefrología.",
                )
            elif gfr < 30:
                alert(
                    "warning",
                    f"Enfermedad renal crónica grave (FG {fmt(gfr, 0)} ml/min/1,73 m², G4).",
                )
            elif gfr < 60:
                alert(
                    "info",
                    f"Función renal reducida (FG {fmt(gfr, 0)} ml/min/1,73 m²): "
                    "compatible con enfermedad renal crónica si se mantiene en el tiempo.",
                )

    # Discordancias entre parámetros. Solo con valores posibles: con un
    # TSAT imposible (>100 %) o una ferritina negativa ya salta el error
    # de plausibilidad y la discordancia solo añadiría ruido.
    _iron_profile_plausible = (
        ferritin is not None and tsat is not None
        and ferritin >= 0 and 0 <= tsat <= 100
    )
    if _iron_profile_plausible:
        if tsat > 30 and ferritin < 100:
            alert(
                "warning",
                "Perfil férrico discordante: TSAT >30 % con ferritina <100 ng/mL. "
                "Reevaluar la analítica y el caso clínico; en caso de duda, Hematología.",
            )
        if tsat < 20 and ferritin > 500:
            alert(
                "warning",
                "TSAT <20 % con ferritina >500 ng/mL: posible déficit funcional "
                "de hierro/inflamación. Valorar contexto inflamatorio (p. ej. PCR) "
                "antes de decidir.",
            )
        if ferritin <= 30 and 20 <= tsat < 30:
            alert(
                "info",
                "Ferritina baja con TSAT no baja: perfil férrico poco concordante, "
                "revisar la analítica.",
            )
    if hb is not None and hb > 13 and (
        (ferritin is not None and ferritin <= 30) or (tsat is not None and tsat < 20)
    ):
        alert(
            "warning",
            "Hb >13 g/dL pero con datos de déficit férrico: no candidato a "
            "optimización según el algoritmo, pero conviene valorar el déficit "
            "férrico sin anemia.",
        )
    if (
        hb is not None and hb < 10 and ferritin is not None and ferritin > 500
        and tsat is not None and 30 <= tsat <= 100
    ):
        alert(
            "warning",
            "Anemia importante con ferritina alta y TSAT no bajo: la anemia "
            "probablemente no es solo ferropénica; valorar otras causas/Hematología.",
        )
    if (
        patient.get("malabsorption") and hb is not None and hb > 12.5
        and ferritin is not None and ferritin > 500
        and tsat is not None and tsat <= 20
    ):
        alert(
            "warning",
            "Mala absorción digestiva pero la rama del algoritmo pauta hierro "
            "oral (ferritina >500 ng/mL): revisar si procede vía intravenosa.",
        )
    # Perfil que el algoritmo deriva a valorar con Hematología sin pautar
    # hierro: TSAT >30 % con Hb <11 y ferritina >=100 ng/mL, o con
    # Hb 11-12,5 y ferritina exactamente 100 ng/mL. Sin esta alerta, las
    # casillas de TSAT y ferritina quedaban sin marcar en esos casos.
    _iron_contraindicated = any(
        patient.get(key)
        for key in (
            "infection",
            "iron_hypersensitivity",
            "cirrhosis",
            "transaminases_above_3x",
        )
    )
    if (
        not patient.get("hematological_condition")
        and not _iron_contraindicated
        and hb is not None
        and ferritin is not None
        and tsat is not None
        and 30 < tsat <= 100
        and (
            (hb < 11 and ferritin >= 100)
            or (11 <= hb <= 12.5 and ferritin == 100)
        )
    ):
        alert(
            "warning",
            "TSAT >30 % con este perfil férrico: el algoritmo indica "
            "valorar con Hematología antes de iniciar tratamiento con hierro.",
        )

    # Casillas a marcar en el formulario: valores discordantes, graves,
    # imposibles o extremos que hay que comprobar.
    highlight_fields = {}
    _priority = {"info": 1, "warning": 2, "error": 3}

    def mark(field, level):
        if _priority[level] > _priority.get(highlight_fields.get(field), 0):
            highlight_fields[field] = level

    if age is not None and (age <= 0 or age > 120):
        mark("age", "error")
    elif age is not None and (age < 18 or age > 100):
        mark("age", "warning")
    if hb is not None:
        if hb <= 0 or hb > 25 or hb < 7:
            mark("hb", "error")
        elif hb < 10 or hb > 17:
            mark("hb", "warning")
    if ferritin is not None:
        if ferritin < 0 or ferritin > 20000:
            mark("ferritin", "error")
        elif ferritin == 0 or ferritin > 1000:
            mark("ferritin", "warning")
    if tsat is not None:
        if tsat < 0 or tsat > 100:
            mark("tsat", "error")
        elif tsat == 0 or tsat > 50:
            mark("tsat", "warning")
    if b12 is not None:
        if b12 < 0 or b12 > 20000:
            mark("b12", "error")
        elif b12 == 0 or b12 > 2000:
            mark("b12", "warning")
    if folate is not None:
        if folate < 0 or folate > 200:
            mark("folate", "error")
        elif folate == 0 or folate > 20:
            mark("folate", "warning")
    if gfr is not None:
        if gfr < 0 or gfr > 250 or gfr < 15:
            mark("gfr", "error")
        elif gfr < 30 or gfr > 150:
            mark("gfr", "warning")
        elif gfr < 60:
            mark("gfr", "info")
    # Discordancias: se marcan todas las casillas implicadas (solo con
    # valores posibles, igual que en las alertas de arriba)
    if _iron_profile_plausible:
        if tsat > 30 and ferritin < 100:
            mark("tsat", "warning")
            mark("ferritin", "warning")
        if tsat < 20 and ferritin > 500:
            mark("tsat", "warning")
            mark("ferritin", "warning")
        if ferritin <= 30 and 20 <= tsat < 30:
            mark("ferritin", "warning")
            mark("tsat", "warning")
    if hb is not None and hb > 13 and (
        (ferritin is not None and ferritin <= 30)
        or (tsat is not None and tsat < 20)
    ):
        mark("hb", "warning")
        if ferritin is not None and ferritin <= 30:
            mark("ferritin", "warning")
        if tsat is not None and tsat < 20:
            mark("tsat", "warning")
    if (
        hb is not None and hb < 10 and ferritin is not None and ferritin > 500
        and tsat is not None and 30 <= tsat <= 100
    ):
        mark("hb", "warning")
        mark("ferritin", "warning")
        mark("tsat", "warning")
    if (
        patient.get("malabsorption") and hb is not None and hb > 12.5
        and ferritin is not None and ferritin > 500
        and tsat is not None and tsat <= 20
    ):
        mark("malabsorption", "warning")
        mark("hb", "warning")
        mark("ferritin", "warning")
        mark("tsat", "warning")
    if (
        not patient.get("hematological_condition")
        and not _iron_contraindicated
        and hb is not None
        and ferritin is not None
        and tsat is not None
        and 30 < tsat <= 100
        and (
            (hb < 11 and ferritin >= 100)
            or (11 <= hb <= 12.5 and ferritin == 100)
        )
    ):
        mark("tsat", "warning")
        mark("ferritin", "warning")

    return {
        "errors": errors,
        "confirmations": confirmations,
        "alerts": alerts,
        "highlight_fields": highlight_fields,
    }


def _ferinject_text(dose_mg, single_dose_no_followup=False):
    msg = f"<b>Administrar Ferinject {dose_mg} mg IV por el Banco de Sangre.</b>"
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
    # Valores exactos acordados: ferritina 100/200/500 e IST 20/30 entran en
    # la rama de tratamiento (<=). Con Hb <11, IST =30 da Ferinject 500 mg;
    # la discordancia IST/ferritina es solo con IST >30 y ferritina <100.
    r = {
        "iron_treatment": None,
        "b12_treatment": None,
        "folate_treatment": None,
        "follow_up": None,
        "blood_bank_followup_10_15_days": False,
        "follow_up_reasons": [],
        "hematology_direct": False,
        "iron_contraindicated": False,
        "episode_required": False,
        "excluded_iron": False,
        "discordant_iron": False,
        "error": None,
        "alerts": [],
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
                "posteriormente 5 mg vía oral/24 h hasta la cirugía. Se le ha "
                "pautado en la receta electrónica y debe continuar el tratamiento "
                "hasta un nuevo control analítico por su médico de Atención Primaria."
            )

        elif 2 <= folate <= 3:
            r["folate_treatment"] = (
                "<b>Ácido fólico 5 mg vía oral/24 h hasta la cirugía.</b> Se le ha "
                "pautado en la receta electrónica y debe continuar el tratamiento "
                "hasta un nuevo control analítico por su médico de Atención Primaria."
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
        r["follow_up"] = "No precisa seguimiento por Hematología"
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
        if not (tsat <= 30 or ferritin <= 100):
            r["excluded_iron"] = True
            r["iron_treatment"] = "No candidato a optimización con hierro."
            r["follow_up"] = "No precisa seguimiento por Hematología"
            return r

        if r["iron_contraindicated"]:
            r["iron_treatment"] = (
                "<b>Paciente con contraindicación para el tratamiento con hierro.</b>"
            )
            r["follow_up"] = "Hematología"
            return r

        # Subrama Hb 11 - 12,5 g/dL
        if hb <= 12.5:
            if tsat < 20:
                if ferritin <= 200:
                    r["iron_treatment"] = _ferinject_text(1000)
                    r["episode_required"] = True
                    r["follow_up"] = "Hematología"
                    r["blood_bank_followup_10_15_days"] = True
                else:
                    r["iron_treatment"] = _ferinject_text(500)
                    r["episode_required"] = True
                    r["follow_up"] = "Hematología"
                    r["blood_bank_followup_10_15_days"] = True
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

        # Subrama Hb > 12,5 - 13 g/dL
        else:
            if ferritin <= 500:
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
                if tsat <= 20:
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
                    r["excluded_iron"] = True
                    r["iron_treatment"] = "No candidato a optimización con hierro."
                    r["follow_up"] = "No precisa seguimiento por Hematología"

    # Rama Hb < 11 g/dL
    else:
        if tsat > 30 and ferritin < 100:
            r["discordant_iron"] = True
            r["iron_treatment"] = (
                "<b>Situación analítica discordante: TSAT >30 % con "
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
            if ferritin <= 200:
                r["iron_treatment"] = _ferinject_text(1000)
                r["episode_required"] = True
                r["follow_up"] = "Hematología"
                r["blood_bank_followup_10_15_days"] = True
            else:
                r["iron_treatment"] = _ferinject_text(500)
                r["episode_required"] = True
                r["follow_up"] = "Hematología"
                r["blood_bank_followup_10_15_days"] = True
        elif 20 <= tsat <= 30:
            r["iron_treatment"] = _ferinject_text(500)
            r["episode_required"] = True
            r["follow_up"] = "Hematología"
            r["blood_bank_followup_10_15_days"] = True
        else:
            r["iron_treatment"] = (
                "Valorar con Hematología antes de iniciar tratamiento con hierro."
            )
            r["follow_up"] = "Hematología"

    return r


# =========================================================
# TEXTO CLÍNICO (EPISODIO)
# =========================================================


def build_copy_text(patient, result):
    # Edad y sexo opcionales: si no constan, el texto va directo a la cirugía.
    if patient.get("age") not in ("", None):
        sex_text = f", {patient['sex'].lower()}" if patient.get("sex") else ""
        intro = (
            f"Paciente de {patient['age']} años{sex_text}, que va a ser "
            f"operado de <b>{patient['procedure']}</b> ({patient['specialty']})."
        )
    elif patient.get("sex"):
        intro = (
            f"Paciente ({patient['sex'].lower()}) que va a ser operado de "
            f"<b>{patient['procedure']}</b> ({patient['specialty']})."
        )
    else:
        intro = (
            f"Paciente que va a ser operado de <b>{patient['procedure']}</b> "
            f"({patient['specialty']})."
        )
    lines = [
        "<b>OPTIMIZACIÓN PBM HCU/SECTOR III.</b>",
        "",
        intro,
        "",
        "<b>Analítica:</b>",
        f"Hb: <b>{fmt(patient['hb'])} g/dL.</b>",
    ]
    # Todos los parámetros constan siempre: con su valor o como no valorados,
    # para que ningún dato quede sin indicación.
    if patient["ferritin"] not in ("", None):
        lines.append(f"Ferritina: {fmt(patient['ferritin'], 0)} ng/mL.")
    else:
        lines.append("Ferritina: no valorada (sin dato).")
    if patient["tsat"] not in ("", None):
        lines.append(f"TSAT: {fmt(patient['tsat'], 0)} %.")
    else:
        lines.append("TSAT: no valorado (sin dato).")
    if patient["b12"] not in ("", None):
        lines.append(f"Vitamina B12: {fmt(patient['b12'], 0)} pg/mL.")
    else:
        lines.append("Vitamina B12: no valorada (sin dato).")
    if patient["folate"] not in ("", None):
        lines.append(f"Ácido fólico: {fmt(patient['folate'], 1)} ng/mL.")
    else:
        lines.append("Ácido fólico: no valorado (sin dato).")
    if patient["gfr"] not in ("", None):
        lines.append(f"FG: {fmt(patient['gfr'], 0)} ml/min/1,73 m².")
    else:
        lines.append("FG: no valorado (sin dato).")

    conditioners = patient_conditioners(patient)
    if conditioners:
        lines.extend(["", "<b>Condicionantes del paciente:</b>"])
        lines.extend(f"• {item}" for item in conditioners)

    episode_alerts = [
        a["text"] for a in result.get("alerts", []) if a.get("episode")
    ]
    if episode_alerts:
        lines.extend(["", "<b>Alertas:</b>"])
        lines.extend(f"• {text}" for text in episode_alerts)

    if result["b12_treatment"]:
        lines.extend(["", "<b>Tratamiento con vitamina B12:</b>", result["b12_treatment"]])
    elif patient["b12"] not in ("", None):
        lines.extend([
            "",
            "<b>Vitamina B12:</b> no hay déficit según el protocolo "
            "(>180 pg/mL); no precisa tratamiento.",
        ])
    else:
        lines.extend([
            "",
            "<b>Vitamina B12:</b> no valorada; valorar si procede determinarla.",
        ])

    if result["folate_treatment"]:
        lines.extend(["", "<b>Tratamiento con ácido fólico:</b>", result["folate_treatment"]])
    elif patient["folate"] not in ("", None):
        lines.extend([
            "",
            "<b>Ácido fólico:</b> no hay déficit según el protocolo "
            "(>3 ng/mL); no precisa tratamiento.",
        ])
    else:
        lines.extend([
            "",
            "<b>Ácido fólico:</b> no valorado; valorar si procede determinarlo.",
        ])

    if result["iron_treatment"]:
        lines.extend(["", "<b>Tratamiento con hierro:</b>", result["iron_treatment"]])
    else:
        lines.extend([
            "",
            "<b>Tratamiento con hierro:</b> sin indicación con los datos "
            "introducidos; revisar la analítica.",
        ])

    if result["follow_up"]:
        follow_up_line = f"<b>{result['follow_up']}.</b>"
        if result.get("blood_bank_followup_10_15_days"):
            follow_up_line += " Citar en Banco de Sangre a los 10–15 días."
        lines.extend(["", "<b>Seguimiento:</b>", follow_up_line])
    else:
        lines.extend([
            "",
            "<b>Seguimiento:</b> no precisa seguimiento por Hematología.",
        ])

    return chr(10).join(lines)


# =========================================================
# GENERADOR PDF
# =========================================================


def make_pdf(title, paragraphs):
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
                ["Edad", f"{patient['age']} años" if patient["age"] not in ("", None) else "No consta"],
                ["Sexo", patient["sex"] or "No consta"],
                ["Cirugía", f"{patient['specialty']} — {patient['procedure']}"],
                ["Historia clínica", patient["history_number"] or "No consta"],
            ],
        ),
        ("heading", "Analítica"),
        (
            "table",
            [
                ["Hemoglobina", f"{fmt(patient['hb'])} g/dL"],
                ["Ferritina", f"{fmt(patient['ferritin'], 0)} ng/mL" if patient["ferritin"] not in ("", None) else "No valorada (sin dato)"],
                ["TSAT", f"{fmt(patient['tsat'], 0)} %" if patient["tsat"] not in ("", None) else "No valorado (sin dato)"],
                ["Vitamina B12", f"{fmt(patient['b12'], 0)} pg/mL" if patient["b12"] not in ("", None) else "No valorada (sin dato)"],
                ["Ácido fólico", f"{fmt(patient['folate'], 1)} ng/mL" if patient["folate"] not in ("", None) else "No valorado (sin dato)"],
                ["FG", f"{fmt(patient['gfr'], 0)} ml/min/1,73 m²" if patient["gfr"] not in ("", None) else "No valorado (sin dato)"],
            ],
        ),
        ("heading", "Conducta"),
        ("body", build_copy_text(patient, result)),
    ]
    return make_pdf("Informe de Optimización PBM", paragraphs)


# =========================================================
# INFORMACIÓN AL PACIENTE
# =========================================================


def patient_information_pdf(patient, result):
    paragraphs = []

    # 1. Introducción PBM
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

    if "Ferinject" in iron_tx:
        paragraphs.append(("heading", "Hierro intravenoso (Ferinject)"))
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

    elif "Ferbisol" in iron_tx or "Fisiogen Ferro Forte" in iron_tx or "Fe oral" in iron_tx:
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

    else:
        # Ningún caso queda sin plan en la hoja del paciente: también cuando
        # no se indica hierro, consta qué se ha decidido y qué debe hacer.
        if result.get("hematology_direct"):
            plan_heading = "Valoración por Hematología"
            plan_text = (
                "En su caso, antes de decidir cualquier tratamiento con hierro, "
                "su situación será valorada directamente por el Servicio de "
                "Hematología.\n\n"
                "No se le ha indicado hierro en este momento y no debe iniciar "
                "ningún tratamiento con hierro por su cuenta. El equipo médico "
                "le indicará la cita y los pasos a seguir."
            )
        elif "contraindicación" in iron_tx:
            plan_heading = "Sin tratamiento con hierro en este momento"
            plan_text = (
                "En su caso no se le ha indicado tratamiento con hierro porque "
                "existe una contraindicación para administrarlo en este momento.\n\n"
                "No debe iniciar ningún tratamiento con hierro por su cuenta. "
                "Su caso será seguido por Hematología, que valorará la conducta "
                "más adecuada antes de la cirugía."
            )
        elif result.get("discordant_iron") or "Valorar con Hematología" in iron_tx:
            plan_heading = "Valoración adicional de sus análisis"
            plan_text = (
                "Los resultados de sus análisis necesitan una valoración "
                "adicional por Hematología antes de decidir si precisa "
                "tratamiento con hierro.\n\n"
                "No se le ha indicado hierro en este momento y no debe iniciar "
                "ningún tratamiento con hierro por su cuenta. El equipo médico "
                "le indicará si necesita repetir la analítica o acudir a una cita."
            )
        else:
            plan_heading = "No precisa tratamiento con hierro"
            plan_text = (
                "Con los resultados actuales, no precisa tratamiento con "
                "hierro según el protocolo de optimización antes de la cirugía.\n\n"
                "No tiene que tomar hierro por este motivo. Siga las "
                "indicaciones de su equipo médico y de su médico de Atención "
                "Primaria, que le indicarán si necesita algún control posterior."
            )
        paragraphs.append(("heading", plan_heading))
        paragraphs.append(("card", plan_text))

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

    # 3. Seguimiento personalizado: siempre consta, también cuando no
    # precisa seguimiento, para que ningún caso quede sin indicación.
    paragraphs.append(("heading", "Su seguimiento personalizado"))
    follow_up = result.get("follow_up") or ""
    if result.get("blood_bank_followup_10_15_days"):
        follow_up_text = (
            "Seguimiento por Hematología.\n"
            "• Citar en Banco de Sangre a los 10–15 días para control analítico."
        )
    elif "sin seguimiento" in follow_up.lower():
        follow_up_text = (
            "No precisa un control específico de seguimiento por esta dosis "
            "única. Siga las indicaciones de su equipo médico de cara a la cirugía."
        )
    elif follow_up == "Hematología":
        follow_up_text = (
            "Su seguimiento será realizado por Hematología. El equipo médico "
            "le indicará la cita o los pasos a seguir."
        )
    elif follow_up == "Hierro oral hasta IQ":
        follow_up_text = (
            "Mantenga el hierro oral hasta la cirugía y continúe el "
            "tratamiento hasta un nuevo control analítico por su médico de "
            "Atención Primaria."
        )
    elif "No precisa seguimiento" in follow_up:
        follow_up_text = (
            "No precisa seguimiento por Hematología por este motivo. Siga "
            "las indicaciones de su equipo médico y de su médico de Atención Primaria."
        )
    elif follow_up:
        follow_up_text = f"Conducta a seguir: {follow_up}."
    else:
        follow_up_text = (
            "No precisa seguimiento por Hematología por este motivo. Siga "
            "las indicaciones de su equipo médico y de su médico de Atención Primaria."
        )
    paragraphs.append(("card", follow_up_text))

    # 4. Qué ocurre después
    paragraphs.append(("heading", "¿Qué ocurre después?"))
    paragraphs.append(
        (
            "body",
            "El objetivo es que su organismo tenga tiempo para aprovechar el tratamiento antes de la intervención. "
            "El equipo médico realizará el seguimiento necesario y le indicará cuándo debe realizarse el siguiente control analítico.\n\n"
            "Si la cirugía se realiza antes del siguiente control, siga las indicaciones de su equipo médico y continúe el tratamiento que se le haya indicado.",
        )
    )

    # 5. Cierre
    paragraphs.append(("heading", "Estamos preparando su cirugía con usted"))
    paragraphs.append(
        (
            "body",
            "El objetivo de este tratamiento es ayudarle a llegar a la intervención en las mejores condiciones posibles y favorecer una buena recuperación.\n\n"
            "Si tiene alguna duda sobre el tratamiento indicado, consulte con su equipo médico.",
        )
    )

    return make_pdf("PREPARACIÓN ANTES DE SU CIRUGÍA", paragraphs)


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
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stToolbar"] {display: none;}
    [data-testid="stDecoration"] {display: none;}
    [data-testid="stStatusWidget"] {visibility: hidden;}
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

# Algoritmo de decisión para repasar mientras se usa la app.
# La imagen va en algoritmo_imagen.py (JPEG en base64), en la misma carpeta.
import base64 as _base64

try:
    from algoritmo_imagen import ALGORITMO_JPG_B64

    _algorithm_bytes = _base64.b64decode(ALGORITMO_JPG_B64)
except Exception:
    _algorithm_bytes = None

with st.expander("Ver algoritmo de decisión"):
    if _algorithm_bytes:
        st.image(_algorithm_bytes, use_container_width=True)
        st.caption(
            "Algoritmo de optimización de hierro y anemia preoperatoria · "
            "Versión 21/12/2026. Pulsar sobre la imagen para ampliarla."
        )
        st.download_button(
            "Descargar algoritmo (JPG)",
            data=_algorithm_bytes,
            file_name="algoritmo_pbm.jpg",
            mime="image/jpeg",
        )
    else:
        st.warning("No se encuentra la imagen del algoritmo.")

# Acceso directo al protocolo de optimización (PDF en protocolo_pdf.py).
# Cuando el protocolo esté hecho, basta rellenar PROTOCOLO_PDF_B64 en ese
# archivo: el botón de descarga se activa solo, sin tocar este código.
try:
    from protocolo_pdf import PROTOCOLO_PDF_B64

    _protocol_bytes = (
        _base64.b64decode(PROTOCOLO_PDF_B64) if PROTOCOLO_PDF_B64 else None
    )
except Exception:
    _protocol_bytes = None

if _protocol_bytes:
    st.download_button(
        "Descargar protocolo de optimización (PDF)",
        data=_protocol_bytes,
        file_name="protocolo_optimizacion.pdf",
        mime="application/pdf",
    )
else:
    st.button(
        "Descargar protocolo de optimización (PDF) — pendiente de incorporar",
        disabled=True,
    )

init_db()

FORM_DEFAULTS = {
    "form_age": None,
    "form_sex": None,
    "form_history_number": "",
    "form_specialty": None,
    "form_procedure": None,
    "form_hb": None,
    "form_ferritin": None,
    "form_tsat": None,
    "form_b12": None,
    "form_folate": None,
    "form_gfr": None,
    "form_chemotherapy": False,
    "form_malabsorption": False,
    "form_hematological_condition": False,
    "form_infection": False,
    "form_iron_hypersensitivity": False,
    "form_cirrhosis": False,
    "form_transaminases_above_3x": False,
    "form_admin_password": "",
}
for _key, _default in FORM_DEFAULTS.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default
if "result" not in st.session_state:
    st.session_state.result = None
if "patient" not in st.session_state:
    st.session_state.patient = None
if "result_fingerprint" not in st.session_state:
    st.session_state.result_fingerprint = None


def reset_form():
    """NUEVO PACIENTE: limpia todos los campos y el resultado anterior."""
    for key, default in FORM_DEFAULTS.items():
        st.session_state[key] = default
    st.session_state.patient = None
    st.session_state.result = None
    st.session_state.result_fingerprint = None


def patient_fingerprint(patient):
    """Huella de los datos usados al calcular, para detectar cambios."""
    payload = json.dumps(patient, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# =========================================================
# 1. DATOS DEL PACIENTE
# =========================================================

st.markdown('<div class="section-title">1. Datos del paciente</div>', unsafe_allow_html=True)

c1, c2, c3 = st.columns(3)

with c1:
    age = st.number_input(
        "Edad (años, opcional)", min_value=-1000, max_value=1000, step=1,
        placeholder="Ej.: 65", key="form_age",
    )

with c2:
    sex = st.selectbox(
        "Sexo (opcional)", ["Mujer", "Hombre"],
        placeholder="Selecciona una opción", key="form_sex",
    )

with c3:
    history_number = st.text_input(
        "N.º de historia clínica", placeholder="Ej.: 123456",
        key="form_history_number",
    )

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
    SPECIALTIES,
    placeholder="Selecciona la especialidad",
    key="form_specialty",
)

if specialty:
    if st.session_state.form_procedure not in SURGERIES[specialty]:
        st.session_state.form_procedure = None
    procedure = st.selectbox(
        "Procedimiento",
        SURGERIES[specialty],
        placeholder="Selecciona el procedimiento",
        key="form_procedure",
    )
else:
    st.session_state.form_procedure = None
    procedure = st.selectbox(
        "Procedimiento",
        ["Selecciona primero la especialidad"],
        disabled=True,
    )
    procedure = None

st.divider()


# =========================================================
# 3. ANALÍTICA
# =========================================================

st.markdown('<div class="section-title">3. Analítica</div>', unsafe_allow_html=True)

c1, c2 = st.columns(2)

with c1:
    hb = st.number_input(
        "Hemoglobina (Hb) g/dL", min_value=-1000.0, max_value=1000.0,
        step=0.1, format="%.1f", placeholder="Ej.: 11,5", key="form_hb",
        help="En g/dL. Si tu laboratorio da g/L, divide entre 10.",
    )
    ferritin = st.number_input(
        "Ferritina ng/mL", min_value=-100000.0, max_value=100000.0,
        step=1.0, format="%.0f", placeholder="Ej.: 40", key="form_ferritin",
    )
    tsat = st.number_input(
        "TSAT %", min_value=-1000.0, max_value=1000.0,
        step=1.0, format="%.0f", placeholder="Ej.: 15", key="form_tsat",
        help="Saturación de transferrina, entre 0 y 100 %.",
    )

with c2:
    b12 = st.number_input(
        "Vitamina B12 pg/mL", min_value=-100000.0, max_value=100000.0,
        step=1.0, format="%.0f", placeholder="Ej.: 250", key="form_b12",
        help="Comprobar que el laboratorio informa en pg/mL (= ng/L).",
    )
    folate = st.number_input(
        "Ácido fólico ng/mL", min_value=-1000.0, max_value=1000.0,
        step=0.1, format="%.1f", placeholder="Ej.: 6,5", key="form_folate",
        help="Comprobar que el laboratorio informa en ng/mL (= µg/L).",
    )
    gfr = st.number_input(
        "FG ml/min/1,73 m²", min_value=-1000.0, max_value=1000.0,
        step=1.0, format="%.0f", placeholder="Ej.: 75", key="form_gfr",
    )

st.divider()


# =========================================================
# 4. SITUACIONES CLÍNICAS
# =========================================================

st.markdown('<div class="section-title">4. Situaciones clínicas</div>', unsafe_allow_html=True)

chemotherapy = st.checkbox("Paciente en tratamiento con quimioterapia (QT)", key="form_chemotherapy")
malabsorption = st.checkbox("Mala absorción digestiva", key="form_malabsorption")
hematological_condition = st.checkbox(
    "Enfermedad hematológica conocida o sospecha",
    key="form_hematological_condition",
)

st.markdown("**Contraindicaciones del hierro**")

infection = st.checkbox("Infección aguda o crónica", key="form_infection")
iron_hypersensitivity = st.checkbox("Hipersensibilidad al hierro", key="form_iron_hypersensitivity")
cirrhosis = st.checkbox("Cirrosis", key="form_cirrhosis")
transaminases_above_3x = st.checkbox("Transaminasas >3×", key="form_transaminases_above_3x")

# Datos tal como están ahora en el formulario
current_patient = {
    "age": age,
    "sex": sex or "",
    "history_number": (history_number or "").strip(),
    "specialty": specialty or "",
    "procedure": procedure or "",
    "hb": hb if hb is not None else "",
    "ferritin": ferritin if ferritin is not None else "",
    "tsat": tsat if tsat is not None else "",
    "b12": b12 if b12 is not None else "",
    "folate": folate if folate is not None else "",
    "gfr": gfr if gfr is not None else "",
    "chemotherapy": chemotherapy,
    "malabsorption": malabsorption,
    "hematological_condition": hematological_condition,
    "infection": infection,
    "iron_hypersensitivity": iron_hypersensitivity,
    "cirrhosis": cirrhosis,
    "transaminases_above_3x": transaminases_above_3x,
}
validation = validate_patient(current_patient)

# Marcar en el formulario las casillas discordantes o a comprobar
if validation.get("highlight_fields"):
    _field_keys = {
        "age": "form_age",
        "hb": "form_hb",
        "ferritin": "form_ferritin",
        "tsat": "form_tsat",
        "b12": "form_b12",
        "folate": "form_folate",
        "gfr": "form_gfr",
        "malabsorption": "form_malabsorption",
    }
    _level_colors = {
        "error": ("#b91c1c", "#fef2f2"),
        "warning": ("#b45309", "#fff7ed"),
        "info": ("#1d4ed8", "#eff6ff"),
    }
    _css_rules = []
    for _field, _level in validation["highlight_fields"].items():
        _key = _field_keys.get(_field)
        if not _key:
            continue
        _border, _background = _level_colors[_level]
        _css_rules.append(
            f".st-key-{_key} input {{"
            f"border: 2px solid {_border} !important;"
            f"background-color: {_background} !important;"
            f"box-shadow: 0 0 0 2px {_background} !important;"
            "}"
            f".st-key-{_key} label {{"
            f"color: {_border} !important;"
            "font-weight: 700 !important;"
            "}"
            f".st-key-{_key} label::after {{"
            'content: " ⚠️";'
            "}"
        )
    st.markdown(
        "<style>" + "".join(_css_rules) + "</style>",
        unsafe_allow_html=True,
    )
    st.caption(
        "⚠️ Casillas marcadas: valores discordantes, graves o a comprobar."
    )

# Alertas en vivo (gravedad/discordancia/plausibilidad), sin esperar a calcular
for _msg in validation["errors"]:
    if not _msg.startswith(("Introducir", "Seleccionar")):
        st.error(_msg)
for _item in validation["alerts"]:
    if _item["level"] == "error":
        st.error(_item["text"])
    elif _item["level"] == "warning":
        st.warning(_item["text"])
    else:
        st.info(_item["text"])
for _msg in validation["confirmations"]:
    st.warning("Valor a comprobar: " + _msg)

values_confirmed = True
if validation["confirmations"]:
    _confirm_key = "confirm_" + patient_fingerprint(current_patient)[:12]
    values_confirmed = st.checkbox(
        "He comprobado que los valores señalados son correctos "
        "(valor y unidades).",
        key=_confirm_key,
    )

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
    st.button(
        "NUEVO PACIENTE",
        use_container_width=True,
        on_click=reset_form,
    )


# =========================================================
# CÁLCULO
# =========================================================

if calculate:
    if validation["errors"]:
        for _msg in validation["errors"]:
            if _msg.startswith(("Introducir", "Seleccionar")):
                st.error(_msg)
    elif validation["confirmations"] and not values_confirmed:
        st.warning(
            "Hay valores extremos o poco habituales señalados arriba. "
            "Compruébalos y marca la casilla de confirmación para calcular."
        )
    else:
        result = calculate_pbm(current_patient)
        result["alerts"] = validation["alerts"]
        st.session_state.patient = current_patient
        st.session_state.result = result
        st.session_state.result_fingerprint = patient_fingerprint(current_patient)


# =========================================================
# RESULTADO
# =========================================================

if st.session_state.result:
    result = st.session_state.result
    patient = st.session_state.patient

    st.divider()

    if patient_fingerprint(current_patient) != st.session_state.result_fingerprint:
        st.warning(
            "⚠️ Los datos han cambiado desde el último cálculo. La conducta "
            "anterior ya no es válida y se ha ocultado para evitar copiar, "
            "registrar o descargar un resultado desactualizado. "
            "Pulsa «CALCULAR CONDUCTA» para recalcular con los datos actuales."
        )
    else:
        st.markdown(
            '<div class="section-title">CONDUCTA — COPIAR EN EPISODIO</div>',
            unsafe_allow_html=True,
        )

        if result["error"]:
            st.error(result["error"])
            if result["b12_treatment"] or result["folate_treatment"]:
                st.info(
                    "Aun así, sí se han podido valorar la vitamina B12 y/o "
                    "el ácido fólico:"
                )
                if result["b12_treatment"]:
                    st.markdown(result["b12_treatment"], unsafe_allow_html=True)
                if result["folate_treatment"]:
                    st.markdown(result["folate_treatment"], unsafe_allow_html=True)
        else:
            if result["excluded_iron"]:
                st.warning(result["iron_treatment"])

            if result["iron_treatment"] and "Ferinject" in result["iron_treatment"]:
                st.info(
                    "Hierro intravenoso: 1) abrir nuevo episodio "
                    "«Optimización Hb preoperatoria»; 2) pautar en anotación "
                    "clínica la dosis de Ferinject; 3) escribir si precisa "
                    "cita en Hematología."
                )

            copy_text_html = build_copy_text(patient, result)
            copy_text_plain = strip_bold_tags(copy_text_html)
            copy_html_payload = copy_text_html.replace("\n", "<br>")

            st.markdown(
                '<div class="result-box">' + copy_html_payload + "</div>",
                unsafe_allow_html=True,
            )

            copy_button_html = f"""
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
                const plainText = {json.dumps(copy_text_plain)};
                const htmlText = {json.dumps(copy_html_payload)};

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
                """
            # st.iframe sustituye a components.html en Streamlit recientes
            if hasattr(st, "iframe"):
                st.iframe(copy_button_html, height=70)
            else:
                components.html(copy_button_html, height=70)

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
        placeholder="Introduce la contraseña",
        key="form_admin_password",
    )

    if ADMIN_PASSWORD and admin_password == ADMIN_PASSWORD:
        st.success("Acceso autorizado.")

        if st.button(
            "📊 EXPORTAR BASE DE DATOS A EXCEL",
            use_container_width=True,
        ):
            excel_data = export_database()
            if excel_data is None:
                st.error("No está instalada la librería pandas.")
            else:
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
    "La conducta debe ser revisada por el profesional responsable. "
    "Versión 21/12/2026."
)
