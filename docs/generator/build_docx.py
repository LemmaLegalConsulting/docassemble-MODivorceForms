import re, sys
import openpyxl
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Inches, RGBColor

XLSX, OUT = sys.argv[1], sys.argv[2]
PKG = sys.argv[3] if len(sys.argv) > 3 else "docassemble/MODivorceForms"
BRANCH = sys.argv[4] if len(sys.argv) > 4 else "section9-fixes"
import os
_cache = {}
def _lines(f):
    if f not in _cache:
        base = os.path.join(PKG, f) if f.endswith(".py") or "/" in f else os.path.join(PKG, "data/questions", f)
        _cache[f] = open(base, encoding="utf-8").read().split("\n")
    return _cache[f]
def L(f, pattern, nth=1):
    """Line number of the nth line in file f matching regex pattern."""
    c = 0
    for n, line in enumerate(_lines(f), 1):
        if re.search(pattern, line):
            c += 1
            if c == nth:
                return n
    raise SystemExit(f"anchor not found: {f} {pattern}")
def LALL(f, pattern):
    return [n for n, line in enumerate(_lines(f), 1) if re.search(pattern, line)]
def SIZE(f):
    n = len(_lines(f))
    return f"~{round(n, -2) if n >= 1000 else (round(n, -1) if n >= 100 else n):,} lines"
WB_NAME = "MO Divorce Forms - Variable Index.xlsx"
NAVY = RGBColor(0x1F, 0x38, 0x64)
FONT = "Calibri"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Inches(1))

st = doc.styles
st["Normal"].font.name = FONT
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(6)
st["Normal"].paragraph_format.line_spacing = 1.1
for name, size, before, after in (("Heading 1", 18, 18, 8), ("Heading 2", 14, 14, 6), ("Heading 3", 12, 10, 4)):
    s = st[name]
    s.font.name, s.font.size, s.font.bold, s.font.color.rgb = FONT, Pt(size), True, NAVY
    rpr = s.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(before), Pt(after)
    s.paragraph_format.keep_with_next = True

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")

def runs(p, text, size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1]); r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
            r.font.size = Pt((size or 11) - 1); r.font.color.rgb = RGBColor(0x9C, 0x27, 0x06)
            continue
        elif part.startswith("*"):
            r = p.add_run(part[1:-1]); r.italic = True
        else:
            r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
    return p

def H(text, level=1):
    return doc.add_heading(text, level)

def P(text="", size=None, style=None):
    p = doc.add_paragraph(style=style)
    return runs(p, text, size)

def bullets(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        p.paragraph_format.space_after = Pt(3)
        runs(p, it)

def steps(items):
    # Restart numbering per list by creating a new num instance
    numbering = doc.part.numbering_part.numbering_definitions._numbering
    abstract_id = None
    for p in doc.styles["List Number"].element.iter(qn("w:numId")):
        num_id = p.get(qn("w:val"))
        for n in numbering.findall(qn("w:num")):
            if n.get(qn("w:numId")) == num_id:
                abstract_id = n.find(qn("w:abstractNumId")).get(qn("w:val"))
    new = None
    if abstract_id is not None:
        new = numbering.add_num(int(abstract_id))
        lo = new.add_lvlOverride(ilvl=0)
        lo.add_startOverride(1)
    for it in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.space_after = Pt(3)
        if new is not None:
            pPr = p._p.get_or_add_pPr()
            numPr = pPr.get_or_add_numPr()
            numPr.get_or_add_ilvl().val = 0
            numPr.get_or_add_numId().val = new.numId
        runs(p, it)

def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)

def cell_margins(table, twips=80):
    tblPr = table._tbl.tblPr
    m = OxmlElement("w:tblCellMar")
    for side in ("top", "bottom", "left", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(twips if side in ("left", "right") else 40)); e.set(qn("w:type"), "dxa")
        m.append(e)
    tblPr.append(m)

def table(headers, rows, widths, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    cell_margins(t)
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = RGBColor(255, 255, 255)
        shade(c, "1F3864")
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            lines = str(v).split("\n")
            for li, line in enumerate(lines):
                para = cells[i].paragraphs[0] if li == 0 else cells[i].add_paragraph()
                para.paragraph_format.space_after = Pt(1)
                runs(para, line, size)
            if ri % 2 == 1:
                shade(cells[i], "EEF2F8")
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t

def callout(title, lines, fill="FFF4E0", border="E0A030"):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell_margins(t, 160)
    c = t.rows[0].cells[0]
    c.width = Inches(6.5)
    shade(c, fill)
    tcPr = c._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "8"); e.set(qn("w:color"), border)
        b.append(e)
    tcPr.append(b)
    p = c.paragraphs[0]
    r = p.add_run(title); r.bold = True; r.font.color.rgb = NAVY
    for ln in lines:
        para = c.add_paragraph()
        para.paragraph_format.space_after = Pt(3)
        if ln.startswith("- "):
            para.paragraph_format.left_indent = Inches(0.2)
            runs(para, "•  " + ln[2:])
        else:
            runs(para, ln)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

def howto(title, when, where, step_list, watch=None):
    if title:
        H(title, 3)
    P(f"**When:** {when}")
    P(f"**Where:** {where}")
    steps(step_list)
    if watch:
        P(f"**Watch out:** {watch}")

def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

def add_toc():
    p = doc.add_paragraph()
    r = p.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = 'TOC \\o "1-2" \\h \\z \\u'
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = "Right-click here and choose “Update Field” to build the table of contents."
    f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end")
    for e in (f1, it, f2, t, f3):
        r._r.append(e)
    s = doc.settings.element
    u = OxmlElement("w:updateFields"); u.set(qn("w:val"), "true"); s.append(u)

# footer page numbers
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fr = fp.add_run("MO Divorce Forms – Maintainer Guide   |   Page ")
fr.font.size = Pt(9); fr.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
r = fp.add_run()
for typ, txt in (("begin", None), (None, "PAGE"), ("end", None)):
    if typ:
        e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), typ)
    else:
        e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt
    r._r.append(e)
r.font.size = Pt(9)

# ===================================================================== TITLE
p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(120)
r = p.add_run("MO Divorce Forms"); r.font.size = Pt(32); r.bold = True; r.font.color.rgb = NAVY
p = doc.add_paragraph()
r = p.add_run("Maintainer Guide"); r.font.size = Pt(20); r.font.color.rgb = NAVY
p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(18)
runs(p, "A plain-language guide to the docassemble interview **docassemble-MODivorceForms**: what it does, how its files fit together, and how to update the wording, help text and court forms.", 12)
p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(24)
runs(p, f"Companion workbook: **{WB_NAME}** (full index of screens, variables and form fields)", 10.5)
P("Written for: staff, volunteers and attorneys who edit text. No programming experience is needed for most tasks.", 10.5)
P(f"Based on: branch {BRANCH} of the GitHub repository, December 2026.", 10.5)
page_break()

H("Contents", 1)
add_toc()
page_break()

# ===================================================================== 1
H("1. Start here", 1)
P("This guide is for people who need to keep the MO Divorce Forms interview accurate: fixing a typo, rewording a confusing question, updating a court address, or swapping in a new version of a court form. It explains the interview in everyday language and points you to the exact file to edit.")
P("Use it together with the Excel workbook. The workbook lists every screen, every variable, and every field on every court form. This guide explains how to use that information.")
callout("Six rules for safe editing", [
    "- **Change the words people read, not the names the computer reads.** In `Is your marriage irretrievably broken?: marriage.is_broken`, you can reword the question on the left. Never change `marriage.is_broken` on the right.",
    "- **Keep the spacing exactly as it is.** YAML files use spaces at the start of each line to show structure. Do not use the Tab key, and do not add or remove spaces at the start of a line.",
    "- **Leave code alone.** Do not change anything inside `${ }`, `{{ }}` or `{% %}`, or any line that starts with `%`. You can edit the plain words around them.",
    "- **Do not rename fields on PDF forms.** The interview fills each PDF box by its field name. If a name changes, that box will be blank.",
    "- **Do not remove the `---` lines.** Each one separates two blocks.",
    "- **Test before publishing.** Make the change on a branch, try it in the docassemble Playground, and only then merge it (see section 8.18).",
], fill="EAF1FB", border="1F3864")

# ===================================================================== 2
H("2. Key terms", 1)
P("These words come up throughout this guide and in the files.")
table(["Term", "What it means"], [
    ["Interview", "The whole online questionnaire. Users answer questions, and at the end the interview fills in court forms for them."],
    ["docassemble", "The free, open-source software that runs the interview."],
    ["Assembly Line (AL)", "A shared toolkit built on docassemble by Suffolk LIT Lab. It supplies standard screens (names, addresses, signature, download screen), so some questions you see are not in this repository. They come from the AssemblyLine package."],
    ["YAML file (.yml)", "A text file that holds questions, help text and rules. All of them are in `docassemble/MODivorceForms/data/questions/`."],
    ["Block", "One section of a YAML file, between two `---` lines. A block can be a screen, a calculation, a list of choices, or a document."],
    ["Screen / question block", "A block with a `question:` line. That line is the heading on the page. `subquestion:` is the text below the heading, `fields:` are the boxes or choices, `help:` is the collapsible help, and `under:` is text below the buttons."],
    ["Block id", "The `id:` line at the top of many blocks, for example `id: Bankruptcy`. Use it to find a block. Changing it can break saved answers, so leave it alone."],
    ["Variable", "The name under which an answer is stored, like `users[0].birthdate`. The documents use these names to fill in answers."],
    ["users[0] / other_parties[0]", "The person using the interview, and their spouse."],
    ["petitioner / respondent", "Whoever files first is the petitioner, and the other spouse is the respondent. The interview sets these automatically from the answer to “Has a case been filed?”"],
    ["x. (generic)", "A screen written once and reused. For example, `x.address.county` asks for the county of whichever person (x) is needed."],
    ["[i]", "One item in a list, for example `children[i]` is each child and `real_estate[i]` is each property."],
    ["`${ … }` (Mako)", "Code inside screen text that prints an answer, for example `${ users[0].name.full() }` prints the user's name."],
    ["`% if … / % endif`", "Lines that show the text between them only in some cases. Keep these lines exactly as they are."],
    ["`{{ … }}` and `{% … %}` (Jinja)", "The same idea, but used inside the Word (.docx) templates."],
    ["Template (help snippet)", "A block with `template:`, `subject:` and `content:`. It is reusable text, often shown as a click-to-expand explanation."],
    ["PDF template", "An official court PDF with fillable boxes (fields). The interview maps answers into those boxes."],
    ["Word template", "A .docx file with `{{ }}` placeholders. Used for the Next Steps instructions, the service-by-mail forms, and the overflow addenda."],
    ["Addendum / overflow", "When an answer is too long for a box on the PDF, the extra text goes on an added page built from a Word template ending in `_addendum.docx`."],
    ["Redacted / unredacted", "Most documents come in two copies: a redacted copy for the court file (Social Security numbers and similar data hidden), and an unredacted copy for the user."],
    ["Kickout / exit screen", "A screen that ends the interview because the tool cannot help, for example during bankruptcy."],
    ["Playground", "The docassemble workspace where developers load and test changes before they go live."],
], [1.7, 4.8])

# ===================================================================== 3
H("3. What the interview does", 1)
P("The interview helps a Missouri resident prepare the forms for a **dissolution of marriage** (divorce). It works for both sides of a case:")
bullets([
    "**Petitioner**: the user is starting the divorce (or already filed). They get the Petition, Confidential Case Filing Information Sheet, Certificate of Dissolution, Notice of Hearing, and an optional proposed Judgment.",
    "**Respondent**: the spouse already filed, and the user is responding. They get an Answer.",
    "**Both sides** can get the Statement of Income and Expenses, the Statement of Property and Debt, a Fee Waiver, and, when there are minor children, a Parenting Plan with Form 14 child support worksheets.",
])
P("When the user finishes, they download two bundles. The **court bundle** holds the redacted copies to file. The **user bundle** holds the unredacted copies plus a personalized **Next Steps** instruction document.")

H("3.1 The order of the interview", 2)
P(f"The sidebar sections are listed in `main.yml` (block `sections:`, around line {L("main.yml", r"^sections:")}). The order the questions are asked in is set by the “interview order” blocks near the top of `main.yml`. The user goes through these sections:")
table(["#", "Section (sidebar)", "What is asked", "Main files"], [
    ["1", "Is this the right tool for you?", "Divorce or custody, whether the marriage is broken, bankruptcy, children (including children born outside the marriage and pregnancy), whether a case is already filed, whether it is contested, and where each spouse lives (90-day Missouri residency rule).", "main.yml, shared.yml"],
    ["2", "Help provided", "Which documents the user wants, and what they are asking the court for (custody, name change, property division, maintenance).", "main.yml, petition.yml"],
    ["3", "Case information", "County and courthouse, case number, division and judge (if filed), attorneys, party type codes.", "county.yml, shared.yml"],
    ["4", "Information about you", "Name, prior name, address, residency, contact details, birthdate, SSN, gender, pronouns, race, education, prior marriages, military service.", "shared.yml"],
    ["5", "Information about the other party", "The same details about the spouse.", "shared.yml"],
    ["6", "Marriage", "Date and place of marriage, date of separation, whether the couple lived together in Missouri.", "shared.yml, main.yml"],
    ["7", "Parenting Plan (Parts A and B)", "Legal and physical custody, communications, phone contact, vacations, exchanges, weekly schedule, holiday schedule, dispute resolution, domestic violence, child support, insurance and uncovered medical costs.", "parenting_plan.yml, weekly_scheduler.yml, shared.yml"],
    ["8", "Children", "Each child's details, where they lived for the last 5 years, other custody cases.", "shared.yml"],
    ["9", "Income", "Jobs, self-employment, public benefits, other income, maintenance and child support received.", "shared.yml (uses al_income.py)"],
    ["10", "Expenses", "Monthly expenses, maintenance and child support paid, health insurance and child-care costs.", "shared.yml"],
    ["11", "Assets", "Real estate, vehicles, personal goods, bank accounts, investments, retirement, life insurance, trusts, businesses, farm, other.", "shared.yml"],
    ["12", "Debts", "Secured and unsecured debts and who should pay them.", "shared.yml"],
    ["13", "Service and filing documents", "How the spouse will be served: sheriff, mail, at work, or publication.", "shared.yml, service_by_publication.yml"],
    ["14", "Review your answers", "Review screens for property and parenting plan, additional provisions, signature date, then download.", "main.yml, shared.yml"],
], [0.3, 1.5, 3.4, 1.3])
P("Many questions only appear when the user has picked a document that needs them. For example, race and education are asked only when the Certificate of Dissolution is selected. These rules are the `if … :` lines in the interview order blocks of `main.yml`.")

H("3.2 Exit and warning screens", 2)
P(f"These screens stop the user or warn them. They are all in `main.yml`, roughly lines {L('main.yml', r'^id: Welcome')}–{L('main.yml', r'^id: Presumption of Custody')}.")
table(["Screen (id)", "When it shows", "Type"], [
    ["child custody kickout", "User picked “Child Custody and Support (for parents who are not married)”", "Exit"],
    ["legal separation kickout", "Marriage can be preserved or is not irretrievably broken", "Exit"],
    ["bankruptcy_kickout", "Either spouse is in bankruptcy", "Exit"],
    ["Child Born Outside of Marriage", "A child was born outside the marriage", "Exit"],
    ["Pregnancy", "A spouse is pregnant", "Exit"],
    ["jurisdiction_kickout", "Neither spouse has lived in Missouri for 90 days (petitioner)", "Exit"],
    ["respondent_jurisdiction_kickout", "Neither spouse meets residency and the respondent does not consent", "Exit"],
    ["personal_jurisdiction_warning (both versions)", "The other spouse lives outside Missouri and the couple never lived together in Missouri", "Warning"],
    ["third party custody warning", "Someone other than the parents would have custody. No parenting plan is generated.", "Warning"],
    ["active duty warning", "A spouse is on active military duty (Servicemembers Civil Relief Act)", "Warning"],
    ["Children Born Before Marriage", "Minor children were born before the marriage", "Information"],
    ["mediation information screen", "The case is contested or the user is not sure", "Information"],
], [2.2, 3.4, 0.9])

# ===================================================================== 4
H("4. The documents", 1)
P("Every document is defined in a YAML block that starts with `attachment:`. That block names the template file and maps answers into it. All template files are in `docassemble/MODivorceForms/data/templates/`.")
table(["Document", "Template file", "Defined in", "Who gets it"], [
    ["Confidential Case Filing Information Sheet", "confidential_information_sheet.pdf", "confidential_information_sheet.yml", "Petitioner (default)"],
    ["Petition for Dissolution of Marriage", "petition.pdf", "petition.yml", "Petitioner (default)"],
    ["Answer", "answer.pdf", "answer.yml", "Respondent (default)"],
    ["Certificate of Dissolution of Marriage", "certificate_of_dissolution.pdf", "certificate_of_dissolution.yml", "Petitioner (default)"],
    ["Statement of Income and Expenses", "income_statement.pdf", "income_statement.yml", "Everyone (default)"],
    ["Statement of Property and Debt", "property_statement.pdf", "property_statement.yml", "Everyone (default)"],
    ["Judgment and Decree of Dissolution", "judgment.pdf", "judgment.yml", "Petitioner, uncontested cases"],
    ["Parenting Plan", "parenting_plan.pdf", "parenting_plan.yml", "Minor children (default)"],
    ["Form 14 Child Support Worksheets (1–6 children)", "form_14.pdf (filled up to 6 times)", "form_14.yml", "With the Parenting Plan, or “Form 14 only”"],
    ["Notice of Hearing", "notice_of_hearing.pdf", "notice_of_hearing.yml", "Petitioner (default)"],
    ["Redaction Certification", "redaction_certification.pdf", "redaction_certification.yml", "Always"],
    ["Fee Waiver (Motion to Proceed as a Poor Person)", "fee_waiver.pdf", "fee_waiver.yml", "Optional, anyone"],
    ["Request for Service by Publication", "service_by_publication.pdf", "service_by_publication.yml", "When serving by publication"],
    ["Notice and Acknowledgment for Service by Mail", "service_by_mail_notice.docx", f"shared.yml (~line {L('shared.yml', r'docx template file: service_by_mail_notice.docx')})", "When serving by mail"],
    ["Affidavit of Service by Mail", "service_by_mail_affidavit.docx", f"shared.yml (~line {L('shared.yml', r'docx template file: service_by_mail_affidavit.docx')})", "When serving by mail"],
    ["Next Steps instructions", "mo_divorce_forms_next_steps.docx", f"shared.yml (~line {L('shared.yml', r'docx template file: mo_divorce_forms_next_steps.docx')})", "Always (user bundle)"],
    ["Overflow addenda (one per long form)", "<form>_attachment_addendum.docx", "each form's .yml", "Only when an answer does not fit"],
], [2.1, 1.9, 1.5, 1.0])
P(f"**Which documents are offered** is controlled by the list `doc_list_options` in `main.yml` (around line {L('main.yml', r'^variable name: doc_list_options')}). Each entry has a `label` (what the user sees), a `help` description, `relevant` (when it is offered) and `default` (whether it is pre-checked). Whether a document is actually produced is set in the “per-key document settings” code blocks (`main.yml` around lines {L('main.yml', r'answer_attachment\[i\]\.enabled = True') - 4}–{L('main.yml', r'form_14_attachment_6\.enabled =') + 1}).")
P("**Form 14:** the interview fills a separate Form 14 for each child count from 1 up to the number of children. These worksheets show what support would be as each child stops being covered.")
P("The **Documents** tab of the workbook has this table with exact line numbers. The **Document Fields** tab lists every PDF box and what fills it.")

# ===================================================================== 5
H("5. The files in this repository", 1)
H("5.1 Question files (data/questions/)", 2)
table(["File", "What is in it", "Size"], [
    ["main.yml", "The starting file. Metadata (title, authors, review date), the order of questions, the document choice list, exit screens, the intro and final screens, the sidebar sections, and the download logic.", SIZE("main.yml")],
    ["shared.yml", "Most of the questions: people, children, marriage, income, expenses, assets, debts, service, review screens, the Next Steps and service-by-mail documents. The largest file.", SIZE("shared.yml")],
    ["parenting_plan.yml", "Parenting plan questions (custody, communications, holidays, vacations, insurance, child support) and all the Form 14 child support calculations, plus the Parenting Plan PDF mapping.", SIZE("parenting_plan.yml")],
    ["weekly_scheduler.yml", "The weekly/bi-weekly parenting time schedule builder (exchanges).", SIZE("weekly_scheduler.yml")],
    ["property_statement.yml", "Statement of Property and Debt: extra questions and the PDF mapping (the largest mapping, about 660 fields).", SIZE("property_statement.yml")],
    ["petition.yml", "Petition questions (grounds, allegations, relief) and the Petition PDF mapping.", SIZE("petition.yml")],
    ["answer.yml", "Answer questions (denials, parenting plan agreement, SCRA) and the Answer PDF mapping.", SIZE("answer.yml")],
    ["judgment.yml", "Proposed Judgment: court appearance, third party, former name, and the PDF mapping.", SIZE("judgment.yml")],
    ["confidential_information_sheet.yml", "Confidential Case Filing Information Sheet mapping.", SIZE("confidential_information_sheet.yml")],
    ["form_14.yml", "Six Form 14 PDF mappings (1 to 6 children).", SIZE("form_14.yml")],
    ["income_statement.yml", "Statement of Income and Expenses mapping.", SIZE("income_statement.yml")],
    ["fee_waiver.yml", "Fee waiver (Poor Person) mapping.", SIZE("fee_waiver.yml")],
    ["certificate_of_dissolution.yml", "Certificate of Dissolution mapping.", SIZE("certificate_of_dissolution.yml")],
    ["notice_of_hearing.yml", "Notice of Hearing mapping.", SIZE("notice_of_hearing.yml")],
    ["redaction_certification.yml", "Redaction Certification mapping.", SIZE("redaction_certification.yml")],
    ["service_by_publication.yml", "Questions about trying to find the spouse, and the Service by Publication mapping.", SIZE("service_by_publication.yml")],
    ["county.yml", "Every Missouri county: circuit, Case.net code, legal aid program, and each courthouse's address, phone, hours, website, local rules and photo. Also the county and court questions.", SIZE("county.yml")],
], [1.9, 3.8, 0.8])
H("5.2 Other folders and files", 2)
table(["Location", "What is in it"], [
    ["data/templates/", "Official court PDFs (fillable) and Word templates (Next Steps, service by mail, addenda). See section 4."],
    ["data/static/", "Courthouse photos (`Adair.jpeg` and so on), referenced by the `photo:` lines in county.yml, plus other images shown on screens."],
    ["data/sources/basic_child_support_schedule.json", "Missouri's Form 14 basic child support schedule as data: for each number of children (1–6) and each $50 income step, the support amount. See 8.6."],
    ["data/sources/*.feature", "Automated tests that click through the interview (happy path, edge cases, kickouts, overflow, validation)."],
    ["al_income.py", "Python code for income, expense, asset and job lists. Rarely edited."],
    ["jod_functions.py", "Small Python helpers, including the child support lookup and the wording printed for some choices (see 8.12)."],
    ["progressivedisclosure.py", "Shows the click-to-expand help."],
    [".github/workflows/", "Automatic checks run on GitHub when changes are pushed: build the package, check Word template syntax, and compare Word documents."],
    ["setup.py / pyproject.toml", "Package settings (version number, dependencies). Bump the version when releasing."],
], [2.3, 4.2])

# ===================================================================== 6
H("6. How screens, variables and documents connect", 1)
P("Every answer flows through the same chain:")
steps([
    "A **screen** in a YAML file asks a question and stores the answer in a **variable**, for example `marriage.separation_date`.",
    "Sometimes a **code block** calculates new values from answers, for example `number_of_children` or `support_payer.presumed_child_support_amount_12`.",
    "A **document mapping** (the `fields:` under `attachment:`) puts the variable into a PDF box: `\"marriage_last_resided_date\": ${ format_date(marriage.separation_date, format='M/d/yyyy') }`. Word templates use the same variable inside `{{ }}`.",
])
P("To trace any piece of text on a finished form back to its question:")
steps([
    "Open the **Document Fields** tab and filter **Document** to the form.",
    "Find the PDF field. Its name usually matches the label on the paper form. The **Variables used** column shows which answers fill it.",
    "Look up that variable on the **Variables** tab. **Asked on screen** gives the file, line and heading of the question.",
])
P("To go the other way (“if I change this question, which forms are affected?”), look up the variable on the **Variables** tab and read **Used in documents**.")
H("6.1 The most widely used variables", 2)
P("These variables appear in the most documents. Treat them with extra care.")

wb = openpyxl.load_workbook(XLSX, read_only=True)
rows = list(wb["Variables"].iter_rows(values_only=True))[1:]
rows = [r for r in rows if r[9] and not r[0].startswith(("x.", "x["))]
rows.sort(key=lambda r: (-r[9], r[0]))
top = []
seen = set()
for r in rows:
    if r[0].endswith(".there_are_any"):
        continue
    k = re.sub(r"\.name\.(first|middle|last|suffix)$", ".name", r[0])
    if k in seen:
        continue
    seen.add(k)
    note = r[7] or ""
    if r[2]:
        label = r[2].split("\n")[0]
    elif "Assembly Line name" in note or (note.startswith("Standard") and ".name" in r[0]):
        label = "Name (standard Assembly Line question)"
    elif "another name for" in note:
        label = "Alias for the user or spouse (see People Aliases tab)"
    elif r[6]:
        label = "Calculated (" + r[6].split("\n")[0] + ")"
    else:
        label = note.split(";")[0]
    label = re.sub(r"\$\{[^}]*\}", "…", label)[:90]
    top.append([k, label, str(r[9])])
    if len(top) == 30:
        break
table(["Variable", "Question label or note", "# docs"], top, [2.4, 3.5, 0.6], size=9)

# ===================================================================== 7
H("7. Finding where something is", 1)
H("7.1 Find a screen", 2)
steps([
    "Copy a short, unusual phrase from the screen, avoiding names or amounts that change from user to user.",
    "In the workbook, open the **Screens** tab, press Ctrl+F and paste the phrase. The row gives the file and line number.",
    "If it is not there, the phrase is probably in the explanation text further down. Search GitHub instead: open the repository, press the `/` key or use the search box, and search for the phrase. Choose “Code” results.",
    "If nothing is found anywhere, the screen probably comes from the Assembly Line package (for example the standard name, address or signature screens). Those are changed in that package, not here.",
])
H("7.2 Find text on a finished form", 2)
bullets([
    "**Text typed by the user** (names, amounts): find the PDF field on the **Document Fields** tab, then follow the variable as described in section 6.",
    "**Fixed text printed on the PDF** (headings, legal language): this text is part of the court's PDF and cannot be changed in YAML. See 8.4.",
    "**Fixed text in a Word document** (Next Steps, service by mail, addenda): edit the .docx in Word. See 8.3.",
    "**Long sentences built from choices** (for example the child support payment wording): look in the form's `fields:` mapping, or in `jod_functions.py` (see 8.12).",
])
H("7.3 Find a help text snippet", 2)
P("Click-to-expand help is usually a `template:` block. The **Help Text Snippets** tab lists all of them with file and line.")

# ===================================================================== 8
H("8. Common updates and how to make them", 1)
P("Each task below says when it is needed, where to edit, and the steps. Edits are made on GitHub, either in the browser (the pencil icon on a file) or in an editor, and tested in the Playground before release (8.18). Tasks marked **[Developer]** involve code. Ask a developer to do them or check your work.")

H("8.1 Reword a question, explanation or help text", 2)
howto("", "A question is confusing, there is a typo, or the law or practice changed.",
      "The file and line from the Screens tab (usually main.yml, shared.yml, parenting_plan.yml or petition.yml).",
      ["Find the block (section 7).",
       "Edit only the text after `question:`, `subquestion:`, `help:`, `under:`, `note:`, or the label to the left of a field's colon.",
       "Keep the indentation of every line the same. Multi-line text after `subquestion: |` must stay indented by the same number of spaces.",
       "If a label contains a colon (`:`), wrap the whole label in double quotes, for example `- \"Note: this is optional\": some_variable`.",
       "Commit the change on a branch and test it."],
      "Markdown works in screen text: `**bold**`, `*italic*`, `[link text](https://…)`, and a blank line starts a new paragraph.")
P(f"Example: the respondent's personal jurisdiction warning (`main.yml` line {L('main.yml', r'If you do not live in Missouri currently')}) once said “If **your** do not live in Missouri…”. Correcting it to “If you do not…” was a safe text-only edit: only the words changed.")

H("8.2 Change the wording of a choice", 2)
howto("", "A radio button or checkbox label needs rewording.",
      "The `choices:` under the field.",
      ["Choices are written as `- \"Label the user sees\": stored_value`, for example `- \"Divorce (this includes child custody and support)\": Divorce`.",
       "Change **only** the label on the left.",
       "Leave the stored value on the right unchanged. The rules and documents check for that exact value (`case_type == \"Divorce\"`)."],
      "Some choices have no separate value (for example `- Other`). Then the label is the stored value, and changing it breaks the rules that test for it. Ask a developer first.")

H("8.3 Edit a Word template (Next Steps, service by mail, addenda)", 2)
howto("", "The filing instructions change, a court process changes, or there is a typo in a generated Word document.",
      "`data/templates/mo_divorce_forms_next_steps.docx`, `service_by_mail_notice.docx`, `service_by_mail_affidavit.docx`, or `*_attachment_addendum.docx`.",
      ["Download the .docx from GitHub (“Download raw file”).",
       "Open it in Microsoft Word with track changes **off**. Edit the plain text as usual.",
       "Do not edit anything inside `{{ }}`, `{% %}`, `{%p %}` or `{%tr %}`. Those lines control what appears. Keep each `{%p if … %}` paired with its `{%p endif %}`.",
       "Avoid “smart quotes” inside the `{{ }}` and `{% %}` tags. If Word turns `\"` into curly quotes inside a tag, the template can fail. (Turn off AutoFormat As You Type › “Straight quotes with smart quotes” while editing.)",
       "Save as .docx (not .doc) with the same file name and upload it to the same folder on GitHub.",
       "The GitHub check “Validate DOCX Templates” runs automatically. If it fails, the error names the broken tag."],
      "The Next Steps document has separate sections for petitioners and respondents, with and without children, and filed or not filed. A change usually has to be repeated in every matching section.")

H("8.4 The court releases a new version of a PDF form", 2)
howto("", "The Missouri courts publish a revised form, for example a new Parenting Plan or Form 14.",
      "`data/templates/<form>.pdf` and the matching `fields:` list in `<form>.yml`.",
      ["Get the new fillable PDF. Use a PDF editor (Adobe Acrobat Pro or similar) to add or rename form fields so they match the **old** field names wherever the boxes mean the same thing. The Document Fields tab lists every old name.",
       "For boxes that are new, add a field name. Ask a developer to add a line to the `fields:` list (`- \"new_field_name\": ${ some_variable }`), and a question if the information is not already collected.",
       "For boxes that were removed, the matching line in `fields:` can be deleted.",
       "Replace the old PDF in `data/templates/` with the new one, keeping the same file name.",
       "Update `original_form` and `original_form_published_on` in the metadata at the top of `main.yml` if relevant.",
       "Run the interview to the end and check every page of the new form, including the redacted copy."],
      "Checkboxes in PDFs are filled with True/False expressions. If the new form uses different “on” values for checkboxes or radio groups, a developer may need to adjust them.")

H("8.5 Update a courthouse address, phone, hours, website, or legal aid program", 2)
howto("", "A courthouse moves, changes its phone or hours, or a county's legal aid provider changes.",
      f"`county.yml`, the `county_dictionary` block (starts around line {L('county.yml', r'^variable name: county_dictionary')}), in alphabetical order by county.",
      ["Search county.yml for the county name, for example `Adair County:`.",
       "Edit the value after the colon on the line you need: `address:`, `city:`, `zip:`, `phone:`, `rules:` (local rules link), `website:`, `schedule:` (hours), `legal_aid_program:` or `legal_aid_program_website:`.",
       "To add a second courthouse, copy an entire `- name:` entry, including all of its indented lines, and paste it directly below with the same indentation.",
       "To change a courthouse photo, upload the image to `data/static/` and put its exact file name on the `photo:` line."],
      "Values like `phone: (660) 665-2552` are fine as they are, but if a value contains a colon followed by a space, or starts with a special character like `@`, `*` or `%`, put it in double quotes. These details appear in the Next Steps document and on the forms.")

H("8.6 Update the Form 14 child support schedule [Developer]", 2)
howto("", "The Missouri Supreme Court revises the Form 14 schedule of basic child support obligations, typically every few years.",
      f"`data/sources/basic_child_support_schedule.json`. The income limits (currently $1,300 and $40,000 combined monthly income) are in `parenting_plan.yml` around lines {L('parenting_plan.yml', r'monthly_income_1 < 1300')}–{L('parenting_plan.yml', r'combined_income_index = 40000')}.",
      ["Get the new schedule table from the courts.",
       "The JSON is organized as number of children (\"1\" to \"6\"), then combined monthly income in $50 steps (\"1300\", \"1350\", …), then `obligation` (the amount) and `poverty` (true/false for the shaded low-income area).",
       "Convert the new table into the same structure. This is best done with a short script, not by hand. Then replace the file.",
       "If the lowest or highest income on the schedule changes, update the 1300 / 40000 numbers in parenting_plan.yml.",
       "Check that the PDF `form_14.pdf` is the matching revision (see 8.4), then test cases with 1, 3 and 6 children."])

H("8.7 Update the minimum-wage income assumption", 2)
howto("", "Missouri's minimum wage changes (usually every January).",
      f"`shared.yml` around lines {L('shared.yml', r'monthly income of \$2600')}–{L('shared.yml', r'Income is assumed based on minimum wage')} (the screen about the other party's income when the user doesn't know it).",
      ["The text says the spouse can be assumed to earn “$2600, which is minimum wage, working 40 hours per week”, and the field `default: 2600` pre-fills that amount.",
       "Calculate the new monthly amount: hourly minimum wage × 40 × 52 ÷ 12, rounded.",
       "Change both the number in the sentence and the `default:` number."])

H("8.8 Change which documents are offered, or their descriptions", 2)
howto("", "A form becomes required or optional, or its description needs updating.",
      f"`main.yml`, `doc_list_options`, around line {L('main.yml', r'^variable name: doc_list_options')}.",
      ["Each document is one entry with `label`, `value`, `relevant`, `default` and `help`.",
       "To reword the description, edit the text inside the quotes on the line under `help: |`. Keep the outer double quotes.",
       "To pre-check or un-check a document, change `default:` to `True` or `False`.",
       "Do not change `value:`. Changing `relevant:` (who sees the document) is a logic change, so ask a developer."],
      "The text under the checkboxes (“In addition to the documents you select above…”) is the `under:` text of the “document choice” screen just above that list.")

H("8.9 Update or replace a help video", 2)
howto("", "A video is replaced or a link breaks.",
      "Lines like `[YOUTUBE mUQoXFwO5fU]` in main.yml (lines " + ", ".join(map(str, LALL('main.yml', r'\[YOUTUBE'))) + ") and shared.yml (lines " + ", ".join(map(str, LALL('shared.yml', r'\[YOUTUBE'))) + ").",
      ["The code after YOUTUBE is the video ID, the part after `v=` in a YouTube link.",
       "Replace only the ID, keeping `[YOUTUBE ` and the closing `]`."])

H("8.10 Update exit screens, legal citations and outside links", 2)
howto("", "A statute or rule number changes, a website moves, or the wording on an exit screen needs updating.",
      f"Exit screens: main.yml lines {L('main.yml', r'^id: Welcome')}–{L('main.yml', r'^id: Presumption of Custody')} (section 3.2). Links to courts.mo.gov and other sites appear throughout. Search for `http`.",
      ["Links are written `[text shown](https://address)`. Change the address inside the parentheses.",
       "Citations such as “11 USC § 362(b)(2)(A)(iv)” or “RSMo 506.150” are plain text and safe to edit."],
      "Citations that appear on PDF forms are part of the court's PDF. The service-by-mail notice cites RSMo 506.150 inside its Word template.")

H("8.11 Change the holiday list in the parenting plan", 2)
howto("", "You want to add, remove or reword a holiday, or change which parent has it by default in even and odd years.",
      f"`parenting_plan.yml`: the `holidays` list (around line {L('parenting_plan.yml', r'^variable name: holidays')}) and the “holidays intro” checkbox screen (around line {L('parenting_plan.yml', r'^id: holidays intro')}).",
      ["To reword a holiday, change its `description:` and the matching label on the holidays intro screen.",
       "To swap the default parent, swap the `${ petitioner.name.full() }` and `${ respondent.name.full() }` values on `even_default` and `odd_default`.",
       "Adding or removing a holiday also changes the Parenting Plan PDF mapping. **[Developer]**"])

H("8.12 Change the wording printed for some choices [Developer]", 2)
howto("", "A sentence printed on the Parenting Plan or Judgment, such as how child support is paid, needs rewording.",
      f"`jod_functions.py`, the `_CHOICE_LABELS` list (starts at line {L('jod_functions.py', r'^_CHOICE_LABELS')}).",
      ["Each line is `\"stored_value\": \"Text printed on the form\",`.",
       "Change only the text in the second set of quotes, and keep the comma at the end.",
       "Make the same change to the matching choice label in the YAML screen, so the screen and the form say the same thing."],
      "This is a Python file, so a missing quote or comma stops the whole interview from loading. Have a developer review the change.")

H("8.13 Rename sidebar sections", 2)
howto("", "You want different section names in the left-hand navigation.",
      f"`main.yml`, the `sections:` block (around line {L('main.yml', r'^sections:')}) and the `al_nav_sections` block just below it.",
      ["Change the text after the colon (for example `Help provided`), not the short name before it (`relief`)."])

H("8.14 Update the interview's title, description, authors, or review date", 2)
howto("", "A periodic review is finished, an author joins or leaves, or the description needs updating.",
      f"`main.yml`, the `metadata:` block (lines {L('main.yml', r'^metadata:')}–{L('main.yml', r'^  update_notes:')}).",
      ["`title`, `short title` and `description` are shown in interview listings.",
       "`before_you_start` is the “what to gather” and “what to do after” checklist shown before the interview starts. Each item is a line starting with `1. ` (Markdown numbers them automatically).",
       "Update `review_date` (currently 2025-03-13) after each review.",
       "`authors` is a simple list, one name per line, each starting with `- `."])

H("8.15 Update the intro and final screens", 2)
howto("", "The welcome text, the three-step description, or the closing instructions change.",
      f"`main.yml`: “basic questions intro screen” (around line {L('main.yml', r'^id: basic questions intro screen')}), “Welcome” (line {L('main.yml', r'^id: Welcome')}), and the service and filing instruction screens around lines {L('main.yml', r'^id: Publication Service Information Screen')}–{L('main.yml', r'^id: Final Page')}.",
      ["Edit the text as in 8.1."])

H("8.16 Add or change asset, debt, income or expense categories [Developer]", 2)
howto("", "A new kind of property, benefit or expense needs its own option.",
      f"`shared.yml`, the `terms_ordered` lists (for example `real_estate.terms_ordered` around line {L('shared.yml', r'^variable name: real_estate.terms_ordered')}, `x.expenses.terms_ordered` around line {L('shared.yml', r'^variable name: x.expenses.terms_ordered')}).",
      ["Rewording an existing label is safe: change the text after the colon only.",
       "Adding a category usually also needs a place on the PDF (the Statement of Property or Income Statement mapping), so a developer should do it."])

H("8.17 Change rules about who sees a question [Developer]", 2)
P(f"Questions are skipped or shown by the `if` lines in the interview-order blocks of `main.yml` (lines {L('main.yml', r'^id: interview order certificate')}–{L('main.yml', r'^###################### Main order')}), and by `show if:` under individual fields. These are logic, not text. Describe the change you want (for example “only ask about pronouns when the Confidential Information Sheet is selected”) and have a developer make it.")

H("8.18 Test and publish a change", 2)
steps([
    "On GitHub, make your edit on a **new branch**, not on `main`. When you save, choose “Create a new branch” and then open a pull request.",
    "Wait for the automatic checks on the pull request (build, Word template validation). A red ✗ means something is broken. Click it to see what.",
    "In docassemble, open **Playground › Packages**, pull the branch from GitHub, and run `main.yml`. Go through the screens you changed and download the documents they affect.",
    "When you are satisfied, merge the pull request. A developer (or the server's package update) installs the new version on the live server. Bump the version number in `setup.py` for each release.",
])
callout("If the interview shows an error after your change", [
    "- Most errors after a text edit come from **indentation** (a line moved left or right), a **colon** in an unquoted label, or an **unmatched quote**.",
    "- The error usually gives a file name and line number. Look at that line and the line just above it.",
    "- You can always undo: on GitHub, open the file's History and copy back the previous version.",
])

# ===================================================================== 9
H("9. Fixes made and remaining notes", 1)
P("While this guide was being written, the problems below were found and fixed on branch **section9-fixes**, which starts from **xmasfix-clean**. Line numbers refer to that branch.")
table(["#", "Where", "Problem", "Fix made"], [
    ["1", f"main.yml:{L('main.yml', r'If you do not live in Missouri currently')}", "Typo in the respondent's personal jurisdiction warning: “If your do not live in Missouri…”", "Changed to “If you do not live in Missouri…”."],
    ["2", f"petition.yml:{L('petition.yml', r'^  filename: petition')}", "The Petition's file name was missing a `$`, so the code was not run and the braces appeared in the downloaded file name.", "Added the `$`, matching the other forms. The files are now named petition.pdf and petition_unredacted.pdf."],
    ["3", "mo_divorce_forms_next_steps.docx (title)", "The heading began “PRIYA – …’S NEXT STEPS”, which looked like a leftover project name.", "Removed “PRIYA – ”. The heading now reads “<USER NAME>’S NEXT STEPS”. *If PRIYA was intentional branding, restore it in Word.*"],
    ["4", "shared.yml (service by publication)", "A duplicate “Request for Service by Publication” attachment pointed at a file that does not exist (`service_by_publication.docx`) under a variable nothing used.", "Removed the duplicate. The working version is still in service_by_publication.yml."],
    ["5", "service_by_mail_notice.docx, service_by_mail_affidavit.docx", "These printed `{{ case.number }}` and `{{ case.division }}`, which are never set. The interview stores them as `case.docket_number` and `case.division_number`.", "Now print `showifdef('case.docket_number')` and `showifdef('case.division_number')`, which leave the space blank if the user has no case number yet instead of causing an error."],
    ["6", f"certificate_of_dissolution.yml:{L('certificate_of_dissolution.yml', r'marriage_decree_court')}", "The `marriage_decree_court` box used `case.court`, which is never set.", "Now uses `showifdef('case.court_name')`, the courthouse picked in the case information section."],
    ["7", "court_locator.yml, description_code.yml", "Two unused files.", "Already removed on xmasfix-clean. No change needed."],
    ["8", "notice_of_hearing.yml", "Redefined `al_user_bundle` and `al_court_bundle` with only the Notice of Hearing. main.yml's definitions were the ones used.", "Removed the duplicate bundle definitions."],
    ["9", f"main.yml metadata (lines {L('main.yml', r'^  before_you_start:')}–{L('main.yml', r'^  maturity:')-1})", "`before_you_start` had empty numbered items and said the interview asks for “a Certificate of dissolution of marriage”.", "Wrote a short description and filled in the “gather” and “when you are finished” lists. Edit the wording as needed (see 8.14)."],
], [0.3, 1.6, 2.4, 2.2], size=9)
H("9.1 Still open", 2)
P("These were noticed but deliberately left alone. A developer should decide what to do.")
bullets([
    f"**notice_of_hearing.yml** still has a leftover `mandatory: True` block (line {L('notice_of_hearing.yml', r'^mandatory: True')}) and a `notice_of_hearing_attachment.enabled = True` block. They come from when the Notice of Hearing was a stand-alone interview. main.yml's own settings take priority, so they have no effect today, but they could be removed to avoid confusion.",
    "**original_form** in main.yml's metadata lists only the 11th Circuit's Certificate of Dissolution. It could list the statewide forms instead.",
    "**Testing:** the fixes were checked by reading the files and confirming every YAML block still parses. They have not been run end-to-end in the Playground. Before merging, run the interview once as a petitioner serving by mail (to check the case number and division on the service-by-mail forms) and download the Petition and Next Steps documents.",
])

# ===================================================================== 10
H("10. About the Excel workbook", 1)
P(f"**{WB_NAME}** was built automatically by reading every YAML file and Word template. It has these tabs:")
table(["Tab", "Use it to…"], [
    ["Read Me", "Learn how to read the workbook."],
    ["Documents", "See every document, its template, the YAML block that defines it, whether it has a redacted copy, and when it is produced."],
    ["Screens", "Find a screen by its heading or text and get its file and line. Lists the variables each screen collects and any condition."],
    ["Variables", "See, for each variable, its question label, answer type, choices, where it is asked or calculated, and which documents use it."],
    ["Document Fields", "See every fillable field on every PDF, the code that fills it, and the variables involved. Fields that are always blank are marked."],
    ["Word Template Variables", "See which variables each Word template uses."],
    ["Help Text Snippets", "See every reusable help or explanation block, with file and line."],
    ["People Aliases", "See which names refer to the same person (petitioner, respondent, users[0]…)."],
], [1.8, 4.7])
P("The links between documents and questions were matched by variable name. Where a variable is calculated, or is asked by the standard Assembly Line screens, the **Note** column says so. Line numbers are for the version of the files this guide was based on. If the files have changed since, search by block id or text instead.")
P("To regenerate the workbook after major changes, ask a developer to run the extraction script used to produce it (kept with this documentation).")

doc.save(OUT)
print("saved", OUT)
