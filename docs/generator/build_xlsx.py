import json, re, sys
from collections import defaultdict, OrderedDict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

d = json.load(open(sys.argv[1]))
UNUSED = {"court_locator.yml", "description_code.yml"}
SCREENS_ALL = list(d["questions"])
d["questions"] = [q for q in d["questions"] if q["file"] not in UNUSED]
d["code_blocks"] = [c for c in d["code_blocks"] if c["file"] not in UNUSED]
d["attachments"] = [a for a in d["attachments"] if a["file"] not in UNUSED]
d["templates"] = [t for t in d["templates"] if t["file"] not in UNUSED]
OUT = sys.argv[2]

DOC_TITLES = OrderedDict([
    ("confidential_information_sheet_attachment", "Confidential Case Filing Information Sheet"),
    ("petition_attachment", "Petition for Dissolution of Marriage"),
    ("answer_attachment", "Answer (Respondent)"),
    ("certificate_of_dissolution_attachment", "Certificate of Dissolution of Marriage"),
    ("income_statement_attachment", "Statement of Income and Expenses"),
    ("property_statement_attachment", "Statement of Property and Debt"),
    ("judgment_attachment", "Judgment and Decree of Dissolution of Marriage"),
    ("parenting_plan_attachment", "Parenting Plan"),
    ("form_14_attachment", "Form 14 Child Support Worksheet (1 child)"),
    ("form_14_attachment_2", "Form 14 Child Support Worksheet (2 children)"),
    ("form_14_attachment_3", "Form 14 Child Support Worksheet (3 children)"),
    ("form_14_attachment_4", "Form 14 Child Support Worksheet (4 children)"),
    ("form_14_attachment_5", "Form 14 Child Support Worksheet (5 children)"),
    ("form_14_attachment_6", "Form 14 Child Support Worksheet (6 children)"),
    ("notice_of_hearing_attachment", "Notice of Hearing"),
    ("redaction_certification_attachment", "Redaction Certification"),
    ("fee_waiver_attachment", "Fee Waiver (Motion and Affidavit to Proceed as a Poor Person)"),
    ("service_by_mail_notice_attachment", "Notice and Acknowledgment for Service by Mail"),
    ("service_by_mail_affidavit_attachment", "Affidavit of Service by Mail"),
    ("service_by_publication_attachment", "Request for Service by Publication"),
    ("service_by_mail_publication_attachment", "Request for Service by Publication (duplicate definition - see notes)"),
    ("mo_divorce_forms_Post_interview_instructions", "Next Steps instructions"),
])
WHEN = {
    "confidential_information_sheet_attachment": "Petitioner only (user is filing first). Checked by default.",
    "petition_attachment": "Petitioner only. Checked by default.",
    "answer_attachment": "Respondent only (spouse already filed). Checked by default.",
    "certificate_of_dissolution_attachment": "Petitioner only. Checked by default.",
    "income_statement_attachment": "Everyone. Checked by default.",
    "property_statement_attachment": "Everyone. Checked by default.",
    "judgment_attachment": "Petitioner, when the case is not contested. Checked unless user is unsure if contested.",
    "parenting_plan_attachment": "When there are minor children. Checked by default.",
    "form_14_attachment": "With the Parenting Plan, or chosen alone as 'Form 14 only'.",
    "form_14_attachment_2": "Automatically, with Form 14 / Parenting Plan, when there are 2+ children.",
    "form_14_attachment_3": "Automatically, when there are 3+ children.",
    "form_14_attachment_4": "Automatically, when there are 4+ children.",
    "form_14_attachment_5": "Automatically, when there are 5+ children.",
    "form_14_attachment_6": "Automatically, when there are 6 children.",
    "notice_of_hearing_attachment": "Petitioner only. Checked by default.",
    "redaction_certification_attachment": "Always included (not shown as a choice).",
    "fee_waiver_attachment": "Everyone, optional (not checked by default).",
    "service_by_mail_notice_attachment": "Automatically, when the other party will be served by mail.",
    "service_by_mail_affidavit_attachment": "Automatically, when the other party will be served by mail.",
    "service_by_publication_attachment": "Automatically, when the other party will be served by publication.",
    "service_by_mail_publication_attachment": "Not used (duplicate).",
    "mo_divorce_forms_Post_interview_instructions": "Always included in the user's download (not the court bundle).",
}

ALIASES = {
    "children_of_marriage": "Children of the marriage, filtered from the 'children' list.",
    "children_of_marriage_minor": "Minor children of the marriage, filtered from the 'children' list.",
    "petitioner": "Whoever filed first. Same person as users[0] if the user is filing (or filed); otherwise other_parties[0].",
    "respondent": "The spouse who did not file first. Opposite of petitioner.",
    "support_payer": "The parent who pays child support (petitioner or respondent, set in parenting_plan.yml).",
    "support_recipient": "The parent who receives child support.",
    "users": "users[0] is the person using the interview.",
    "other_parties": "other_parties[0] is the user's spouse.",
}

def root(v):
    return re.match(r"[A-Za-z_]\w*", v).group(0)

def norm(v):
    v = v.replace('"', "'")
    v = re.sub(r"\[(\d+|i|j|k|l|m|n)\]", "[i]", v)
    return re.sub(r"\s+", "", v)

VAR_RE = re.compile(r"(?<![\w.'\"])([A-Za-z_]\w*)((?:\[[^\[\]]*\]|\.[A-Za-z_]\w*)*)(\s*\()?")
def var_chains(expr):
    res = []
    # showifdef('a.b') / defined("a.b") name a variable inside quotes
    expr = re.sub(r"\b(?:showifdef|defined)\(\s*['\"]([^'\"]+)['\"]", r"(\1", expr or "")
    for m in VAR_RE.finditer(expr):
        r, chain, call = m.group(1), m.group(2), m.group(3)
        full = r + chain
        if call:
            full = re.sub(r"\.[A-Za-z_]\w*$", "", full) if chain else ""
            if not full:
                continue
        res.append(full)
    return res

# ---------- known variable roots ----------
known_roots = set()
for q in d["questions"]:
    for f in q["fields"]:
        known_roots.add(root(f["var"]))
for o in d["objects"]:
    known_roots.add(root(o["var"]))
for c in d["code_blocks"]:
    for v in c["sets"]:
        known_roots.add(root(v))
for b in d["data_blocks"]:
    known_roots.add(root(b["var"]))
known_roots |= {"users", "other_parties", "petitioner", "respondent", "case", "children", "al_form_type",
                "support_payer", "support_recipient", "trial_court", "people_served", "marriage"}
known_roots -= {"x", "i", "j", "row_item", "temp", "field", "row", "item", "y", "k", "key", "value"}
known_roots = {r for r in known_roots if not r.startswith("temp_")}

def doc_vars(expr):
    out = []
    for v in var_chains(expr):
        if root(v) in known_roots and v not in out:
            out.append(v)
    return out

def doc_key(var):
    m = re.match(r"([A-Za-z_]\w*?)(\[|$|\.)", var)
    return m.group(1) if m else var

# ---------- question lookup ----------
asked = defaultdict(list)       # norm var -> question info
generic_asked = defaultdict(list)  # var with x replaced
for q in d["questions"]:
    for f in q["fields"]:
        info = dict(q=q, f=f)
        nv = norm(f["var"])
        if nv.startswith("x.") or nv.startswith("x["):
            generic_asked[nv].append(info)
        else:
            asked[nv].append(info)
computed = defaultdict(list)
generic_computed = defaultdict(list)
for c in d["code_blocks"]:
    for v in c["sets"]:
        nv = norm(v)
        (generic_computed if (nv.startswith("x.") or nv.startswith("x[")) else computed)[nv].append(c)

def to_generic(nv):
    g = re.sub(r"^[A-Za-z_]\w*(\[i\])?", "x", nv)
    g2 = re.sub(r"^[A-Za-z_]\w*(\[i\])?", "x[i]", nv)
    return [g, g2]

AL_STANDARD = ("name", "address", "birthdate", "phone_number", "email", "mobile_number", "signature", "pronouns")

def lookup(var):
    """Return (asked list, computed list, note) for a variable, trying fallbacks."""
    nv = norm(var)
    tries = [nv]
    # strip dictionary keys from the end: relief['custody'] -> relief
    t = nv
    while re.search(r"\['[^\]]*'\]$|\[\"[^\]]*\"\]$", t):
        t = re.sub(r"\[[^\]]*\]$", "", t)
        tries.append(t)
    for t in tries:
        if asked.get(t) or computed.get(t):
            return asked.get(t, []), computed.get(t, []), "" if t == nv else f"via {t}"
    for t in tries:
        for g in to_generic(t):
            if generic_asked.get(g) or generic_computed.get(g):
                return generic_asked.get(g, []), generic_computed.get(g, []), f"Reused (generic x.) block for {g}"
    r = root(nv)
    rest = nv[len(r):]
    if r in ("children_of_marriage", "children_of_marriage_minor"):
        a2, c2, n2 = lookup("children" + rest)
        if a2 or c2 or n2:
            return a2, c2, f"{r} is the list of children filtered from 'children' - asked as children{rest}" + (f"; {n2}" if n2 else "")
    if r in ("petitioner", "respondent", "support_payer", "support_recipient"):
        for alt in ("users[i]", "other_parties[i]"):
            a2, c2, n2 = lookup(alt + rest)
            if a2 or c2:
                return a2, c2, f"{r} is an alias - see People Aliases; matched {alt.replace('[i]','[0]')}{rest}"
            if n2.startswith("Standard"):
                return a2, c2, n2
    m = re.match(r"^(.*)\.(name)\.(first|middle|last|suffix)$|^(.*)\.(address)\.(address|unit|city|state|zip|county|country)$", nv)
    if m:
        pre = m.group(1) or m.group(4)
        kind = m.group(2) or m.group(5)
        probe = pre + (".name.first" if kind == "name" else ".address.address")
        if probe != nv:
            a2, c2, n2 = lookup(probe)
            if a2 or c2:
                return a2, c2, f"Asked together with {probe} (name/address fields are asked as a group)"
    if m and nv.count(".") >= 2:
        return [], [], ("Asked by the standard Assembly Line name question" if (m.group(2) == "name") else "Asked by the standard Assembly Line address question")
    if r in ("users", "other_parties", "petitioner", "respondent", "children") and any(
            rest.lstrip("[i]").startswith("." + s) for s in AL_STANDARD):
        return [], [], "Standard Assembly Line question (asked by the AssemblyLine package, not this repo)"
    return [], [], ""

def similar(var):
    m = re.search(r"\[i\](\.[A-Za-z_]\w*)$", norm(var))
    if not m:
        return ""
    cands = sorted({k for k in list(asked) + list(generic_asked) if k.endswith("[i]" + m.group(1))})
    return ("Probably asked as: " + ", ".join(cands[:3])) if cands else ""

def where_q(infos):
    seen, out = set(), []
    for i in infos:
        k = (i["q"]["file"], i["q"]["line"])
        if k in seen:
            continue
        seen.add(k)
        out.append(f'{i["q"]["file"]}:{i["q"]["line"]} "{i["q"]["question"][:80]}"')
    return "\n".join(out[:4]) + ("\n…" if len(out) > 4 else "")

def where_c(cs):
    seen, out = set(), []
    for c in cs:
        k = (c["file"], c["line"])
        if k in seen:
            continue
        seen.add(k)
        out.append(f'{c["file"]}:{c["line"]}' + (f' ({c["id"]})' if c["id"] else ""))
    return "\n".join(out[:4]) + ("\n…" if len(out) > 4 else "")

# ---------- styling helpers ----------
FONT = "Arial"
HDR_FILL = PatternFill("solid", start_color="1F3864")
HDR_FONT = Font(name=FONT, bold=True, color="FFFFFF", size=10)
BODY = Font(name=FONT, size=10)
WRAP = Alignment(wrap_text=True, vertical="top")
thin = Side(style="thin", color="BFBFBF")

wb = Workbook()

def sheet(title, headers, rows, widths, table_name=None, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for r in rows:
        ws.append([("" if v is None else v) for v in r])
    for c in ws[1]:
        c.font, c.fill = HDR_FONT, HDR_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font, c.alignment = BODY, WRAP
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"
    if rows:
        ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
        t = Table(displayName=table_name or re.sub(r"\W", "", title), ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
        ws.add_table(t)
    return ws

# ---------- Read Me ----------
ws = wb.active
ws.title = "Read Me"
readme = [
    ("MO Divorce Forms - Interview and Document Index", True),
    ("Companion to the Word guide 'MO Divorce Forms - Maintainer Guide'. Generated from the YAML files on branch section9-fixes (based on xmasfix-clean), December 2026.", False),
    ("", False),
    ("How to use this workbook", True),
    ("Every tab is a filterable table. Click the small arrow in a header to filter, or press Ctrl+F to search the whole workbook.", False),
    ("'File:line' means the YAML file and line number where the item is written. Open that file on GitHub and go to that line to edit it.", False),
    ("", False),
    ("Tabs", True),
    ("Documents - every document the interview can produce, its template file, and when the user gets it.", False),
    ("Screens - every question screen: the file and line, the heading the user sees, and the variables it collects.", False),
    ("Variables - one row per variable: the question label, where it is asked or calculated, and which documents use it.", False),
    ("Document Fields - every fillable field on every PDF form, the code that fills it, and the variables involved.", False),
    ("Word Template Variables - variables used inside the Word (.docx) templates.", False),
    ("Help Text Snippets - the reusable 'template' blocks (collapsible help text, explanations) and where they live.", False),
    ("People Aliases - names that point to the same person (petitioner, respondent, users[0], other_parties[0]...).", False),
    ("", False),
    ("Reading variable names", True),
    ("users[0] = the person using the interview. other_parties[0] = their spouse. children[i] = each child in the list.", False),
    ("A dot means 'part of': users[0].address.city is the city in the user's address.", False),
    ("x. in a variable (for example x.address.county) means a 'generic' question that is reused for several people or items.", False),
    ("Words in square brackets and quotes, like relief['custody'], are one checkbox in a group of checkboxes.", False),
    ("", False),
    ("Limits", True),
    ("This index was built automatically by reading the YAML files. Links between documents and questions are matched by variable name, so a few rows may say 'not found' for values that are calculated in complex ways or come from the Assembly Line package. Treat it as a map, not as a guarantee.", False),
]
for i, (t, bold) in enumerate(readme, 1):
    c = ws.cell(row=i, column=1, value=t)
    c.font = Font(name=FONT, size=14 if i == 1 else 10, bold=bold)
    c.alignment = Alignment(wrap_text=True, vertical="top")
ws.column_dimensions["A"].width = 120

# ---------- Documents ----------
doc_rows = []
addenda = {}
for a in d["attachments"]:
    if a["variable"].endswith(".addendum"):
        addenda[doc_key(a["variable"])] = a["docx"]
for a in d["attachments"]:
    if not a["variable"] or a["variable"].endswith(".addendum"):
        continue
    k = doc_key(a["variable"])
    redacted = "Yes - redacted (court) and unredacted (user) versions" if "[i][j]" in a["variable"] else "No - single version"
    doc_rows.append([
        DOC_TITLES.get(k, a["name"]), k, a["pdf"] or a["docx"], "PDF form" if a["pdf"].endswith(".pdf") else "Word template",
        f'{a["file"]}:{a["line"]}', addenda.get(k, ""), redacted, len(a["fields"]) or "", WHEN.get(k, ""),
    ])
order = list(DOC_TITLES)
doc_rows.sort(key=lambda r: order.index(r[1]) if r[1] in order else 99)
sheet("Documents", ["Document", "Internal name", "Template file (data/templates/)", "Template type",
                    "Defined in (file:line)", "Overflow addendum template", "Redacted copy?", "# PDF fields",
                    "When the user gets it"], doc_rows, [42, 34, 34, 14, 30, 40, 26, 10, 50])

# ---------- Screens ----------
scr_rows = []
for q in SCREENS_ALL:
    vars_ = "\n".join(f["var"] for f in q["fields"])
    kind = "Exit / information screen" if q["event"] else ("Question" if q["fields"] else "Information screen")
    if q["generic"]:
        kind += f" (reused for each {q['generic']})"
    if q["file"] in UNUSED:
        kind = "NOT USED - file is not included in the interview"
    scr_rows.append([q["file"], q["line"], q["id"], q["question"], q["subquestion"][:250], vars_, q["cond"], q["event"], kind])
sheet("Screens", ["File", "Line", "Block id", "Heading the user sees", "Explanation text (start)", "Variables collected",
                  "Only used when (if:)", "Event name", "Kind"], scr_rows, [22, 7, 32, 45, 55, 38, 22, 22, 26])

# ---------- Document fields + usage map ----------
field_rows = []
usage = defaultdict(lambda: defaultdict(list))  # var -> doc title -> [pdf fields]
for a in d["attachments"]:
    if not a["fields"]:
        continue
    k = doc_key(a["variable"])
    title = DOC_TITLES.get(k, a["name"])
    for f in a["fields"]:
        vs = doc_vars(f["expr"])
        static = ""
        if not vs:
            e = f["expr"].strip()
            if re.fullmatch(r'\$\{\s*(""|\'\'|True|False|None)\s*\}', e):
                static = "Always blank/fixed (" + e + ")"
        field_rows.append([title, a["pdf"], f["pdf_field"], f["expr"][:1000], "\n".join(vs), static, f'{a["file"]}:{a["line"]}'])
        for v in vs:
            usage[v][title].append(f["pdf_field"])
for t in d["docx_vars"]:
    k = t["template"]
    title = {
        "mo_divorce_forms_next_steps.docx": "Next Steps instructions",
        "service_by_mail_notice.docx": "Notice and Acknowledgment for Service by Mail",
        "service_by_mail_affidavit.docx": "Affidavit of Service by Mail",
    }.get(k, k.replace("_attachment_addendum.docx", " addendum").replace("_", " ").title())
    for v in t["vars"]:
        if root(v) in known_roots:
            usage[v][title + " (Word)"].append("")

sheet("Document Fields", ["Document", "PDF template", "PDF field name", "What fills it (code)", "Variables used",
                          "Note", "Defined in (file:line of attachment block)"], field_rows, [38, 26, 34, 70, 40, 22, 30])

# ---------- Variables ----------
all_vars = set()
for q in d["questions"]:
    for f in q["fields"]:
        all_vars.add(f["var"])
for v in usage:
    all_vars.add(v)
for c in d["code_blocks"]:
    for v in c["sets"]:
        if not v.startswith("temp_"):
            all_vars.add(v)

def display(v):
    v = v.replace('"', "'")
    if re.match(r"^(users|other_parties)\[0\]", v):
        head, tail = re.match(r"^(\w+\[0\])(.*)$", v).groups()
        return head + re.sub(r"\[\d+\]", "[i]", tail)
    return re.sub(r"\[\d+\]", "[i]", v)

SKIP_ATTR = re.compile(r"\.(gathered|complete|auto_gather|revisit|ask_number|target_number|review_items|there_is_another|there_is_one_other|new_item_name|enabled|overflow_fields.*|_downloadable_files|table|question_code)$")
def internal(v):
    r = root(v)
    return (r.endswith("_attachment") or re.match(r".*_attachment_\d$", r) or r.startswith(("al_", "temp_", "nav", "section_"))
            or r in ("x",) and False or SKIP_ATTR.search(v) is not None or "_bundle" in r)

merged = {}
for v in all_vars:
    dv = display(v)
    if internal(dv):
        continue
    merged.setdefault(dv, []).append(v)
merged_usage = defaultdict(lambda: defaultdict(list))
for dv, origs in merged.items():
    for o in origs:
        for t, fs in usage.get(o, {}).items():
            merged_usage[dv][t].extend(fs)

def sort_key(v):
    return (root(v).lower(), v.lower())

var_rows = []
for v in sorted(merged, key=sort_key):
    a_list, c_list, note = lookup(v)
    labels, dts, choices = [], [], []
    for i in a_list:
        if i["f"]["label"] and i["f"]["label"] != "no label" and i["f"]["label"] not in labels:
            labels.append(i["f"]["label"])
        if i["f"]["datatype"] not in dts:
            dts.append(i["f"]["datatype"])
        if i["f"]["choices"] and i["f"]["choices"] not in choices:
            choices.append(i["f"]["choices"])
    docs = {}
    for t, fs in merged_usage.get(v, {}).items():
        if t.startswith("Form 14 Child Support Worksheet"):
            t = "Form 14 Child Support Worksheets (1-6 children)"
        docs.setdefault(t, []).extend(fs)
    docs_txt = "\n".join(f"{t}" + (f" ({len([x for x in fs if x])} field{'s' if len([x for x in fs if x]) != 1 else ''})" if any(fs) else "")
                         for t, fs in sorted(docs.items()))
    if not a_list and not c_list and not note and any(o.startswith(v + "[") or o.startswith(v + ".") for o in merged if o != v):
        note = "A group or list - see the rows below that start with this name"
    if not a_list and not c_list and not note:
        r = root(v)
        if r in ("petitioner", "respondent", "support_payer", "support_recipient"):
            note = (f"'{r}' is another name for the user or spouse (see People Aliases tab); look for the same ending under users[0], other_parties[0] or x. " + similar(v)).strip()
        elif v in d["assigned"] or norm(v) in d["assigned"]:
            note = "Created as an object or data list (see Screens/Help tabs)"
        else:
            note = similar(v) or "Calculated elsewhere, from a list, or by the Assembly Line package"
    var_rows.append([
        v, "x (generic - reused for many people/items)" if root(v) == "x" else root(v), "\n".join(labels[:3])[:500], "; ".join(dts), "\n".join(choices[:2])[:600],
        where_q(a_list), where_c(c_list), note, docs_txt, len(docs),
    ])
sheet("Variables", ["Variable", "Group (first part of name)", "Question label shown to user", "Answer type",
                    "Choices (label = stored value)", "Asked on screen (file:line \"heading\")", "Calculated in (file:line)",
                    "Note", "Used in documents", "# documents"], var_rows, [44, 20, 50, 14, 45, 50, 32, 34, 48, 10])

# ---------- Word template variables ----------
wt_rows = []
for t in d["docx_vars"]:
    for v, n in sorted(t["vars"].items()):
        if root(v) in known_roots:
            a_list, c_list, note = lookup(v)
            label = next((i["f"]["label"] for i in a_list if i["f"]["label"]), "")
            wt_rows.append([t["template"], v, n, label[:300], where_q(a_list) or where_c(c_list) or note])
sheet("Word Template Variables", ["Word template (data/templates/)", "Variable", "Times used", "Question label",
                                  "Asked / calculated in"], wt_rows, [44, 50, 10, 50, 60])

# ---------- Help text snippets ----------
tp_rows = [[t["name"], t["file"], t["line"], t["subject"], t["content"], t["generic"]] for t in d["templates"]]
sheet("Help Text Snippets", ["Template name", "File", "Line", "Subject / title", "Content (start)", "Generic for"],
      tp_rows, [36, 22, 8, 50, 80, 16])

# ---------- People aliases ----------
al_rows = [
    ["users[0]", "The person using the interview (the user).", "AssemblyLine + shared.yml"],
    ["other_parties[0]", "The user's spouse.", "AssemblyLine + shared.yml"],
    ["petitioner", "Whoever files (or filed) the Petition. If the user is filing or has filed, this is users[0]; if the spouse filed, this is other_parties[0].", "shared.yml:118-127"],
    ["respondent", "The spouse who responds to the Petition. Always the opposite person from petitioner.", "shared.yml:118-127"],
    ["support_payer / support_recipient", "The parent paying / receiving child support on Form 14 and in the Parenting Plan. Based on the answer to the child support question.", "parenting_plan.yml"],
    ["children[i]", "Each child listed. children[0] is the first child, children[1] the second, and so on.", "shared.yml 'Children question'"],
    ["children_of_marriage / children_of_marriage_minor", "Lists built automatically from children[i]: all children of this marriage, and only the minor ones. Questions are asked about children[i]; documents print these filtered lists.", "shared.yml:943"],
    ["people_served[i]", "The people who must be served with the papers (normally the respondent).", "shared.yml"],
    ["case", "The court case: county, court, docket number, division, judge, etc.", "county.yml, shared.yml"],
    ["marriage", "Facts about the marriage: date and place married, separation date, whether it is broken.", "shared.yml, main.yml"],
]
sheet("People Aliases", ["Name in the code", "Who / what it means", "Set in"], al_rows, [32, 100, 32])

wb.save(OUT)
print("rows:", len(doc_rows), len(scr_rows), len(var_rows), len(field_rows), len(wt_rows), len(tp_rows))
unmatched = sum(1 for r in var_rows if not r[5] and not r[6] and r[7].startswith("Calculated elsewhere"))
print("unmatched vars:", unmatched)
