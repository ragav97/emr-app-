"""Approved medical abbreviation dictionary for NABH compliance.
Default seeded list of common Indian hospital abbreviations. Admin may extend via API.
"""

DEFAULT_APPROVED_ABBREVIATIONS = {
    # Cardiac
    "BP": "Blood Pressure",
    "HR": "Heart Rate",
    "ECG": "Electrocardiogram",
    "EKG": "Electrocardiogram",
    "MI": "Myocardial Infarction",
    "CHF": "Congestive Heart Failure",
    "CAD": "Coronary Artery Disease",
    "AF": "Atrial Fibrillation",
    # Respiratory
    "SOB": "Shortness of Breath",
    "SpO2": "Peripheral Oxygen Saturation",
    "RR": "Respiratory Rate",
    "COPD": "Chronic Obstructive Pulmonary Disease",
    "ARDS": "Acute Respiratory Distress Syndrome",
    "CPAM": "Congenital Pulmonary Airway Malformation",
    # Neuro
    "EDH": "Extradural Hematoma",
    "SDH": "Subdural Hematoma",
    "ICH": "Intracerebral Hemorrhage",
    "SAH": "Subarachnoid Hemorrhage",
    "GCS": "Glasgow Coma Scale",
    "TBI": "Traumatic Brain Injury",
    "CVA": "Cerebrovascular Accident",
    "TIA": "Transient Ischemic Attack",
    "ICP": "Intracranial Pressure",
    "EEG": "Electroencephalogram",
    # GI / Renal
    "AKI": "Acute Kidney Injury",
    "CKD": "Chronic Kidney Disease",
    "GI": "Gastrointestinal",
    "UTI": "Urinary Tract Infection",
    # Labs
    "CBC": "Complete Blood Count",
    "LFT": "Liver Function Test",
    "RFT": "Renal Function Test",
    "ABG": "Arterial Blood Gas",
    # Units / Procedures
    "ICU": "Intensive Care Unit",
    "ER": "Emergency Room",
    "OT": "Operation Theatre",
    "OPD": "Outpatient Department",
    "IPD": "Inpatient Department",
    "IV": "Intravenous",
    "IM": "Intramuscular",
    "PO": "Per Oral",
    "NPO": "Nil Per Os (Nothing by Mouth)",
    "PRN": "Pro Re Nata (As Needed)",
    "BID": "Twice Daily",
    "TID": "Three Times Daily",
    "QID": "Four Times Daily",
    "OD": "Once Daily",
    "HS": "Hora Somni (At Bedtime)",
    "STAT": "Immediately",
    # Admission / Discharge
    "DOA": "Date of Admission",
    "DOD": "Date of Discharge",
    "LOS": "Length of Stay",
    "LAMA": "Left Against Medical Advice",
    "DAMA": "Discharged Against Medical Advice",
    # Vitals / Exam
    "Temp": "Temperature",
    "Pulse": "Pulse Rate",
    "H/O": "History Of",
    "C/O": "Complains Of",
    "K/C/O": "Known Case Of",
    # Diabetes / Endocrine
    "DM": "Diabetes Mellitus",
    "HTN": "Hypertension",
    "T1DM": "Type 1 Diabetes Mellitus",
    "T2DM": "Type 2 Diabetes Mellitus",
    # Infection
    "Abx": "Antibiotics",
    "CRP": "C-Reactive Protein",
    "WBC": "White Blood Cell",
    "RBC": "Red Blood Cell",
}


# Common abbreviations that NABH explicitly discourages (must be written in full)
DANGEROUS_ABBREVIATIONS = {
    "U": "Write 'units' in full — 'U' misread as 0 or 4",
    "IU": "Write 'international units' in full — 'IU' misread as 'IV'",
    "QD": "Write 'daily' in full — 'QD' misread as QID",
    "QOD": "Write 'every other day' in full — misread as QD",
    "MS": "Write 'morphine sulfate' or 'magnesium sulfate' — ambiguous",
    "MSO4": "Write 'morphine sulfate' in full",
    "MgSO4": "Write 'magnesium sulfate' in full",
    "cc": "Use 'mL' instead — 'cc' misread as 'U'",
    "µg": "Use 'mcg' — 'µg' misread as 'mg'",
    ".5": "Write '0.5' — leading zero prevents decimal error",
}
