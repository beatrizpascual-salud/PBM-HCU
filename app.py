import { useState } from "react";

/* =========================================================
   CIRUGÍAS CANDIDATAS A OPTIMIZACIÓN PBM
   ========================================================= */

const surgeries = {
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
};

const specialties = Object.keys(surgeries);

const cotProcedures = ["PTR", "PTC", "PTH"];


/* =========================================================
   ESTADO INICIAL DEL PACIENTE
   ========================================================= */

const initialPatient = {
  specialty: "",
  procedure: "",

  hb: "",
  ferritin: "",
  tsat: "",
  b12: "",
  folate: "",
  gfr: "",

  chemotherapy: false,
  malabsorption: false,

  hematologicalDisease: false,
  suspectedHematologicalDisease: false,

  acuteInfection: false,
  chronicInfection: false,
  ironHypersensitivity: false,
  cirrhosis: false,
  transaminasesAbove3x: false
};


/* =========================================================
   ALGORITMO PBM
   ========================================================= */

function calculatePBM(patient) {

  const result = {
    ironTreatment: null,
    b12Treatment: null,
    folateTreatment: null,
    followUp: null,
    followUpReason: null,
    hematologyDirect: false,
    ironContraindicated: false,
    episodeRequired: false,
    error: null
  };


  /* =======================================================
     VALIDACIÓN DE DATOS BÁSICOS
     ======================================================= */

  if (!patient.specialty) {
    result.error = "Seleccionar la especialidad quirúrgica.";
    return result;
  }

  if (!patient.procedure) {
    result.error = "Seleccionar el procedimiento quirúrgico.";
    return result;
  }

  if (patient.hb === "") {
    result.error = "Introducir la Hb.";
    return result;
  }


  const hb = Number(patient.hb);


  /* =======================================================
     B12
     ======================================================= */

  if (patient.b12 !== "") {

    const b12 = Number(patient.b12);

    if (b12 < 100) {

      result.b12Treatment =
        "Vitamina B12 1 mg VO durante 7 días, continuando posteriormente con 1 mg VO cada 8 días durante 4 semanas, después 1 mg VO cada 48 h durante 4 semanas y posteriormente 1 mg VO/mes.";

    } else if (b12 >= 100 && b12 <= 190) {

      result.b12Treatment =
        "Vitamina B12 1 mg VO cada 8 días durante 4 semanas, posteriormente 1 mg VO cada 48 h durante 4 semanas y posteriormente 1 mg VO/mes.";
    }
  }


  /* =======================================================
     ÁCIDO FÓLICO
     ======================================================= */

  if (patient.folate !== "") {

    const folate = Number(patient.folate);

    if (folate < 2) {

      result.folateTreatment =
        "Ácido fólico 15 mg VO/24 h durante 3 días, posteriormente 5 mg VO/24 h.";

    } else if (folate >= 2 && folate <= 3) {

      result.folateTreatment =
        "Ácido fólico 5 mg VO/24 h.";
    }
  }


  /* =======================================================
     ENFERMEDAD HEMATOLÓGICA
     
     Este criterio tiene prioridad.
     
     Si existe enfermedad hematológica conocida o sospecha:
     → Seguimiento por Hematología
     → NO se añade ningún texto de "no administrar hierro"
     → B12 y ácido fólico siguen siendo independientes
     ======================================================= */

  if (
    patient.hematologicalDisease ||
    patient.suspectedHematologicalDisease
  ) {

    result.hematologyDirect = true;

    result.followUp = "Hematología";

    return result;
  }


  /* =======================================================
     CONTRAINDICACIONES DEL HIERRO
     
     Solo afectan al hierro.
     NO afectan a B12 ni ácido fólico.
     ======================================================= */

  const ironContraindication =
    patient.acuteInfection ||
    patient.chronicInfection ||
    patient.ironHypersensitivity ||
    patient.cirrhosis ||
    patient.transaminasesAbove3x;

  result.ironContraindicated = ironContraindication;


  /* =======================================================
     Hb >13
     ======================================================= */

  if (hb > 13) {

    return result;
  }


  /* =======================================================
     Hb 12,5 - 13
     ======================================================= */

  if (hb >= 12.5 && hb <= 13) {

    if (
      patient.ferritin === ""
    ) {

      result.error =
        "Para Hb entre 12,5 y 13 g/dL es necesario introducir la ferritina.";

      return result;
    }

    const ferritin = Number(patient.ferritin);

    /*
      Ferritina >500 → no hierro
      Ferritina <500 → continuar
    */

    if (
      ferritin < 500 &&
      !ironContraindication
    ) {

      /*
        Mala absorción → Venofer 200 mg
        Sin mala absorción → hierro oral
      */

      if (patient.malabsorption) {

        result.ironTreatment =
          "Administrar Venofer 200 mg IV por el Banco de Sangre.";

      } else {

        result.ironTreatment =
          "Iniciar hierro oral según pauta.";
      }

      result.episodeRequired = true;
    }


    /*
      Seguimiento siempre por Anestesia
    */

    result.followUp =
      "Anestesia telemática";

    return result;
  }


  /* =======================================================
     Hb 11 - 12,5
     ======================================================= */

  if (hb >= 11 && hb < 12.5) {

    if (
      patient.ferritin === "" ||
      patient.tsat === ""
    ) {

      result.error =
        "Para Hb entre 11 y 12,5 g/dL es necesario introducir ferritina y TSAT.";

      return result;
    }

    const ferritin = Number(patient.ferritin);
    const tsat = Number(patient.tsat);


    /*
      Candidato a hierro si:

      TSAT <30 %
      O
      ferritina <100
    */

    const ironIndication =
      tsat < 30 ||
      ferritin < 100;


    if (
      ironIndication &&
      !ironContraindication
    ) {

      /*
        TSAT <20 %
      */

      if (tsat < 20) {

        if (ferritin < 200) {

          result.ironTreatment =
            "Administrar Ferinject 1000 mg IV por el Banco de Sangre.";

        } else if (
          ferritin >= 200 &&
          ferritin <= 500
        ) {

          result.ironTreatment =
            "Administrar Ferinject 500 mg IV por el Banco de Sangre.";
        }
      }


      /*
        TSAT 20-30 %
      */

      else if (
        tsat >= 20 &&
        tsat < 30
      ) {

        if (ferritin < 200) {

          result.ironTreatment =
            "Administrar Ferinject 500 mg IV por el Banco de Sangre.";

        } else if (
          ferritin >= 200 &&
          ferritin <= 500
        ) {

          result.ironTreatment =
            "Administrar Venofer 200 mg IV por el Banco de Sangre.";
        }
      }


      if (result.ironTreatment) {
        result.episodeRequired = true;
      }
    }


    /*
      SEGUIMIENTO

      QT OR FG <60 OR COT
      → Hematología para valorar EPO

      Resto
      → Anestesia telemática
    */

    const gfrBelow60 =
      patient.gfr !== "" &&
      Number(patient.gfr) < 60;

    const cot =
      cotProcedures.includes(patient.procedure);


    if (
      patient.chemotherapy ||
      gfrBelow60 ||
      cot
    ) {

      result.followUp =
        "Hematología";

      result.followUpReason =
        "para valorar EPO.";

    } else {

      result.followUp =
        "Anestesia telemática";
    }

    return result;
  }


  /* =======================================================
     Hb <11
     ======================================================= */

  if (hb < 11) {

    if (
      patient.ferritin === "" ||
      patient.tsat === ""
    ) {

      result.error =
        "Para Hb <11 g/dL es necesario introducir ferritina y TSAT.";

      return result;
    }

    const ferritin = Number(patient.ferritin);
    const tsat = Number(patient.tsat);


    /*
      Mismo algoritmo de hierro que Hb 11-12,5
    */

    if (!ironContraindication) {

      /*
        TSAT <20 %
      */

      if (tsat < 20) {

        if (ferritin < 200) {

          result.ironTreatment =
            "Administrar Ferinject 1000 mg IV por el Banco de Sangre.";

        } else if (
          ferritin >= 200 &&
          ferritin <= 500
        ) {

          result.ironTreatment =
            "Administrar Ferinject 500 mg IV por el Banco de Sangre.";
        }
      }


      /*
        TSAT 20-30 %
      */

      else if (
        tsat >= 20 &&
        tsat < 30
      ) {

        if (ferritin < 200) {

          result.ironTreatment =
            "Administrar Ferinject 500 mg IV por el Banco de Sangre.";

        } else if (
          ferritin >= 200 &&
          ferritin <= 500
        ) {

          result.ironTreatment =
            "Administrar Venofer 200 mg IV por el Banco de Sangre.";
        }
      }


      if (result.ironTreatment) {
        result.episodeRequired = true;
      }
    }


    /*
      Hb <11 → SIEMPRE Hematología
    */

    result.followUp =
      "Hematología";

    return result;
  }


  return result;
}


/* =========================================================
   COMPONENTE PRINCIPAL
   ========================================================= */

export default function App() {

  const [patient, setPatient] =
    useState(initialPatient);

  const [result, setResult] =
    useState(null);

  const [showResetConfirm, setShowResetConfirm] =
    useState(false);

  const [copied, setCopied] =
    useState(false);


  /* =======================================================
     ACTUALIZAR CAMPO
     ======================================================= */

  const updateField = (field, value) => {

    setPatient(prev => ({
      ...prev,
      [field]: value
    }));

    setResult(null);
    setCopied(false);
  };


  /* =======================================================
     CAMBIAR ESPECIALIDAD
     ======================================================= */

  const handleSpecialtyChange = (value) => {

    setPatient(prev => ({
      ...prev,
      specialty: value,
      procedure: ""
    }));

    setResult(null);
    setCopied(false);
  };


  /* =======================================================
     CALCULAR
     ======================================================= */

  const handleCalculate = () => {

    const calculated =
      calculatePBM(patient);

    setResult(calculated);
    setCopied(false);
  };


  /* =======================================================
     RESET
     ======================================================= */

  const resetPatient = () => {

    setPatient(initialPatient);
    setResult(null);
    setCopied(false);
    setShowResetConfirm(false);
  };


  /* =======================================================
     CONSTRUIR TEXTO PARA EPISODIO
     ======================================================= */

  const buildCopyText = () => {

    if (!result) {
      return "";
    }

    const lines = [];

    lines.push(
      "OPTIMIZACIÓN PBM HCU/SECTOR III."
    );


    /*
      Hierro
    */

    if (result.ironTreatment) {

      lines.push("");
      lines.push("Tratamiento con hierro:");
      lines.push(result.ironTreatment);
    }


    /*
      B12
    */

    if (result.b12Treatment) {

      lines.push("");
      lines.push("Vitamina B12:");
      lines.push(result.b12Treatment);
    }


    /*
      Ácido fólico
    */

    if (result.folateTreatment) {

      lines.push("");
      lines.push("Ácido fólico:");
      lines.push(result.folateTreatment);
    }


    /*
      Seguimiento
    */

    if (result.followUp) {

      lines.push("");
      lines.push("Seguimiento:");

      if (
        result.followUp === "Hematología" &&
        result.followUpReason
      ) {

        lines.push(
          `${result.followUp} ${result.followUpReason}`
        );

      } else {

        lines.push(
          result.followUp
        );
      }
    }


    return lines.join("\n");
  };


  /* =======================================================
     COPIAR
     ======================================================= */

  const copyToClipboard = async () => {

    const text = buildCopyText();

    try {

      await navigator.clipboard.writeText(text);

      setCopied(true);

      setTimeout(() => {
        setCopied(false);
      }, 2500);

    } catch (error) {

      alert(
        "No se ha podido copiar automáticamente. Selecciona el texto y cópialo manualmente."
      );
    }
  };


  return (

    <div style={styles.app}>

      {/* ===================================================
          CABECERA
          =================================================== */}

      <header style={styles.header}>

        <h1 style={styles.headerTitle}>
          Optimización PBM
        </h1>

        <div style={styles.headerSubtitle}>
          HCU / SECTOR III
        </div>

      </header>


      <main style={styles.main}>


        {/* =================================================
            CIRUGÍA
            ================================================= */}

        <section style={styles.card}>

          <div style={styles.sectionNumber}>
            1
          </div>

          <h2 style={styles.sectionTitle}>
            Cirugía candidata a optimización
          </h2>


          <label style={styles.label}>
            Especialidad quirúrgica
          </label>

          <select
            style={styles.input}
            value={patient.specialty}
            onChange={(e) =>
              handleSpecialtyChange(e.target.value)
            }
          >

            <option value="">
              Seleccionar especialidad
            </option>

            {specialties.map(specialty => (

              <option
                key={specialty}
                value={specialty}
              >
                {specialty}
              </option>

            ))}

          </select>


          <label style={styles.label}>
            Procedimiento
          </label>

          <select
            style={styles.input}
            value={patient.procedure}
            disabled={!patient.specialty}
            onChange={(e) =>
              updateField(
                "procedure",
                e.target.value
              )
            }
          >

            <option value="">
              Seleccionar procedimiento
            </option>

            {patient.specialty &&
              surgeries[
                patient.specialty
              ].map(procedure => (

                <option
                  key={procedure}
                  value={procedure}
                >
                  {procedure}
                </option>

              ))
            }

          </select>

        </section>


        {/* =================================================
            ANALÍTICA
            ================================================= */}

        <section style={styles.card}>

          <div style={styles.sectionNumber}>
            2
          </div>

          <h2 style={styles.sectionTitle}>
            Analítica
          </h2>


          <div style={styles.grid}>

            <NumberField
              label="Hemoglobina (Hb) g/dL"
              value={patient.hb}
              onChange={(value) =>
                updateField("hb", value)
              }
              step="0.1"
            />


            <NumberField
              label="Ferritina ng/mL"
              value={patient.ferritin}
              onChange={(value) =>
                updateField(
                  "ferritin",
                  value
                )
              }
            />


            <NumberField
              label="TSAT %"
              value={patient.tsat}
              onChange={(value) =>
                updateField(
                  "tsat",
                  value
                )
              }
            />


            <NumberField
              label="Vitamina B12"
              value={patient.b12}
              onChange={(value) =>
                updateField(
                  "b12",
                  value
                )
              }
            />


            <NumberField
              label="Ácido fólico"
              value={patient.folate}
              onChange={(value) =>
                updateField(
                  "folate",
                  value
                )
              }
              step="0.1"
            />


            <NumberField
              label="FG ml/min"
              value={patient.gfr}
              onChange={(value) =>
                updateField(
                  "gfr",
                  value
                )
              }
            />

          </div>

        </section>


        {/* =================================================
            SITUACIONES CLÍNICAS
            ================================================= */}

        <section style={styles.card}>

          <div style={styles.sectionNumber}>
            3
          </div>

          <h2 style={styles.sectionTitle}>
            Situaciones clínicas
          </h2>


          <CheckBox
            checked={patient.chemotherapy}
            onChange={(value) =>
              updateField(
                "chemotherapy",
                value
              )
            }
            text="Quimioterapia (QT)"
          />


          <CheckBox
            checked={patient.malabsorption}
            onChange={(value) =>
              updateField(
                "malabsorption",
                value
              )
            }
            text="Mala absorción digestiva"
          />


          <div style={styles.subsection}>
            Enfermedad hematológica
          </div>


          <CheckBox
            checked={
              patient.hematologicalDisease
            }
            onChange={(value) =>
              updateField(
                "hematologicalDisease",
                value
              )
            }
            text="Enfermedad hematológica conocida"
          />


          <CheckBox
            checked={
              patient.suspectedHematologicalDisease
            }
            onChange={(value) =>
              updateField(
                "suspectedHematologicalDisease",
                value
              )
            }
            text="Sospecha de enfermedad hematológica"
          />


          <div style={styles.subsection}>
            Contraindicaciones del hierro
          </div>


          <CheckBox
            checked={
              patient.acuteInfection
            }
            onChange={(value) =>
              updateField(
                "acuteInfection",
                value
              )
            }
            text="Infección aguda"
          />


          <CheckBox
            checked={
              patient.chronicInfection
            }
            onChange={(value) =>
              updateField(
                "chronicInfection",
                value
              )
            }
            text="Infección crónica"
          />


          <CheckBox
            checked={
              patient.ironHypersensitivity
            }
            onChange={(value) =>
              updateField(
                "ironHypersensitivity",
                value
              )
            }
            text="Hipersensibilidad al hierro"
          />


          <CheckBox
            checked={
              patient.cirrhosis
            }
            onChange={(value) =>
              updateField(
                "cirrhosis",
                value
              )
            }
            text="Cirrosis"
          />


          <CheckBox
            checked={
              patient.transaminasesAbove3x
            }
            onChange={(value) =>
              updateField(
                "transaminasesAbove3x",
                value
              )
            }
            text="Transaminasas >3×"
          />

        </section>


        {/* =================================================
            BOTONES
            ================================================= */}

        <div style={styles.buttonRow}>

          <button
            style={styles.calculateButton}
            onClick={handleCalculate}
          >
            CALCULAR CONDUCTA
          </button>


          <button
            style={styles.resetButton}
            onClick={() =>
              setShowResetConfirm(true)
            }
          >
            NUEVO PACIENTE
          </button>

        </div>


        {/* =================================================
            RESULTADO
            ================================================= */}

        {result && (

          <section style={styles.resultCard}>

            {result.error ? (

              <div style={styles.errorBox}>
                {result.error}
              </div>

            ) : (

              <>
                <h2 style={styles.resultTitle}>
                  CONDUCTA — COPIAR EN EPISODIO
                </h2>


                <div style={styles.copyBox}>

                  <div style={styles.mainText}>
                    OPTIMIZACIÓN PBM HCU/SECTOR III.
                  </div>


                  {result.ironTreatment && (

                    <div style={styles.resultSection}>

                      <strong>
                        Tratamiento con hierro:
                      </strong>

                      <div>
                        {result.ironTreatment}
                      </div>

                    </div>

                  )}


                  {result.b12Treatment && (

                    <div style={styles.resultSection}>

                      <strong>
                        Vitamina B12:
                      </strong>

                      <div>
                        {result.b12Treatment}
                      </div>

                    </div>

                  )}


                  {result.folateTreatment && (

                    <div style={styles.resultSection}>

                      <strong>
                        Ácido fólico:
                      </strong>

                      <div>
                        {result.folateTreatment}
                      </div>

                    </div>

                  )}


                  {result.followUp && (

                    <div style={styles.resultSection}>

                      <strong>
                        Seguimiento:
                      </strong>

                      <div>

                        {result.followUp}

                        {result.followUpReason
                          ? ` ${result.followUpReason}`
                          : ""
                        }

                      </div>

                    </div>

                  )}

                </div>


                <button
                  style={styles.copyButton}
                  onClick={copyToClipboard}
                >

                  {copied
                    ? "✓ COPIADO"
                    : "📋 COPIAR AL PORTAPAPELES"
                  }

                </button>

              </>

            )}

          </section>

        )}

      </main>


      {/* ===================================================
          MODAL RESET
          =================================================== */}

      {showResetConfirm && (

        <div style={styles.overlay}>

          <div style={styles.modal}>

            <h2>
              ¿Nuevo paciente?
            </h2>

            <p style={styles.modalText}>
              Se borrarán todos los datos
              introducidos del paciente actual.
            </p>


            <div style={styles.modalButtons}>

              <button
                style={styles.cancelButton}
                onClick={() =>
                  setShowResetConfirm(false)
                }
              >
                CANCELAR
              </button>


              <button
                style={styles.confirmResetButton}
                onClick={resetPatient}
              >
                SÍ, NUEVO PACIENTE
              </button>

            </div>

          </div>

        </div>

      )}

    </div>
  );
}


/* =========================================================
   COMPONENTE CAMPO NUMÉRICO
   ========================================================= */

function NumberField({
  label,
  value,
  onChange,
  step = "1"
}) {

  return (

    <div>

      <label style={styles.label}>
        {label}
      </label>

      <input
        style={styles.input}
        type="number"
        step={step}
        value={value}
        onChange={(e) =>
          onChange(e.target.value)
        }
      />

    </div>
  );
}


/* =========================================================
   COMPONENTE CHECKBOX
   ========================================================= */

function CheckBox({
  checked,
  onChange,
  text
}) {

  return (

    <label style={styles.checkbox}>

      <input
        type="checkbox"
        checked={checked}
        onChange={(e) =>
          onChange(e.target.checked)
        }
      />

      <span>
        {text}
      </span>

    </label>
  );
}


/* =========================================================
   ESTILOS
   ========================================================= */

const styles = {

  app: {
    minHeight: "100vh",
    background: "#f3f6f9",
    color: "#1f2937",
    fontFamily:
      "Arial, Helvetica, sans-serif"
  },


  header: {
    background: "#17365d",
    color: "white",
    textAlign: "center",
    padding: "28px 20px",
    boxShadow:
      "0 2px 8px rgba(0,0,0,0.12)"
  },


  headerTitle: {
    margin: 0,
    fontSize: "30px"
  },


  headerSubtitle: {
    marginTop: "7px",
    fontSize: "15px",
    opacity: 0.9
  },


  main: {
    maxWidth: "900px",
    margin: "30px auto",
    padding: "0 20px 60px"
  },


  card: {
    background: "white",
    borderRadius: "14px",
    padding: "26px",
    marginBottom: "20px",
    boxShadow:
      "0 3px 12px rgba(0,0,0,0.06)"
  },


  sectionNumber: {
    display: "inline-flex",
    width: "32px",
    height: "32px",
    borderRadius: "50%",
    background: "#17365d",
    color: "white",
    alignItems: "center",
    justifyContent: "center",
    fontWeight: "bold",
    marginRight: "10px"
  },


  sectionTitle: {
    display: "inline",
    fontSize: "21px",
    verticalAlign: "middle"
  },


  label: {
    display: "block",
    fontWeight: "600",
    marginTop: "20px",
    marginBottom: "7px",
    fontSize: "14px"
  },


  input: {
    width: "100%",
    padding: "12px",
    border:
      "1px solid #cbd5e1",
    borderRadius: "8px",
    fontSize: "16px",
    background: "white",
    color: "#1f2937",
    outline: "none"
  },


  grid: {
    display: "grid",
    gridTemplateColumns:
      "repeat(2, minmax(0, 1fr))",
    gap: "8px 18px"
  },


  checkbox: {
    display: "flex",
    alignItems: "center",
    gap: "10px",
    marginTop: "14px",
    fontSize: "15px",
    cursor: "pointer"
  },


  subsection: {
    marginTop: "28px",
    marginBottom: "8px",
    fontWeight: "700",
    fontSize: "16px",
    color: "#17365d"
  },


  buttonRow: {
    display: "flex",
    gap: "15px",
    marginBottom: "25px"
  },


  calculateButton: {
    flex: 2,
    border: "none",
    borderRadius: "9px",
    padding: "15px",
    background: "#17365d",
    color: "white",
    fontWeight: "700",
    fontSize: "16px",
    cursor: "pointer"
  },


  resetButton: {
    flex: 1,
    border: "1px solid #cbd5e1",
    borderRadius: "9px",
    padding: "15px",
    background: "white",
    color: "#374151",
    fontWeight: "700",
    fontSize: "15px",
    cursor: "pointer"
  },


  resultCard: {
    background: "white",
    borderRadius: "14px",
    padding: "26px",
    marginBottom: "20px",
    boxShadow:
      "0 4px 16px rgba(0,0,0,0.08)"
  },


  resultTitle: {
    marginTop: 0,
    color: "#17365d",
    fontSize: "21px"
  },


  copyBox: {
    background: "#f8fafc",
    border:
      "1px solid #dbe3ea",
    borderRadius: "9px",
    padding: "22px",
    lineHeight: "1.6"
  },


  mainText: {
    fontWeight: "700",
    fontSize: "16px",
    marginBottom: "18px"
  },


  resultSection: {
    marginTop: "18px"
  },


  copyButton: {
    width: "100%",
    marginTop: "16px",
    border: "none",
    borderRadius: "9px",
    padding: "15px",
    background: "#17365d",
    color: "white",
    fontWeight: "700",
    fontSize: "15px",
    cursor: "pointer"
  },


  errorBox: {
    background: "#fff4f4",
    border:
      "1px solid #f3b5b5",
    color: "#a61b1b",
    borderRadius: "8px",
    padding: "16px",
    fontWeight: "600"
  },


  overlay: {
    position: "fixed",
    inset: 0,
    background:
      "rgba(0,0,0,0.45)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    padding: "20px",
    zIndex: 1000
  },


  modal: {
    background: "white",
    borderRadius: "14px",
    padding: "30px",
    maxWidth: "430px",
    width: "100%",
    boxShadow:
      "0 10px 40px rgba(0,0,0,0.25)"
  },


  modalText: {
    lineHeight: "1.5",
    color: "#4b5563"
  },


  modalButtons: {
    display: "flex",
    gap: "10px",
    marginTop: "25px"
  },


  cancelButton: {
    flex: 1,
    padding: "13px",
    border: "1px solid #cbd5e1",
    borderRadius: "8px",
    background: "white",
    fontWeight: "700",
    cursor: "pointer"
  },


  confirmResetButton: {
    flex: 1,
    padding: "13px",
    border: "none",
    borderRadius: "8px",
    background: "#b91c1c",
    color: "white",
    fontWeight: "700",
    cursor: "pointer"
  }

};import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
