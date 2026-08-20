import streamlit as st

st.set_page_config(page_title="Optimización PBM", page_icon="🩸", layout="centered")

SURGERIES = {
    "Cirugía General": ["Neoplasias digestivas", "Obesidad mórbida", "Hemorroides", "Eventraciones gigantes", "Sarcomas", "Colectomías por enfermedad inflamatoria"],
    "Cirugía ORL": ["Faringectomía", "Laringectomía"],
    "Cirugía Urológica": ["Cistectomía radical", "Prostatectomía", "RTUs"],
    "Cirugía Ginecológica": ["Histerectomía", "Vulvectomía", "Miomectomía", "Cirugía oncológica mayor"],
    "Unidad de Mama": ["Mastectomía"],
    "Cirugía Ortopédica y Traumatología": ["PTR", "PTC", "PTH"],
}
SPECIALTIES = list(SURGERIES.keys())
COT_PROCEDURES = {"PTR", "PTC", "PTH"}


def _txt(v, decimals=1):
    return f"{v:.{decimals}f}"


def calculate_pbm(p):
    r = {"iron_treatment": None, "b12_treatment": None, "folate_treatment": None,
         "follow_up": None, "follow_up_reasons": [], "hematology_direct": False,
         "iron_contraindicated": False, "episode_required": False,
         "excluded_iron": False, "discordant_iron": False, "error": None}

    if not p["specialty"]: r["error"] = "Seleccionar la especialidad quirúrgica."; return r
    if not p["procedure"]: r["error"] = "Seleccionar el procedimiento quirúrgico."; return r
    if p["hb"] == "": r["error"] = "Introducir la Hb."; return r
    hb = float(p["hb"])

    # B12: independiente del hierro
    if p["b12"] != "":
        b12 = float(p["b12"])
        if b12 < 100:
            r["b12_treatment"] = ("Vitamina B12 1 mg VO durante 7 días, continuando posteriormente "
                                   "con 1 mg VO cada 8 días durante 4 semanas, después 1 mg VO cada 48 h "
                                   "durante 4 semanas y posteriormente 1 mg VO/mes. Continuar hasta nuevo "
                                   "control analítico por su médico de Atención Primaria.")
        elif b12 <= 190:
            r["b12_treatment"] = ("Vitamina B12 1 mg VO cada 8 días durante 4 semanas, posteriormente "
                                   "1 mg VO cada 48 h durante 4 semanas y posteriormente 1 mg VO/mes. "
                                   "Continuar hasta nuevo control analítico por su médico de Atención Primaria.")

    # Ácido fólico: independiente del hierro
    if p["folate"] != "":
        fol = float(p["folate"])
        if fol < 2:
            r["folate_treatment"] = ("Ácido fólico 15 mg VO/24 h durante 3 días, posteriormente 5 mg VO/24 h. "
                                     "Continuar hasta nuevo control analítico por su médico de Atención Primaria.")
        elif fol <= 3:
            r["folate_treatment"] = ("Ácido fólico 5 mg VO/24 h. Continuar hasta nuevo control analítico "
                                     "por su médico de Atención Primaria.")

    # Enfermedad hematológica: prioridad; no entra en algoritmo de hierro
    if p["hematological_condition"]:
        r["hematology_direct"] = True
        r["follow_up"] = "Hematología"
        return r

    r["iron_contraindicated"] = (
        p["infection"] or p["iron_hypersensitivity"] or p["cirrhosis"] or p["transaminases_above_3x"]
    )

    if r["iron_contraindicated"]:
        r["iron_treatment"] = "No administrar hierro por contraindicación."

    # Hb >=13: no hierro
    if hb >= 13:
        r["excluded_iron"] = True
        r["iron_treatment"] = "Paciente con Hb >13 g/dL, no candidato a optimización con hierro según protocolo."
        return r

    # Hb 12.5-<13
    if 12.5 <= hb < 13:
        if p["ferritin"] == "":
            r["error"] = "Para Hb entre 12,5 y <13 g/dL es necesario introducir la ferritina."
            return r
        ferr = float(p["ferritin"])
        if ferr >= 500:
            r["iron_treatment"] = "Ferritina ≥500 ng/mL: no candidato a optimización con hierro."
        elif not r["iron_contraindicated"]:
            r["iron_treatment"] = ("Administrar Venofer 200 mg IV por el Banco de Sangre."
                                    if p["malabsorption"] else "Iniciar hierro oral según pauta.")
            r["episode_required"] = True
        r["follow_up"] = "Anestesia telemática"
        return r

    # Función común de dosis para Hb <12.5
    if p["ferritin"] == "" or p["tsat"] == "":
        r["error"] = "Para Hb <12,5 g/dL es necesario introducir ferritina y TSAT."
        return r
    ferr = float(p["ferritin"])
    tsat = float(p["tsat"])

    # TSAT >=30 + ferritina <100: discordancia, no hierro automático
    if tsat >= 30 and ferr < 100:
        r["discordant_iron"] = True
        r["iron_treatment"] = ("TSAT ≥30 % con ferritina <100 ng/mL: situación analítica discordante. "
                                "Reevaluar la analítica y el contexto clínico. En caso de duda, derivar a "
                                "Hematología. No pautar hierro automáticamente.")
    elif r["iron_contraindicated"]:
        # La contraindicación prevalece sobre cualquier indicación de hierro
        r["iron_treatment"] = "No administrar hierro por contraindicación."
    else:
        # Indicación general: TSAT <30 O ferritina <100
        indication = tsat < 30 or ferr < 100
        if not indication:
            r["iron_treatment"] = "No candidato a optimización con hierro."
        elif tsat < 20:
            if ferr < 200: r["iron_treatment"] = "Administrar Ferinject 1000 mg IV por el Banco de Sangre."
            elif ferr < 500: r["iron_treatment"] = "Administrar Ferinject 500 mg IV por el Banco de Sangre."
            else: r["iron_treatment"] = "Ferritina ≥500 ng/mL: no candidato a optimización con hierro."
        elif tsat < 30:
            if ferr < 200: r["iron_treatment"] = "Administrar Ferinject 500 mg IV por el Banco de Sangre."
            elif ferr < 500: r["iron_treatment"] = "Administrar Venofer 200 mg IV por el Banco de Sangre."
            else: r["iron_treatment"] = "Ferritina ≥500 ng/mL: no candidato a optimización con hierro."

        if r["iron_treatment"].startswith("Administrar"):
            r["episode_required"] = True

    if hb < 11:
        r["follow_up"] = "Hematología"
    else:
        if p["chemotherapy"]: r["follow_up_reasons"].append("Paciente en tratamiento con quimioterapia.")
        if p["gfr"] != "" and float(p["gfr"]) < 60: r["follow_up_reasons"].append("Paciente con FG <60 ml/min.")
        if p["procedure"] in COT_PROCEDURES: r["follow_up_reasons"].append("Paciente pendiente de cirugía de COT.")
        r["follow_up"] = "Hematología para valorar administración de EPO." if r["follow_up_reasons"] else "Anestesia telemática"
    return r


def build_copy_text(p, r):
    if not r or r["error"]: return ""
    lines = ["OPTIMIZACIÓN PBM HCU/SECTOR III.", "", f"Paciente de {p['age']} años, sexo {p['sex']}, que va a ser intervenido/a de {p['procedure']}."]
    if r["hematology_direct"] or (r["iron_treatment"] and ("Administrar" in r["iron_treatment"] or "hierro oral" in r["iron_treatment"] or r["discordant_iron"])):
        lines += ["", f"Hb: {_txt(float(p['hb']))} g/dL."]
        if p["tsat"]: lines.append(f"TSAT: {_txt(float(p['tsat']))} %.")
        if p["ferritin"]: lines.append(f"Ferritina: {_txt(float(p['ferritin']), 0)} ng/mL.")
    if r["hematology_direct"]: lines += ["", "Enfermedad hematológica conocida o sospecha."]
    if r["excluded_iron"]: lines += ["", "Paciente con Hb >13 g/dL, no candidato a optimización con hierro según protocolo."]
    if r["iron_contraindicated"]: lines += ["", "Paciente con contraindicación para el tratamiento con hierro."]
    if r["iron_treatment"] and not r["excluded_iron"]: lines += ["", "Tratamiento con hierro:", r["iron_treatment"]]
    if r["b12_treatment"]: lines += ["", "Vitamina B12:", r["b12_treatment"]]
    if r["folate_treatment"]: lines += ["", "Ácido fólico:", r["folate_treatment"]]
    if r["follow_up"]:
        lines += ["", "Seguimiento:"]
        if r["follow_up"] == "Hematología" and float(p["hb"]) < 11:
            lines += ["Hematología.", "Si hay hematólogo disponible, consultar con Hematólogo antes de administrar el hierro pautado.", "Si no hay hematólogo disponible, administrar el hierro pautado y agendar cita en Hematología."]
        elif r["follow_up_reasons"]:
            lines.append(r["follow_up"]); lines.extend(r["follow_up_reasons"])
        else: lines.append(r["follow_up"])
    return "\n".join(lines)

st.markdown("""<style>.main-title{background:#17365d;color:white;padding:25px;border-radius:10px;text-align:center}.main-title h1{margin:0}.section-title{color:#17365d;font-size:21px;font-weight:700;margin-top:15px;margin-bottom:15px}.result-box{background:#f8fafc;border:1px solid #dbe3ea;border-radius:10px;padding:20px;line-height:1.6}</style>""", unsafe_allow_html=True)
st.markdown('<div class="main-title"><h1>Optimización PBM</h1><p>HCU / SECTOR III</p></div>', unsafe_allow_html=True)

if "result" not in st.session_state: st.session_state.result = None

st.markdown('<div class="section-title">1. Datos del paciente</div>', unsafe_allow_html=True)
c1, c2 = st.columns(2)
with c1: age = st.number_input("Edad (años)", min_value=0, max_value=120, step=1)
with c2: sex = st.selectbox("Sexo", ["", "Mujer", "Hombre"])
st.divider()

st.markdown('<div class="section-title">2. Cirugía candidata a optimización</div>', unsafe_allow_html=True)
specialty = st.selectbox("Especialidad quirúrgica", [""] + SPECIALTIES)
procedure = st.selectbox("Procedimiento", [""] + SURGERIES[specialty]) if specialty else ""
st.divider()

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

st.markdown('<div class="section-title">4. Situaciones clínicas</div>', unsafe_allow_html=True)
chemotherapy = st.checkbox("Tratamiento con quimioterapia (QT)")
malabsorption = st.checkbox("Mala absorción digestiva")
hematological_condition = st.checkbox("Enfermedad hematológica conocida o sospecha")
st.markdown("**Contraindicaciones del hierro**")
infection = st.checkbox("Infección aguda o crónica")
iron_hypersensitivity = st.checkbox("Hipersensibilidad al hierro")
cirrhosis = st.checkbox("Cirrosis")
transaminases_above_3x = st.checkbox("Transaminasas >3×")
st.divider()

st.markdown('<div class="section-title">5. Historia clínica</div>', unsafe_allow_html=True)
clinical_history_number = st.text_input("Número de historia clínica")

c1, c2 = st.columns([2,1])
with c1: calculate = st.button("CALCULAR CONDUCTA", type="primary", use_container_width=True)
with c2: new_patient = st.button("NUEVO PACIENTE", use_container_width=True)
if new_patient: st.session_state.clear(); st.rerun()

if calculate:
    if age <= 0: st.error("Introducir la edad del paciente.")
    elif not sex: st.error("Seleccionar el sexo del paciente.")
    else:
        patient = {"age": age, "sex": sex, "specialty": specialty, "procedure": procedure,
                   "hb": str(hb) if hb > 0 else "", "ferritin": str(ferritin) if ferritin > 0 else "",
                   "tsat": str(tsat) if tsat > 0 else "", "b12": str(b12) if b12 > 0 else "",
                   "folate": str(folate) if folate > 0 else "", "gfr": str(gfr) if gfr > 0 else "",
                   "chemotherapy": chemotherapy, "malabsorption": malabsorption,
                   "hematological_condition": hematological_condition, "infection": infection,
                   "iron_hypersensitivity": iron_hypersensitivity, "cirrhosis": cirrhosis,
                   "transaminases_above_3x": transaminases_above_3x,
                   "clinical_history_number": clinical_history_number}
        st.session_state.patient = patient
        st.session_state.result = calculate_pbm(patient)

if st.session_state.result:
    result = st.session_state.result
    st.divider(); st.markdown('<div class="section-title">CONDUCTA — COPIAR EN EPISODIO</div>', unsafe_allow_html=True)
    if result["error"]: st.error(result["error"])
    else:
        if result["excluded_iron"]: st.warning("Hb ≥13 g/dL: paciente no candidato a optimización con hierro.")
        if result["discordant_iron"]: st.warning("Situación analítica discordante: TSAT ≥30 % + ferritina <100 ng/mL. Reevaluar la analítica y el contexto clínico; en caso de duda, derivar a Hematología.")
        text = build_copy_text(st.session_state.patient, result)
        st.markdown('<div class="result-box">' + text.replace("\n", "<br>") + '</div>', unsafe_allow_html=True)
        st.text_area("Texto para copiar en el episodio:", value=text, height=350)
        st.caption("Puedes seleccionar el texto anterior y copiarlo al episodio clínico.")
