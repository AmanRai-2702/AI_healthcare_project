
"""Rule-based extraction of medical measurements from report text."""

import re
from typing import Any

from app.document_processing.text_cleaning import clean_medical_text


# Known measurement names and common aliases.
# This initial list is intentionally small; we can expand it later.
TEST_ALIASES = {
    "hemoglobin": ("hemoglobin", "haemoglobin", "hgb", "hb"),
    "glucose": ("glucose", "blood sugar"),
    "total cholesterol": ("total cholesterol", "cholesterol, total"),
    "platelets": ("platelets", "platelet count"),
    "creatinine": ("creatinine", "serum creatinine"),
    "white blood cell count": ("white blood cell count", "wbc count", "wbc"),
    "red blood cell count": ("red blood cell count", "rbc count", "rbc"),
    "hematocrit": ("hematocrit", "haematocrit", "hct", "pcv"),
    "mean corpuscular volume": ("mean corpuscular volume", "mcv"),
    "mean corpuscular hemoglobin": ("mean corpuscular hemoglobin", "mch"),
    "mean corpuscular hemoglobin concentration": ("mean corpuscular hemoglobin concentration", "mchc"),
    "neutrophils": ("neutrophils",),
    "lymphocytes": ("lymphocytes",),
    "eosinophils": ("eosinophils",),
    "monocytes": ("monocytes",),
    "basophils": ("basophils",),
    "sodium": ("sodium",),
    "potassium": ("potassium",),
    "chloride": ("chloride",),
    "urea": ("blood urea", "urea"),
    "hba1c": ("hba1c", "glycated hemoglobin"),
    "hdl cholesterol": ("hdl cholesterol", "hdl-c"),
    "ldl cholesterol": ("ldl cholesterol", "ldl-c"),
    "triglycerides": ("triglycerides",),
}

# Match a numeric result, including decimals and optional signs.
NUMBER_PATTERN = r"[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d*)?|\.\d+)"

# Keep units explicit rather than guessing them.
UNIT_PATTERN = (
    r"(?:g/dL|mg/dL|mmol/L|µmol/L|umol/L|"
    r"10\^?\d+/L|10\^\d+/?L|"
    r"million/µL|million/uL|cells/µL|cells/uL|"
    r"mL/min(?:/1\.73m2)?|%|IU/L|U/L|fL|pg|g/L|mg/L)"
)


def _find_test_name(line: str) -> str | None:
    """Return the canonical test name if a known alias occurs in a line."""
    lowered = line.casefold()

    for canonical_name, aliases in TEST_ALIASES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
            if re.search(pattern, lowered):
                return canonical_name

    return None


def extract_medical_findings(text: str) -> list[dict[str, Any]]:
    """
    Extract recognized test names, numeric values, and explicitly written units.

    Each finding includes the source line so a reviewer can verify the result.
    This function does not determine whether a result is normal or abnormal.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    cleaned_text = clean_medical_text(text)
    findings: list[dict[str, Any]] = []

    for line in cleaned_text.splitlines():
        labels = [(canonical, match) for canonical, aliases in TEST_ALIASES.items()
                  for alias in aliases
                  if (match := re.search(rf'(?<!\w){re.escape(alias)}(?!\w)', line, re.I))]
        if not labels:
            continue
        test_name, label = max(labels, key=lambda item: len(item[1].group()))
        # Only accept a measurement immediately following its label. Arbitrary
        # numbers elsewhere in a coursework paragraph are not patient results.
        tail = line[label.end():]
        number_match = re.match(r'\s*[:=]?\s*(' + NUMBER_PATTERN + r')', tail)

        if number_match is None:
            continue

        value_text = number_match.group(1)
        value = float(value_text.replace(',', ''))

        # Find an explicitly stated unit after the extracted number.
        remainder = tail[number_match.end():]
        if re.match(r'\s*[-\u2013]\s*\d', remainder):
            # A bare range is not a recorded result.
            continue
        unit_match = re.match(
            r"\s*(" + UNIT_PATTERN + r")(?!\w)",
            remainder,
            flags=re.IGNORECASE,
        )

        unit = unit_match.group(1) if unit_match else None

        findings.append(
            {
                "name": test_name,
                "value": value,
                "value_text": value_text,
                "unit": unit,
                "source_text": line,
            }
        )

    return findings
