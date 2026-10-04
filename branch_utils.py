"""Branch normalization helpers for ID-card OCR results and reports."""

import re


# Canonical branch codes used by the attendance system.
# Keep AIML first so OCR variants such as "CSE (AIML)" resolve to AIML.
_BRANCH_ALIASES = {
    "AIML": "AIML",
    "AIM": "AIML",
    "AIMML": "AIML",
    "ATML": "AIML",
    "AI ML": "AIML",
    "ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING": "AIML",
    "ARTIFICIAL INTELLIGENCE & MACHINE LEARNING": "AIML",
    "CSE AIML": "AIML",
    "CSE (AIML)": "AIML",
    "CSE": "CSE",
    "COMPUTER SCIENCE AND ENGINEERING": "CSE",
    "COMPUTER SCIENCE ENGINEERING": "CSE",
    "ECE": "ECE",
    "ELECTRONICS AND COMMUNICATION ENGINEERING": "ECE",
    "ELECTRONICS COMMUNICATION ENGINEERING": "ECE",
    "EEE": "EEE",
    "ELECTRICAL AND ELECTRONICS ENGINEERING": "EEE",
    "ELECTRICAL ELECTRONICS ENGINEERING": "EEE",
    "IT": "IT",
    "INFORMATION TECHNOLOGY": "IT",
    "ME": "ME",
    "MECH": "ME",
    "MECHANICAL": "ME",
    "MECHANICAL ENGINEERING": "ME",
    "CE": "CE",
    "CIVIL": "CE",
    "CIVIL ENGINEERING": "CE",
}


def normalize_branch(value):
    """Return a compact canonical branch code from OCR text.

    Examples:
        B.Tech: AIML -> AIML
        B.TECH: ECE  -> ECE
        Computer Science and Engineering -> CSE
        AI ML -> AIML
    """
    if value is None:
        return ""

    original = str(value).strip().upper()
    if not original:
        return ""

    # Normalize punctuation/spacing first, while retaining a copy of the
    # compact form for OCR variations.
    cleaned = original.replace("&", " AND ")
    cleaned = re.sub(r"\bB\s*\.?\s*TECH(?:NOLOGY)?\b", " ", cleaned)
    cleaned = re.sub(r"\bBACHELOR\s+OF\s+TECHNOLOGY\b", " ", cleaned)
    cleaned = re.sub(r"[^A-Z0-9]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    compact = cleaned.replace(" ", "")

    # Exact canonical/known OCR variants.
    if cleaned in _BRANCH_ALIASES:
        return _BRANCH_ALIASES[cleaned]
    if compact in _BRANCH_ALIASES:
        return _BRANCH_ALIASES[compact]

    # Common OCR output may contain extra words around the branch. Check the
    # most specific branches first so "CSE AIML" becomes AIML.
    if "ARTIFICIALINTELLIGENCEANDMACHINELEARNING" in compact:
        return "AIML"
    if "AIML" in compact or "AIMML" in compact or "ATML" in compact:
        return "AIML"
    if "ELECTRONICSANDCOMMUNICATIONENGINEERING" in compact or "ECE" in compact:
        return "ECE"
    if "ELECTRICALANDELECTRONICSENGINEERING" in compact or "EEE" in compact:
        return "EEE"
    if "COMPUTERSCIENCEANDENGINEERING" in compact or re.search(r"\bCSE\b", cleaned):
        return "CSE"
    if "INFORMATIONTECHNOLOGY" in compact or re.search(r"\bIT\b", cleaned):
        return "IT"
    if "MECHANICALENGINEERING" in compact or re.search(r"\bMECH\b", cleaned):
        return "ME"
    if "CIVILENGINEERING" in compact or re.search(r"\bCIVIL\b", cleaned):
        return "CE"

    # If the model already returned a short branch code, keep it. This also
    # supports future branches without changing the scanner again.
    if re.fullmatch(r"[A-Z]{2,5}", compact):
        return compact

    # Last resort: return the cleaned text rather than storing "B.Tech: ...".
    return cleaned
