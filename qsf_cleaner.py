import json, re, sys, copy, argparse

REPLACED = "REPLACED_IN_PUBLIC_COPY"

# --- Placeholder sets ---------------------------------------------------------

def get_placeholders(mode: str, keep_division_null: bool):
    """
    mode = "simple" (your request) or "api-safe" (regex-conforming dummy IDs)
    keep_division_null: if True, DivisionID will be set to None (null) even in api-safe mode
    """
    if mode == "api-safe":
        placeholders = {
            # Must match ^URH?_[A-Za-z0-9]{11,15}$
            "SurveyOwnerID": "UR_ABCDEFGHIJKL",
            "CreatorID": "UR_MNOPQRSTUVWX",
            # Must match ^RS_[A-Za-z0-9]{11,15}$
            "SurveyActiveResponseSet": "RS_ZYXWVUTSRQP",
            # Brand is usually a slug; this is typically fine
            "SurveyBrandID": "brand-placeholder",
            # DivisionID: either DV_* or null if user forces it
            "DivisionID": None if keep_division_null else "DV_1234567890AB",
        }
    else:
        # SIMPLE mode = your requested placeholders
        placeholders = {
            "SurveyOwnerID": "UR_PLACEHOLDER",
            "CreatorID": "UR_PLACEHOLDER",
            "SurveyActiveResponseSet": "RS_PLACEHOLDER",
            "SurveyBrandID": "brand-placeholder",
            "DivisionID": None,  # null
        }
    return placeholders

# ------------------------------------------------------------------------------

def rm(d, key):
    if isinstance(d, dict) and key in d:
        del d[key]

def walk(obj, fn):
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            obj[k] = walk(v, fn)
        obj = fn(obj)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            obj[i] = walk(v, fn)
    return obj

# Keep external <script src="...">, remove inline <script>...</script>.
INLINE_SCRIPT_RE = re.compile(r'<script(?![^>]*\bsrc=)[\s\S]*?</script>', flags=re.IGNORECASE)

def sanitize_header_html(html: str) -> str:
    if not isinstance(html, str) or not html:
        return html
    html = INLINE_SCRIPT_RE.sub('', html)  # remove inline script blocks only
    return html.strip()

def sanitize_survey_options_payload(payload: dict) -> dict:
    # Keep header HTML but strip inline JS. Preserve <script src="..."> links.
    if "Header" in payload:
        payload["Header"] = sanitize_header_html(payload.get("Header"))
    # Replace SONA redirect token with a placeholder (keep the survey_code pipe)
    if "EOSRedirectURL" in payload:
        payload["EOSRedirectURL"] = "REPLACE_WITH_SONA_URL?survey_code=${e://Field/id}"
    return payload

def neutralize_contacts(html):
    # Replace emails and phone numbers with placeholders (consent/debrief blocks)
    if not isinstance(html, str):
        return html
    html = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', 'researcher@example.edu', html)
    html = re.sub(
        r'(?:(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4})(?:\s*x\d+)?',
        '+1-XXX-XXX-XXXX',
        html,
    )
    return html

def sanitize_question(q):
    # Remove legacy unsafe text container; keep canonical QuestionText
    if "QuestionText_Unsafe" in q:
        q["QuestionText_Unsafe"] = ""
    # Scrub console logging and obvious tokens in inline QuestionJS; keep logic otherwise
    if "QuestionJS" in q and isinstance(q["QuestionJS"], str):
        js = q["QuestionJS"]
        js = re.sub(r'console\.log\(.*?\);\s*', '', js, flags=re.DOTALL)
        js = re.sub(
            r'(?i)(apikey|token|authorization|bearer)\s*[:=]\s*["\'][^"\']+["\']',
            r'\1:"' + REPLACED + '"',
            js,
        )
        q["QuestionJS"] = js
    if "QuestionText" in q and isinstance(q["QuestionText"], str):
        q["QuestionText"] = neutralize_contacts(q["QuestionText"])
    return q

def sanitize_flow_node(node):
    # End-of-survey redirect → placeholder URL preserving survey_code pipe
    if node.get("Type") == "EndSurvey":
        opts = node.get("Options") or {}
        if "EOSRedirectURL" in opts:
            opts["EOSRedirectURL"] = "REPLACE_WITH_SONA_URL?survey_code=${e://Field/id}"
        node["Options"] = opts

    # Embedded Data: keep specific fields, including ChatHistory (used by client-side JS)
    if node.get("Type") == "EmbeddedData":
        ed = node.get("EmbeddedData", [])
        cleaned = []
        for item in ed:
            field = (item.get("Field") or "").lower()
            if field in {"id", "condition", "completion_code", "chathistory"}:
                cleaned.append(item)
        node["EmbeddedData"] = cleaned
    return node

def final_scrub(node):
    # Strip credit_token parameters anywhere; replace REB numbers
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if isinstance(v, str):
                # Remove sensitive SONA credit_token values if any remain
                v = re.sub(r'([?&]credit_token=)[^&"\'\s]+', r'\1' + REPLACED, v, flags=re.I)
                # Replace REB numbers in the exact format (REB [#47304]) -> (REB [#XXXXX])
                v = re.sub(r'\(REB\s*\[#\d+\]\)', r'(REB [#XXXXX])', v, flags=re.I)
                node[k] = v
    return node

def main(inp, outp, placeholder_mode: str, keep_division_null: bool):
    with open(inp, "r", encoding="utf-8") as f:
        data = json.load(f)

    # --- Top-level SurveyEntry: ensure required fields exist with placeholders
    placeholders = get_placeholders(placeholder_mode, keep_division_null)
    se = data.get("SurveyEntry", {})
    for k, placeholder in placeholders.items():
        se[k] = placeholder  # None becomes JSON null
    data["SurveyEntry"] = se

    new_elements = []
    for el in data.get("SurveyElements", []):
        typ = el.get("Element")
        payload = el.get("Payload")

        # Remove Preview Link elements entirely
        if typ == "PL":
            continue

        # Remove quota-related elements (avoid shipping broken quotas)
        if typ in {"QG", "QGO", "QO"}:
            continue

        # Remove Trash blocks inside BL payloads
        if typ == "BL" and isinstance(payload, dict):
            pruned = copy.deepcopy(payload)
            for key, blk in list(pruned.items()):
                if isinstance(blk, dict) and blk.get("Type") == "Trash":
                    del pruned[key]
            el["Payload"] = pruned

        # Survey Options (SO): keep external <script src>, drop inline <script>, set redirect placeholder
        if typ == "SO" and isinstance(payload, dict):
            el["Payload"] = sanitize_survey_options_payload(payload)

        # Flow (FL): sanitize nodes recursively
        if typ == "FL" and isinstance(payload, dict):
            def rec(n):
                n = sanitize_flow_node(n)
                if "Flow" in n and isinstance(n["Flow"], list):
                    n["Flow"] = [rec(c) for c in n["Flow"]]
                return n
            el["Payload"]["Flow"] = [rec(n) for n in payload.get("Flow", [])]

        # Questions (SQ): scrub JS tokens & unsafe text; keep everything else
        if typ == "SQ" and isinstance(payload, dict):
            el["Payload"] = sanitize_question(payload)

        new_elements.append(el)

    data["SurveyElements"] = new_elements

    # Final pass: remove sensitive query params & REB numbers
    data = walk(data, final_scrub)

    # --- Write JSON preserving forward-slash escapes as `\/`
    text = json.dumps(
        data,
        ensure_ascii=True,   # keep non-ascii escaped
        indent=2,
        separators=(',', ': ')
    )
    # Force-escape all forward slashes to preserve original QSF style (e.g., "Non-binary \/ third gender")
    text = text.replace('/', r'\/')

    with open(outp, "w", encoding="utf-8") as f:
        f.write(text)

    print(f"Sanitized QSF written to: {outp}")
    if placeholder_mode == "simple":
        print("Note: Using SIMPLE placeholders (UR_PLACEHOLDER/RS_PLACEHOLDER, DivisionID=null).")
        print("      Some API endpoints may reject these; use --placeholder-mode api-safe if needed.")
    else:
        print("Using API-SAFE placeholders (regex-conforming dummy IDs).")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="Input QSF")
    ap.add_argument("output", help="Output cleaned QSF")
    ap.add_argument(
        "--placeholder-mode",
        choices=["simple", "api-safe"],
        default="simple",
        help="simple = UR_PLACEHOLDER/RS_PLACEHOLDER and DivisionID=null (your request). "
             "api-safe = regex-valid dummy IDs for API import."
    )
    ap.add_argument(
        "--keep-division-null",
        action="store_true",
        help="Force DivisionID to be null even in api-safe mode."
    )
    args = ap.parse_args()
    main(args.input, args.output, placeholder_mode=args.placeholder_mode, keep_division_null=args.keep_division_null)

