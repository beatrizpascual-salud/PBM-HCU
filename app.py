import streamlit as st

# =========================================================
# CONFIGURACIÓN
# =========================================================

st.set_page_config(
    page_title="Optimización PBM",
    page_icon="🩸",
    layout="centered"
)

# =========================================================
# CIRUGÍAS CANDIDATAS A OPTIMIZACIÓN PBM
# =========================================================

SURGERIES = {
    "Cirugía General": [
        "Neoplasias digestivas",
        "Obesidad mórbida",
        "Hemorroides",
        "Eventraciones gigantes",
        "Sarcomas",
        "Colectomías por enfermedad inflamatoria"
    ],

    "Cirugía ORL": [
        "Faringectomía",
        "Laringectomía"
    ],

    "Cirugía Urológica": [
        "Cistectomía radical",
        "Prostatectomía",
        "RTUs"
    ],

    "Cirugía Ginecológica": [
        "Histerectomía",
        "Vulvectomía",
        "Miomectomía",
        "Cirugía oncológica mayor"
    ],

    "Unidad de Mama": [
        "Mastectomía"
    ],

    "Cirugía Ortopédica y Traumatología": [
        "PTR",
        "PTC",
        "PTH"
    ]
}

SPECIALTIES = list(SURGERIES.keys())

COT_PROCEDURES = ["PTR", "PTC", "PTH"]


# =========================================================
# ALGORITMO PBM
# =========================================================

def calculate_pbm(patient):

    result = {
        "iron_treatment": None,
        "b12_treatment": None,
        "folate_treatment": None,
        "follow_up": None,
        "follow_up_reason": None,
        "hematology_direct": False,
        "iron_contraindicated": False,
        "episode_required": False,
        "excluded_iron": False,
        "error": None
    }

    # =====================================================
    # VALIDACIÓN
    # =====================================================

    if not patient["specialty"]:
        result["error"] = "Seleccionar la especialidad quirúrgica."
        return result

    if not patient["procedure"]:
        result["error"] = "Seleccionar el procedimiento quirúrgico."
        return result

    if patient["hb"] == "":
        result["error"] = "Introducir la Hb."
        return result

    hb = float(patient["hb"])

    # =====================================================
    # B12
    # =====================================================

    if patient["b12"] != "":

        b12 = float(patient["b12"])

        if b12 < 100:

            result["b12_treatment"] = (
                "Vitamina B12 1 mg VO durante 7 días, "
                "continuando posteriormente con 1 mg VO cada 8 días "
                "durante 4 semanas, después 1 mg VO cada 48 h "
                "durante 4 semanas y posteriormente 1 mg VO/mes."
            )

        elif 100 <= b12 <= 190:

            result["b12_treatment"] = (
                "Vitamina B12 1 mg VO cada 8 días durante 4 semanas, "
                "posteriormente 1 mg VO cada 48 h durante 4 semanas "
                "y posteriormente 1 mg VO/mes."
            )

    # =====================================================
    # ÁCIDO FÓLICO
    # =====================================================

    if patient["folate"] != "":

        folate = float(patient["folate"])

        if folate < 2:

            result["folate_treatment"] = (
                "Ácido fólico 15 mg VO/24 h durante 3 días, "
                "posteriormente 5 mg VO/24 h."
            )

        elif 2 <= folate <= 3:

            result["folate_treatment"] = (
                "Ácido fólico 5 mg VO/24 h."
            )

    # =====================================================
    # ENFERMEDAD HEMATOLÓGICA
    # =====================================================

    if (
        patient["hematological_disease"]
        or patient["suspected_hematological_disease"]
    ):

        result["hematology_direct"] = True
        result["follow_up"] = "Hematología"

        return result

    # =====================================================
    # CONTRAINDICACIONES DEL HIERRO
    # =====================================================

    iron_contraindication = (
        patient["acute_infection"]
        or patient["chronic_infection"]
        or patient["iron_hypersensitivity"]
        or patient["cirrhosis"]
        or patient["transaminases_above_3x"]
    )

    result["iron_contraindicated"] = iron_contraindication

    # =====================================================
    # Hb >13
    # EXCLUYENTE PARA OPTIMIZACIÓN CON HIERRO
    #
    # B12 Y ÁCIDO FÓLICO YA HAN SIDO CALCULADOS ARRIBA
    # Y POR TANTO SIGUEN SIENDO INDEPENDIENTES.
    # =====================================================

    if hb > 13:

        result["excluded_iron"] = True

        result["iron_treatment"] = (
            "Hb >13 g/dL: no candidato a optimización con hierro."
        )

        return result

    # =====================================================
    # Hb 12,5 - 13
    # =====================================================

    if 12.5 <= hb <= 13:

        if patient["ferritin"] == "":

            result["error"] = (
                "Para Hb entre 12,5 y 13 g/dL es necesario "
                "introducir la ferritina."
            )

            return result

        ferritin = float(patient["ferritin"])

        # Ferritina >500 → no hierro
        # Ferritina <500 → continuar

        if ferritin < 500 and not iron_contraindication:

            if patient["malabsorption"]:

                result["iron_treatment"] = (
                    "Administrar Venofer 200 mg IV "
                    "por el Banco de Sangre."
                )

            else:

                result["iron_treatment"] = (
                    "Iniciar Tardyferon 80 mg VO cada 24 h. "
    "Tragar el comprimido entero, sin masticar, "
    "preferentemente 1 hora antes o 3 horas después "
    "de las comidas. Separar al menos 2 horas de "
    "café, té, leche y lácteos."
)

            result["episode_required"] = True

        elif ferritin >= 500:

            result["iron_treatment"] = (
                "Ferritina ≥500 ng/mL: no candidato "
                "a optimización con hierro."
            )

        elif iron_contraindication:

            result["iron_treatment"] = (
                "No administrar hierro por contraindicación."
            )

        # Seguimiento siempre por Anestesia

        result["follow_up"] = "Anestesia telemática"

        return result

    # =====================================================
    # Hb 11 - 12,5
    # =====================================================

    if 11 <= hb < 12.5:

        if (
            patient["ferritin"] == ""
            or patient["tsat"] == ""
        ):

            result["error"] = (
                "Para Hb entre 11 y 12,5 g/dL es necesario "
                "introducir ferritina y TSAT."
            )

            return result

        ferritin = float(patient["ferritin"])
        tsat = float(patient["tsat"])

        # =================================================
        # INDICACIÓN DE HIERRO
        #
        # TSAT <30 %
        # O
        # Ferritina <100
        # =================================================

        iron_indication = (
            tsat < 30
            or ferritin < 100
        )

        if iron_indication:

            if iron_contraindication:

                result["iron_treatment"] = (
                    "No administrar hierro por contraindicación."
                )

            else:

                # -----------------------------------------
                # TSAT <20 %
                # -----------------------------------------

                if tsat < 20:

                    if ferritin < 200:

                        result["iron_treatment"] = (
                            "Administrar Ferinject 1000 mg IV "
                            "por el Banco de Sangre."
                        )

                    elif 200 <= ferritin <= 500:

                        result["iron_treatment"] = (
                            "Administrar Ferinject 500 mg IV "
                            "por el Banco de Sangre."
                        )

                # -----------------------------------------
                # TSAT 20-30 %
                # -----------------------------------------

                elif 20 <= tsat < 30:

                    if ferritin < 200:

                        result["iron_treatment"] = (
                            "Administrar Ferinject 500 mg IV "
                            "por el Banco de Sangre."
                        )

                    elif 200 <= ferritin <= 500:

                        result["iron_treatment"] = (
                            "Administrar Venofer 200 mg IV "
                            "por el Banco de Sangre."
                        )

                if result["iron_treatment"] and not iron_contraindication:
                    result["episode_required"] = True

        else:

            result["iron_treatment"] = (
                "No candidato a optimización con hierro."
            )

        # =================================================
        # SEGUIMIENTO
        #
        # QT
        # O FG <60
        # O COT
        # → Hematología para valorar EPO
        #
        # Resto
        # → Anestesia telemática
        # =================================================

        gfr_below_60 = (
            patient["gfr"] != ""
            and float(patient["gfr"]) < 60
        )

        cot = (
            patient["procedure"] in COT_PROCEDURES
        )

        if (
            patient["chemotherapy"]
            or gfr_below_60
            or cot
        ):

            result["follow_up"] = "Hematología"

            result["follow_up_reason"] = (
                "para valorar EPO."
            )

        else:

            result["follow_up"] = (
                "Anestesia telemática"
            )

        return result

    # =====================================================
    # Hb <11
    # =====================================================

    if hb < 11:

        if (
            patient["ferritin"] == ""
            or patient["tsat"] == ""
        ):

            result["error"] = (
                "Para Hb <11 g/dL es necesario "
                "introducir ferritina y TSAT."
            )

            return result

        ferritin = float(patient["ferritin"])
        tsat = float(patient["tsat"])

        # =================================================
        # HIERRO
        # =================================================

        if iron_contraindication:

            result["iron_treatment"] = (
                "No administrar hierro por contraindicación."
            )

        else:

            # ---------------------------------------------
            # TSAT <20 %
            # ---------------------------------------------

            if tsat < 20:

                if ferritin < 200:

                    result["iron_treatment"] = (
                        "Administrar Ferinject 1000 mg IV "
                        "por el Banco de Sangre."
                    )

                elif 200 <= ferritin <= 500:

                    result["iron_treatment"] = (
                        "Administrar Ferinject 500 mg IV "
                        "por el Banco de Sangre."
                    )

            # ---------------------------------------------
            # TSAT 20-30 %
            # ---------------------------------------------

            elif 20 <= tsat < 30:

                if ferritin < 200:

                    result["iron_treatment"] = (
                        "Administrar Ferinject 500 mg IV "
                        "por el Banco de Sangre."
                    )

                elif 200 <= ferritin <= 500:

                    result["iron_treatment"] = (
                        "Administrar Venofer 200 mg IV "
                        "por el Banco de Sangre."
                    )

            if result["iron_treatment"]:
                result["episode_required"] = True

        # Hb <11 → siempre Hematología

        result["follow_up"] = "Hematología"

        return result

    return result


# =========================================================
# TEXTO PARA EPISODIO
# =========================================================

def build_copy_text(result):

    if not result:
        return ""

    lines = []

    lines.append(
        "OPTIMIZACIÓN PBM HCU/SECTOR III."
    )

    # Hierro

    if result["iron_treatment"]:

        lines.append("")
        lines.append("Tratamiento con hierro:")
        lines.append(result["iron_treatment"])

    # B12

    if result["b12_treatment"]:

        lines.append("")
        lines.append("Vitamina B12:")
        lines.append(result["b12_treatment"])

    # Ácido fólico

    if result["folate_treatment"]:

        lines.append("")
        lines.append("Ácido fólico:")
        lines.append(result["folate_treatment"])

    # Seguimiento

    if result["follow_up"]:

        lines.append("")
        lines.append("Seguimiento:")

        if (
            result["follow_up"] == "Hematología"
            and result["follow_up_reason"]
        ):

            lines.append(
                f'{result["follow_up"]} '
                f'{result["follow_up_reason"]}'
            )

        else:

            lines.append(
                result["follow_up"]
            )

    return "\n".join(lines)


# =========================================================
# ESTILOS
# =========================================================

st.markdown(
    """
    <style>

    .main-title {
        background-color: #17365d;
        color: white;
        padding: 25px;
        border-radius: 10px;
        text-align: center;
        margin-bottom: 25px;
    }

    .main-title h1 {
        margin: 0;
        font-size: 30px;
    }

    .main-title p {
        margin: 6px 0 0 0;
        font-size: 15px;
    }

    .section-title {
        color: #17365d;
        font-size: 21px;
        font-weight: 700;
        margin-top: 15px;
        margin-bottom: 15px;
    }

    .result-box {
        background-color: #f8fafc;
        border: 1px solid #dbe3ea;
        border-radius: 10px;
        padding: 20px;
        line-height: 1.6;
    }

    </style>
    """,
    unsafe_allow_html=True
)


# =========================================================
# CABECERA
# =========================================================

st.markdown(
    """
    <div class="main-title">
        <h1>Optimización PBM</h1>
        <p>HCU / SECTOR III</p>
    </div>
    """,
    unsafe_allow_html=True
)


# =========================================================
# INICIALIZAR RESULTADO
# =========================================================

if "result" not in st.session_state:
    st.session_state.result = None


# =========================================================
# 1. CIRUGÍA
# =========================================================

st.markdown(
    '<div class="section-title">'
    '1. Cirugía candidata a optimización'
    '</div>',
    unsafe_allow_html=True
)

specialty = st.selectbox(
    "Especialidad quirúrgica",
    [""] + SPECIALTIES
)

if specialty:

    procedure = st.selectbox(
        "Procedimiento",
        [""] + SURGERIES[specialty]
    )

else:

    procedure = ""

st.divider()


# =========================================================
# 2. ANALÍTICA
# =========================================================

st.markdown(
    '<div class="section-title">'
    '2. Analítica'
    '</div>',
    unsafe_allow_html=True
)

col1, col2 = st.columns(2)

with col1:

    hb = st.number_input(
        "Hemoglobina (Hb) g/dL",
        min_value=0.0,
        step=0.1,
        format="%.1f"
    )

    ferritin = st.number_input(
        "Ferritina ng/mL",
        min_value=0.0,
        step=1.0
    )

    tsat = st.number_input(
        "TSAT %",
        min_value=0.0,
        step=1.0
    )

with col2:

    b12 = st.number_input(
        "Vitamina B12",
        min_value=0.0,
        step=1.0
    )

    folate = st.number_input(
        "Ácido fólico",
        min_value=0.0,
        step=0.1
    )

    gfr = st.number_input(
        "FG ml/min",
        min_value=0.0,
        step=1.0
    )

st.divider()


# =========================================================
# 3. SITUACIONES CLÍNICAS
# =========================================================

st.markdown(
    '<div class="section-title">'
    '3. Situaciones clínicas'
    '</div>',
    unsafe_allow_html=True
)

chemotherapy = st.checkbox(
    "Quimioterapia (QT)"
)

malabsorption = st.checkbox(
    "Mala absorción digestiva"
)

st.markdown("**Enfermedad hematológica**")

hematological_disease = st.checkbox(
    "Enfermedad hematológica conocida"
)

suspected_hematological_disease = st.checkbox(
    "Sospecha de enfermedad hematológica"
)

st.markdown("**Contraindicaciones del hierro**")

acute_infection = st.checkbox(
    "Infección aguda"
)

chronic_infection = st.checkbox(
    "Infección crónica"
)

iron_hypersensitivity = st.checkbox(
    "Hipersensibilidad al hierro"
)

cirrhosis = st.checkbox(
    "Cirrosis"
)

transaminases_above_3x = st.checkbox(
    "Transaminasas >3×"
)

st.divider()


# =========================================================
# BOTONES
# =========================================================

col_button1, col_button2 = st.columns([2, 1])

with col_button1:

    calculate = st.button(
        "CALCULAR CONDUCTA",
        type="primary",
        use_container_width=True
    )

with col_button2:

    new_patient = st.button(
        "NUEVO PACIENTE",
        use_container_width=True
    )


# =========================================================
# NUEVO PACIENTE
# =========================================================

if new_patient:

    st.session_state.clear()

    st.rerun()


# =========================================================
# CALCULAR
# =========================================================

if calculate:

    patient = {

        "specialty": specialty,

        "procedure": procedure,

        "hb": (
            str(hb)
            if hb > 0
            else ""
        ),

        "ferritin": (
            str(ferritin)
            if ferritin > 0
            else ""
        ),

        "tsat": (
            str(tsat)
            if tsat > 0
            else ""
        ),

        "b12": (
            str(b12)
            if b12 > 0
            else ""
        ),

        "folate": (
            str(folate)
            if folate > 0
            else ""
        ),

        "gfr": (
            str(gfr)
            if gfr > 0
            else ""
        ),

        "chemotherapy": chemotherapy,

        "malabsorption": malabsorption,

        "hematological_disease":
            hematological_disease,

        "suspected_hematological_disease":
            suspected_hematological_disease,

        "acute_infection":
            acute_infection,

        "chronic_infection":
            chronic_infection,

        "iron_hypersensitivity":
            iron_hypersensitivity,

        "cirrhosis":
            cirrhosis,

        "transaminases_above_3x":
            transaminases_above_3x
    }

    st.session_state.result = calculate_pbm(
        patient
    )


# =========================================================
# RESULTADO
# =========================================================

if st.session_state.result:

    result = st.session_state.result

    st.divider()

    st.markdown(
        '<div class="section-title">'
        'CONDUCTA — COPIAR EN EPISODIO'
        '</div>',
        unsafe_allow_html=True
    )

    if result["error"]:

        st.error(
            result["error"]
        )

    else:

        # =============================================
        # MENSAJE ESPECIAL Hb >13
        # =============================================

        if result["excluded_iron"]:

            st.warning(
                "Hb >13 g/dL: paciente no candidato "
                "a optimización con hierro."
            )

        copy_text = build_copy_text(
            result
        )

        st.markdown(
            '<div class="result-box">'
            + copy_text.replace(
                "\n",
                "<br>"
            )
            + '</div>',
            unsafe_allow_html=True
        )

        st.text_area(
            "Texto para copiar en el episodio:",
            value=copy_text,
            height=250
        )

        st.caption(
            "Puedes seleccionar el texto anterior "
            "y copiarlo al episodio clínico."
        )
